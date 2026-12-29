# MedLog Migration Validator
![CI](https://github.com/kingtut83/medlog-migration-validator/actions/workflows/ci.yml/badge.svg)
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

### NiFi flow

![NiFi flow](docs/nifi-flow.png)

The flow definition is in [`nifi/medlog-migration-flow.json`](nifi/medlog-migration-flow.json).
Build notes, settings and design decisions are in [`docs/nifi-flow.md`](docs/nifi-flow.md).

## Stack

Java 21 · Spring Boot 3 (Web, Data JPA, Data MongoDB, Actuator) · PostgreSQL 16 · MongoDB 7 ·
Apache NiFi 1.28 · Python (pandas, SciPy) managed with uv · Docker Compose

## Quick start

Requires Docker Desktop and [uv](https://docs.astral.sh/uv/).

```bash
# 1. Generate 5,000 legacy rows with ~8% injected defects + an answer key
uv run generator/generate_legacy_data.py --rows 5000 --defect-rate 0.08

# 2. Start Postgres, Mongo, the API and NiFi
docker compose up -d --build

# 3. Load the NiFi flow (docs/nifi-flow.md), start it, then drop the file in
mkdir -p data/in data/alerts
cp data/legacy_inventory.csv data/in/

# 4. Export the loaded rows and run reconciliation
docker compose exec postgres psql -U medlog -d medlog \
  -c "\copy (SELECT * FROM migrated_item WHERE record_id LIKE 'LEG%') TO STDOUT WITH CSV HEADER" \
  > data/target_export.csv
uv run analysis/reconcile.py
```

Unit tests for the rule engine: `cd validation-service && mvn test`

> **Windows / Git Bash:** when passing a Linux path to `docker compose exec` (for example
> `/opt/nifi/data/in`), prefix the command with `MSYS_NO_PATHCONV=1` so Git Bash doesn't
> rewrite it into a Windows path.

To reset between runs:

```bash
docker compose exec postgres psql -U medlog -d medlog -c "TRUNCATE migrated_item, batch_run;"
docker compose exec mongo mongosh medlog --quiet --eval "db.quarantine.deleteMany({})"
```

## API

The API reads and writes **snake_case** JSON to match the legacy extract's field names
(`spring.jackson.property-naming-strategy: SNAKE_CASE`). See `docs/nifi-flow.md` for why.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/validate/batch` | Validate a JSON array of legacy rows; load clean, quarantine bad. Optional `X-Batch-Id` header |
| GET | `/api/batches` | Audit trail of every batch |
| GET | `/api/batches/{id}/quarantine` | Rejected rows and their rule failures |
| GET | `/api/metadata/rules` | Rule catalog (doubles as a data-quality dictionary) |
| GET | `/actuator/health` | Health check |

Example:

```bash
curl -X POST http://localhost:8080/api/validate/batch \
  -H "Content-Type: application/json" \
  -d '[{"record_id":"T100","nsn":"6505-01-234-5678","item_description":"Gauze pad","unit_of_issue":"BX","quantity_on_hand":"120","unit_price":"14.25","lot_number":"LOT-1","expiration_date":"2099-06-30","site_dodaac":"W81ABC","last_transaction_date":"2026-10-01"}]'
```

## Validation rules

| ID | Field | Severity | Rule |
|---|---|---|---|
| REQ-001 / REQ-002 | record_id, item_description | Error | Required |
| FMT-001 | nsn | Error | `####-##-###-####` |
| FMT-002 | site_dodaac | Error | 6 uppercase alphanumerics |
| DOM-001 | unit_of_issue | Error | In approved code list |
| NUM-001 / NUM-002 | quantity, price | Error | Numeric, qty ≥ 0, price > 0 |
| DTE-001 | expiration_date | Error | Valid ISO date |
| DUP-001 | record_id | Error | Unique in batch |
| BUS-001 | expiration_date | Warning | Expired: flag for disposal review |
| BUS-002 | lot_number | Warning | Dated items should carry a lot |

## Measuring outcomes

`analysis/reconcile.py` answers four questions a Government Lead will ask after a migration:

1. **Did everything arrive?** Record counts, quantity and extended-value control totals.
2. **Did the validator catch the bad data?** Precision and recall against the answer key, broken out by defect type.
3. **Did rejecting rows bias the data?** Two-sample Kolmogorov-Smirnov on unit price; chi-square on unit-of-issue mix.
4. **Is one site's data worse than the rest?** Chi-square test of independence on defect rate by DODAAC.
5. **What did the rules miss?** The generator also plants realistic defects no rule covers
   (dropped decimal points, extra zeros, future dates, wrong supply class, wrong site).
   Robust z-score and consistency checks on the loaded data find about 77% of them with
   no false flags; the rest need reference data or SME review.

Latest output: [`data/reconciliation_report.md`](data/reconciliation_report.md).

## Roadmap

Cross-batch duplicate checks, performance tuning, Spring Security,
AWS deployment with Terraform, CI, and reporting. See [docs/roadmap.md](docs/roadmap.md).
