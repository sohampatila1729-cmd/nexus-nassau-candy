# NEXUS | Factory reallocation at Nassau Candy

**Factory Reallocation & Shipping Optimization Recommendation System**  
Soham Nilesh Patil · Machine Learning Intern · Unified Mentor

Which products should move to another factory, and which regions should stay with the current site? NEXUS evaluates **15 products across five factories** using 10,194 order lines and 654 postal destinations. The interactive app runs on aggregate files included here.

| What to explore | Where to look |
| --- | --- |
| Compare current and proposed service for a product | Optimizer → Product simulator |
| Find a shortlist for operations staff | Optimizer → Ranked recommendations |
| Check sales, margin and distance by region | Business analytics |
| Verify assignments and source quality | Factory network |
| Compare model errors and identify recurring delays | Model lab |

## Run the dashboard

Use Python 3.13 in a dedicated environment. From the repository root, run

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

For the portable verification suite, run `python -m unittest discover -s tests -v`. Checks requiring private inputs skip automatically. The app needs no credentials or model downloads.

## Factory reallocation and recommendations

Open **Optimizer** to compare all five sites and inspect regional splits. Start with Nutty Crunch Surprise. Choose the full Secret Factory option in **What-if analysis** to see why the Pacific region changes the decision. Check **Risk and profit** for the low-rate case. In **Ranked recommendations**, change the speed priority and download the decisions or all tested scenarios.

Under the editable example assumptions, five regional pilots pass the checks. None of the 60 full moves qualifies. The portfolio estimate is 16.44% less simulated time and 2,604.01 additional contribution in unspecified currency units across the historical demand mix. These are illustrative results. Obtain freight quotes, production approval, service records and capacity before acting.

Read [Phase 4 assumptions, results and limitations](docs/phase4.md). See [all decisions](data/summary/phase4/decisions.csv) and [all scenarios](data/summary/phase4/scenarios.csv). Run `python -m nexus.optimizer` with the project environment to regenerate the defaults from aggregate data alone.

## Model evaluation and route clusters

Open **Model lab** to compare three regressors with the training average for each shipping mode. Choose a model to inspect errors, review feature importance and filter the route profiles for recurring gaps. All charts use aggregate files included with the source.

The shipping-mode average had the lowest test error (RMSE 0.998 days). The target is a reconstructed dispatch interval. The dataset lacks delivery timestamps and alternate factories for the same product. Review [the benchmark and route findings](docs/phase3.md) before using these estimates.

## Business analytics and feature engineering

Open **Business analytics** to filter sales, gross margin, regional demand and factory distances by product, region and shipping mode. Choose **Wonka Bar - Nutty Crunch Surprise** with all regions selected to see the regional trade-off. Open **Factory network** to inspect current assignments and the source audit.

Read [Phase 2 findings and methods](docs/phase2.md). The dashboard uses precomputed aggregate data and runs without an internet connection or private line files. Distance estimates use the [GeoNames](https://www.geonames.org/) postal files, adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No live geocoding is required.

## Data investigation and cleaning

Explore the 15 current product assignments across five factories. Open **Data checks** for financial reconciliation, the effect of possible duplicates, postal corrections and reconstructed dispatch intervals. The 60 alternatives are candidates for feasibility review. Financial savings remain unverified.

## Run on Windows

In the prepared workspace, double-click **run.cmd**. To stop the server, press Ctrl+C in its terminal.

For a fresh checkout, use Python 3.13 and run these commands from the project root in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.cmd
```

With uv installed, the equivalent setup is `uv venv --python 3.13` followed by `uv pip install -r requirements.txt` and `.\run.cmd`.

## Source data and checks

The source archive includes the factory catalog and a saved aggregate audit. It excludes order lines and the local environment. To reproduce the audit, put the unchanged **Nassau Candy Distributor.csv** in `data/raw/`. The file digest protects against accidental edits, including date conversions introduced by spreadsheet software. Use the original download if verification fails.

```powershell
.\.venv\Scripts\python.exe -m nexus.phase1
.\.venv\Scripts\python.exe -m nexus.phase2
.\.venv\Scripts\python.exe -m nexus.models
.\.venv\Scripts\python.exe -m nexus.clusters
.\.venv\Scripts\python.exe -m nexus.optimizer
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The first command requires the original file. It writes private data to `data/processed/` and verifies both exports. Phase 2 requires the original file, Phase 1 output and the private postal lookup. Extract the private ZIP alongside the source ZIP to restore that lookup. Alternatively, after Phase 1 download [US.zip](https://download.geonames.org/export/zip/US.zip) and [CA.zip](https://download.geonames.org/export/zip/CA.zip) and run `.\.venv\Scripts\python.exe -m nexus.geography --US US.zip --CA CA.zip` before Phase 2. Refreshing the reference files may change distances. The tests that require private inputs skip in reference mode. Keep all private files out of public repositories.

With the Phase 3 private archive extracted, you can start at the models command to repeat training and regenerate the cluster profiles. The private package omits the original CSV. Keep your existing data/raw file for the full audit. Only load trusted local model files. The dashboard never needs to deserialize an estimator.

## Project layout

| Path | Purpose |
| --- | --- |
| `app.py` | Local Streamlit view |
| nexus/models.py | Customer-grouped evaluation and private trained estimators |
| nexus/clusters.py | Descriptive route clustering and recurrence flags |
| nexus/lab.py | Model comparison, diagnostics, importance and route profiles |
| nexus/optimizer.py | Regional subset enumeration, financial screening and ranking |
| nexus/planner.py | Interactive simulator, pilot shortlist, risk and exports |
| artifacts/phase3/ | Private predictions and trained pipelines |
| `nexus/source.py` | Source verification, catalog joins and diagnostic counts |
| `nexus/phase1.py` | Data preparation, reconciliation and private exports |
| `nexus/geography.py` | Validated postal joins and haversine distances |
| `nexus/phase2.py` | Feature preparation, train/test separation and aggregate tables |
| `nexus/analytics.py` | Interactive charts, route filters and CSV exports |
| `data/summary/` | Aggregate dashboard inputs and postal source hashes |
| `docs/phase1-audit.json` | Aggregate results verified against the live pipeline |
| `docs/cleaning.md` | Field definitions, assumptions and review rules |
| `data/reference/` | Factory coordinates and product assignments from the brief |
| `data/raw/` | Private local copy of the original CSV |
| `tests/` | Automated source, cleaning, export and interface checks |
| `docs/architecture.md` | Evidence, technical decisions and planned components |

## Current evidence

All 10,194 lines balance to the cent. The 8,549 distinct Order IDs include product codes. For dispatch estimates, each of the 5,111 ID prefixes contributes one observation. The raw gaps span 904–1,642 days. The 0–11 day estimates rely on an unverified 2,000-day offset. Keep original dates intact and label all timing results as reconstructed.

See [architecture and next steps](docs/architecture.md) for the safeguards and release plan.
