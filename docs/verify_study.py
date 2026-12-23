"""Reproduce the paper's network and sensitivity checks.
Run from the repository root with python docs/verify_study.py.
The optional flag --private uses the original Phase 2 feature export locally.
"""
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nexus.optimizer import (MODE, PRODUCT, REGION, ROUTE, SNAPSHOT, Settings,
                             decisions, inputs, simulate)
from nexus.phase2 import aggregate, routes


def summarize(plans):
    picks = decisions(plans)
    pilots = picks[picks.status.eq("Pilot")]
    before = np.average(picks.before_days, weights=picks.units)
    after = np.average(picks.after_days, weights=picks.units)
    print(f"{len(pilots)} pilots, {picks.moved_units.sum()} moved, "
          f"{before:.5f} to {after:.5f} days, {100*(1-after/before):.5f}% saved, "
          f"contribution change {picks.profit_delta.sum():.2f}")
    return pilots


def private_checks(pilots, sites):
    features = pd.read_parquet(ROOT / "data/processed/features.parquet")
    total, slower = 0, 0
    for row in pilots.itertuples():
        target = next(k for k, v in sites.items() if row.factory == v)
        moved = features[features[PRODUCT].eq(row.product) &
                         features[REGION].isin(row.regions.split(", "))]
        assert moved.units_count.sum() == row.moved_units
        delta = (moved.distance_km - moved["km_" + target]) / 800 - 0.25
        loss = moved.loc[delta < 0, "units_count"].sum()
        total += row.moved_units
        slower += loss
        print(row.product, "units with slower service", loss)
    print(f"Slower share {slower}/{total} = {slower/total:.3%}")
    assert (slower, total) == (112, 19900)

    # Keep the dispatch model fixed and recompute all demand-dependent inputs.
    clean = features[~features.extra_match].copy()
    assert len(clean) == 9881
    cube = aggregate(clean)
    stats = json.loads((SNAPSHOT / "phase3/selection.json").read_text())
    cube["dispatch_total"] = cube[MODE].map(stats["mode_means"]) * cube.units
    cube["year"] = cube.period.str[:4]
    years = cube.groupby(ROUTE).year.agg(lambda x: tuple(sorted(set(x)))).rename("years_present")
    g = cube.groupby([*ROUTE, "factory"], as_index=False).sum(numeric_only=True).join(years, on=ROUTE)
    g = g.merge(routes(clean)[ROUTE+["groups"]], on=ROUTE, validate="one_to_one")
    g["persistent"] = False  # Display only. Route flags never enter the ranking.
    robust = summarize(simulate(g, sites))
    columns = ["product", "factory", "regions"]
    assert set(map(tuple, pilots[columns].values)) == set(map(tuple, robust[columns].values))
    print("Without extra matches, ranked by score")
    print(robust[columns].to_string(index=False))


if __name__ == "__main__":
    data, sites = inputs()
    plans = simulate(data, sites)
    pilots = summarize(plans)
    print("Fixed portfolio under three rates")
    print(pilots[["low_delta", "profit_delta", "high_delta"]].sum().round(2))
    full = plans[plans.plan.eq("Full") & plans.reduction.gt(0)]
    print("Faster full moves", len(full), "with a slower region", full.slower_pct.gt(0).sum())
    assert len(plans) == 731 and len(pilots) == 5
    for change in [dict(rate=.05), dict(rate=.075), dict(rate=.15), dict(setup=500),
                   dict(km_day=1000, delay=.5), dict(premium=.03), dict(premium=.05)]:
        print(change)
        summarize(simulate(data, sites, Settings(**change)))
    if "--private" in sys.argv:
        private_checks(pilots, sites)
