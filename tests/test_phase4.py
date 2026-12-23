import unittest

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from nexus.optimizer import (ALL_MODES, ALL_REGIONS, DEFAULT_PRODUCT, PRODUCT, Settings,
                             decisions, export, inputs, simulate)
from nexus.phase1 import OUTPUT
from nexus.phase2 import SNAPSHOT
from nexus.source import ROOT


class SimulationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.sites = inputs()
        cls.plans = simulate(cls.data, cls.sites)
        cls.picks = decisions(cls.plans)

    def test_enumeration(self):
        t = self.plans
        self.assertEqual(t.plan.value_counts().to_dict(), {"Current":15, "Full":60, "Split":656})
        self.assertFalse(t.duplicated(["product","factory","regions"]).any())
        self.assertTrue(t[t.plan.ne("Split")].groupby("product").factory.nunique().eq(5).all())
        self.assertEqual(len(self.picks), 15)
        self.assertEqual(self.picks.units.sum(), 38654)
        self.assertAlmostEqual(self.picks.gross_profit.sum(), 93442.80)
        self.assertTrue(self.picks["product"].is_unique)

    def test_accounting_on_every_plan(self):
        for x in self.plans.itertuples():
            moved = sum(v["units"] for v in x.detail if v["site"] != x.origin)
            self.assertEqual(moved, x.moved_units)
            self.assertAlmostEqual(sum(v["saved_days"]*v["units"] for v in x.detail)/x.units,
                                   x.saved_days)
            baseline = x.gross_profit - x.before_km * x.units * .10/1000
            self.assertAlmostEqual(x.contribution - baseline, x.profit_delta)
            self.assertAlmostEqual(x.setup_limit - (100 if moved else 0), x.profit_delta)
            if not moved:
                self.assertEqual(x.status, "Current")
                self.assertEqual(x.saved_days, 0)
                self.assertEqual(x.profit_delta, 0)

    def test_eligibility(self):
        accepted = self.plans[self.plans.status.eq("Pilot")]
        self.assertTrue((accepted.min_groups >= 30).all() and (accepted.min_years >= 2).all())
        self.assertTrue((accepted.slower_pct == 0).all())
        self.assertTrue((accepted.stable == 3).all() and (accepted.low_delta >= 0).all())
        self.assertTrue((accepted.confidence <= 80).all())
        self.assertTrue((accepted.reduction > 0).all() and (accepted.profit_delta > 0).all())
        self.assertEqual(self.picks.status.eq("Pilot").sum(), 5)
        self.assertEqual(self.picks.moved_units.sum(), 19900)
        self.assertAlmostEqual(self.picks.profit_delta.sum(), 2604.00782, places=4)

    def test_regional_tradeoff(self):
        p = self.plans[self.plans["product"].eq(DEFAULT_PRODUCT)]
        full = p[p.plan.eq("Full") & p.factory.eq("Secret Factory")].iloc[0]
        self.assertGreater(full.reduction, 0)
        self.assertGreater(full.slower_pct, 0)
        self.assertIn("Slower region", full.reasons)
        pick = self.picks[self.picks["product"].eq(DEFAULT_PRODUCT)].iloc[0]
        self.assertEqual(pick.factory, "The Other Factory")
        self.assertEqual(pick.regions, "Atlantic, Gulf, Interior")
        self.assertEqual(pick.moved_units, 4639)
        self.assertAlmostEqual(pick.reduction, 18.501, places=2)

    def test_financial_stress(self):
        for cfg in [Settings(rate=0), Settings(rate=.05), Settings(setup=500),
                    Settings(premium=2), Settings(delay=10)]:
            t = simulate(self.data, self.sites, cfg)
            self.assertTrue(decisions(t).status.eq("Current").all())
        for cfg in [dict(km_day=0),dict(speed_weight=125),dict(rate=-1),dict(delay=np.nan)]:
            with self.assertRaises(ValueError):
                Settings(**cfg)

    def test_priority_and_filtering(self):
        results = [decisions(simulate(self.data, self.sites, Settings(speed_weight=w)))
                   for w in [0, 100]]
        self.assertNotEqual(results[0]["product"].iloc[0], results[1]["product"].iloc[0])
        no_split = simulate(self.data, self.sites, splits=False)
        self.assertEqual(len(no_split), 75)
        self.assertTrue(decisions(no_split).status.eq("Current").all())
        one = simulate(self.data, self.sites, region="Pacific", mode="Second Class")
        self.assertTrue(one.plan.ne("Split").all())
        applicable = self.data[self.data.Region.eq("Pacific") & self.data["Ship Mode"].eq("Second Class")]
        self.assertEqual(decisions(one).units.sum(), applicable.units.sum())
        self.assertTrue(simulate(self.data, self.sites, region="Missing").empty)

    def test_portable_exports(self):
        for name, data in [("decisions",self.picks), ("scenarios",self.plans)]:
            saved = pd.read_csv(SNAPSHOT / "phase4" / (name+".csv"), keep_default_na=False)
            expected = export(data, Settings(), ALL_REGIONS, ALL_MODES, True)
            self.assertFalse({"Customer ID","Row ID","Postal Code","detail"} & set(expected))
            self.assertListEqual(expected.columns.tolist(), saved.columns.tolist())
            self.assertListEqual(expected.factory.tolist(), saved.factory.tolist())
            np.testing.assert_allclose(expected.profit_delta, saved.profit_delta, atol=1e-7)

    @unittest.skipUnless((OUTPUT/"features.parquet").exists(), "Private features unavailable")
    def test_reconcile_private_inputs(self):
        raw = pd.read_parquet(OUTPUT/"features.parquet")
        self.assertTrue(raw.groupby("order_group").Region.nunique().eq(1).all())
        self.assertTrue(raw.groupby("order_group")["Ship Mode"].nunique().eq(1).all())
        for product, rows in raw.groupby(PRODUCT):
            self.assertEqual(rows.order_group.nunique(), self.data[self.data[PRODUCT].eq(product)].groups.sum())
            for code, name in self.sites.items():
                plan = self.plans[self.plans["product"].eq(product) &
                                  self.plans.plan.ne("Split") & self.plans.factory.eq(name)].iloc[0]
                self.assertAlmostEqual(plan.after_km, np.average(rows["km_"+code], weights=rows.units_count))


class SimulatorUI(unittest.TestCase):
    def test_controls(self):
        a = AppTest.from_file(str(ROOT/"app.py"), default_timeout=90).run()
        self.assertFalse(list(a.exception) + list(a.error))
        self.assertEqual(a.dataframe[0].value.shape[0], 5)
        self.assertEqual(len(a.get("plotly_chart")), 3)
        self.assertEqual(a.metric[2].value, "18.5%")
        a.slider[0].set_value(100).run()
        self.assertEqual(a.dataframe[2].value["Product"].iloc[0], DEFAULT_PRODUCT)
        a.toggle[0].set_value(False).run()
        self.assertEqual(a.metric[2].value, "0.0%")
        self.assertTrue(any("No pilots" in message.value for message in a.info))
        a.selectbox[0].select("Nerds").run()
        a.selectbox[1].select("Pacific").run()
        self.assertTrue(any("No demand for this product" in x.value for x in a.info))
        a.button[0].click().run()
        self.assertEqual(a.selectbox[0].value, DEFAULT_PRODUCT)
        self.assertEqual(a.slider[0].value, 50)
        self.assertTrue(a.toggle[0].value)
        self.assertEqual(a.metric[2].value, "18.5%")
        self.assertFalse(list(a.exception))

    def test_risk_panel(self):
        a = AppTest.from_file(str(ROOT/"app.py"), default_timeout=90).run()
        full = next(v for v in a.selectbox[3].options if "Secret Factory" in v and "All selected" in v)
        a.selectbox[3].select(full).run()
        self.assertTrue(any("Slower region" in w.value for w in a.warning))
        self.assertFalse(list(a.exception))
        next(v for v in a.number_input if v.label == "Setup per product move").set_value(500.0).run()
        self.assertTrue(any("No pilots" in v.value for v in a.info))
        self.assertFalse(list(a.exception))
