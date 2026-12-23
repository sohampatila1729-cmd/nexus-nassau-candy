"""Portable checks for the Streamlit deployment."""
import re
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

from nexus.source import ROOT


class ReleaseChecks(unittest.TestCase):
    def test_no_identifiers_in_aggregate_data(self):
        forbidden = {"Customer ID", "Row ID", "Order ID", "order_group", "postal_normalized",
                     "Postal Code", "City", "dest_lat", "dest_lon"}
        for path in (ROOT / "data/summary").rglob("*"):
            if path.suffix == ".csv":
                columns = pd.read_csv(path, nrows=0).columns
            elif path.suffix == ".parquet":
                columns = pd.read_parquet(path).columns
            else:
                continue
            self.assertFalse(forbidden.intersection(columns), path.name)

    def test_document_links(self):
        for source in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", source.read_text(encoding="utf-8")):
                if not link.startswith(("http:", "https:", "#")):
                    path = link.split("#")[0]
                    target = (source.parent / path).resolve()
                    self.assertTrue(target.is_relative_to(ROOT), (source, link))
                    self.assertTrue(target.is_dir() if path.endswith("/") else target.is_file(), (source, link))

    def test_trial_survives_parameter_changes(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
        trial = next(v for v in app.selectbox[3].options if "Secret Factory" in v and "All selected" in v)
        app.selectbox[3].select(trial).run()
        app.selectbox[2].select("First Class").run()
        self.assertFalse(list(app.exception))
        app.selectbox[0].select("Wonka Bar - Milk Chocolate").run()
        self.assertFalse(list(app.exception))
        app.button[0].click().run()
        self.assertFalse(list(app.exception))
        self.assertEqual(app.metric[2].value, "18.5%")
        self.assertEqual(len(app.get("download_button")), 2)
