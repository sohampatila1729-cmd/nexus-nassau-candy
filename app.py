"""NEXUS decision support for the Nassau Candy network."""
import json
import streamlit as st
from nexus.design import header

from nexus.source import RAW, ROOT, catalog, load_source, overview
from nexus.phase1 import audit, prepare

st.set_page_config(page_title="NEXUS · Nassau Candy", page_icon="🏭", layout="wide")
header()
page = st.segmented_control("Workspace", ["Optimizer", "Business analytics", "Factory network", "Model lab"],
                            default="Optimizer", key="workspace",
                            label_visibility="collapsed")
if page == "Optimizer" or page is None:
    from nexus.planner import render
    render()
    st.stop()
if page == "Model lab":
    from nexus.lab import render
    render()
    st.stop()
if page != "Factory network":
    from nexus.analytics import render
    st.title("Demand and distribution")
    render()
    st.stop()

st.title("Factory network")
st.write("Explore current assignments and check which figures you can use for planning.")


@st.cache_data(show_spinner=False)
def local_checks(raw_bytes, product_bytes, factory_bytes):
    # Include the source and reference file contents in the cache key.
    lines, products = load_source()
    return overview(lines, products)[0], audit(prepare(lines, products))


try:
    if RAW.exists():
        reference = ROOT / "data/reference"
        table, report = local_checks(RAW.read_bytes(), (reference / "products.csv").read_bytes(),
                                     (reference / "factories.csv").read_bytes())
        local = True
    else:
        table = catalog()
        local = False
        report = json.loads((ROOT / "docs/phase1-audit.json").read_text(encoding="utf-8"))
        st.info("This view uses the verified aggregate audit. Customer records stay private.")
except (ValueError, OSError, KeyError) as error:
    st.error(f"Input check failed. {error}")
    st.stop()

sites = table.factory.nunique()
for column, (label, value) in zip(st.columns(4), [
    ("Verified order lines" if local else "Archived line count", f"{report['lines']:,}"),
    ("Products", len(table)), ("Factories", sites),
    ("Alternatives to assess", len(table) * (sites - 1)),
]):
    column.metric(label, value, border=True)

st.caption("Each product has four alternative sites. Manufacturing feasibility is still unverified.")
network, checks = st.tabs(["Current assignments", "Data checks"])
with network:
    selection = st.selectbox("Factory", ["All factories", *sorted(table.factory.unique())])
    view = table if selection == "All factories" else table[table.factory == selection]
    if selection != "All factories":
        site = view.iloc[0]
        st.caption(f"{len(view)} products   ·   Latitude {site.latitude:.6f}   ·   Longitude {site.longitude:.6f}")
    labels = {"product": "Product", "factory": "Current factory", "brief_division": "Brief division"}
    if local:
        labels.update(csv_division="CSV division", lines="Order lines")
    st.dataframe(view.sort_values(["factory", "product"])[list(labels)].rename(columns=labels),
                 hide_index=True, width="stretch", height="content")
with checks:
    st.subheader("Sales reconciliation")
    st.caption("All sites combined. The source does not specify a currency.")
    if local:
        st.success("Source verified. Sales minus manufacturing cost equals gross profit on every line.")
    reduced = report["excluding_extra_matches"]
    st.dataframe([
        {"Treatment": name, "Lines": n, "Units": u, "Sales": values["sales_cents"] / 100,
         "Cost": values["cost_cents"] / 100, "Gross profit": values["profit_cents"] / 100}
        for name, n, u, values in [
            ("All lines · retained", report["lines"], report["units"], report),
            ("One per matching set", report["lines"] - report["matched_extras"],
             reduced["units_count"], reduced),
        ]], hide_index=True, width="stretch",
        column_config={key: st.column_config.NumberColumn(format="%.2f")
                       for key in ["Sales", "Cost", "Gross profit"]})
    difference = (report["sales_cents"] - reduced["sales_cents"]) / 100
    st.write(f"Removing {report['matched_extras']} repeats would lower recorded sales by "
             f"**{difference:,.2f}**. Each has a distinct Row ID, so we retained them for review.")
    st.subheader("Dispatch time estimates")
    st.warning(f"The raw gaps span {report['raw_min']:,} to {report['raw_max']:,} days. "
               "The estimates below use reconstructed dates. Actual delivery times are unknown.")
    st.dataframe([{"Ship mode": row["mode"], "Lines": row["lines"], "Timing groups": row["groups"],
                   "Median days": row["median"], "Range in days": f"{row['minimum']}–{row['maximum']}"}
                  for row in report["modes"]], hide_index=True, width="stretch")
    with st.expander("How the dates were reconstructed"):
        st.write("We kept the original month and day and used the year in the Order ID. "
                 "The 49 Same Day groups from 2021 had a median gap of 2,000 days. "
                 "We subtracted that offset from each ship date as a working assumption.")
        st.write(f"In later years, {report['later_zero_groups']} of {report['later_same_day_groups']} "
                 "Same Day groups returned zero days. This check cannot verify the true dates. "
                 "The table counts each country, year and numeric ID combination once for timing.")
    with st.expander("Postal codes and product divisions"):
        st.write(f"Restored leading zeros on {report['padded']} US ZIP codes and retained "
                 f"{report['canadian_prefixes']} Canadian postal prefixes at their supplied precision.")
        st.write(f"For {report['conflicts']} Fizzy Lifting Drinks lines the CSV lists Sugar and the brief "
                 "lists Other. We preserve both labels and use Product ID for the Sugar Shack assignment.")
    st.download_button("Download aggregate audit", json.dumps(report, indent=2),
                       file_name="NEXUS-audit.json", mime="application/json")
