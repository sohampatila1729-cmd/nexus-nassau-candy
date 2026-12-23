"""Descriptive route clusters across all cohorts. These are never model inputs."""
import json
import os
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "2")
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score, normalized_mutual_info_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from nexus.phase1 import OUTPUT, require
from nexus.phase2 import ROUTE, TARGET
from nexus.models import PUBLIC, SEED

SIGNALS = ["gap_days", "sd_gap", "tail_gap_pp"]


def profiles(f):
    base = f.drop_duplicates("order_group").copy()
    base["mean_days"] = base.groupby("Ship Mode")[TARGET].transform("mean")
    base["tail"] = (base[TARGET] >= base.mean_days + 1).astype(float)
    stats = base.groupby("Ship Mode").agg(mode_days=(TARGET, "mean"), mode_sd=(TARGET, "std"),
                                         mode_tail=("tail", "mean"))
    x = f.drop_duplicates(ROUTE + ["order_group"]).copy().join(stats, on="Ship Mode")
    x["tail"] = (x[TARGET] >= x.mode_days + 1).astype(float)
    summary = x.groupby(ROUTE).agg(groups=(TARGET, "size"), days=(TARGET, "mean"),
                                   sd=(TARGET, "std"), tail_rate=("tail", "mean")).reset_index()
    summary = summary.join(stats, on="Ship Mode")
    summary["gap_days"] = summary.days - summary.mode_days
    summary["sd_gap"] = summary.sd - summary.mode_sd
    summary["tail_gap_pp"] = 100 * (summary.tail_rate - summary.mode_tail)
    year_mean = base.groupby(["id_year", "Ship Mode"])[TARGET].mean().rename("reference")
    y = x.groupby(ROUTE + ["id_year"])[TARGET].agg(["mean", "size"]).reset_index()
    y = y[y["size"].ge(5)].join(year_mean, on=["id_year", "Ship Mode"])
    y["above"] = y["mean"] > y.reference
    yearly = y.groupby(ROUTE).above.agg(years="size", years_above="sum")
    return summary.join(yearly, on=ROUTE).fillna({"years": 0, "years_above": 0})


def cluster(f, destination=PUBLIC):
    destination.mkdir(parents=True, exist_ok=True)
    table = profiles(f)
    valid = table.groups.ge(30)
    active = table.loc[valid].copy()
    z = StandardScaler().fit_transform(active[SIGNALS])
    candidates, assignments = [], {}
    for k in range(2, 6):
        labels = KMeans(n_clusters=k, random_state=SEED, n_init=30).fit_predict(z)
        counts = np.bincount(labels)
        candidates.append(dict(k=k, silhouette=float(silhouette_score(z, labels)),
                               smallest=int(counts.min()), eligible=bool(counts.min() >= 5)))
        assignments[k] = labels
    choices = [c for c in candidates if c["eligible"]]
    require(bool(choices), "No sufficiently populated cluster solution")
    winner = max(choices, key=lambda c: c["silhouette"])
    k = winner["k"]
    labels = assignments[k]
    active["cluster"] = labels
    ordered = active.groupby("cluster").gap_days.mean().sort_values().index
    name = {j: "C" + str(i+1) for i,j in enumerate(ordered)}
    active["cluster"] = active.cluster.map(name)
    table["cluster"] = active.cluster.reindex(table.index).fillna("Sparse")
    table["persistent"] = valid & table.years_above.ge(3) & table.gap_days.gt(0)
    table[["years", "years_above"]] = table[["years", "years_above"]].astype(int)
    profile = active.groupby("cluster").agg(routes=("groups", "size"),
               mean_gap_days=("gap_days", "mean"), mean_sd_gap=("sd_gap", "mean"),
               mean_tail_pp=("tail_gap_pp", "mean")).reset_index()
    # Seed consistency is an algorithm diagnostic, not a statistical confidence interval.
    consistency = [adjusted_rand_score(labels, KMeans(n_clusters=k, n_init=10,
                   random_state=SEED+i).fit_predict(z)) for i in range(1,11)]
    info = dict(scored=len(active), sparse=int((~valid).sum()), candidates=candidates, k=k,
                silhouette=winner["silhouette"], persistent=int(table.persistent.sum()),
                seed_ari=float(np.mean(consistency)),
                mode_nmi=float(normalized_mutual_info_score(active["Ship Mode"], labels)))
    table.sort_values(["cluster","gap_days"], ascending=[True, False]).to_csv(
        destination / "clusters.csv", index=False, float_format="%.9f")
    profile.to_csv(destination / "centers.csv", index=False)
    (destination / "clustering.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        print(cluster(pd.read_parquet(OUTPUT / "features.parquet")))
