"""Validate original order lines and the two reference tables without changing source data."""
from hashlib import sha256
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/Nassau Candy Distributor.csv"
REF = ROOT / "data/reference"
SOURCE_HASH = "6ae9208e77ce410e90073b19813d29f89853ce9f3cce43d41f9643781696e94f"
FIELDS = (
    "Row ID", "Order ID", "Order Date", "Ship Date", "Ship Mode", "Customer ID",
    "Country/Region", "City", "State/Province", "Postal Code", "Division", "Region",
    "Product ID", "Product Name", "Sales", "Units", "Gross Profit", "Cost",
)


def validate_keys(frame, key, count):
    if (len(frame) != count or not frame[key].is_unique
            or frame.isna().any().any() or frame.eq("").any().any()):
        raise ValueError(f"Expected {count} complete records with unique {key} values.")


def catalog():
    sites = pd.read_csv(REF / "factories.csv")
    products = pd.read_csv(REF / "products.csv")
    validate_keys(sites, "factory_id", 5)
    validate_keys(products, "product_id", 15)
    if not (sites.latitude.between(-90, 90).all() and sites.longitude.between(-180, 180).all()):
        raise ValueError("Factory coordinates outside valid bounds.")
    if not products.factory_id.isin(sites.factory_id).all():
        raise ValueError("Unknown factory in assignment table.")
    return products.merge(sites, on="factory_id", validate="many_to_one")


def validate_lines(lines, products):
    if tuple(lines.columns) != FIELDS:
        raise ValueError("Expected the original 18 columns in source order.")
    if not lines["Row ID"].is_unique or lines["Row ID"].str.strip().eq("").any():
        raise ValueError("Row ID must be present and unique.")
    expected = lines["Product ID"].map(products.set_index("product_id")["product"])
    if expected.isna().any() or not expected.eq(lines["Product Name"]).all():
        raise ValueError("Unrecognized product ID or product name mismatch.")


def load_source(path=RAW):
    if sha256(path.read_bytes()).hexdigest() != SOURCE_HASH:
        raise ValueError("Source differs from the original CSV. Check the file before using it.")
    lines = pd.read_csv(path, dtype=str, keep_default_na=False)
    products = catalog()
    validate_lines(lines, products)
    return lines, products


def overview(lines, products):
    """Summarize the current mapping. The raw date gaps are diagnostic only."""
    grouped = lines.groupby("Product ID")
    counts = grouped.size().rename("lines")
    divisions = grouped["Division"].agg(lambda x: ", ".join(sorted(set(x)))).rename("csv_division")
    table = products.join(counts, on="product_id").join(divisions, on="product_id")
    table["lines"] = table.lines.fillna(0).astype(int)
    dates = [pd.to_datetime(lines[col], format="%d-%m-%Y") for col in ("Order Date", "Ship Date")]
    gaps = (dates[1] - dates[0]).dt.days
    return table, (int(gaps.min()), int(gaps.max()))


if __name__ == "__main__":
    data, mapping = load_source()
    summary, span = overview(data, mapping)
    print(f"Verified {len(data):,} rows, {len(mapping)} products, {mapping.factory.nunique()} factories.")
    print(f"Raw date gaps: {span[0]} to {span[1]} days. Lead-time modeling on hold.")
    print(summary.loc[summary.csv_division != summary.brief_division,
                      ["product", "lines", "csv_division", "brief_division"]].to_string(index=False))
