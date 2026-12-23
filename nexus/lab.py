"""Aggregate results only. The public dashboard never loads serialized estimators."""
import json
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from nexus.phase2 import SNAPSHOT


def error_charts(root, name):
    values = pd.read_csv(root / "diagnostics.csv")
    d = values[values.model.eq(name)]
    left, right = st.columns(2)
    with left:
        st.markdown("#### Predictions by dispatch interval")
        fig = go.Figure()
        lim = int(d.proxy_days.max())
        fig.add_scatter(x=[0, lim], y=[0, lim], mode="lines",
                        line=dict(dash="dot", color="#94A3B8"), hoverinfo="skip")
        fig.add_scatter(x=d.proxy_days.tolist(), y=d.predicted.tolist(), mode="markers",
                        marker=dict(size=(7 + 0.7 * d.groups**0.5).tolist(), color="#43D7BE"),
                        customdata=d.groups.tolist(),
                        hovertemplate="%{x} estimated days · %{y:.2f} predicted<br>%{customdata} groups<extra></extra>")
        fig.update_layout(yaxis_title="Mean prediction (days)", showlegend=False)
        st.caption("The diagonal marks a perfect prediction. Marker size reflects group count.")
    with right:
        st.markdown("#### Mean prediction error")
        bars = go.Figure(go.Bar(x=d.proxy_days.tolist(), y=d.bias.tolist(),
                         marker_color=["#83AFFF" if b >= 0 else "#F2AF69" for b in d.bias],
                         customdata=d.groups.tolist(),
                         hovertemplate="%{x} estimated days · %{y:+.2f} error<br>%{customdata} groups<extra></extra>"))
        bars.update_layout(yaxis_title="Prediction minus estimate (days)")
        st.caption("Orange bars show underestimates. Blue bars show overestimates.")
    for box, figure in [(left, fig), (right, bars)]:
        figure.update_layout(xaxis_title="Reconstructed days", height=280, margin=dict(t=10, b=5, l=5, r=10))
        figure.update_xaxes(dtick=1)
        box.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def route_chart(data):
    fig = go.Figure()
    for label, color in zip(sorted(set(data.cluster) - {"Sparse"}), ["#43D7BE","#F2AF69","#83AFFF","#D489FA","#FD93A0"]):
        rows = data[data.cluster.eq(label)]
        fig.add_scatter(x=rows.gap_days.tolist(), y=rows.tail_gap_pp.tolist(),
                        name=label, mode="markers",
                        marker=dict(size=(6 + 0.5 * rows.groups**0.5).tolist(), color=color, opacity=0.85),
                        customdata=rows[["Product Name","Region","Ship Mode","groups"]].values.tolist(),
                        hovertemplate=("%{customdata[0]}<br>%{customdata[1]} · %{customdata[2]}"
                        "<br>%{customdata[3]} groups · %{x:+.2f} days · %{y:+.2f} pp<extra></extra>"))
    fig.update_layout(height=320, margin=dict(t=10,b=10), legend=dict(orientation="h"),
                      xaxis_title="Mean gap vs shipping mode (days)",
                      yaxis_title="Excess slow share (percentage points)")
    st.plotly_chart(fig, width="stretch")


def render():
    root = SNAPSHOT / "phase3"
    st.title("Model evaluation")
    if not (root / "clustering.json").exists() or not (root / "selection.json").exists():
        st.info("Train the regressors and run clustering to prepare these results.")
        return
    metadata = json.loads((root / "selection.json").read_text())
    clusters = json.loads((root / "clustering.json").read_text())
    results = pd.read_csv(root / "scores.csv").set_index("model")
    selected, reg = metadata["selected"], metadata["regressor"]
    st.warning("Target · Estimated dispatch time reconstructed from dates. Actual delivery time and "
               "the effect of switching factories remain unobserved.")
    st.subheader(f"Selected by cross-validation · {selected}")
    if selected == "Mode average" and results.RMSE.idxmin() == selected:
        st.write("The average for each shipping mode had the lowest test error. Adding distance and product details did not improve the estimate for this cohort.")
    st.caption("Lower RMSE and MAE indicate smaller errors. R² measures explained variation. "
               "A timing group receives one vote regardless of the number of lines.")
    chosen = results.loc[selected]
    for c, (label, value) in zip(st.columns(4), [
        ("Test RMSE", f"{chosen.RMSE:.3f} days"), ("Test MAE", f"{chosen.MAE:.3f} days"),
        ("Test R²", f"{chosen.R2:.3f}"), ("Test groups", f"{metadata['test_groups']:,}")
    ]):
        c.metric(label, value, border=True)
    scores, factors, routing = st.tabs(["Comparison", "Feature importance", "Route clusters"])
    with scores:
        st.write("Five folds keep each customer together. We refit scaling and encoding inside each fold. "
                 "Within 0.01 days of the best RMSE, we compare MAE and prefer simpler models "
                 "when that difference is also at most 0.01 days. The 2024 ID cohort is held out.")
        table = results.rename(columns={"cv_RMSE":"CV RMSE", "cv_MAE":"CV MAE", "cv_R2":"CV R²",
            "R2":"Test R²", "RMSE":"Test RMSE", "MAE":"Test MAE","bias":"Test bias"})
        st.dataframe(table.drop(columns="cv_bias").round(4), width="stretch")
        lo, hi = metadata["bootstrap_days"]
        st.write(f"Among the three required regressors, {reg} was selected. Its test RMSE difference "
                 f"against the shipping-mode mean has a 95% paired bootstrap interval of "
                 f"{lo:+.3f} to {hi:+.3f} days. Negative values favor the regressor.")
        st.caption("Positive bias means predicted dispatch took longer than the reconstruction.")
        name = st.selectbox("Inspect errors by shipping mode", results.index.tolist(),
                            index=results.index.tolist().index(selected))
        mode = pd.read_csv(root / "by_mode.csv")
        error_charts(root, name)
        st.dataframe(mode[mode.model.eq(name)].drop(columns=["model"]).round(3).rename(columns={
                     "mode":"Mode", "groups":"Groups", "observed_proxy":"Est. days",
                     "predicted":"Predicted days", "bias":"Bias", "R2":"R²"}),
                     hide_index=True, width="stretch")
        with st.expander("Training sensitivity and fold results"):
            st.write("Removing training intervals over seven estimated days leaves the test rows unchanged.")
            st.dataframe(pd.read_csv(root / "sensitivity.csv").round(4), hide_index=True)
            st.dataframe(pd.read_csv(root / "folds.csv").round(4), hide_index=True)
        st.download_button("Download comparison", (root / "scores.csv").read_bytes(),
                           "NEXUS-models.csv", "text/csv")
    with factors:
        imp = pd.read_csv(root / "importance.csv").sort_values("delta_rmse")
        st.subheader(reg + " · change in test RMSE")
        st.write("Each bar shows the mean change after 20 shuffles of the named input block. "
                 "Larger increases imply stronger predictive dependence. Product and factory move together.")
        fig = go.Figure(go.Bar(x=imp.delta_rmse.tolist(), y=imp.block.tolist(), orientation="h",
                              marker_color="#43D7BE", error_x=dict(type="data", array=imp.spread.tolist()),
                              hovertemplate="%{y} · %{x:.4f} days<extra></extra>"))
        fig.update_layout(height=320, margin=dict(t=5, b=10), xaxis_title="Change in RMSE (days)")
        st.plotly_chart(fig, width="stretch")
        st.caption("Whiskers show shuffle variability. Correlated inputs can make isolated shuffles unrealistic. "
                   "These values cannot establish the benefit of a factory move.")
    with routing:
        st.subheader(f"{clusters['k']} route profiles · {clusters['scored']} combinations")
        st.write(f"Silhouette {clusters['silhouette']:.3f}. K-means uses dispatch gaps, variability gaps "
                 "and the excess share at least one day above the mode average. All are relative to "
                 "the same shipping mode. The clusters use all cohorts for description only.")
        data = pd.read_csv(root / "clusters.csv")
        route_chart(data)
        st.dataframe(pd.read_csv(root / "centers.csv").round(3).rename(columns={
            "cluster":"Profile", "routes":"Routes", "mean_gap_days":"Mean gap (days)",
            "mean_sd_gap":"Std. dev. gap (days)", "mean_tail_pp":"Slow share gap (pp)"}), hide_index=True)
        st.caption(f"{clusters['sparse']} combinations have fewer than 30 timing groups and remain unclustered. "
                   "A persistent flag means a positive overall gap and above-mode means in at least three ID years "
                   "with five or more groups each. Confirm operational causes with dispatch records.")
        flag = st.checkbox("Only recurring positive gaps", value=True)
        view = data[data.persistent] if flag else data
        columns = ["Product Name", "Region", "Ship Mode", "groups", "gap_days",
                   "years_above", "years", "cluster"]
        st.dataframe(view[columns].sort_values("gap_days", ascending=False).round(3).rename(columns={
                     "groups":"Groups", "gap_days":"Gap (days)", "years_above":"Slower years",
                     "years":"Eligible years", "cluster":"Profile"}),
                     width="stretch", hide_index=True)
        st.download_button("Download route profiles", data.to_csv(index=False),
                           "NEXUS-clusters.csv", "text/csv")
