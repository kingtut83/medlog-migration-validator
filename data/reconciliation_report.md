# Migration reconciliation report

## 1. Control totals (expected clean source vs. PostgreSQL target)

| Measure | Expected | Target | Difference |
|---|---:|---:|---:|
| records | 4,572 | 4,671 | 99 |
| total_qty | 242,500 | 833,382 | 590,882 |
| extended_value | $11,045,943.50 | $95,928,638.70 | $84,882,695.20 |

Any difference is bad data that passed validation; sections 2 and 5 show what it is.

## 2. Validator accuracy (rejections vs. injected defects)

- Defective rows correctly rejected (TP): **329**
- Defective rows that leaked into target (FN): **99**
- Clean rows wrongly rejected (FP): **0**
- Precision: **1.000**  |  Overall recall: **0.769**
- Recall on defect types a rule covers: **1.000**
- Recall on defect types no rule covers: **0.000**

| Defect type | Rule covers it | Injected | Leaked |
|---|---|---:|---:|
| bad_date | yes | 35 | 0 |
| bad_dodaac | yes | 46 | 0 |
| bad_nsn | yes | 35 | 0 |
| bad_uoi | yes | 39 | 0 |
| duplicate_id | yes | 41 | 0 |
| missing_desc | yes | 35 | 0 |
| negative_qty | yes | 34 | 0 |
| nonnumeric_qty | yes | 27 | 0 |
| zero_price | yes | 37 | 0 |
| future_txn_date | no | 23 | 23 |
| price_outlier | no | 18 | 18 |
| qty_outlier | no | 21 | 21 |
| wrong_fsc | no | 24 | 24 |
| wrong_site | no | 13 | 13 |

## 3. Distribution checks

- Unit price, two-sample Kolmogorov-Smirnov: D = 0.0018, p = 1.0000
- Unit-of-issue mix, chi-square: chi2 = 0.29, dof = 5, p = 0.9978
- A small p-value (< 0.05) means the loaded data's shape differs from the source, i.e. rejections are not random and may bias downstream reporting. A large p-value means no bias was detected, not that none exists.

## 4. Is defect rate uneven across sites?

Chi-square test of independence: chi2 = 4.94, p = 0.4227

| Site | Defect rate |
|---|---:|
| N00123 | 9.0% |
| W81ABC | 8.4% |
| FA4801 | 7.9% |
| W91XYZ | 7.6% |
| W81DEF | 6.8% |
| N61234 | 6.6% |

Rows with a corrupted site code are excluded from this table.

## 5. Anomaly checks on loaded data (defects no rule covers)

Statistical outliers use a robust z-score within each item, |z| > 3.5. Consistency checks compare each record with what is possible or usual for that item.

| Check | Rows flagged |
|---|---:|
| A1 quantity outlier | 11 |
| A2 price outlier | 18 |
| A3 future transaction date | 23 |
| A4 NSN class doesn't match item | 24 |

- Leaked unknown defects found by the checks: **76 of 99** (76.8%)
- Clean rows wrongly flagged: **0 of 4487** (0.00%)
- Flags that point at a real defect (precision): **1.000**

| Unknown defect type | Leaked | Found by checks |
|---|---:|---:|
| future_txn_date | 23 | 23 |
| price_outlier | 18 | 18 |
| qty_outlier | 21 | 11 |
| wrong_fsc | 24 | 24 |
| wrong_site | 13 | 0 |

Flagged rows for analyst triage: `anomaly_flags.csv`
