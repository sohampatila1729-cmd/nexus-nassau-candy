import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from streamlit.testing.v1 import AppTest

from nexus.phase1 import FLAGS, audit, build, money, prepare
from nexus.source import RAW, ROOT, load_source


class PortableChecks(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(money(pd.Series(["3", "2.1", "3.09"])).tolist(), [300, 210, 309])
        for text in ("", "12.555", "3x", "-1"):
            with self.assertRaises(ValueError):
                money(pd.Series([text]))

    def test_dashboard_audit(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["workspace"] = "Factory network"
        app.run()
        self.assertFalse(list(app.error) + list(app.exception))
        self.assertEqual(len(app.dataframe), 3)
        self.assertEqual(app.dataframe[1].value["Sales"].tolist(), [141783.63, 138284.12])
        self.assertEqual(app.dataframe[2].value["Timing groups"].sum(), 5111)
        self.assertTrue(any("reconstructed" in w.value for w in app.warning))


@unittest.skipUnless(RAW.exists(), "Original source unavailable")
class PhaseOneChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.catalog = load_source()
        cls.data = prepare(cls.raw, cls.catalog)

    def test_all_lines_preserved(self):
        pd.testing.assert_frame_equal(self.data[self.raw.columns], self.raw)
        self.assertEqual(self.data.factory_id.value_counts().to_dict(),
                         {"LOT": 5692, "WIC": 4152, "SEC": 217, "OTH": 100, "SUG": 33})
        self.assertEqual(self.data.loc[self.data.division_conflict, "Product ID"].unique().tolist(),
                         ["OTH-FIZ-56000"])

    def test_postal_values(self):
        f = self.data
        us = f["Country/Region"].eq("United States")
        self.assertTrue(f.loc[us, "postal_normalized"].str.fullmatch(r"\d{5}").all())
        self.assertEqual(f.postal_padded.sum(), 449)
        self.assertTrue(f.loc[~us, "postal_normalized"].eq(f.loc[~us, "Postal Code"]).all())
        self.assertEqual(f.loc[f.multi_destination, "order_group"].nunique(), 2)

    def test_groups_and_proxies(self):
        f = self.data
        self.assertTrue((f.ship_date_proxy - f.order_date_proxy).dt.days.eq(f.dispatch_days_proxy).all())
        self.assertEqual((f.raw_gap_days.min(), f.raw_gap_days.max()), (904, 1642))
        self.assertEqual(f.groupby("order_group").dispatch_days_proxy.nunique().max(), 1)
        self.assertEqual(f.over_week_proxy.sum(), 4)
        g = f.drop_duplicates("order_group")
        self.assertEqual(g.groupby("Ship Mode").dispatch_days_proxy.median().to_dict(),
                         {"Same Day": 0, "First Class": 2, "Second Class": 3, "Standard Class": 5})
        self.assertEqual(len(g), 5111)

    def test_repeats_and_money(self):
        f = self.data
        self.assertTrue(f.sales_cents.eq(f.cost_cents + f.profit_cents).all())
        self.assertEqual(f.matching_line.sum(), 620)
        self.assertEqual(f.extra_match.sum(), 313)
        self.assertEqual(f.loc[f.extra_match, "sales_cents"].sum(), 349951)
        self.assertEqual(f.loc[~f.extra_match, "profit_cents"].sum(), 9107641)

    def test_rejects_inconsistent_input(self):
        for field, bad, reason in [("Sales", "99.99", "Profit mismatch"),
                                   ("Postal Code", "?", "Postal format"),
                                   ("Units", "0", "Invalid units"),
                                   ("City", " ", "Missing values"),
                                   ("Order ID", "invalid", "Unexpected order key")]:
            with self.subTest(field=field):
                example = self.raw.copy()
                example.loc[0, field] = bad
                with self.assertRaisesRegex(ValueError, reason):
                    prepare(example, self.catalog)

    def test_exports_and_snapshot(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            result = build(base)
            self.assertEqual(result, json.loads((ROOT / "docs/phase1-audit.json").read_text()))
            self.assertEqual(result, json.loads((base / "audit.json").read_text()))
            pd.testing.assert_frame_equal(pd.read_parquet(base / "lines.parquet"), self.data)
            csv = pd.read_csv(base / "lines.csv", dtype=str, keep_default_na=False)
            pd.testing.assert_frame_equal(csv[self.raw.columns], self.raw)
            review = pd.read_csv(base / "review.csv", dtype={"Row ID": str})
            expected = self.data.loc[self.data[FLAGS].any(axis=1), ["Row ID", *FLAGS]]
            pd.testing.assert_frame_equal(review, expected.reset_index(drop=True))
            self.assertEqual(result, audit(self.data))
