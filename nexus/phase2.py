"""Phase 2 analytics and a forward holdout for proxy dispatch prediction."""
import json
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from nexus.geography import POINTS, KEY, attach
from nexus.phase1 import OUTPUT, audit, prepare, require
from nexus.source import ROOT, load_source

SNAPSHOT = ROOT / "data/summary"
NUMERIC = ["distance_km", "units_count", "month_sin", "month_cos"]
CATEGORICAL = ["Product ID", "factory_id", "Region", "Ship Mode", "Country/Region"]
ROUTE = ["Product Name", "Region", "Ship Mode"]
TARGET = "dispatch_days_proxy"


def enrich(lines):
    points = pd.read_csv(POINTS, dtype={"postal_normalized": str})
    f = attach(lines, points)
    angle = (f.order_date_proxy.dt.month - 1) * (2 * np.pi / 12)
    f["month_sin"] = np.sin(angle)
    f["month_cos"] = np.cos(angle)
    f["period"] = f.order_date_proxy.dt.strftime("%Y-%m")
    held = f.id_year.eq(2024)
    repeated = f["Customer ID"].isin(f.loc[held, "Customer ID"])
    f["split"] = np.select([held, repeated], ["test", "purged"], default="train")
    # One unit of total evaluation weight per timing group, irrespective of basket size.
    f["group_weight"] = 1 / f.groupby("order_group")["Row ID"].transform("size")
    return f


def encoder():
    return ColumnTransformer([
        ("scaled", StandardScaler(), NUMERIC),
        ("encoded", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)
    ], remainder="drop", verbose_feature_names_out=False)


def matrices(f):
    transform = encoder()
    train, test = (f.loc[f.split.eq(name)] for name in ["train", "test"])
    require(set(train["Customer ID"]).isdisjoint(test["Customer ID"]), "Split leak")
    transform.fit(train[NUMERIC + CATEGORICAL])
    arrays = {}
    for label, subset in [("train", train), ("test", test)]:
        block = transform.transform(subset[NUMERIC + CATEGORICAL])
        require(np.isfinite(block).all(), "Invalid feature")
        arrays["X_" + label] = block
        arrays["y_" + label] = subset[TARGET].to_numpy(dtype=float)
        arrays["weight_" + label] = subset.group_weight.to_numpy()
        arrays["row_" + label] = subset["Row ID"].to_numpy(dtype=int)
    # Retain all observations for the primary benchmark. Only training rows get a sensitivity mask.
    arrays["trimmed_train_mask"] = (~train.over_week_proxy).to_numpy()
    arrays["feature_names"] = np.asarray(transform.get_feature_names_out(), dtype=str)
    return arrays


def routes(f):
    # A basket can have multiple products. Use each prefix only once within each route.
    baskets = f.drop_duplicates("order_group")
    baseline = baskets.groupby("Ship Mode")[TARGET].mean()
    unique = f.drop_duplicates(ROUTE + ["order_group"])
    view = unique.groupby(ROUTE)[TARGET].agg(groups="size", days="mean", sd="std").reset_index()
    view["mode_days"] = view["Ship Mode"].map(baseline)
    view["gap_days"] = view.days - view.mode_days
    view["screen"] = np.where(view.groups.lt(30), "Sparse", "Reviewable")
    return view.sort_values("gap_days", ascending=False).reset_index(drop=True)


def aggregate(f):
    values = {"lines": ("units_count", "size"), "units": ("units_count", "sum"),
              "sales": ("sales_cents", "sum"), "profit": ("profit_cents", "sum"),
              "unit_km": ("unit_km", "sum")}
    d = f.assign(unit_km=f.units_count * f.distance_km)
    for column in f.filter(regex="^km_"):
        d[column] = d[column] * d.units_count
        values[column] = (column, "sum")
    return d.groupby([*ROUTE, "factory", "period"], as_index=False).agg(**values)


def breakdown(cube, field):
    t = cube.groupby(field)[["lines", "units", "sales", "profit", "unit_km"]].sum()
    t["margin_pct"] = 100 * t.profit / t.sales
    t["avg_km"] = t.unit_km / t.units
    t[["sales", "profit"]] = t[["sales", "profit"]] / 100
    return t.drop(columns="unit_km").sort_values("sales", ascending=False).reset_index()


def build():
    # Check that the private Phase 1 export still agrees with its original records.
    lines = pd.read_parquet(OUTPUT / "lines.parquet")
    pd.testing.assert_frame_equal(lines, prepare(*load_source()))
    audit(lines)
    f = enrich(lines)
    arrays = matrices(f)
    cube, profile = aggregate(f), routes(f)
    require(cube.units.sum() == f.units_count.sum() and cube.sales.sum() == f.sales_cents.sum()
            and cube.profit.sum() == f.profit_cents.sum(), "Aggregation changed totals")
    SNAPSHOT.mkdir(parents=True, exist_ok=True)
    f.to_parquet(OUTPUT / "features.parquet", index=False)
    np.savez_compressed(OUTPUT / "model-inputs.npz", **arrays)
    cube.to_parquet(SNAPSHOT / "demand.parquet", index=False)
    profile.to_csv(SNAPSHOT / "routes.csv", index=False, float_format="%.8f")
    for col, name in [("Region", "regions"), ("Product Name", "products"), ("factory", "factories"),
                      ("Ship Mode", "modes")]:
        breakdown(cube, col).to_csv(SNAPSHOT / (name + ".csv"), index=False, float_format="%.4f")
    metadata = dict(lines=len(f), destinations=len(f[KEY].drop_duplicates()), rows=f.split.value_counts().to_dict(),
                    train_columns=len(arrays["feature_names"]), routes=len(profile),
                    reviewable=int(profile.groups.ge(30).sum()),
                    unit_weighted_km=float(cube.unit_km.sum() / cube.units.sum()),
                    train_missing_products=sorted(set(f["Product Name"]) -
                                                  set(f.loc[f.split.eq("train"), "Product Name"])),
                    sources=json.loads((OUTPUT / "postal-sources.json").read_text()))
    (SNAPSHOT / "coverage.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    build()
