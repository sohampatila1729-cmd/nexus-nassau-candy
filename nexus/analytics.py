"""Interactive aggregate views. No row-level order records are required."""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from nexus.phase2 import SNAPSHOT, breakdown
from nexus.source import catalog

TEAL = "#43D7BE"
BLUE = "#83AFFF"


def chart(fig, height=270, **layout):
    fig.update_layout(height=height, margin=dict(l=2, r=10, t=14, b=8),
                      font=dict(size=12), **layout)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "displayModeBar": False})


def distance_grid(cube, sites):
    """Compare each site against the identical set of destination units in each region."""
    region = cube.groupby("Region").sum(numeric_only=True)
    cols = ["km_" + key for key in sites.factory_id]
    distance = region[cols].div(region.units, axis=0).T
    distance.index = sites.factory.tolist()
    return distance


def render():
    all_demand = pd.read_parquet(SNAPSHOT / "demand.parquet")
    demand = all_demand
    routes = pd.read_csv(SNAPSHOT / "routes.csv")
    sites = catalog().drop_duplicates("factory_id")
    info = json.loads((SNAPSHOT / "coverage.json").read_text())
    controls = st.columns([1.7, 1, 1])
    for col, field, label, default in zip(controls, ["Product Name", "Region", "Ship Mode"],
                                          ["Product", "Region", "Shipping mode"],
                                          ["All products", "All regions", "All modes"]):
        selected = col.selectbox(label, [default, *sorted(all_demand[field].unique())], key="filter_" + field)
        if selected != default:
            routes = routes[routes[field].eq(selected)]
            demand = demand[demand[field].eq(selected)]
    if demand.empty:
        st.info("No order lines match these filters. Broaden the selection to see recorded demand.")
        return
    totals = demand.sum(numeric_only=True)
    avg = totals.unit_km / totals.units
    for col, (name, value) in zip(st.columns(4), [
        ("Sales", f"{totals.sales / 100:,.2f}"),
        ("Gross profit", f"{totals.profit / 100:,.2f}"),
        ("Gross margin", f"{totals.profit / totals.sales:.2%}"),
        ("Distance per unit", f"{avg:,.0f} km"),
    ]):
        col.metric(name, value, border=True)
    st.caption(f"{int(totals.lines):,} order lines  ·  {int(totals.units):,} units  ·  "
               "Currency unspecified  ·  Distances are straight-line estimates to postal areas.")
    if totals.lines < 30:
        st.warning("Fewer than 30 order lines match. Treat this selection as descriptive only.")

    left, right = st.columns([1.4, 1])
    with left, st.container(border=True):
        st.subheader("Sales and gross profit")
        st.caption("Monthly totals by reconstructed order date")
        axis = pd.period_range("2021-01", "2024-12", freq="M").astype(str)
        series = demand.groupby("period")[["sales", "profit"]].sum().reindex(axis, fill_value=0) / 100
        fig = go.Figure()
        for field, name, color in [("sales", "Sales", BLUE), ("profit", "Gross profit", TEAL)]:
            fig.add_scatter(x=series.index.tolist(), y=series[field].tolist(), name=name,
                            mode="lines+markers", marker_size=4, line=dict(color=color, width=2),
                            hovertemplate="%{y:,.2f}<extra>" + name + "</extra>")
        fig.update_yaxes(rangemode="tozero", tickformat=",.0f")
        chart(fig, hovermode="x unified", legend=dict(orientation="h", y=1.18),
              xaxis=dict(type="date", dtick="M12", tickformat="%Y"))
    with right, st.container(border=True):
        st.subheader("Demand by region")
        st.caption("Units sold across the current selection")
        areas = breakdown(demand, "Region").sort_values("units")
        bars = go.Figure(go.Bar(x=areas.units.tolist(), y=areas.Region.tolist(), orientation="h",
                                text=areas.units.map("{:,}".format).tolist(), textposition="outside",
                                cliponaxis=False, marker_color=TEAL, hovertemplate="%{y} · %{x:,} units<extra></extra>"))
        chart(bars, xaxis=dict(range=[0, areas.units.max()*1.4], visible=False))
    with st.container(border=True):
        st.subheader("Performance breakdown")
        option = st.radio("Group by", ["Product", "Factory", "Region", "Shipping mode"],
                          horizontal=True, label_visibility="collapsed")
        key = {"Product": "Product Name", "Factory": "factory", "Region": "Region",
               "Shipping mode": "Ship Mode"}[option]
        ranking = breakdown(demand, key).rename(columns={key: option, "lines": "Lines", "units": "Units",
                        "sales": "Sales", "profit": "Gross profit", "margin_pct": "Margin %", "avg_km": "Km per unit"})
        st.dataframe(ranking, hide_index=True, width="stretch", height=min(340, 39+35*len(ranking)),
                     column_config={k: st.column_config.NumberColumn(format="%.2f") for k in
                                    ["Sales", "Gross profit", "Margin %", "Km per unit"]})
        st.download_button("Download breakdown", ranking.to_csv(index=False, float_format="%.2f"),
                           "NEXUS-breakdown.csv", "text/csv")
    with st.container(border=True):
        st.subheader("Factory distance by destination region")
        st.caption("Mean kilometres per unit if each site served the same selected demand. "
                   "Lower values indicate shorter straight-line distances.")
        grid = distance_grid(demand, sites)
        heat = go.Figure(go.Heatmap(z=grid.to_numpy().tolist(), x=grid.columns.tolist(),
                                    y=grid.index.tolist(), texttemplate="%{z:,.0f}",
                                    colorscale=[[0, "#126B66"], [.5, "#253F5A"], [1, "#884527"]],
                                    showscale=False, hovertemplate="%{y} → %{x} · %{z:,.1f} km<extra></extra>"))
        heat.update_yaxes(autorange="reversed")
        heat.update_traces(textfont=dict(color="white"), xgap=4, ygap=4)
        chart(heat, 245)
        if demand["Product Name"].nunique() == 1:
            current = demand.factory.iloc[0]
            means = grid.dot(demand.groupby("Region").units.sum()) / totals.units
            nearest = means.idxmin()
            if nearest == current:
                st.write(f"**{current}** has the shortest average distance for this selection "
                         "and is the current site.")
            else:
                changes = 1 - grid.loc[nearest] / grid.loc[current]
                st.write(f"**{nearest}** has the shortest average distance for these units. "
                         f"Moving from {current} would reduce the estimate from {avg:,.0f} to "
                         f"{means[nearest]:,.0f} km per unit ({1 - means[nearest]/avg:.1%}).")
                if changes.min() < 0:
                    st.warning(f"Regional trade-off · {changes.idxmin()} would see a "
                               f"{-changes.min():.1%} increase in distance. Compare a split assignment.")
            st.caption("Distance screening only. Production feasibility, cost and lead time require separate checks.")
        else:
            st.caption("Choose a single product to check which regions would gain or lose distance at the closest site.")
        st.caption("Estimates use [GeoNames](https://www.geonames.org/) postal points "
                   "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). "
                   "They exclude road detours, freight charges and manufacturing limits.")
    with st.container(border=True):
        st.subheader("Routes to investigate")
        st.caption("Gap compares mean reconstructed dispatch days with the network average "
                   "for that shipping mode. Positive values indicate slower dispatch. "
                   "Each order prefix counts once within a route. These differences cannot establish congestion.")
        low = int(routes.groups.lt(30).sum())
        include = st.checkbox(f"Include {low} routes with fewer than 30 timing groups", value=False)
        show = routes if include else routes[routes.groups.ge(30)]
        if show.empty:
            st.info("No matching route has 30 timing groups. Include smaller samples to inspect them.")
        else:
            display = show[["Product Name", "Region", "Ship Mode", "groups", "days", "mode_days", "gap_days"]].copy()
            display.columns = ["Product", "Region", "Mode", "Groups", "Est. days", "Mode mean", "Gap (days)"]
            st.dataframe(display.round(3), hide_index=True, width="stretch",
                         height=min(315, 39+35*len(display)))
            st.download_button("Download route comparisons", display.to_csv(index=False, float_format="%.4f"),
                               "NEXUS-routes.csv", "text/csv")
    with st.expander("Model preparation and limitations"):
        sizes = info["rows"]
        st.write(f"Matched {info['destinations']} postal areas. The training split has "
                 f"{sizes['train']:,} lines and {info['train_columns']} encoded features. "
                 f"The 2024 order-ID cohort holds {sizes['test']:,} test lines. "
                 f"We excluded {sizes['purged']} earlier lines with overlapping customer IDs from training.")
        st.write("Both dates use an unconfirmed reconstruction. The target estimates dispatch, "
                 "and the dataset contains no arrival dates. Each product has one historical assignment, "
                 "so comparing factories requires separate scenarios.")
