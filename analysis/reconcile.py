"""
Post-migration reconciliation and outcome measurement.

Compares the legacy extract with what actually landed in PostgreSQL, scores the
validator against the answer key, and runs anomaly checks on the loaded data to
find bad rows that no validation rule covers. Produces a Markdown report and a
triage file of flagged rows.

Export the target table first:
    docker compose exec postgres psql -U medlog -d medlog \
      -c "\\copy (SELECT * FROM migrated_item WHERE record_id LIKE 'LEG%') TO STDOUT WITH CSV HEADER" \
      > data/target_export.csv

Then:
    uv run analysis/reconcile.py
"""
import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

DATA = Path(__file__).resolve().parent.parent / "data"
Z_THRESHOLD = 3.5          # robust z-score cut-off for outliers (Iglewicz & Hoaglin)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load(args):
    for path in (args.source, args.answer_key, args.target):
        if not path.exists() or path.stat().st_size == 0:
            sys.exit(f"{path.name} is missing or empty. Is Docker running, and has NiFi "
                     f"loaded the data? See the README quick start.")
    src = pd.read_csv(args.source, dtype=str, keep_default_na=False)
    src["row_number"] = np.arange(1, len(src) + 1)
    key = pd.read_csv(args.answer_key, dtype={"record_id": str})
    if "covered_by_rule" not in key:            # answer keys from older generator versions
        key["covered_by_rule"] = "yes"
    tgt = pd.read_csv(args.target, dtype={"record_id": str, "nsn": str})
    return src, key, tgt


def money(x) -> Decimal:
    """Exact decimal arithmetic for dollar amounts (never float)."""
    try:
        return Decimal(str(x).strip())
    except Exception:
        return Decimal(0)


def control_totals(df: pd.DataFrame) -> dict:
    qty = pd.to_numeric(df["quantity_on_hand"], errors="coerce").fillna(0).astype("int64")
    value = sum((money(p) * int(q) for q, p in zip(qty, df["unit_price"])), Decimal(0))
    return {"records": len(df), "total_qty": int(qty.sum()), "extended_value": value}


def fmt(v) -> str:
    return f"${v:,.2f}" if isinstance(v, Decimal) else f"{v:,}"


# ---------------------------------------------------------------------------
# Anomaly checks: things no validation rule looks at
# ---------------------------------------------------------------------------
def robust_z(values: pd.Series) -> pd.Series:
    """Modified z-score: (x - median) / (1.4826 * MAD). Resistant to the outliers it hunts."""
    med = values.median()
    mad = (values - med).abs().median()
    if mad == 0 or np.isnan(mad):
        return pd.Series(0.0, index=values.index)
    return (values - med) / (1.4826 * mad)


def anomaly_checks(tgt: pd.DataFrame) -> pd.DataFrame:
    t = tgt.copy()
    t["log_qty"] = np.log1p(t["quantity_on_hand"].astype(float))
    t["log_price"] = np.log(t["unit_price"].astype(float))
    by_item = t.groupby("item_description")

    # A1 / A2: statistical outliers, compared only against the same item
    t["z_qty"] = by_item["log_qty"].transform(robust_z)
    t["z_price"] = by_item["log_price"].transform(robust_z)

    # A3: consistency - a transaction can't happen in the future
    txn = pd.to_datetime(t["last_transaction_date"], errors="coerce")
    future = txn > pd.Timestamp(date.today())

    # A4: consistency - the NSN's supply class (first 4 digits) should match what
    #     every other record for the same item uses
    t["fsc"] = t["nsn"].str[:4]
    usual_fsc = by_item["fsc"].agg(lambda s: s.mode().iloc[0])
    fsc_mismatch = t["fsc"] != t["item_description"].map(usual_fsc)

    checks = {
        "A1 quantity outlier": t["z_qty"].abs() > Z_THRESHOLD,
        "A2 price outlier": t["z_price"].abs() > Z_THRESHOLD,
        "A3 future transaction date": future,
        "A4 NSN class doesn't match item": fsc_mismatch,
    }
    for name, mask in checks.items():
        t[name] = mask
    t["flags"] = [", ".join(n.split(" ", 1)[0] for n, m in checks.items() if m.loc[i])
                  for i in t.index]
    t["flagged"] = t["flags"] != ""
    return t, list(checks)


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DATA / "legacy_inventory.csv")
    ap.add_argument("--answer-key", type=Path, default=DATA / "answer_key.csv")
    ap.add_argument("--target", type=Path, default=DATA / "target_export.csv")
    ap.add_argument("--report", type=Path, default=DATA / "reconciliation_report.md")
    ap.add_argument("--flags", type=Path, default=DATA / "anomaly_flags.csv")
    args = ap.parse_args()

    src, key, tgt = load(args)
    rejects = key[key.expected_outcome == "REJECT"]
    reject_rows = set(rejects.row_number)
    src["should_load"] = ~src.row_number.isin(reject_rows)
    src["loaded"] = src.record_id.isin(set(tgt.record_id))
    # A duplicated record_id is "loaded" for both rows; only the first, clean row should count.
    src.loc[src.row_number.isin(reject_rows) & src.duplicated("record_id"), "loaded"] = False
    src = src.merge(key[["row_number", "injected_defect", "covered_by_rule"]], on="row_number", how="left")

    expected = src[src.should_load]
    lines = ["# Migration reconciliation report", ""]

    # 1. Record counts and control totals ---------------------------------
    exp_tot, tgt_tot = control_totals(expected), control_totals(tgt)
    lines += ["## 1. Control totals (expected clean source vs. PostgreSQL target)", "",
              "| Measure | Expected | Target | Difference |", "|---|---:|---:|---:|"]
    for k in exp_tot:
        lines.append(f"| {k} | {fmt(exp_tot[k])} | {fmt(tgt_tot[k])} | {fmt(tgt_tot[k] - exp_tot[k])} |")
    lines += ["", "Any difference is bad data that passed validation; sections 2 and 5 show what it is.", ""]

    # 2. Validator accuracy vs. answer key ---------------------------------
    tp = int((~src.should_load & ~src.loaded).sum())   # bad row correctly blocked
    fn = int((~src.should_load & src.loaded).sum())    # bad row leaked into target
    fp = int((src.should_load & ~src.loaded).sum())    # good row wrongly blocked
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    bad = src[~src.should_load]
    rec_by_cov = bad.groupby("covered_by_rule")["loaded"].agg(lambda s: 1 - s.mean())
    lines += ["## 2. Validator accuracy (rejections vs. injected defects)", "",
              f"- Defective rows correctly rejected (TP): **{tp}**",
              f"- Defective rows that leaked into target (FN): **{fn}**",
              f"- Clean rows wrongly rejected (FP): **{fp}**",
              f"- Precision: **{precision:.3f}**  |  Overall recall: **{recall:.3f}**",
              f"- Recall on defect types a rule covers: **{rec_by_cov.get('yes', float('nan')):.3f}**",
              f"- Recall on defect types no rule covers: **{rec_by_cov.get('no', float('nan')):.3f}**", ""]
    by_defect = (bad.groupby(["covered_by_rule", "injected_defect"])["loaded"]
                 .agg(injected="size", leaked="sum").reset_index()
                 .sort_values(["covered_by_rule", "injected_defect"], ascending=[False, True]))
    lines += ["| Defect type | Rule covers it | Injected | Leaked |", "|---|---|---:|---:|"]
    lines += [f"| {r.injected_defect} | {r.covered_by_rule} | {r.injected} | {int(r.leaked)} |"
              for r in by_defect.itertuples()]
    lines.append("")

    # 3. Distribution checks: did the migration bias the data? -------------
    src_price = pd.to_numeric(src["unit_price"], errors="coerce").dropna()
    src_price = src_price[src_price > 0]
    ks = stats.ks_2samp(src_price, tgt["unit_price"].astype(float))
    uoi = pd.crosstab(
        pd.concat([src["unit_of_issue"].str.upper(), tgt["unit_of_issue"]]),
        ["source"] * len(src) + ["target"] * len(tgt))
    uoi = uoi[(uoi > 0).all(axis=1)]                    # drop codes that only exist in bad source rows
    chi2, p_uoi, dof, _ = stats.chi2_contingency(uoi)
    lines += ["## 3. Distribution checks", "",
              f"- Unit price, two-sample Kolmogorov-Smirnov: D = {ks.statistic:.4f}, p = {ks.pvalue:.4f}",
              f"- Unit-of-issue mix, chi-square: chi2 = {chi2:.2f}, dof = {dof}, p = {p_uoi:.4f}",
              "- A small p-value (< 0.05) means the loaded data's shape differs from the source, "
              "i.e. rejections are not random and may bias downstream reporting. A large p-value "
              "means no bias was detected, not that none exists.", ""]

    # 4. Data quality by site -----------------------------------------------
    site = pd.crosstab(src["site_dodaac"].str.upper().str[:6], src["should_load"])
    site = site[site.sum(axis=1) >= 20]
    chi2_s, p_site, _, _ = stats.chi2_contingency(site)
    rate = (site.get(False, 0) / site.sum(axis=1)).sort_values(ascending=False)
    lines += ["## 4. Is defect rate uneven across sites?", "",
              f"Chi-square test of independence: chi2 = {chi2_s:.2f}, p = {p_site:.4f}", "",
              "| Site | Defect rate |", "|---|---:|"]
    lines += [f"| {s} | {r:.1%} |" for s, r in rate.items()]
    lines += ["", "Rows with a corrupted site code are excluded from this table.", ""]

    # 5. Anomaly checks on the loaded data ---------------------------------
    flagged, check_names = anomaly_checks(tgt)
    flagged = flagged.merge(src.loc[src.loaded, ["record_id", "injected_defect", "covered_by_rule"]],
                            on="record_id", how="left")
    leaked_unknown = flagged[flagged.covered_by_rule == "no"]
    clean = flagged[flagged.injected_defect.isna()]
    caught = int(leaked_unknown.flagged.sum())
    false_flags = int(clean.flagged.sum())
    n_flagged = int(flagged.flagged.sum())
    lines += ["## 5. Anomaly checks on loaded data (defects no rule covers)", "",
              f"Statistical outliers use a robust z-score within each item, |z| > {Z_THRESHOLD}. "
              "Consistency checks compare each record with what is possible or usual for that item.", "",
              "| Check | Rows flagged |", "|---|---:|"]
    lines += [f"| {c} | {int(flagged[c].sum())} |" for c in check_names]
    lines += ["",
              f"- Leaked unknown defects found by the checks: **{caught} of {len(leaked_unknown)}**"
              + (f" ({caught / len(leaked_unknown):.1%})" if len(leaked_unknown) else ""),
              f"- Clean rows wrongly flagged: **{false_flags} of {len(clean)}**"
              + (f" ({false_flags / len(clean):.2%})" if len(clean) else ""),
              f"- Flags that point at a real defect (precision): **"
              + (f"{(n_flagged - false_flags) / n_flagged:.3f}" if n_flagged else "n/a") + "**", "",
              "| Unknown defect type | Leaked | Found by checks |", "|---|---:|---:|"]
    det = leaked_unknown.groupby("injected_defect")["flagged"].agg(leaked="size", found="sum")
    lines += [f"| {d} | {r.leaked} | {int(r.found)} |" for d, r in det.iterrows()]
    lines += ["", f"Flagged rows for analyst triage: `{args.flags.name}`", ""]

    cols = ["record_id", "flags", "item_description", "nsn", "quantity_on_hand", "unit_price",
            "last_transaction_date", "site_dodaac", "z_qty", "z_price"]
    flagged.loc[flagged.flagged, cols].round({"z_qty": 1, "z_price": 1}).to_csv(args.flags, index=False)

    args.report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nReport written to {args.report}")


if __name__ == "__main__":
    main()
