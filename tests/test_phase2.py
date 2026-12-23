import json
import unittest

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from nexus.analytics import distance_grid
from nexus.geography import POINTS, attach, km
from nexus.phase2 import SNAPSHOT, aggregate, enrich, matrices, routes, NUMERIC, CATEGORICAL
from nexus.phase1 import OUTPUT
from nexus.source import ROOT, catalog


class AnalyticsTests(unittest.TestCase):
    def test_great_circle(self):
        self.assertAlmostEqual(km(30, -70, 30, -70), 0)
        self.assertAlmostEqual(km(0, 0, 0, 1), 111.195, places=2)
        self.assertAlmostEqual(km(0, 179, 0, -179), km(0, 0, 2, 0))

    def test_sample_summaries(self):
        cube = pd.read_parquet(SNAPSHOT / "demand.parquet")
        self.assertEqual(cube.sales.sum(), 14178363)
        self.assertEqual(cube.profit.sum(), 9344280)
        self.assertEqual(cube.units.sum(), 38654)
        self.assertEqual(cube.lines.sum(), 10194)
        self.assertFalse({"Row ID", "Customer ID", "Order ID", "City", "postal_normalized"} & set(cube))
        grid = distance_grid(cube, catalog().drop_duplicates("factory_id"))
        self.assertEqual(grid.shape, (5, 4))
        self.assertTrue((grid > 0).all().all())
        for site, rows in cube.groupby("factory"):
            current = distance_grid(rows, catalog().drop_duplicates("factory_id")).loc[site]
            np.testing.assert_allclose(current, rows.groupby("Region").unit_km.sum() /
                                       rows.groupby("Region").units.sum())

    def test_filters_and_sparse_routes(self):
        a = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
        a.session_state["workspace"] = "Business analytics"
        a.run()
        self.assertFalse(list(a.exception) + list(a.error))
        self.assertEqual([m.value for m in a.metric], ["141,783.63", "93,442.80", "65.91%", "2,016 km"])
        self.assertEqual(len(a.get("plotly_chart")), 3)
        self.assertEqual(len(a.dataframe[1].value), 63)
        a.selectbox[0].select("Wonka Bar - Nutty Crunch Surprise").run()
        self.assertTrue(any("Pacific" in w.value and "154.2%" in w.value for w in a.warning))
        a.selectbox[0].select("All products")
        a.selectbox[1].select("Atlantic").run()
        self.assertEqual(a.metric[0].value, "41,197.24")
        a.selectbox[0].select("SweeTARTS").run()
        a.selectbox[2].select("Second Class").run()
        self.assertTrue(a.info)
        a.checkbox[0].check().run()
        self.assertEqual(a.dataframe[1].value["Groups"].tolist(), [1])
        a.selectbox[0].select("Fun Dip").run()
        a.selectbox[2].select("Same Day").run()
        self.assertFalse(list(a.exception) + list(a.error))
        self.assertTrue(any("No order lines" in x.value for x in a.info))


@unittest.skipUnless(POINTS.exists() and (OUTPUT / "lines.parquet").exists(), "Private inputs absent")
class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = pd.read_parquet(OUTPUT / "lines.parquet")
        cls.data = enrich(cls.lines)

    def test_coordinates(self):
        points = pd.read_csv(POINTS, dtype={"postal_normalized": str})
        self.assertEqual(len(points), 654)
        self.assertTrue(self.data.distance_km.between(0, 6500).all())
        self.assertEqual(self.data["Row ID"].tolist(), self.lines["Row ID"].tolist())
        with self.assertRaises(ValueError):
            attach(self.lines, points.iloc[1:])
        with self.assertRaises(pd.errors.MergeError):
            attach(self.lines, pd.concat([points, points.iloc[:1]]))

    def test_train_only(self):
        f = self.data
        train, test = f[f.split.eq("train")], f[f.split.eq("test")]
        self.assertFalse(set(train["Customer ID"]) & set(test["Customer ID"]))
        self.assertTrue(train.id_year.lt(2024).all() and test.id_year.eq(2024).all())
        self.assertEqual(f.groupby("order_group").split.nunique().max(), 1)
        np.testing.assert_allclose(f.groupby("order_group").group_weight.sum(), 1)
        self.assertFalse({"dispatch_days_proxy", "order_group", "Ship Date", "raw_gap_days",
                          "over_week_proxy", "Customer ID", "Order ID"} & set(NUMERIC + CATEGORICAL))
        a = matrices(f)
        self.assertEqual(a["X_train"].shape, (6710, 34))
        self.assertEqual(a["X_test"].shape, (3379, 34))
        np.testing.assert_allclose(a["X_train"][:, :len(NUMERIC)].mean(axis=0), 0, atol=1e-10)
        changed = f.copy()
        changed.loc[test.index, "distance_km"] += 1000
        np.testing.assert_array_equal(a["X_train"], matrices(changed)["X_train"])
        self.assertEqual((~a["trimmed_train_mask"]).sum(), 2)

    def test_snapshot_reproduction(self):
        f = self.data
        pd.testing.assert_frame_equal(aggregate(f), pd.read_parquet(SNAPSHOT / "demand.parquet"))
        pd.testing.assert_frame_equal(routes(f), pd.read_csv(SNAPSHOT / "routes.csv"), atol=1e-7)
        meta = json.loads((SNAPSHOT / "coverage.json").read_text())
        self.assertEqual(meta["rows"], f.split.value_counts().to_dict())
        self.assertEqual(meta["reviewable"], 63)
        self.assertEqual(meta["train_missing_products"], [])
