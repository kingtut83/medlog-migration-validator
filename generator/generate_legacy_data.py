"""
Generate a synthetic legacy medical logistics inventory extract with known,
injected defects, plus an answer key so the validator's accuracy can be measured.

Usage:
    python generator/generate_legacy_data.py --rows 5000 --defect-rate 0.08 --seed 42

Outputs (in ./data):
    legacy_inventory.csv   the "legacy system" extract NiFi will pick up
    answer_key.csv         every injected defect and the expected outcome
"""
import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ITEMS = [
    ("6505", "Acetaminophen tablets 325mg", "BT", 6.40),
    ("6505", "Amoxicillin capsules 500mg", "BT", 11.75),
    ("6510", "Gauze pad sterile 4x4", "BX", 14.25),
    ("6510", "Elastic bandage 4in", "EA", 2.10),
    ("6515", "Syringe 10ml luer lock", "BX", 18.90),
    ("6515", "Nitrile exam gloves medium", "BX", 9.60),
    ("6515", "IV catheter 20G", "BX", 42.00),
    ("6530", "Litter folding aluminum", "EA", 315.00),
    ("6545", "First aid kit individual", "KT", 54.80),
    ("6505", "Sodium chloride 0.9% 1000ml", "CS", 38.50),
    ("6640", "Specimen container 4oz", "PG", 7.15),
    ("6515", "Tourniquet combat application", "EA", 29.99),
]
SITES = ["W81ABC", "W81DEF", "N00123", "FA4801", "W91XYZ", "N61234"]
TODAY = date.today()

REJECT_DEFECTS = ["bad_nsn", "negative_qty", "nonnumeric_qty", "bad_uoi", "zero_price",
                  "bad_dodaac", "missing_desc", "bad_date", "duplicate_id"]
WARN_DEFECTS = ["expired", "missing_lot"]


def random_nsn(fsc: str) -> str:
    return f"{fsc}-01-{random.randint(0, 999):03d}-{random.randint(0, 9999):04d}"


def clean_row(i: int) -> dict:
    fsc, desc, uoi, base_price = random.choice(ITEMS)
    price = round(base_price * random.uniform(0.85, 1.15), 2)
    return {
        "record_id": f"LEG{i:07d}",
        "nsn": random_nsn(fsc),
        "item_description": desc,
        "unit_of_issue": uoi,
        "quantity_on_hand": str(int(random.lognormvariate(3.5, 1.0))),
        "unit_price": f"{price:.2f}",
        "lot_number": f"LOT-{random.randint(10000, 99999)}",
        "expiration_date": (TODAY + timedelta(days=random.randint(60, 1460))).isoformat(),
        "site_dodaac": random.choice(SITES),
        "last_transaction_date": (TODAY - timedelta(days=random.randint(0, 700))).isoformat(),
    }


def inject(row: dict, defect: str) -> dict:
    r = dict(row)
    if defect == "bad_nsn":
        r["nsn"] = r["nsn"].replace("-", "")            # legacy systems often drop dashes
    elif defect == "negative_qty":
        r["quantity_on_hand"] = str(-random.randint(1, 50))
    elif defect == "nonnumeric_qty":
        r["quantity_on_hand"] = random.choice(["N/A", "12 BX", ""])
    elif defect == "bad_uoi":
        r["unit_of_issue"] = random.choice(["EACH", "BOX", "XX"])
    elif defect == "zero_price":
        r["unit_price"] = "0.00"
    elif defect == "bad_dodaac":
        r["site_dodaac"] = r["site_dodaac"].lower()[:5]
    elif defect == "missing_desc":
        r["item_description"] = ""
    elif defect == "bad_date":
        d = date.fromisoformat(r["expiration_date"])
        r["expiration_date"] = d.strftime("%m/%d/%Y")    # wrong format from legacy export
    elif defect == "expired":
        r["expiration_date"] = (TODAY - timedelta(days=random.randint(1, 400))).isoformat()
    elif defect == "missing_lot":
        r["lot_number"] = ""
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=5000)
    ap.add_argument("--defect-rate", type=float, default=0.08)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data")
    args = ap.parse_args()

    random.seed(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    rows, key = [], []

    i = 0
    while len(rows) < args.rows:
        i += 1
        row = clean_row(i)
        if random.random() < args.defect_rate:
            defect = random.choice(REJECT_DEFECTS + WARN_DEFECTS)
            if defect == "duplicate_id":
                # Emit the clean original, then an adjacent duplicate so both land in one NiFi batch.
                rows.append(row)
                dup = clean_row(i)
                dup["record_id"] = row["record_id"]
                rows.append(dup)
                key.append({"row_number": len(rows), "record_id": dup["record_id"],
                            "injected_defect": defect, "expected_outcome": "REJECT"})
                continue
            row = inject(row, defect)
            key.append({"row_number": len(rows) + 1, "record_id": row["record_id"],
                        "injected_defect": defect,
                        "expected_outcome": "WARN" if defect in WARN_DEFECTS else "REJECT"})
        rows.append(row)

    rows = rows[: args.rows]
    key = [k for k in key if k["row_number"] <= args.rows]

    with open(args.out / "legacy_inventory.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(args.out / "answer_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row_number", "record_id", "injected_defect", "expected_outcome"])
        w.writeheader()
        w.writerows(key)

    rejects = sum(k["expected_outcome"] == "REJECT" for k in key)
    print(f"Wrote {len(rows)} rows to {args.out/'legacy_inventory.csv'}")
    print(f"Injected {len(key)} defects ({rejects} should be rejected, {len(key) - rejects} warnings)")


if __name__ == "__main__":
    main()
