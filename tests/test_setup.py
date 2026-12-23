import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from nexus.source import RAW, ROOT, catalog, load_source, overview, validate_lines


class SetupChecks(unittest.TestCase):
    def test_assignments(self):
        products = catalog()
        self.assertEqual(products.groupby("factory_id").size().to_dict(),
                         {"LOT": 3, "WIC": 2, "SUG": 5, "SEC": 3, "OTH": 2})
        self.assertEqual(products.set_index("product_id").loc["OTH-FIZ-56000", "factory"], "Sugar Shack")

    def test_changed_input_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "changed.csv"
            path.write_text("modified")
            with self.assertRaisesRegex(ValueError, "differs"):
                load_source(path)

    @unittest.skipUnless(RAW.exists(), "Original source unavailable")
    def test_original(self):
        data, products = load_source()
        self.assertEqual(data.shape, (10194, 18))
        self.assertEqual(data["Order ID"].nunique(), 8549)
        table, span = overview(data, products)
        self.assertEqual(span, (904, 1642))
        self.assertEqual(table.lines.sum(), len(data))
        self.assertEqual(table[table.csv_division != table.brief_division].lines.tolist(), [6])
        sample = data.iloc[:2].copy()
        sample.loc[0, "Product ID"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "product ID"):
            validate_lines(sample, products)

    def test_app_filter(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["workspace"] = "Factory network"
        app.run()
        self.assertFalse(list(app.exception) + list(app.error))
        self.assertEqual(len(app.dataframe[0].value), 15)
        app.selectbox[0].select("Sugar Shack").run()
        self.assertFalse(list(app.exception) + list(app.error))
        self.assertEqual(len(app.dataframe[0].value), 5)
        self.assertEqual(set(app.dataframe[0].value["Current factory"]), {"Sugar Shack"})

    def test_reference_only(self):
        with patch("nexus.source.RAW", ROOT / "absent.csv"):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
            app.session_state["workspace"] = "Factory network"
            app.run()
            self.assertFalse(list(app.exception) + list(app.error))
            self.assertTrue(app.info)
            self.assertNotIn("Order lines", app.dataframe[0].value)


if __name__ == "__main__":
    unittest.main()
