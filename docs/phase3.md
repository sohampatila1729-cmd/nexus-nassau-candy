# What drives the estimated time to dispatch?

**NEXUS · Nassau Candy Distributor · Phase 3**  
Soham Nilesh Patil · Machine Learning Intern · Unified Mentor

## Decision for the simulator

Use the training average for the selected shipping mode as the dispatch estimate. It achieved the lowest cross-validation and test RMSE. Retain linear regression as the strongest of the three required regressors under the selection rule. A change of factory alone has no verified dispatch benefit in this dataset. For fixed service, evaluate distance, freight and transit assumptions separately.

## What the target measures

Raw ship dates fall 904–1,642 days after order dates. The reconstruction combines the order ID year with the original order month and day. It subtracts 2,000 days from the ship date, using the median aligned gap for 49 Same Day groups in the earliest cohort. This produces 0–11 days from order to dispatch. The offset remains unconfirmed. All metrics describe this reconstruction. There is no delivery timestamp. See [the cleaning audit](cleaning.md) for the source checks.

## Comparison

| Model | CV RMSE in days | Test RMSE in days | Test MAE in days | Test R² |
| --- | ---: | ---: | ---: | ---: |
| Shipping-mode average | 0.98282 | 0.99847 | 0.81029 | 0.67592 |
| Linear regression | 0.98455 | 1.00232 | 0.81885 | 0.67342 |
| Gradient boosting | 0.98440 | 1.00246 | 0.82319 | 0.67333 |
| Random forest | 0.98958 | 1.02146 | 0.84147 | 0.66083 |

The training averages were 0.040 days for Same Day, 2.188 for First Class, 3.224 for Second Class and 4.991 for Standard Class. The differences across modes account for most of the explained variation. Within each individual mode, all four models had test R² at or below zero. Plan for substantial error on any single order.

- **Split.** Of 10,194 lines, 6,710 lines in 3,340 timing groups trained the models on the 2021–2023 ID cohorts. The 2024 cohort supplied 3,379 test lines in 1,723 groups. We excluded 105 earlier lines for customers also present in the test cohort. The holdout is an internal benchmark because earlier descriptive work included these records.
- **Weighting.** Lines sharing an order prefix divide a total weight of one. This limits the influence of multi-line orders in fitting the regressors and in scoring. The mode baseline uses one row per timing group.
- **Validation.** Five shuffled folds kept customer IDs together. Each training fold fitted its own scaling and one-hot encoding. Inputs covered product, assigned factory, destination country and region, shipping mode, straight-line distance, month and quantity. Negative predictions were clipped to zero. The random seed was 1729.
- **Selection.** Keep models within 0.01 days of the lowest pooled validation RMSE. From these, keep those within 0.01 days of the lowest shortlisted MAE. Break ties in order of simplicity, starting with the mode average, then linear regression, gradient boosting and random forest. This explains why linear regression edged out boosting despite boosting's slightly lower CV RMSE.
- **Robustness.** Linear regression increased test RMSE by 0.00385 days compared with the mode average. Across 2,000 paired customer bootstrap samples the 95% interval was +0.00121 to +0.00661 days. The difference is small. Excluding the two training lines above seven reconstructed days left the best test model unchanged. Neither check resolves uncertainty in the reconstructed dates.
- **Feature importance.** Shuffling shipping mode increased linear regression RMSE by 1.281 days on average across 20 repeats. Shuffling distance changed RMSE by −0.00042 days. The product and assigned site always occur together. These data cannot measure the effect of moving a product to another site.

## Routes worth checking

Start with **Wonka Bar – Milk Chocolate, Interior, Second Class**. Its 79 timing groups averaged 3.696 reconstructed days against 3.231 for Second Class overall. The gap of 0.465 days recurred in all four ID years. Check original dispatch timestamps, batching and carrier pickup schedules before attributing this pattern to congestion.

The descriptive analysis counts each timing group once per product, region and shipping mode combination. Of 154 observed combinations, 63 had at least 30 timing groups. These covered only the five chocolate products. The remaining 91 stay visible with a sparse label. Fourteen eligible combinations exceeded their mode average overall and their corresponding annual mode averages in at least three years with five or more groups each.

K-means used standardized gaps against each mode in mean days, standard deviation and the share at least one day above the mode mean. Of two through five clusters, we selected the highest silhouette with at least five routes per cluster. The 42 routes in C1 averaged −0.061 days relative to mode and the 21 in C2 averaged +0.103 days. Separation was modest (silhouette 0.312). Mean adjusted Rand index across ten alternative seeds was 0.949. Profiles describe all cohorts and never enter the prediction pipeline.

## Reproduction

Follow the [Windows setup](../README.md) and run the models and clusters commands after restoring the Phase 2 features. The models command verifies the feature table, trains all four estimators, saves them privately and checks predictions after reloading. The Model lab reads only [aggregate Phase 3 outputs](../data/summary/phase3/). Keep the trained estimators, individual forecasts and original lines private.
