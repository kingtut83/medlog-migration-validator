# Migration reconciliation report

## 1. Control totals (expected clean source vs. PostgreSQL target)

| Measure | Expected | Target | Difference |
|---|---:|---:|---:|
| records | 4,685 | 4,688 | 3 |
| total_qty | 259,055 | 259,075 | 20 |
| extended_value | 11,282,899.0 | 11,282,899.0 | 0.0 |

## 2. Validator accuracy (rejections vs. injected defects)

- Defective rows correctly rejected (TP): **312**
- Defective rows that leaked into target (FN): **3**
- Clean rows wrongly rejected (FP): **0**
- Precision: **1.000**  |  Recall: **0.990**

| Defect type | Injected | Leaked |
|---|---:|---:|
| bad_date | 40 | 0 |
| bad_dodaac | 31 | 0 |
| bad_nsn | 27 | 0 |
| bad_uoi | 41 | 0 |
| duplicate_id | 37 | 0 |
| missing_desc | 38 | 0 |
| negative_qty | 35 | 0 |
| nonnumeric_qty | 36 | 0 |
| zero_price | 30 | 3 |

## 3. Distribution checks

- Unit price, two-sample Kolmogorov-Smirnov: D = 0.0026, p = 1.0000
- Unit-of-issue mix, chi-square: chi2 = 0.05, dof = 5, p = 1.0000
- A small p-value (< 0.05) means the loaded data's shape differs from the source, i.e. rejections are not random and may bias downstream reporting.

## 4. Is defect rate uneven across sites?

Chi-square test of independence: chi2 = 7.23, p = 0.2040

| Site | Defect rate |
|---|---:|
| N00123 | 7.5% |
| W81DEF | 5.9% |
| FA4801 | 5.7% |
| N61234 | 5.4% |
| W81ABC | 5.1% |
| W91XYZ | 4.6% |
