"""GeoNames country archives -> verified postal points -> great-circle distances."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from nexus.phase1 import OUTPUT, require
from nexus.source import REF

KEY = ["Country/Region", "State/Province", "postal_normalized"]
POINTS = OUTPUT / "postal.csv"
NATIONS = {"US": "United States", "CA": "Canada"}


def reference(lines, archives):
    """Keep the required public postal points locally. Never transmit a destination."""
    frames = []
    for code, country in NATIONS.items():
        with ZipFile(archives[code]) as z:
            member = z.getinfo(code + ".txt")
            require(member.file_size < 50_000_000, "Unexpected postal archive size")
            with z.open(member) as src:
                raw = pd.read_csv(src, sep="\t", header=None, usecols=[0, 1, 3, 9, 10],
                                  quoting=3, dtype=str, keep_default_na=False)
        require(raw[0].eq(code).all(), "Wrong postal reference country")
        raw[0] = country
        raw.columns = [KEY[0], KEY[2], KEY[1], "dest_lat", "dest_lon"]
        frames.append(raw)
    points = pd.concat(frames, ignore_index=True)
    wanted = lines[KEY].drop_duplicates()
    # C0A has two named places with identical coordinates. Reject ambiguous coordinates.
    selected = wanted.merge(points.drop_duplicates(), on=KEY, how="left")
    require(len(selected) == len(wanted), "Ambiguous postal points")
    require(not selected.isna().any().any(), "Unmatched postal area or state")
    return selected.sort_values(KEY).reset_index(drop=True)


def km(a, b, c, d):
    """Great-circle distance from latitude/longitude pairs in degrees."""
    a, b, c, d = map(np.deg2rad, (a, b, c, d))
    h = np.sin((c - a) / 2)**2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2)**2
    return 12742.0176 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def attach(lines, points):
    f = lines.merge(points, how="left", on=KEY, validate="many_to_one")
    require(f.dest_lat.between(-90, 90).all() and f.dest_lon.between(-180, 180).all(),
            "Missing or invalid destination")
    sites = pd.read_csv(REF / "factories.csv")
    for site in sites.itertuples():
        f["km_" + site.factory_id] = km(site.latitude, site.longitude, f.dest_lat, f.dest_lon)
    f["distance_km"] = km(f.latitude, f.longitude, f.dest_lat, f.dest_lon)
    return f


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for code in NATIONS:
        parser.add_argument("--" + code, required=True, type=Path)
    paths = vars(parser.parse_args())
    data = pd.read_parquet(OUTPUT / "lines.parquet")
    coords = reference(data, paths)
    coords.to_csv(POINTS, index=False)
    manifest = {k: {"url": f"https://download.geonames.org/export/zip/{k}.zip",
                    "sha256": sha256(v.read_bytes()).hexdigest()} for k, v in paths.items()}
    (OUTPUT / "postal-sources.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(coords.groupby(KEY[0]).size())
