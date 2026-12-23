# Where to test a factory change

**NEXUS · Nassau Candy Distributor · Phase 4**  
Soham Nilesh Patil · Machine Learning Intern · Unified Mentor

## Decision brief

Start with a quote and production review for Fudge Mallows and Nutty Crunch Surprise. Keep Pacific demand at Lot's O' Nuts. For Atlantic, Gulf and Interior demand, request quotes from The Other Factory and Secret Factory. The choice is sensitive to very small differences in price and processing time. Use a limited pilot only after confirming capacity and qualification.

Across 38,654 units, the 50/50 default scenario selects five regional pilots and retains the other ten products. It moves 19,900 units and estimates a **16.44%** reduction in unit-weighted time and a **2,604.01** improvement in contribution across the full study period. Currency is unspecified. These figures describe an illustrative scenario. Actual freight prices, factory capacity and delivery dates are unavailable.

| Rank | Product | Proposed factory | Regions transferred | Units | Estimated time saved | Contribution change |
| ---: | --- | --- | --- | ---: | ---: | ---: |
| 1 | Fudge Mallows | The Other Factory | Atlantic, Gulf, Interior | 4,685 | 18.13% | +521.47 |
| 2 | Nutty Crunch Surprise | The Other Factory | Atlantic, Gulf, Interior | 4,639 | 18.50% | +515.39 |
| 3 | Scrumdiddlyumptious | The Other Factory | Atlantic, Gulf, Interior | 5,275 | 18.21% | +597.81 |
| 4 | Milk Chocolate | Lot's O' Nuts | Pacific | 2,706 | 14.78% | +495.67 |
| 5 | Triple Dazzle Caramel | Lot's O' Nuts | Pacific | 2,595 | 15.51% | +473.67 |

The Other Factory would receive 14,599 units and Lot's O' Nuts would receive 5,301 before allowing for products transferred out. These are gross additions across several years. Confirm production line compatibility and period-specific capacity. The ranking considers each product separately.

## How to demonstrate the decision

1. Select Nutty Crunch Surprise, all regions and all modes. Inspect the five single-site options. The full move to Secret Factory shortens the average distance by 29.9% but lengthens the Pacific route by 154.2%.
2. Compare the proposed split with that full move in the regional chart. The selected plan retains 2,116 Pacific units and moves 4,639 units elsewhere. Estimated time changes from 6.619 to 5.395 days per unit. Distance falls from 2,138 to 1,020 km per unit. The same split using Secret Factory gives about 1,025 km per unit, so quotes could readily change the preferred site.
3. Open the risk panel. The proposed split saves 754.56 in illustrative freight, uses 139.17 in split overhead and 100 in setup, leaving 515.39 additional contribution. Break-even setup is 615.39 at the base rate.
4. Set speed priority to 100% and inspect the ranked list. Nutty Crunch Surprise comes first. At 0%, Fudge Mallows comes first. Neither setting overrides margin or regional service checks.
5. At the default 50% priority, disable splits. All 60 full moves fail at least one check. Restore splits and set setup to 500 or freight to 0.05. Each change separately removes all pilots. Restore the defaults before exporting the example.

## Inputs and accounting

The historical mix comes from the [aggregate demand cube](../data/summary/demand.parquet). Quantities, product mix, destination mix and shipping services stay fixed. Great-circle distances use postal area coordinates as documented in [Phase 2](phase2.md). The [Phase 3](phase3.md) shipping-mode averages supply reconstructed dispatch days. Historical dates require an unverified adjustment. There is no observed end-to-end transit target.

| Editable input | Default | Interpretation |
| --- | ---: | --- |
| Effective speed | 800 km/day | Straight-line equivalent, held constant across sites and modes |
| Freight | 0.10 | Currency units per unit per 1,000 km |
| Setup | 100 | One cost per product transfer across the selected demand |
| Transfer handling | 0.25 day | Added to each moved unit |
| Split overhead | 0.03 | Cost per moved unit when some selected regions stay |
| Production premium | 0 | Additional manufacturing cost per moved unit |
| Speed priority | 50% | Remaining weight assigned to contribution |

These inputs are deliberately editable examples. No carrier benchmark or service-level guarantee is implied. Ship mode influences reconstructed dispatch only. Even Same Day can have positive simulated transit. Product weights, routing, packaging, road detours, load consolidation, fixed shipment costs and factory queues are unavailable. Reprice the model with operational quotes before evaluating a rollout.

- Estimated time per unit equals the mode dispatch average plus distance divided by speed, plus handling for moved units. The portfolio reduction divides total saved unit-days by original unit-days, including unchanged products.
- Freight savings equal the reduction in unit-km times the rate divided by 1,000. Subtract setup, premium and any split overhead to obtain contribution change. Break-even setup equals freight savings less premium and split overhead.
- Reported gross profit remains sales less manufacturing cost. Estimated contribution subtracts simulated freight and transfer costs from that gross profit. Neither the contribution nor the change is measured net income.
- The selected region and mode define an independent study. A full assignment covers all selected demand. A single-region filter cannot incur a within-scope split charge. Adding results across independent runs can duplicate setup or omit split costs.

## Selection and uncertainty

For each product with R observed regions, the engine enumerates the current assignment and 4 × (2^R − 1) alternatives. Each alternative sends a nonempty subset to one other factory. All remaining regions stay at the original site. Across all products, the result is 15 current assignments, 60 full moves and 656 splits. The default assumptions admit 44 splits before picking one per product.

A pilot requires at least 30 timing groups and two represented years in each moved region, a positive portfolio benefit for that product, no slower regional mean, positive contribution and a positive base contribution change. The change must also be nonnegative at half and 1.5 times the selected rate. Region means can hide individual delays. The screening thresholds are analyst choices.

- **Stability** counts how many of the three freight rates preserve contribution relative to the current site. Holding the five default plans fixed, halving freight leaves an aggregate gain of 753.50. Rerunning with the halved base rate also tests a new downside rate of 0.025, which removes all five pilots.
- **Exposure** is the share of all selected product units in transferred regions that would be slower if both factories achieved 25% higher speed and transfer handling rose by a further 0.25 days.
- **Score** equals speed weight times fractional time savings divided by 0.10, plus profit weight times contribution change divided by 2% of reported gross profit, less 0.2 times exposure as a fraction. The scaling gives comparable priority to a 10% time gain and a 2% gain relative to gross profit. Require a positive score and take the highest eligible score. Break ties by contribution change and then names. Retain when no move passes.
- **Scenario confidence** is an evidence checklist. It awards up to 40 points for the minimum regional group count capped at 100 groups, 20 for the minimum number of represented years divided by four, and 20 for the fraction of freight cases passing. The remaining 20 are withheld because commercial and operational evidence is missing. The score cannot be interpreted as the probability of success.
- **Coverage** is pilot products divided by products with demand in scope. The Top N control changes only the table length. Downloads include all decisions or all tested plans with settings.

## Reproduce and verify

Run `python -m nexus.optimizer` in the configured environment to regenerate [decisions](../data/summary/phase4/decisions.csv) and [all scenarios](../data/summary/phase4/scenarios.csv). Run `python -m unittest discover -s tests -v` for regression checks. The source package runs from aggregate data. The complete private test suite also reconciles all 75 product-site distances and timing group counts to the original feature records.
