"""Streamlit views for assignment comparisons, pilot screening and stress tests."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from nexus.analytics import chart, TEAL, BLUE
from nexus.optimizer import (ALL_MODES, ALL_REGIONS, DEFAULT_PRODUCT, MODE, PRODUCT,
                             REGION, Settings, decisions, export, inputs, simulate)

AMBER = "#F2AF69"


def metrics(items):
    for box, (label, value) in zip(st.columns(len(items)), items):
        box.metric(label, value, border=True)


def reset_scenario():
    for key in list(st.session_state):
        if key.startswith(("sim_", "top_")):
            del st.session_state[key]


def controls(data):
    product_col, region_col, mode_col = st.columns([2, 1, 1])
    products = sorted(data[PRODUCT].unique())
    product = product_col.selectbox("Product", products, index=products.index(DEFAULT_PRODUCT), key="sim_product")
    region = region_col.selectbox("Region", [ALL_REGIONS, *sorted(data[REGION].unique())], key="sim_region")
    mode = mode_col.selectbox("Shipping mode", [ALL_MODES, *sorted(data[MODE].unique())], key="sim_mode")
    a, b = st.columns([2, 1])
    weight = a.slider("Speed priority (%)", 0, 100, 50, step=5, key="sim_weight",
                      help="The remaining weight goes to contribution improvement. Risk checks always apply.")
    splits = b.toggle("Allow regional splits", value=True, key="sim_splits")
    b.caption(f"{weight}% speed  ·  {100-weight}% profit  ·  Risk checks on")
    with st.expander("Edit transit and cost assumptions"):
        st.caption("Illustrative inputs for the selected demand over the entire recorded period. "
                   "All monetary amounts use the dataset's unspecified currency.")
        a, b, c = st.columns(3)
        km = a.number_input("Effective km per day", 50, 5000, 800, step=50, key="sim_km")
        rate = b.number_input("Freight per unit per 1,000 km", 0.0, 10.0, 0.10, 0.01, format="%.3f", key="sim_rate")
        setup = c.number_input("Setup per product move", 0.0, 100000.0, 100.0, 25.0, key="sim_setup")
        delay = a.number_input("Extra handling days per move", 0.0, 30.0, 0.25, 0.05, key="sim_delay")
        split = b.number_input("Split overhead per moved unit", 0.0, 10.0, 0.03, 0.01, format="%.3f", key="sim_split")
        premium = c.number_input("Production premium per moved unit", 0.0, 100.0, 0.0, 0.01, format="%.3f", key="sim_premium")
        st.write("Estimated days combine reconstructed dispatch by mode, straight-line km divided by effective "
                 "speed and extra handling on transferred units. The model assumes unchanged demand. "
                 "Full means all units in the selected scope. Each filtered run is a separate study.")
    return product, region, mode, splits, Settings(weight, km, rate, setup, delay, split, premium)


def label(row):
    if row.plan == "Current":
        return f"Keep {row.origin}"
    area = row.regions if row.plan == "Split" else "All selected regions"
    return f"{row.factory}  ·  {area}  ·  {row.status}"


def outcome(pick, cfg):
    if pick.status == "Pilot":
        keep = ", ".join(x["region"] for x in pick.detail if x["site"] == pick.origin)
        rest = f"Keep {keep} at **{pick.origin}**." if keep else f"Current site · {pick.origin}."
        st.success(f"**Pilot candidate** · Move {pick.regions} to **{pick.factory}**. {rest}")
    else:
        st.info(f"Keep **{pick.origin}**. No alternative passes every check under these assumptions.")
    metrics([("Current estimate", f"{pick.before_days:.2f} days"),
             ("Proposed estimate", f"{pick.after_days:.2f} days"),
             ("Lead time reduction", f"{pick.reduction:.1f}%"),
             ("Contribution change", f"{pick.profit_delta:+,.2f}")])
    st.caption(f"Selected plan vs current  ·  {pick.units:,} units  ·  {pick.dispatch:.2f} reconstructed "
               f"dispatch days  ·  {cfg.km_day:,.0f} km/day  ·  Freight {cfg.rate:.3f} per unit per 1,000 km  ·  "
               f"Setup {cfg.setup:,.2f} per product  ·  Currency unspecified")


def comparison(subset, pick):
    st.subheader("All five factories")
    st.caption("Each bar assigns the full selection to one site. A recommended regional split appears separately.")
    full = subset[subset.plan.ne("Split")].sort_values("after_days")
    names = full.factory.tolist()
    values = full.after_days.tolist()
    colors = [BLUE if r.plan == "Current" else TEAL if r.status == "Pilot" else "#889CB7"
              for r in full.itertuples()]
    if pick.plan == "Split":
        names.append("Selected split")
        values.append(pick.after_days)
        colors.append(TEAL)
    fig = go.Figure(go.Bar(x=values, y=names, orientation="h", marker_color=colors,
                           text=[f"{x:.2f} d" for x in values], textposition="outside",
                           hovertemplate="%{y} · %{x:.3f} days<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(range=[0, max(values)*1.22], title="Simulated days per unit")
    fig.add_vline(x=pick.before_days, line_dash="dot", line_color=BLUE)
    chart(fig, 280, showlegend=False)
    columns = {"factory":"Factory", "after_km":"km / unit", "after_days":"Days",
               "reduction":"Time saved %", "profit_delta":"Contribution Δ", "slower_pct":"Slower volume %",
               "status":"Decision", "reasons":"Review flags"}
    st.dataframe(full[list(columns)].rename(columns=columns).round(2), hide_index=True, width="stretch")
    if pick.plan == "Split":
        st.write(f"Check capacity at **{pick.factory}** for {pick.moved_units:,} "
                 f"of {pick.units:,} units over the study period.")
        rivals = subset[(subset.status == "Pilot") & (subset.factory != pick.factory)]
        if not rivals.empty:
            second = rivals.iloc[0]
            st.caption(f"Next qualifying factory by score · {second.factory} for {second.regions}. "
                       f"Estimated time {second.after_days:.3f} days and contribution change "
                       f"{second.profit_delta:+,.2f}. Check quotes before choosing between close results.")


def what_if(trial):
    rows = pd.DataFrame(trial.detail)
    metrics([("Distance per unit", f"{trial.after_km:,.0f} km"),
             ("Simulated days", f"{trial.after_days:.2f}"),
             ("Days saved", f"{trial.saved_days:+.2f}"),
             ("Contribution change", f"{trial.profit_delta:+,.2f}")])
    if trial.reasons:
        st.warning(trial.reasons)
    fig = go.Figure()
    for field, name, color in [("before_days", "Current", BLUE), ("after_days", "What-if", TEAL)]:
        fig.add_bar(x=rows.region.tolist(), y=rows[field].tolist(), name=name, marker_color=color,
                    texttemplate="%{y:.2f}", hovertemplate="%{x} · %{y:.3f} days<extra></extra>")
    chart(fig, 290, barmode="group", yaxis_title="Days per unit", legend=dict(orientation="h"))
    cols = {"region":"Region", "site":"Assigned factory", "units":"Units", "groups":"Timing groups",
            "before_km":"Current km", "after_km":"Scenario km", "saved_days":"Days saved",
            "flagged_routes":"Historical flags"}
    st.dataframe(rows[list(cols)].rename(columns=cols).round(2), width="stretch", hide_index=True)
    st.caption("Historical flags count recurring dispatch gaps from Model lab. They do not predict delays at another factory.")


def risk(trial, cfg):
    if trial.plan == "Current":
        st.info("Choose a move in the comparison selector to stress-test it. The current site incurs no transfer costs.")
        return
    metrics([("Scenario confidence", f"{trial.confidence:.0f} / 100"),
             ("Profit stability", f"{int(trial.stable)} / 3 rates"),
             ("Slower volume", f"{trial.slower_pct:.1f}%"),
             ("Stress exposure", f"{trial.exposed_pct:.1f}%")])
    if trial.reasons:
        st.error(f"Hold this move  ·  {trial.reasons}")
    if trial.exposed_pct:
        st.warning("Some regions lose time if transit is 25% faster for both sites and handling adds another 0.25 days.")
    if trial.low_delta < 0 or trial.high_delta < 0:
        st.warning("At least one tested freight rate produces a loss against the current assignment.")
    st.write(f"Freight change saves **{trial.freight_saved:,.2f}** before incremental operating costs of "
             f"**{trial.extra_cost:,.2f}** and setup of **{cfg.setup:,.2f}**. "
             f"Reported gross profit stays at **{trial.gross_profit:,.2f}**. "
             f"Illustrative contribution after freight and transfer costs is **{trial.contribution:,.2f}**.")
    if trial.setup_limit >= 0:
        st.write(f"Break-even setup cost at this rate is **{trial.setup_limit:,.2f}** per product.")
    else:
        st.warning("This plan loses money even with zero setup cost.")
    changes = [trial.low_delta, trial.profit_delta, trial.high_delta]
    fig = go.Figure(go.Bar(x=["Half rate", "Base rate", "1.5× rate"], y=changes,
                            marker_color=[TEAL if v >= 0 else AMBER for v in changes],
                            texttemplate="%{y:+,.2f}", hovertemplate="%{x} · %{y:+,.2f}<extra></extra>"))
    chart(fig, 240, yaxis_title="Contribution change")
    st.caption(f"Smallest moved region · {trial.min_groups} timing groups. Minimum years represented · "
               f"{trial.min_years}. Confidence measures evidence coverage. "
               "It cannot exceed 80 without verified freight and factory feasibility.")
    st.write("Before transfer, verify production qualification, spare capacity, freight quotes, "
             "handling delays and actual delivery timestamps.")


def portfolio(plans, picks, cfg, region, mode, splits):
    st.subheader("Pilot shortlist")
    st.caption(f"All products with demand  ·  {region}  ·  {mode}. The product selector affects only the individual views.")
    chosen = picks[picks.status.eq("Pilot")]
    n = len(chosen)
    total = len(picks)
    pct = 100 * (picks.saved_days*picks.units).sum() / (picks.before_days*picks.units).sum()
    metrics([("Coverage", f"{n}/{total} · {100*n/total:.0f}%"),
             ("Units moved", f"{chosen.moved_units.sum():,}"),
             ("Portfolio time saved", f"{pct:.1f}%"),
             ("Contribution change", f"{chosen.profit_delta.sum():+,.2f}")])
    st.caption("Totals include every qualifying product once and assume capacity is available. "
               "Time reduction includes retained demand. Top N changes the displayed list only.")
    cols = {"product":"Product", "origin":"From", "factory":"To", "regions":"Move regions",
            "moved_units":"Units moved", "reduction":"Time saved %", "profit_delta":"Contribution Δ",
            "low_delta":"Half-rate Δ", "confidence":"Confidence", "score":"Score"}
    if n:
        limit = st.number_input("Top N", 1, total, min(5, n), key=f"top_{total}") if total > 1 else 1
        ranked = chosen.head(limit)[list(cols)].rename(columns=cols).round(3)
        ranked.insert(0, "Rank", range(1, len(ranked)+1))
        st.dataframe(ranked, hide_index=True, width="stretch")
        demand = chosen.groupby("factory").moved_units.sum()
        st.write("Check additional capacity over the study period at " +
                 " and ".join(f"**{site}** ({qty:,} units)" for site, qty in demand.items()) + ".")
    else:
        st.info("No pilots pass the checks. Retain the current assignments for this scope.")
    others = picks[picks.status.eq("Current")]
    if not others.empty:
        with st.expander(f"Why {len(others)} products stay at their current factory"):
            rejected = plans[plans["product"].isin(others["product"]) & plans.plan.ne("Current")]
            best = rejected.drop_duplicates("product")[["product", "factory", "reasons"]]
            st.dataframe(best.rename(columns={"product":"Product", "factory":"Top alternative",
                                              "reasons":"Reasons to hold"}), hide_index=True, width="stretch")
    a, b = st.columns(2)
    for col, table, label, filename in [(a, picks, "Download decisions", "decisions"),
                                         (b, plans, "Download all scenarios", "scenarios")]:
        col.download_button(label, export(table, cfg, region, mode, splits).to_csv(index=False,
                            float_format="%.8f").encode("utf-8-sig"), "NEXUS-"+filename+".csv", "text/csv")


def render():
    title, reset = st.columns([4, 1], vertical_alignment="center")
    title.title("Factory reallocation")
    reset.button("Reset scenario", on_click=reset_scenario, width="stretch")
    st.caption("Compare full moves and regional splits. Simulated times and costs use editable assumptions. "
               "Confirm delivery times, freight rates and capacity before acting.")
    data, sites = inputs()
    product, region, mode, splits, cfg = controls(data)
    plans = simulate(data, sites, cfg, region, mode, splits)
    if plans.empty:
        st.info("No demand matches this combination. Broaden the region or shipping mode.")
        return
    picks = decisions(plans)
    subset = plans[plans['product'].eq(product)]
    single, network = st.tabs(["Product simulator", "Ranked recommendations"])
    with single:
        if subset.empty:
            st.info("No demand for this product in the selected scope. Try another product, region or mode.")
        else:
            pick = picks[picks['product'].eq(product)].iloc[0]
            outcome(pick, cfg)
            comparison(subset, pick)
            st.divider()
            st.subheader("What-if analysis")
            ordered = pd.concat([subset[subset.plan.ne("Split")], subset[subset.plan.eq("Split")]])
            choices = {label(row): row for row in ordered.itertuples()}
            first = label(pick) if pick.status == "Pilot" else label(subset[subset.plan.ne("Current")].iloc[0])
            if st.session_state.get("sim_trial") not in choices:
                st.session_state.pop("sim_trial", None)
            key = st.selectbox("Compare a plan with the current assignment",
                               [first, *[k for k in choices if k != first]], key="sim_trial")
            trial = choices[key]
            left, right = st.tabs(["Regional impact", "Risk and profit"])
            with left:
                what_if(trial)
            with right:
                risk(trial, cfg)
    with network:
        portfolio(plans, picks, cfg, region, mode, splits)
    with st.expander("How ranking and safeguards work"):
        st.write("The simulator tests every nonempty subset of the selected regions for each alternate factory. "
                 "Other regions stay at their current site. A pilot needs 30 timing groups and two years per moved "
                 "region, faster average service, no slower regional mean, positive contribution and positive "
                 "improvement. Contribution change must stay nonnegative at half and 1.5 times the freight rate.")
        st.write("The slider weights time saved relative to 10% and contribution improvement relative to 2% "
                 "of gross profit. Subtract 0.2 times the share of volume in regions slower under stress. "
                 "Keep the highest positive qualifying score per product. Confidence awards up to 40 points "
                 "for sample size, 20 for years and 20 for stability. The remaining 20 require external checks.")
        st.caption("All pilot thresholds and prices are planning assumptions. Confidence does not measure causal "
                   "certainty. Region averages may hide individual losses. Simultaneous moves require a capacity check.")
