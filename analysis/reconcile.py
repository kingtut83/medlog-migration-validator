"""
Post-migration reconciliation and outcome measurement.

Compares the legacy extract with what actually landed in PostgreSQL and scores
the validator against the answer key. Produces a Markdown report.

Export the target table first:
    docker compose exec postgres psql -U medlog -d medlog \
      -c "\\copy migrated_item TO STDOUT WITH CSV HEADER" > data/target_export.csv

Then:
    python analysis/reconcile.py
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

DATA = Path(__file__).resolve().parent.parent / "data"


def load(args):
    src = pd.read_csv(args.source, dtype=str, keep_default_na=False)
    src["row_number"] = np.arange(1, len(src) + 1)
    key = pd.read_csv(args.answer_key, dtype={"record_id": str})
    tgt = pd.read_csv(args.target, dtype={"record_id": str})
    return src, key, tgt


def control_totals(df: pd.DataFrame) -> dict:
    qty = pd.to_numeric(df["quantity_on_hand"], errors="coerce")
    price = pd.to_numeric(df["unit_price"], errors="coerce")
    return {"records": len(df), "total_qty": int(qty.sum()), "extended_value": round(float((qty * price).sum()), 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DATA / "legacy_inventory.csv")
    ap.add_argument("--answer-key", type=Path, default=DATA / "answer_key.csv")
    ap.add_argument("--target", type=Path, default=DATA / "target_export.csv")
    ap.add_argument("--report", type=Path, default=DATA / "reconciliation_report.md")
    args = ap.parse_args()

    src, key, tgt = load(args)
    reject_rows = set(key.loc[key.expected_outcome == "REJECT", "row_number"])
    src["should_load"] = ~src.row_number.isin(reject_rows)
    src["loaded"] = src.record_id.isin(set(tgt.record_id))
    # A duplicated record_id is "loaded" for both rows; only the first, clean row should count.
    src.loc[src.row_number.isin(reject_rows) & src.duplicated("record_id"), "loaded"] = False

    expected = src[src.should_load]
    lines = ["# Migration reconciliation report", ""]

    # 1. Record counts and control totals ---------------------------------
    exp_tot, tgt_tot = control_totals(expected), control_totals(tgt)
    lines += ["## 1. Control totals (expected clean source vs. PostgreSQL target)", "",
              "| Measure | Expected | Target | Difference |", "|---|---:|---:|---:|"]
    for k in exp_tot:
        diff = round(tgt_tot[k] - exp_tot[k], 2)
        lines.append(f"| {k} | {exp_tot[k]:,} | {tgt_tot[k]:,} | {diff:,} |")
    lines.append("")

    # 2. Validator accuracy vs. answer key ---------------------------------
    tp = int((~src.should_load & ~src.loaded).sum())   # bad row correctly blocked
    fn = int((~src.should_load & src.loaded).sum())    # bad row leaked into target
    fp = int((src.should_load & ~src.loaded).sum())    # good row wrongly blocked
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    lines += ["## 2. Validator accuracy (rejections vs. injected defects)", "",
              f"- Defective rows correctly rejected (TP): **{tp}**",
              f"- Defective rows that leaked into target (FN): **{fn}**",
              f"- Clean rows wrongly rejected (FP): **{fp}**",
              f"- Precision: **{precision:.3f}**  |  Recall: **{recall:.3f}**", ""]
    by_defect = (key[key.expected_outcome == "REJECT"]
                 .merge(src[["row_number", "loaded"]], on="row_number")
                 .groupby("injected_defect")["loaded"]
                 .agg(injected="size", leaked="sum"))
    lines += ["| Defect type | Injected | Leaked |", "|---|---:|---:|"]
    lines += [f"| {d} | {r.injected} | {int(r.leaked)} |" for d, r in by_defect.iterrows()]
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
              "i.e. rejections are not random and may bias downstream reporting.", ""]

    # 4. Data quality by site -----------------------------------------------
    site = pd.crosstab(src["site_dodaac"].str.upper().str[:6], src["should_load"])
    site = site[site.sum(axis=1) >= 20]
    chi2_s, p_site, _, _ = stats.chi2_contingency(site)
    rate = (site.get(False, 0) / site.sum(axis=1)).sort_values(ascending=False)
    lines += ["## 4. Is defect rate uneven across sites?", "",
              f"Chi-square test of independence: chi2 = {chi2_s:.2f}, p = {p_site:.4f}", "",
              "| Site | Defect rate |", "|---|---:|"]
    lines += [f"| {s} | {r:.1%} |" for s, r in rate.items()]
    lines.append("")

    args.report.write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nReport written to {args.report}")


if __name__ == "__main__":
    main()
