# MedLog Migration Validator

A small, end-to-end **legacy data migration and validation pipeline** for a simulated
medical logistics inventory. It shows how to move untyped legacy records into a modern
schema without losing track of anything: every record is either loaded clean or
quarantined with the reasons it failed, and the result is measured statistically.

> All data is synthetic. NSNs, DODAACs and lot numbers are randomly generated.

## Architecture

```
 legacy_inventory.csv                         ┌──────────────► PostgreSQL  (clean, typed target + data dictionary)
        │                                      │
        ▼                                      │
  Apache NiFi ── batches of 500 ──► Spring Boot validation API ─┤
  (GetFile → SplitRecord → InvokeHTTP)    (11 rules, Java 21)     │
                                                                  └──────────────► MongoDB  (quarantine: raw row + rule failures)
                                                                                       │
                     Python reconciliation  ◄──────── exports ─────────────────────────┘
                     (control totals, precision/recall, KS + chi-square tests)
```

## Stack

Java 21 · Spring Boot 3 (Web, Data JPA, Data MongoDB, Actuator) · PostgreSQL 16 · MongoDB 7 ·
Apache NiFi · Python (pandas, SciPy) · Docker Compose

## Quick start

```bash
# 1. Generate 5,000 legacy rows with ~8% injected defects + an answer key
pip install -r requirements.txt
python generator/generate_legacy_data.py --rows 5000 --defect-rate 0.08

# 2. Start Postgres, Mongo, the API and NiFi
docker compose up --build

# 3. Build the NiFi flow (docs/nifi-flow.md), then drop the file in
mkdir -p data/in && cp data/legacy_inventory.csv data/in/

# 4. Export the target table and run reconciliation
docker compose exec postgres psql -U medlog -d medlog \
  -c "\copy migrated_item TO STDOUT WITH CSV HEADER" > data/target_export.csv
python analysis/reconcile.py
```

Unit tests for the rule engine: `cd validation-service && mvn test`

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/validate/batch` | Validate a JSON array of legacy rows; load clean, quarantine bad |
| GET | `/api/batches` | Audit trail of every batch |
| GET | `/api/batches/{id}/quarantine` | Rejected rows and their rule failures |
| GET | `/api/metadata/rules` | Rule catalog (doubles as a data-quality dictionary) |
| GET | `/actuator/health` | Health check |

## Validation rules

| ID | Field | Severity | Rule |
|---|---|---|---|
| REQ-001 / REQ-002 | recordId, itemDescription | Error | Required |
| FMT-001 | nsn | Error | `####-##-###-####` |
| FMT-002 | siteDodaac | Error | 6 uppercase alphanumerics |
| DOM-001 | unitOfIssue | Error | In approved code list |
| NUM-001 / NUM-002 | quantity, price | Error | Numeric, qty ≥ 0, price > 0 |
| DTE-001 | expirationDate | Error | Valid ISO date |
| DUP-001 | recordId | Error | Unique in batch |
| BUS-001 | expirationDate | Warning | Expired: flag for disposal review |
| BUS-002 | lotNumber | Warning | Dated items should carry a lot |

## Measuring outcomes

`analysis/reconcile.py` answers four questions a Government Lead will ask after a migration:

1. **Did everything arrive?** Record counts, quantity and extended-value control totals.
2. **Did the validator catch the bad data?** Precision and recall against the answer key, broken out by defect type.
3. **Did rejecting rows bias the data?** Two-sample Kolmogorov-Smirnov on unit price; chi-square on unit-of-issue mix.
4. **Is one site's data worse than the rest?** Chi-square test of independence on defect rate by DODAAC.

Sample output: `data/reconciliation_report.md`.

## Roadmap

NiFi flow export, cross-batch duplicate checks, performance tuning, Spring Security,
AWS deployment with Terraform, CI, and reporting. See [docs/roadmap.md](docs/roadmap.md).
