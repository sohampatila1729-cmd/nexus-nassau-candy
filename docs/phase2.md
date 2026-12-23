# Where a shorter average hides a longer route

**NEXUS · Nassau Candy Distributor · Phase 2**  
Soham Nilesh Patil · Machine Learning Intern

## The candidate to investigate

For Wonka Bar – Nutty Crunch Surprise, compare a regional split with a full move. Its 6,755 units currently map to Lot's O' Nuts. Secret Factory has the shortest unit-weighted average distance among the five single-site options. A full transfer would shorten the average from 2,138 km to 1,499 km per unit (29.9%), but it would lengthen the Pacific route considerably.

| Region | Units | Current km per unit | Secret Factory km per unit | Change |
| --- | ---: | ---: | ---: | ---: |
| Atlantic | 1,857 | 3,313 | 1,262 | −61.9% |
| Gulf | 1,088 | 2,665 | 1,155 | −56.7% |
| Interior | 1,694 | 1,955 | 737 | −62.3% |
| Pacific | 2,116 | 981 | 2,493 | +154.2% |

Keeping Pacific at Lot's O' Nuts and assigning the other three regions to Secret Factory reduces the distance estimate by **52.1%** for this product. The full-move reduction is 30.2% if extra matching lines are excluded, compared with 29.9% when retained. These comparisons hold quantities and destinations fixed. Check whether Secret Factory can manufacture this product, whether it has capacity for 4,639 units over the observed period, and whether freight savings exceed changeover and inventory costs. No profit or lead-time improvement is established.

## Demand and profitability

| Region | Units | Sales | Gross profit | Margin | Estimated km per unit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pacific | 12,466 | 46,301.53 | 30,485.94 | 65.84% | 2,070 |
| Atlantic | 11,159 | 41,197.24 | 26,973.70 | 65.47% | 2,365 |
| Interior | 8,820 | 32,037.60 | 21,282.49 | 66.43% | 1,678 |
| Gulf | 6,209 | 22,247.26 | 14,700.67 | 66.08% | 1,760 |

- Pacific accounts for 32.25% of units. Atlantic has the greatest average distance. The network average is 2,016 km per unit.
- Lot's O' Nuts to Atlantic and Wicked Choccy's to Pacific together account for 50.04% of the total units multiplied by distance. Check those two lanes first when requesting freight quotes.
- Triple Dazzle Caramel leads sales at 28,485.00. Scrumdiddlyumptious leads gross profit at 19,357.50. Kazookles earns a 7.69% gross margin. Its limited margin makes additional costs particularly important.
- The five Wonka Bars account for 96.43% of units. Small products warrant separate sample-size checks. Factory financial comparisons also reflect product mix.
- Gross margin is total gross profit divided by total sales. Monetary values use the dataset's unspecified currency. Monthly charts use reconstructed order years and the supplied month. A month with no matching records contributes zero recorded sales.

## Dispatch screening

A route here is one product, region and shipping mode. Of 154 observed combinations, 63 have at least 30 distinct timing groups. The threshold is an exploratory filter. It does not give a statistical confidence level.

The largest positive gap among these 63 is Milk Chocolate in Interior via Second Class. Across 79 timing groups, its estimated mean is 3.70 days compared with 3.23 days for the same mode across the network. Investigate dispatch records before assigning a cause. The date offset remains unverified. The analysis cannot establish congestion, actual delivery time or the effect of switching sites.

## Data and distance method

The [GeoNames postal files](https://download.geonames.org/export/zip/) for [US ZIP codes](https://download.geonames.org/export/zip/US.zip) and [Canadian prefixes](https://download.geonames.org/export/zip/CA.zip) supplied reference coordinates. Credit [GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The project selects relevant rows, collapses identical postal coordinates and derives distances. File hashes are in data/summary/coverage.json. The original references can change.

All 631 US ZIP codes and 23 Canadian prefixes matched by country, state or province and postal value. Names may differ from postal place names. C0A had two labels with identical coordinates. A many-to-one join preserves 10,194 rows. The haversine formula uses a mean Earth radius of 6,371.0088 km. Each candidate serves the same postal points. Each distance is weighted by units, summed and divided by total units. A postal point approximates a destination. These distances do not account for roads, load consolidation, borders, physical weight or fuel.

## Model preparation

- Predictors are product ID, factory ID, region, ship mode, country, current distance, units and sine/cosine of order month. Only the training split fits the one-hot encoder and standard scaler. Unknown categories map to zeros. The result has 34 columns.
- The latest ID year (2024) supplies 3,379 test lines in 1,723 timing groups. The earlier cohorts supply 6,710 training lines in 3,340 groups. A further 105 earlier lines share a customer ID with test rows and are kept outside training. They remain in business summaries. All 15 products occur in training.
- The reconstructed dispatch target, dates, profit, row identifiers and review flags are excluded from predictors. Each timing group receives total weight one. Report a sensitivity check excluding the two training rows over seven estimated days using trimmed_train_mask. Keep both long test rows in evaluation.
- Use grouped validation within training and refit preprocessing for every fold. Keep the latest cohort for final model scoring. Descriptive summaries include all years. Each product has only one recorded assignment, so alternative-site predictions require explicit assumptions.
- Private features.parquet includes the original and derived fields. In it, km_LOT, km_WIC, km_SUG, km_SEC and km_OTH are distances in km. In the aggregate demand.parquet, the same columns contain sums of distance times units. The dashboard divides by group units. model-inputs.npz stores numeric matrices, target vectors, row references, group weights, the sensitivity mask and feature names.
