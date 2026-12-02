# Proxy validation v2 and 2026 decline diagnostic

## 1. Verdict: **PASS** (primary: O3, M1, full sample)

- N = 51, coefficient on log(pageviews) = 0.455 (SE 0.115), p = 0.000, dR2 = 0.090 (M0 R2 0.673, M1 R2 0.763), partial r = 0.53.
- Rule, fixed in advance: PASS = coefficient > 0, p < 0.05 and dR2 >= 0.05; WEAK = coefficient > 0 and p < 0.10, or PASS only on O2/O4/O5; otherwise FAIL.
- Robustness: the primary result survives all five robustness checks (PASS rule applied to each).
- v1 for reference: Pearson 0.348, Spearman 0.430 (N = 50).

## 2. All outcomes

OLS, HC1 robust SEs. M0 = controls only; M1 = M0 + log(outcome per 1M US en views); M2 = log(viewers) on log(outcome) only. dR2 = R2(M1) - R2(M0). Controls: start_bucket + is_sprint_weekend + network_group + season + is_big_data_panel + is_us_race.

| outcome | N | M0 R2 | M1 coef (SE) | M1 p | M1 R2 | dR2 | partial r | M2 slope | M2 R2 | Pearson | Spearman |
|---|---|---|---|---|---|---|---|---|---|---|---|
| O1 f1_total, Fri-Mon | 51 | 0.673 | 0.351 (0.084) | 0.000 | 0.766 | 0.094 | 0.53 | 0.34 | 0.122 | 0.35 | 0.42 |
| O2 race article, D0+D1 | 51 | 0.673 | 0.371 (0.112) | 0.001 | 0.747 | 0.074 | 0.48 | 0.33 | 0.108 | 0.33 | 0.33 |
| O3 race article + Formula One, D0+D1 | 51 | 0.673 | 0.455 (0.115) | 0.000 | 0.763 | 0.090 | 0.53 | 0.40 | 0.118 | 0.34 | 0.38 |
| O4 race article, D0 only | 51 | 0.673 | 0.358 (0.097) | 0.000 | 0.751 | 0.079 | 0.49 | 0.14 | 0.023 | 0.15 | 0.18 |
| O5 race article + Formula One, D1 only | 51 | 0.673 | 0.389 (0.131) | 0.003 | 0.741 | 0.068 | 0.46 | 0.64 | 0.289 | 0.54 | 0.54 |

## 3. Robustness (O3, M1)

| check | N | coef (SE) | p | dR2 | PASS rule holds |
|---|---|---|---|---|---|
| 1 ESPN cable only | 39 | 0.315 (0.126) | 0.013 | 0.066 | yes |
| 2 without Big Data races | 46 | 0.451 (0.127) | 0.000 | 0.079 | yes |
| 3 without 2024 R16 Italy (already excluded, D8: same as full) | 51 | 0.455 (0.115) | 0.000 | 0.090 | yes |
| 4 without top-3 Cook's D | 48 | 0.382 (0.096) | 0.000 | 0.072 | yes |
| 5 raw pageviews | 51 | 0.441 (0.105) | 0.000 | 0.097 | yes |

Top-3 Cook's distance races dropped in check 4: 2024_21 São Paulo Grand Prix (D=0.19); 2023_21 Las Vegas Grand Prix (D=0.18); 2024_06 Miami Grand Prix (D=0.17).

## 4. Plots

![O3 scatter](proxy_v2_scatter.png)

![Added-variable plot](proxy_v2_residuals.png)

## 5. Part B: is the 2026 decline F1-specific? (descriptive)

Race-weekend medians of gap-free weekends, 2025 vs 2026 (2026 has no Abu Dhabi data yet). All-views row: raw en.wikipedia views, the 272 calendar days from Mar 1 to Nov 28 that are `ok` in both years. 'Median of donor_auto' is the median across the 46 auto-donor countries of each country's % change.

| country | F1 attention (normalized) | F1 attention (raw) | Control sport (normalized) | Control motorsport (normalized) | All en.wikipedia views (raw) |
|---|---|---|---|---|---|
| US | -27.2% | -37.4% | +7.7% | -14.9% | -9.9% |
| GB | -28.8% | -34.4% | -8.3% | -6.1% | -3.1% |
| CA | -42.6% | -47.9% | +4.5% | -29.7% | -11.3% |
| AU | -54.4% | -61.1% | +4.7% | +42.9% | -14.1% |
| IE | -52.7% | -48.4% | -30.2% | n/a | +3.4% |
| NZ | -42.4% | -43.7% | n/a | n/a | +0.6% |
| Median of donor_auto | -32.4% | -32.2% | -21.8% | -13.5% | +2.5% |

![2026 decline](decline_2026.png)

- F1 attention (normalized) fell in the US by -27% and in the comparison countries by -54% to -29% (donor median -32%).
- Control content moved by sport +8% and motorsport -15% in the US (donor medians -22% and -14%); all en.wikipedia views moved -10% in the US (+3% donor median).
- Raw F1 views changed -37% in the US versus -27% normalized, so normalization matters for the US.

## 6. Notes

- Sample: 51 races with viewership in 2023-09-20..2025-12-31; 51 usable. None dropped for missing files or articles.
- O1 equals the panel's `f1_total` weekend sum for all races except 0.
- Gap rule follows PROXY_V2: only manifest status `ok` is required, so low-coverage days (threshold 450) inside 2023-10..11 are not excluded here, unlike v1's `has_gap`.
- N is the same for O1-O5 unless an outcome is 0 (log undefined).
- Part B: n/a = the 2025 median was 0 (nothing released above the threshold), so the % change is undefined.
