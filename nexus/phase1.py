"""Clean Nassau order lines without overwriting source values. Run as python -m nexus.phase1."""
import json
from hashlib import sha256
import pandas as pd
from nexus.source import ROOT, RAW, SOURCE_HASH, load_source, validate_lines

OUTPUT = ROOT / "data/processed"
FLAGS = ["repeat_order_id", "matching_line", "extra_match", "division_conflict",
         "multi_destination", "postal_padded", "over_week_proxy"]
OFFSET_DAYS = 2000  # Hypothesis based on the earliest Same Day cohort


def require(condition, message):
    if not condition:
        raise ValueError(message)


def money(series):
    require(series.str.fullmatch(r"\d+(\.\d{1,2})?").all(), "Unexpected amount")
    parts = series.str.partition(".")
    return parts[0].astype(int)*100 + parts[2].str.ljust(2, "0").astype(int)


def prepare(raw, products):
    validate_lines(raw, products)
    require(raw.shape == (10194, 18), "Unexpected source shape")
    x = raw.apply(lambda col: col.str.strip())
    require(not (x.isna() | x.eq("")).any().any(), "Missing values")
    require(x["Region"].isin(["Pacific", "Gulf", "Interior", "Atlantic"]).all(), "Invalid region")
    require(x["Ship Mode"].isin(["Same Day", "First Class", "Second Class",
                                  "Standard Class"]).all(), "Invalid mode")
    f = raw.copy()
    ids = x["Order ID"].str.extract(r"^(US|CA)-(\d{4})-(\d{6})-(.+)$")
    country = x["Country/Region"].map({"United States":"US", "Canada":"CA"})
    require(not ids.isna().any().any() and ids[0].eq(country).all()
            and ids[2].eq(x["Customer ID"]).all()
            and ids[3].eq(x["Product ID"]).all(), "Unexpected order key")
    f["order_group"] = ids[0] + "-" + ids[1] + "-" + ids[2]
    f["id_year"] = ids[1].astype(int)
    for field in ["Order Date", "Ship Date", "Ship Mode", "Region"]:
        require(f.groupby("order_group")[field].nunique().max() == 1,
                f"Mixed {field} in a timing group")
    f["repeat_order_id"] = x["Order ID"].duplicated(keep=False)
    f["matching_line"] = x.duplicated(subset=x.columns[1:], keep=False)
    f["extra_match"] = x.duplicated(subset=x.columns[1:], keep="first")
    postal = x["Postal Code"].str.upper()
    us = country.eq("US")
    require(postal[us].str.fullmatch(r"\d{4,5}").all() and
            postal[~us].str.fullmatch(r"[A-Z]\d[A-Z]").all(), "Postal format")
    f["postal_normalized"] = postal.where(~us, postal.str.zfill(5))
    f["postal_padded"] = postal.ne(f.postal_normalized)
    f["multi_destination"] = (f.groupby("order_group")["postal_normalized"]
                              .transform("nunique").gt(1))
    lookup = products.set_index("product_id")
    for col in ["brief_division", "factory_id", "factory", "latitude", "longitude"]:
        f[col] = x["Product ID"].map(lookup[col])
    f["division_conflict"] = f.Division.ne(f.brief_division)
    require(x.Units.str.fullmatch(r"[1-9]\d*").all(), "Invalid units")
    f["units_count"] = x.Units.astype(int)
    f["sales_cents"] = money(x.Sales)
    f["cost_cents"] = money(x.Cost)
    f["profit_cents"] = money(x["Gross Profit"])
    require(f.sales_cents.eq(f.cost_cents + f.profit_cents).all(), "Profit mismatch")
    order, ship = [pd.to_datetime(x[c], format="%d-%m-%Y")
                   for c in ("Order Date", "Ship Date")]
    f["raw_gap_days"] = (ship - order).dt.days
    f["order_date_proxy"] = pd.to_datetime(ids[1] + order.dt.strftime("-%m-%d"),
                                           format="%Y-%m-%d")
    aligned = (ship - f.order_date_proxy).dt.days
    anchor = (f.id_year.eq(2021) & f["Ship Mode"].eq("Same Day")
              & ~f.order_group.duplicated())
    require(anchor.sum() == 49 and aligned[anchor].median() == OFFSET_DAYS, "Check offset")
    f["ship_date_proxy"] = ship - pd.Timedelta(days=OFFSET_DAYS)
    f["dispatch_days_proxy"] = aligned - OFFSET_DAYS
    f["over_week_proxy"] = f.dispatch_days_proxy.gt(7)
    pd.testing.assert_frame_equal(f[raw.columns], raw)
    return f


def audit(f):
    """Use each timing group once. Financial totals include every source line."""
    g = f.drop_duplicates("order_group")
    later = g[g.id_year.gt(2021) & g["Ship Mode"].eq("Same Day")]
    checks = {
        "lines": len(f), "timing_groups": len(g), "matched_extras": int(f.extra_match.sum()),
        "padded": int(f.postal_padded.sum()), "conflicts": int(f.division_conflict.sum()),
        "units": int(f.units_count.sum()), "sales_cents": int(f.sales_cents.sum()),
        "cost_cents": int(f.cost_cents.sum()), "profit_cents": int(f.profit_cents.sum()),
        "later_same_day_groups": len(later),
        "later_zero_groups": int(later.dispatch_days_proxy.eq(0).sum()),
    }
    expected = dict(lines=10194, timing_groups=5111, matched_extras=313, padded=449,
                    conflicts=6, units=38654, sales_cents=14178363, cost_cents=4834083,
                    profit_cents=9344280, later_same_day_groups=217, later_zero_groups=206)
    require(checks == expected, "Unexpected reconciliation totals")
    require(f.dispatch_days_proxy.between(0, 11).all(), "Review reconstructed range")
    checks.update(
        source_sha256=SOURCE_HASH, timing_status="Unverified reconstructed dispatch intervals",
        offset_hypothesis_days=OFFSET_DAYS, order_ids=f["Order ID"].nunique(),
        matching_lines=int(f.matching_line.sum()), review_lines=int(f[FLAGS].any(axis=1).sum()),
        multi_destination_groups=int(g.multi_destination.sum()),
        over_week_lines=int(f.over_week_proxy.sum()), over_week_groups=int(g.over_week_proxy.sum()),
        canadian_prefixes=int(f["Country/Region"].eq("Canada").sum()),
        raw_min=int(f.raw_gap_days.min()), raw_max=int(f.raw_gap_days.max()),
        excluding_extra_matches={k: int(f.loc[~f.extra_match, k].sum())
                                 for k in ["units_count", "sales_cents", "cost_cents", "profit_cents"]},
    )
    checks["modes"] = []
    for mode in ["Same Day", "First Class", "Second Class", "Standard Class"]:
        days = g.loc[g["Ship Mode"].eq(mode), "dispatch_days_proxy"]
        checks["modes"].append(dict(mode=mode, lines=int(f["Ship Mode"].eq(mode).sum()),
                                    groups=len(days), median=float(days.median()),
                                    minimum=int(days.min()), maximum=int(days.max())))
    return checks


def build(folder=OUTPUT):
    raw, products = load_source()
    f = prepare(raw, products)
    checks = audit(f)
    folder.mkdir(parents=True, exist_ok=True)
    f.to_csv(folder / "lines.csv", index=False, date_format="%Y-%m-%d")
    f.to_parquet(folder / "lines.parquet", index=False)
    f.loc[f[FLAGS].any(axis=1), ["Row ID", *FLAGS]].to_csv(folder / "review.csv", index=False)
    exported = pd.read_csv(folder / "lines.csv", dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(exported[raw.columns], raw)
    pd.testing.assert_series_equal(exported.postal_normalized, f.postal_normalized)
    pd.testing.assert_frame_equal(pd.read_parquet(folder / "lines.parquet"), f)
    require(sha256(RAW.read_bytes()).hexdigest() == SOURCE_HASH, "Source changed")
    (folder / "audit.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    return checks


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
