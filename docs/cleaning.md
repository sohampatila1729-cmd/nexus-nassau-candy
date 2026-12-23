# How to use the Phase 1 data

The original Nassau Candy Distributor CSV supplies 10,194 line items. The internship brief supplies the factory coordinates and product assignments. All 18 source fields are retained in both exports. No row was discarded, no missing value required imputation and all 15 products mapped to one current factory each.

## Files in the private data package

| File | How to use it |
| --- | --- |
| lines.parquet | Preferred analytical input. Preserves text identifiers, dates, integer amounts and boolean flags. |
| lines.csv | Portable copy. Import identifiers, postal values and original dates as text. |
| review.csv | Row ID and seven flags for the 3,348 lines with one or more review markers. Flags can overlap. A marker does not imply an error. |
| audit.json | Aggregate checks and sensitivity results, with amounts in hundredths of the source currency. |

Keep line-level files private. The dashboard download contains aggregate results only.

## Financial reconciliation

Use units_count, sales_cents, cost_cents and profit_cents for aggregation. Divide monetary totals by 100 for display. The file does not identify a currency. All 38,654 units are retained. Sales of 141,783.63 less cost of 48,340.83 give 93,442.80 in gross profit, a margin of 65.91%. Freight charges are unavailable.

| Flag | Meaning |
| --- | --- |
| repeat_order_id | The full ID occurs more than once. There are 8,549 distinct full IDs. |
| matching_line | All fields except Row ID match another line. There are 620 such lines. |
| extra_match | An occurrence beyond the first in a matching set. Excluding these 313 lines would reduce sales by 3,499.51 and profit by 2,366.39. Use this flag for sensitivity checks only. |
| division_conflict | Six Fizzy Lifting Drinks rows show Sugar in Division and Other in brief_division. Product ID maps them to Sugar Shack. |
| postal_padded | A leading zero was restored in postal_normalized for 449 US ZIP codes. The 200 Canadian entries keep their three-character precision. |
| multi_destination | Two timing groups contain multiple postal codes. Keep routing at line level. |
| over_week_proxy | Four lines in two timing groups have reconstructed intervals over seven days. Retain them for risk analysis. |

## Dispatch timing

The country, year and numeric prefix of the Order ID define order_group. The product suffix is excluded. Each of 5,111 groups has consistent dates, mode and region. Grouping keeps large baskets from dominating the timing summary. These groups are analytical units and do not establish a shipment count.

1. Preserve Order Date, Ship Date and raw_gap_days. Original intervals range from 904 to 1,642 days.
2. Combine id_year with the source order month and day to form order_date_proxy.
3. In the 2021 ID cohort, 49 distinct Same Day groups have a median gap of 2,000 days between that proxy and Ship Date. Subtract the same 2,000 days from every Ship Date to obtain ship_date_proxy.
4. Compute dispatch_days_proxy as the difference in calendar days. The reconstructed range is 0 to 11. The first record has an estimated interval of four days.
5. In the 2022–2024 cohorts, 206 of 217 Same Day groups give zero days. The remaining 11 give one day. This internal consistency check does not independently establish the true dates.

| Shipping mode | Timing groups | Estimated median days | Estimated range |
| --- | ---: | ---: | ---: |
| Same Day | 266 | 0 | 0–1 |
| First Class | 795 | 2 | 1–4 |
| Second Class | 982 | 3 | 1–5 |
| Standard Class | 3,068 | 5 | 3–11 |

A one-day shift in the assumed offset moves all estimates by one day. Present any model benchmark explicitly as a benchmark on reconstructed dispatch intervals. The data contain no delivery timestamps and no observed alternative factory assignments. Preserve these limits when building scenarios.
