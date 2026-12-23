import unittest
import json
import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from nexus.source import ROOT
from nexus.phase1 import OUTPUT
from nexus.models import (BASE, LR, GB, RF, CHOICES, PRIVATE, PUBLIC, TARGET, INPUTS,
                          choose, fit, predict, score)
from nexus.clusters import profiles


class BenchmarkChecks(unittest.TestCase):
    def test_simplicity_rule(self):
        metrics = {n: {"RMSE": 1.0, "MAE": 0.8} for n in CHOICES}
        self.assertEqual(choose(metrics, CHOICES), BASE)
        self.assertEqual(choose(metrics, CHOICES[1:]), LR)
        metrics[RF]["RMSE"] = 0.95
        self.assertEqual(choose(metrics, CHOICES), RF)
        metrics[GB] = {"RMSE": 0.955, "MAE": 0.77}
        self.assertEqual(choose(metrics, CHOICES), GB)

    def test_selection(self):
        info = json.loads((PUBLIC / "selection.json").read_text())
        scores = pd.read_csv(PUBLIC / "scores.csv").set_index("model")
        cv = {name: {"RMSE": row.cv_RMSE, "MAE": row.cv_MAE}
              for name, row in scores.iterrows()}
        self.assertEqual(choose(cv, CHOICES), info["selected"])
        self.assertEqual(choose(cv, CHOICES[1:]), info["regressor"])
        self.assertEqual(len(pd.read_csv(PUBLIC / "folds.csv")), 20)
        self.assertAlmostEqual(scores.loc[BASE, "RMSE"], 0.998472518, places=6)
        self.assertAlmostEqual(scores.loc[BASE, "MAE"], 0.810292793, places=6)
        self.assertAlmostEqual(scores.loc[BASE, "R2"], 0.675922682, places=6)

    def test_profiles(self):
        r = pd.read_csv(PUBLIC / "clusters.csv")
        self.assertEqual(len(r), 154)
        self.assertEqual(r.cluster.eq("Sparse").sum(), 91)
        self.assertTrue(r.cluster.eq("Sparse").eq(r.groups.lt(30)).all())
        self.assertEqual(r.persistent.sum(), 14)
        self.assertGreaterEqual(r.groupby("cluster").size().min(), 5)
        self.assertFalse(set(INPUTS) & {TARGET, "cluster", "gap_days", "raw_gap_days"})

    def test_app(self):
        a = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
        a.session_state["workspace"] = "Model lab"
        a.run()
        self.assertFalse(list(a.exception) + list(a.error))
        self.assertEqual(len(a.metric), 4)
        self.assertEqual(len(a.dataframe[-1].value), 14)
        self.assertEqual(len(a.get("plotly_chart")), 4)
        a.selectbox[0].select("Random forest").run()
        self.assertFalse(list(a.exception) + list(a.error))
        self.assertEqual(a.dataframe[1].value["Groups"].sum(), 1723)
        a.checkbox[0].uncheck().run()
        self.assertEqual(len(a.dataframe[-1].value), 154)

    def test_summary_consistency(self):
        scores = pd.read_csv(PUBLIC / "scores.csv").set_index("model")
        diagnostic = pd.read_csv(PUBLIC / "diagnostics.csv")
        self.assertFalse({"order_group", "Customer ID", "Row ID", "Postal Code"} & set(diagnostic))
        for name in CHOICES:
            view = diagnostic[diagnostic.model.eq(name)]
            self.assertEqual(view.groups.sum(), 1723)
            self.assertAlmostEqual(np.average(view.mae, weights=view.groups), scores.loc[name, "MAE"], places=7)
            self.assertAlmostEqual(np.average(view.bias, weights=view.groups), scores.loc[name, "bias"], places=7)
        imp = pd.read_csv(PUBLIC / "importance.csv")
        self.assertIn("Distance", imp.block.values)
        self.assertEqual(imp.block.iloc[0], "Shipping mode")

    @unittest.skipUnless((PRIVATE / "predictions.parquet").exists() and
                         (OUTPUT / "features.parquet").exists(), "Private inputs missing")
    def test_scores_and_membership(self):
        frame = pd.read_parquet(OUTPUT / "features.parquet")
        train, test = frame[frame.split.eq("train")], frame[frame.split.eq("test")]
        predictions = pd.read_parquet(PRIVATE / "predictions.parquet")
        scores = pd.read_csv(PUBLIC / "scores.csv").set_index("model")
        self.assertListEqual(predictions["Row ID"].tolist(), test["Row ID"].tolist())
        self.assertFalse(set(train.order_group) & set(test.order_group))
        baseline = predict(fit(train, BASE), test)
        np.testing.assert_allclose(baseline, predictions[BASE])
        for name in CHOICES:
            values = predictions[name].to_numpy()
            self.assertTrue(np.isfinite(values).all() and (values >= 0).all())
            for metric, value in score(test, values).items():
                self.assertAlmostEqual(value, scores.loc[name, metric], places=7)
        self.assertEqual(len(profiles(frame)), 154)
