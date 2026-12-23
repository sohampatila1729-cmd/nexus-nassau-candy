# NEXUS technical design

## Current implementation

The source loader uses a SHA-256 fingerprint of the provided file and reads identifiers as strings. It checks the original 18 fields, uniqueness of Row ID, product names, reference keys and coordinate bounds. The catalog maps Product ID to exactly one current site using the supplied assignment table. The factory is inferred from the brief. No per-shipment origin appears in the CSV.

The local view runs the same validation and preparation functions as the command-line export. The reference-only view reads an aggregate audit. All row-level exports stay out of the source archive. See [cleaning decisions](cleaning.md) for the current assumptions.

## Decision gates

| Evidence | Consequence for later work |
| --- | --- |
| Even Same Day rows have multi-year gaps | Inspect date cohorts and verify any correction against reliable evidence. Preserve both original columns. No unverified offset may be used as observed performance. |
| Ship Date records dispatch | Name the target order-to-dispatch days. Delivery time needs separate evidence or clearly specified simulation assumptions. |
| Each product maps to one site | Observed data cannot isolate the effect of a factory switch. Compare hypothetical scenarios separately from model accuracy on historical routes. |
| Cost describes manufacturing | Keep reported gross profit unchanged. Estimate incremental freight separately with explicit units, assumptions and break-even values. |
| Only 3–10 lines for several products | Show sample sizes, flag sparse segments and allow abstention. |
| Fizzy Lifting Drinks is classified differently | Maintain CSV and brief divisions side by side. Join by product ID. |
| No alternate production capacity or qualification data | Treat all four alternate sites per product as potential scenarios. Require operational review before any move. |

## Evidence available for simulation

[Phase 2](phase2.md) provides destination distances, demand, profit and the customer-separated split. [Phase 3](phase3.md) compares regression models and clusters historical routes. The selected dispatch estimate depends only on shipping mode. When simulating a site move with unchanged service, keep that dispatch estimate fixed unless a separate handling assumption is documented. Do not send unseen product and factory pairs through the regression models to claim a time saving.

## Scenarios and pilot screening

[Phase 4](phase4.md) evaluates the current site and every nonempty subset of regions routed to one alternate site. The optimizer consumes the aggregate cube, mode estimates and route profiles. It ranks feasible choices independently for each product, returns the current assignment when no move passes, and exports the input assumptions with the outcomes. Joint capacity allocation needs a capacity and capability matrix.

## Release checklist

Use reviewed aggregates for public display. Test in a clean environment and check access to the repository, paper, deployed app, walkthrough and internship feedback video. Include the stakeholder executive summary with the project.
