"""Scenario screening on aggregate demand. No historical factory effect is inferred."""
from dataclasses import asdict, dataclass
from itertools import combinations
import json
from math import isfinite
import pandas as pd

from nexus.source import catalog
from nexus.phase2 import SNAPSHOT, ROUTE

PRODUCT, REGION, MODE = ROUTE
ALL_REGIONS, ALL_MODES = "All regions", "All modes"
DEFAULT_PRODUCT = "Wonka Bar - Nutty Crunch Surprise"
MIN_GROUPS = 30
RATES = (0.5, 1.0, 1.5)


@dataclass(frozen=True)
class Settings:
    speed_weight: int = 50
    km_day: float = 800.0
    rate: float = 0.10
    setup: float = 100.0
    delay: float = 0.25
    split_cost: float = 0.03
    premium: float = 0.0

    def __post_init__(self):
        if (any(not isfinite(x) or x < 0 for x in asdict(self).values())
                or self.km_day <= 0 or self.speed_weight > 100):
            raise ValueError("Check speed, priority and nonnegative scenario inputs.")


def inputs():
    """One row per product, region and mode. No serialized models needed."""
    selection = json.loads((SNAPSHOT / "phase3/selection.json").read_text())
    if selection["selected"] != "Mode average":
        raise ValueError("Recheck dispatch assumptions after retraining.")
    cube = pd.read_parquet(SNAPSHOT / "demand.parquet")
    sites = catalog().drop_duplicates("factory_id").set_index("factory_id").factory.to_dict()
    routes = pd.read_csv(SNAPSHOT / "phase3/clusters.csv")
    cube["dispatch_total"] = cube[MODE].map(selection["mode_means"]) * cube.units
    if cube.dispatch_total.isna().any():
        raise ValueError("Shipping mode missing from training means")
    cube["year"] = cube.period.str[:4]
    years = cube.groupby(ROUTE).year.agg(lambda x: tuple(sorted(set(x)))).rename("years_present")
    grouped = cube.groupby([*ROUTE, "factory"], as_index=False).sum(numeric_only=True)
    grouped = grouped.join(years, on=ROUTE).merge(
        routes[[*ROUTE, "groups", "persistent"]], on=ROUTE, how="left", validate="one_to_one")
    if grouped.groups.isna().any() or grouped.groupby(PRODUCT).factory.nunique().max() != 1:
        raise ValueError("Check demand coverage and current assignments.")
    for code, name in sites.items():
        part = grouped[grouped.factory.eq(name)]
        if (part.unit_km - part["km_"+code]).abs().max() > 1e-5:
            raise ValueError("Current distance mismatch")
    return grouped, sites


def regional(data, region=ALL_REGIONS, mode=ALL_MODES):
    if region != ALL_REGIONS:
        data = data[data[REGION].eq(region)]
    if mode != ALL_MODES:
        data = data[data[MODE].eq(mode)]
    keys = [PRODUCT, "factory", REGION]
    grouped = data.groupby(keys)
    levels = grouped.sum(numeric_only=True)
    levels["years"] = grouped.years_present.agg(lambda rows: len(set().union(*rows)))
    return levels.reset_index()


def compare(rows, code, name, moved, cfg):
    """Evaluate one destination for a nonempty subset or the unchanged assignment."""
    base = rows[0]
    current = not moved
    split = 0 < len(moved) < len(rows)
    units = sum(x["units"] for x in rows)
    gp = sum(x["profit"] for x in rows) / 100
    dispatch = sum(x["dispatch_total"] for x in rows) / units
    km0 = sum(x["unit_km"] for x in rows)
    km1 = km0
    volume = slower = exposed = 0
    detail = []
    support, years = [], []
    for x in rows:
        n, old = x["units"], x["unit_km"]
        change = x[REGION] in moved
        new = x["km_"+code] if change else old
        time0 = (x["dispatch_total"] + old / cfg.km_day) / n
        gain = 0.0
        if change:
            km1 += new - old
            volume += n
            support.append(x["groups"])
            years.append(x["years"])
            gain = (old - new) / n / cfg.km_day - cfg.delay
            if gain < -1e-9:
                slower += n
            if (old - new) / n / (cfg.km_day * 1.25) < cfg.delay + 0.25:
                exposed += n
        detail.append(dict(region=x[REGION], site=name if change else base["factory"],
                           units=n, groups=x["groups"], before_km=old/n, after_km=new/n,
                           before_days=time0, after_days=time0-gain, saved_days=gain,
                           flagged_routes=int(x["persistent"])))
    before = dispatch + km0 / units / cfg.km_day
    after = dispatch + km1 / units / cfg.km_day + cfg.delay * volume / units
    reduction = 100 * (before - after) / before
    setup = 0 if current else cfg.setup
    handling = volume * (cfg.premium + (cfg.split_cost if split else 0))
    freight_saved = (km0 - km1) * cfg.rate / 1000
    deltas = [freight_saved * k - handling - setup for k in RATES]
    gain = deltas[1]
    contribution = gp - km1 * cfg.rate / 1000 - handling - setup
    stable = sum(d >= -1e-9 for d in deltas)
    minimum = min(support, default=0)
    evidence = min(years, default=0)
    confidence = round(40 * min(minimum / 100, 1) + 20 * evidence / 4 + 20 * stable / 3)
    # 20 further points reserved for verified commercial and operational evidence.
    weight = cfg.speed_weight / 100
    score = (weight * reduction / 10 + (1-weight) * (gain / gp) / 0.02
             - 0.2 * exposed / units) if gp > 0 else 0.0
    flags = []
    if not current:
        if minimum < MIN_GROUPS or evidence < 2:
            flags.append("Sparse history")
        if slower:
            flags.append("Slower region")
        if reduction <= 1e-9:
            flags.append("No time gain")
        if gain <= 1e-9:
            flags.append("No profit gain")
        if stable < 3:
            flags.append("Freight sensitivity")
        if contribution <= 0 or gp <= 0:
            flags.append("Nonpositive contribution")
        if score <= 0:
            flags.append("Low weighted benefit")
    return dict(product=base[PRODUCT], origin=base["factory"], factory=name,
                plan="Current" if current else "Split" if split else "Full",
                regions=", ".join(moved), units=units, moved_units=volume,
                gross_profit=gp, before_km=km0/units, after_km=km1/units,
                dispatch=dispatch, before_days=before, after_days=after, reduction=reduction,
                saved_days=before-after, profit_delta=gain, contribution=contribution,
                freight_saved=freight_saved, extra_cost=handling, setup_limit=freight_saved-handling,
                low_delta=deltas[0], high_delta=deltas[2], stable=stable,
                min_groups=minimum, min_years=evidence, slower_pct=100*slower/units,
                exposed_pct=100*exposed/units, confidence=confidence if not current else None,
                score=score, status="Current" if current else "Review" if flags else "Pilot",
                reasons=" · ".join(flags), detail=detail)


def simulate(data, sites, cfg=Settings(), region=ALL_REGIONS, mode=ALL_MODES, splits=True):
    plans = []
    for _, subset in regional(data, region, mode).groupby(PRODUCT):
        rows = subset.sort_values(REGION).to_dict("records")
        regions = tuple(x[REGION] for x in rows)
        for code, name in sites.items():
            if rows[0]["factory"] == name:
                plans.append(compare(rows, code, name, (), cfg))
                continue
            for count in range(1 if splits else len(rows), len(rows)+1):
                for moved in combinations(regions, count):
                    plans.append(compare(rows, code, name, moved, cfg))
    if not plans:
        return pd.DataFrame()
    result = pd.DataFrame(plans)
    return result.sort_values(["score", "profit_delta", "factory", "regions"],
                              ascending=[False, False, True, True]).reset_index(drop=True)


def decisions(plans):
    """Pick one feasible plan per product. Retain current when no move qualifies."""
    if plans.empty:
        return plans.copy()
    return (plans[plans.status.isin(["Pilot", "Current"])]
            .drop_duplicates("product").reset_index(drop=True))


def export(plans, cfg, region, mode, splits):
    frame = plans.drop(columns="detail").copy()
    for field, val in dict(region_scope=region, mode_scope=mode, allow_splits=splits,
                           **asdict(cfg)).items():
        frame[field] = val
    frame["basis"] = "Illustrative dispatch plus transit. Currency unspecified. Pilot review only."
    return frame


if __name__ == "__main__":
    settings = Settings()
    table = simulate(*inputs(), settings)
    winners = decisions(table)
    folder = SNAPSHOT / "phase4"
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in [("decisions", winners), ("scenarios", table)]:
        export(rows, settings, ALL_REGIONS, ALL_MODES, True).to_csv(
            folder / (name + ".csv"), index=False, float_format="%.8f")
    print(table.groupby(["plan","status"]).size())
    print(winners[winners.status.eq("Pilot")][["product","factory","regions","moved_units",
          "before_days","after_days","reduction","profit_delta","low_delta","confidence"]].round(3).to_string(index=False))
