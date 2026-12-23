"""Group-aware regression benchmarks on reconstructed dispatch days."""
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits

from nexus.phase1 import OUTPUT, require
from nexus.phase2 import (NUMERIC, CATEGORICAL, TARGET, SNAPSHOT, encoder, enrich)
from nexus.source import ROOT

PRIVATE = ROOT / "artifacts" / "phase3"
PUBLIC = SNAPSHOT / "phase3"
SEED = 1729
BASE = "Mode average"
LR = "Linear regression"
GB = "Gradient boosting"
RF = "Random forest"
# Ordered by preference for a transparent prediction when errors are effectively tied.
CHOICES = [BASE, LR, GB, RF]
INPUTS = NUMERIC + CATEGORICAL
TIE = 0.01


def model(name):
    if name == LR:
        reg = LinearRegression()
    elif name == GB:
        reg = GradientBoostingRegressor(n_estimators=100, learning_rate=0.06,
                                        max_depth=2, min_samples_leaf=20, random_state=SEED)
    elif name == RF:
        reg = RandomForestRegressor(n_estimators=100, min_samples_leaf=15, max_depth=10,
                                    random_state=SEED, n_jobs=1)
    else:
        raise ValueError(name)
    return make_pipeline(encoder(), reg)


def fit(train, name):
    if name == BASE:
        return train.drop_duplicates("order_group").groupby("Ship Mode")[TARGET].mean().to_dict()
    pipeline = model(name)
    pipeline.fit(train[INPUTS], train[TARGET],
                 **{pipeline.steps[-1][0] + "__sample_weight": train.group_weight.to_numpy()})
    return pipeline


def predict(estimator, frame):
    if isinstance(estimator, dict):
        p = frame["Ship Mode"].map(estimator).to_numpy(dtype=float)
    else:
        p = estimator.predict(frame[INPUTS])
    require(np.isfinite(p).all(), "Invalid prediction or missing mode")
    return np.maximum(p, 0.0)


def score(data, p):
    y, w = data[TARGET], data.group_weight
    return {"RMSE": float(np.sqrt(mean_squared_error(y, p, sample_weight=w))),
            "MAE": float(mean_absolute_error(y, p, sample_weight=w)),
            "R2": float(r2_score(y, p, sample_weight=w)),
            "bias": float(np.average(p - y, weights=w))}


def choose(metrics, names):
    """Prefer simplicity within 0.01 days of both best RMSE and shortlisted MAE."""
    best = min(metrics[n]["RMSE"] for n in names)
    pool = [n for n in names if metrics[n]["RMSE"] <= best + TIE]
    mae = min(metrics[n]["MAE"] for n in pool)
    return next(n for n in pool if metrics[n]["MAE"] <= mae + TIE)


def validate(train):
    require(train.split.eq("train").all(), "Non-training records in cross-validation")
    oof = {name: np.full(len(train), np.nan) for name in CHOICES}
    fold_scores = []
    folds = GroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    for number, (ia, ib) in enumerate(folds.split(train, groups=train["Customer ID"]), 1):
        a, b = train.iloc[ia], train.iloc[ib]
        require(set(a["Customer ID"]).isdisjoint(b["Customer ID"]), "Customer crossed folds")
        for name in CHOICES:
            p = predict(fit(a, name), b)
            oof[name][ib] = p
            fold_scores.append(dict(model=name, fold=number, train=len(a), validation=len(b),
                                    **score(b, p)))
    return {n: score(train, p) for n, p in oof.items()}, pd.DataFrame(fold_scores)


def importance(estimator, test, repeats=20):
    baseline = score(test, predict(estimator, test))["RMSE"]
    rng = np.random.default_rng(SEED)
    blocks = {"Shipping mode": ["Ship Mode"], "Product and site": ["Product ID", "factory_id"],
              "Country and region": ["Country/Region", "Region"], "Distance": ["distance_km"],
              "Month": ["month_sin", "month_cos"], "Units": ["units_count"]}
    rows = []
    for name, fields in blocks.items():
        deltas = []
        x = test[INPUTS].copy()
        for _ in range(repeats):
            order = rng.permutation(len(x))
            for field in fields:
                x[field] = test[field].to_numpy()[order]
            deltas.append(score(test, predict(estimator, x))["RMSE"] - baseline)
        rows.append(dict(block=name, delta_rmse=float(np.mean(deltas)), spread=float(np.std(deltas))))
    return pd.DataFrame(rows).sort_values("delta_rmse", ascending=False)


def paired_interval(test, p, ref):
    """Paired bootstrap of RMSE differences, resampling whole customer IDs."""
    w, y = test.group_weight, test[TARGET]
    sums = pd.DataFrame({"loss": w*(p-y)**2, "base": w*(ref-y)**2, "w": w})
    a = sums.groupby(test["Customer ID"]).sum().to_numpy()
    rng = np.random.default_rng(SEED)
    differences = []
    for _ in range(20):
        loss, base, weight = a[rng.integers(len(a), size=(100, len(a)))].sum(axis=1).T
        differences.extend(np.sqrt(loss/weight) - np.sqrt(base/weight))
    return np.quantile(differences, [0.025, 0.975]).tolist()


def diagnostics(test, forecasts):
    rows = []
    for name, p in forecasts.items():
        for days, part in test.groupby(TARGET):
            chunk = p[part.index]
            rows.append(dict(model=name, proxy_days=days, groups=part.order_group.nunique(),
                             predicted=np.average(chunk, weights=part.group_weight),
                             bias=np.average(chunk-days, weights=part.group_weight),
                             mae=np.average(abs(chunk-days), weights=part.group_weight)))
    return pd.DataFrame(rows)


def evaluate(data, folder=PUBLIC, private=PRIVATE):
    train = data[data.split.eq("train")].reset_index(drop=True)
    test = data[data.split.eq("test")].reset_index(drop=True)
    require(train.id_year.lt(2024).all() and test.id_year.eq(2024).all(), "Invalid year split")
    require(set(train["Customer ID"]).isdisjoint(test["Customer ID"]), "Customer overlap")
    folder.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    cv, folds = validate(train)
    chosen, required = choose(cv, CHOICES), choose(cv, CHOICES[1:])
    print("CV selections:", chosen, required, flush=True)
    folds.to_csv(folder / "folds.csv", index=False)
    models = {n: fit(train, n) for n in CHOICES}
    forecasts = {n: predict(m, test) for n, m in models.items()}
    diagnostics(test, forecasts).to_csv(folder / "diagnostics.csv", index=False)
    results, by_mode, sensitivity = [], [], []
    long_removed = train[~train.over_week_proxy]
    for name, p in forecasts.items():
        results.append(dict(model=name, **{"cv_"+k: v for k, v in cv[name].items()},
                            **score(test, p)))
        for mode, part in test.groupby("Ship Mode"):
            chunk = p[part.index]
            by_mode.append(dict(model=name, mode=mode, groups=part.order_group.nunique(),
                                observed_proxy=np.average(part[TARGET], weights=part.group_weight),
                                predicted=np.average(chunk, weights=part.group_weight), **score(part, chunk)))
        sensitivity.append(dict(model=name, **score(test, predict(fit(long_removed, name), test))))
    for name, rows in [("scores", results), ("by_mode", by_mode), ("sensitivity", sensitivity)]:
        pd.DataFrame(rows).to_csv(folder / (name + ".csv"), index=False, float_format="%.9f")
    importance(models[required], test).to_csv(folder / "importance.csv", index=False)
    interval = paired_interval(test, forecasts[required], forecasts[BASE])
    summary = dict(selected=chosen, regressor=required, seed=SEED, tie_days=TIE,
                   train_groups=train.order_group.nunique(), test_groups=test.order_group.nunique(),
                   test_lines=len(test), train_lines=len(train), bootstrap_days=interval,
                   excluded_long_train=len(train)-len(long_removed), mode_means=models[BASE],
                   target=TARGET, status="Reconstructed order-to-dispatch days only")
    (folder / "selection.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    output = test[["Row ID", "order_group", "Ship Mode", TARGET, "group_weight"]].copy()
    for name, pred in forecasts.items():
        output[name] = pred
    output.to_parquet(private / "predictions.parquet", index=False)
    joblib.dump(models, private / "regressors.joblib", compress=3)
    restored = joblib.load(private / "regressors.joblib")
    for name in CHOICES:
        np.testing.assert_allclose(predict(restored[name], test), forecasts[name])
    return summary


def build():
    frame = pd.read_parquet(OUTPUT / "features.parquet")
    pd.testing.assert_frame_equal(frame, enrich(pd.read_parquet(OUTPUT / "lines.parquet")))
    with threadpool_limits(limits=1):
        print(evaluate(frame))


if __name__ == "__main__":
    build()
