import pandas as pd
import streamlit as st

from data_utils import (
    build_blood_collection_priorities,
    build_blood_product_shortage_alerts,
    build_demand_supply_comparison,
    build_monthly_demand_comparison,
    build_monthly_demand_forecast,
    build_monthly_facility_demand_forecast,
    build_monthly_product_demand_forecast,
)


def render_demand_planning(filtered_data: pd.DataFrame) -> None:
    st.subheader("Monthly blood demand forecast")
    st.caption(
        "Forecasts use monthly requested units by blood group. Each forecast month "
        "uses that group's demand from the same month in the previous year."
    )
    forecast_horizon = st.selectbox(
        "Forecast horizon",
        (3, 6, 12),
        format_func=lambda months: f"{months} months",
        key="blood_demand_forecast_horizon",
    )
    demand_history, demand_forecast = build_monthly_demand_forecast(
        filtered_data,
        forecast_horizon=forecast_horizon,
    )

    history_chart, forecast_chart = st.columns(2)
    with history_chart:
        st.markdown("**Historical monthly demand**")
        if demand_history.empty:
            st.info("No valid monthly demand history is available.")
        else:
            history_chart_data = demand_history.pivot(
                index="period",
                columns="blood_group",
                values="units_requested_month",
            ).sort_index()
            st.line_chart(history_chart_data)

    with forecast_chart:
        st.markdown("**Predicted monthly demand**")
        if demand_forecast.empty:
            st.info(
                "Not enough history for a seasonal forecast. Matching demand from "
                "the previous year is required."
            )
        else:
            forecast_chart_data = demand_forecast.pivot(
                index="period",
                columns="blood_group",
                values="forecast_units",
            ).sort_index()
            st.line_chart(forecast_chart_data)

            forecast_table = demand_forecast.rename(
                columns={
                    "period": "Forecast month",
                    "blood_group": "Blood group",
                    "forecast_units": "Predicted units",
                    "reference_period": "Based on month",
                }
            )
            st.dataframe(forecast_table, hide_index=True, use_container_width=True)

        expected_forecasts = (
            demand_history["blood_group"].nunique() * forecast_horizon
        )
        if 0 < len(demand_forecast) < expected_forecasts:
            st.info(
                "Some blood-group months are omitted because matching prior-year "
                "demand is unavailable."
            )

    st.markdown("**Predicted monthly demand by blood product**")
    st.caption("Forecast totals reflect the facilities selected in the sidebar.")
    product_history, product_forecast = build_monthly_product_demand_forecast(
        filtered_data,
        forecast_horizon=forecast_horizon,
    )
    if product_forecast.empty:
        st.info(
            "Not enough history to forecast by blood product. Matching demand from "
            "the previous year is required."
        )
    else:
        product_forecast_chart = product_forecast.pivot(
            index="period",
            columns="product_name",
            values="forecast_units",
        ).sort_index()
        st.line_chart(product_forecast_chart)

        product_forecast_table = product_forecast.rename(
            columns={
                "period": "Forecast month",
                "product_name": "Blood product",
                "forecast_units": "Predicted units",
                "reference_period": "Based on month",
            }
        )
        st.dataframe(
            product_forecast_table,
            hide_index=True,
            use_container_width=True,
        )

        expected_product_forecasts = (
            product_history["product_name"].nunique() * forecast_horizon
        )
        if len(product_forecast) < expected_product_forecasts:
            st.info(
                "Some blood-product months are omitted because matching prior-year "
                "demand is unavailable."
            )

    st.markdown("**Predicted monthly demand by facility level**")
    st.caption(
        "Forecast totals are grouped across selected facilities within each level. "
        "The selected forecast horizon uses matching months from the previous year."
    )
    facility_history, facility_forecast = build_monthly_facility_demand_forecast(
        filtered_data,
        forecast_horizon=forecast_horizon,
    )
    facility_level_labels = {
        "national_blood_centre": "National centre",
        "district_hospital": "District hospitals",
        "rural_hospital": "Rural hospitals",
    }
    if facility_forecast.empty:
        st.info(
            "Not enough history to forecast by facility level. Matching demand from "
            "the previous year is required."
        )
    else:
        facility_forecast_chart = facility_forecast.pivot(
            index="period",
            columns="facility_level",
            values="forecast_units",
        ).sort_index()
        facility_forecast_chart = facility_forecast_chart.rename(
            columns=facility_level_labels
        )
        st.line_chart(facility_forecast_chart)

        facility_forecast_table = facility_forecast.rename(
            columns={
                "period": "Forecast month",
                "facility_level": "Facility level",
                "forecast_units": "Predicted units",
                "reference_period": "Based on month",
            }
        ).copy()
        facility_forecast_table["Facility level"] = facility_forecast_table[
            "Facility level"
        ].map(
            lambda level: facility_level_labels.get(
                level,
                str(level).replace("_", " ").title(),
            )
        )
        st.dataframe(
            facility_forecast_table,
            hide_index=True,
            use_container_width=True,
        )

        expected_facility_forecasts = (
            facility_history["facility_level"].nunique() * forecast_horizon
        )
        if len(facility_forecast) < expected_facility_forecasts:
            st.info(
                "Some facility-level months are omitted because matching prior-year "
                "demand is unavailable."
            )

    st.subheader("Forecast demand vs estimated supply")
    st.caption(
        "Estimated supply repeats units collected in the same months one year earlier. "
        "The chart and total metrics include groups with complete supply estimates "
        "for the forecast horizon. Recent shortage rates use reports from the 12 "
        "calendar months before the forecast begins. Critical: supply covers under "
        "80% of demand or historical shortage rate is at least 50%; high: under 100% "
        "or at least 25%; watch: under 110% or any reported shortage."
    )
    demand_supply_chart, shortage_alerts = build_demand_supply_comparison(
        filtered_data,
        demand_forecast,
    )
    product_shortage_alerts = build_blood_product_shortage_alerts(
        filtered_data,
        product_forecast,
    )


    def display_shortage_risk_table(
        risks: pd.DataFrame,
        dimension_column: str,
        dimension_label: str,
    ) -> None:
        if risks.empty:
            st.info(f"No {dimension_label.lower()} forecasts are available for risk review.")
            return

        severity_order = {
            "Critical": 0,
            "High": 1,
            "Watch": 2,
            "Adequate": 3,
            "Insufficient data": 4,
        }
        severity_cues = {
            "Critical": "🔴 Critical",
            "High": "🟠 High",
            "Watch": "🟡 Watch",
            "Adequate": "🟢 Adequate",
            "Insufficient data": "⚪ Insufficient data",
        }
        risks = risks.assign(
            _severity_order=risks["severity"].map(severity_order)
        ).sort_values(["_severity_order", dimension_column])
        risk_table = risks.drop(columns="_severity_order").rename(
            columns={
                dimension_column: dimension_label,
                "forecast_months": "Forecast months",
                "forecast_demand_units": "Forecast demand (units)",
                "estimated_supply_units": "Estimated supply (units)",
                "supply_months_available": "Supply months available",
                "projected_shortage_units": "Projected shortage (units)",
                "supply_coverage_pct": "Supply coverage (%)",
                "historical_shortage_records": "Recent shortage reports",
                "historical_shortage_rate_pct": "Recent shortage rate (%)",
                "status": "Status",
                "severity": "Severity",
            }
        )
        risk_table["Severity"] = risk_table["Severity"].map(severity_cues)
        st.dataframe(
            risk_table,
            hide_index=True,
            use_container_width=True,
        )


    if shortage_alerts.empty:
        st.info("No demand forecasts are available for the demand-supply comparison.")
    else:
        if demand_supply_chart.empty:
            st.info(
                "No blood groups have complete historical supply estimates for the "
                "selected forecast horizon."
            )
        else:
            st.line_chart(demand_supply_chart)

            comparable_alerts = shortage_alerts.dropna(
                subset=["estimated_supply_units"]
            )
            total_demand = comparable_alerts["forecast_demand_units"].sum()
            total_supply = comparable_alerts["estimated_supply_units"].sum()
            total_gap = comparable_alerts["projected_shortage_units"].sum()
            total_coverage = (
                total_supply / total_demand * 100 if total_demand > 0 else None
            )
            supply_metrics = st.columns(4)
            supply_metrics[0].metric("Forecast demand", f"{total_demand:,.0f} units")
            supply_metrics[1].metric("Estimated supply", f"{total_supply:,.0f} units")
            supply_metrics[2].metric("Projected supply gap", f"{total_gap:,.0f} units")
            supply_metrics[3].metric(
                "Supply coverage",
                f"{total_coverage:.1f}%" if total_coverage is not None else "N/A",
            )


    risk_tabs = st.tabs(["By blood group", "By blood product"])
    with risk_tabs[0]:
        display_shortage_risk_table(shortage_alerts, "blood_group", "Blood group")
    with risk_tabs[1]:
        display_shortage_risk_table(
            product_shortage_alerts,
            "product_name",
            "Blood product",
        )

    st.subheader("Blood collection priorities by shortage risk")
    st.caption(
        "Groups are ranked by shortage severity first, then by the largest forecast "
        "collection gap. Recommended quantity is forecast demand minus estimated "
        "supply, with a minimum of zero; no safety-stock buffer is included."
    )
    collection_priorities = build_blood_collection_priorities(
        shortage_alerts
    )
    if collection_priorities.empty:
        st.info("No blood-group forecasts are available for collection planning.")
    else:
        estimable_priorities = collection_priorities.dropna(
            subset=["recommended_collection_units"]
        )
        priority_metrics = st.columns(3)
        priority_metrics[0].metric(
            "Critical / high-risk groups",
            int(
                collection_priorities["severity"]
                .isin(["Critical", "High"])
                .sum()
            ),
        )
        priority_metrics[1].metric(
            "Recommended collection total",
            f"{estimable_priorities['recommended_collection_units'].sum():,.0f} units",
        )
        priority_metrics[2].metric(
            "Groups needing supply review",
            int(
                collection_priorities["planning_guidance"]
                .eq("Review supply estimate")
                .sum()
            ),
        )

        if estimable_priorities.empty:
            st.info(
                "Collection quantities cannot be estimated until matching supply "
                "history is available."
            )
        else:
            collection_chart = estimable_priorities.loc[
                estimable_priorities["recommended_collection_units"] > 0,
                ["blood_group", "recommended_collection_units"],
            ].set_index("blood_group").rename(
                columns={"recommended_collection_units": "Units to collect"}
            )
            if collection_chart.empty:
                st.info("No positive forecast collection gaps are currently projected.")
            else:
                st.bar_chart(collection_chart)

        priority_table = collection_priorities.rename(
            columns={
                "blood_group": "Blood group",
                "collection_priority": "Collection priority",
                "severity": "Risk severity",
                "forecast_demand_units": "Forecast demand (units)",
                "estimated_supply_units": "Estimated supply (units)",
                "recommended_collection_units": "Recommended collection (units)",
                "planning_guidance": "Planning guidance",
            }
        )
        priority_table["Risk severity"] = priority_table["Risk severity"].map(
            {
                "Critical": "🔴 Critical",
                "High": "🟠 High",
                "Watch": "🟡 Watch",
                "Adequate": "🟢 Adequate",
                "Insufficient data": "⚪ Insufficient data",
            }
        )
        st.dataframe(
            priority_table,
            hide_index=True,
            use_container_width=True,
        )

    st.subheader("Forecast vs historical demand comparison")
    st.caption(
        "The comparison uses the 12 calendar months before the first forecast month. "
        "For each blood group, the historical baseline is its average monthly demand "
        "across reported months in that window, projected across the available "
        "forecast months. Change is forecast minus baseline; percentage change is "
        "calculated against the baseline."
    )
    comparison_chart, comparison_summary = build_monthly_demand_comparison(
        demand_history,
        demand_forecast,
    )
    if demand_forecast.empty:
        st.info("No forecast months are available to compare with historical demand.")
    else:
        st.line_chart(comparison_chart)
        comparable_summary = comparison_summary.dropna(subset=["baseline_units"])
        if comparable_summary.empty:
            st.info(
                "No reported historical demand is available in the 12-month comparison "
                "window for the forecasted blood groups."
            )
        else:
            total_forecast = comparable_summary["forecast_units"].sum()
            total_baseline = comparable_summary["baseline_units"].sum()
            total_change = total_forecast - total_baseline
            total_change_pct = (
                total_change / total_baseline * 100 if total_baseline > 0 else None
            )

            comparison_metrics = st.columns(4)
            comparison_metrics[0].metric(
                "Forecast units",
                f"{total_forecast:,.0f}",
            )
            comparison_metrics[1].metric(
                "Historical baseline",
                f"{total_baseline:,.1f}",
            )
            comparison_metrics[2].metric(
                "Change in units",
                f"{total_change:+,.1f}",
            )
            comparison_metrics[3].metric(
                "Change vs baseline",
                f"{total_change_pct:+.1f}%" if total_change_pct is not None else "N/A",
            )

        comparison_table = comparison_summary.rename(
            columns={
                "blood_group": "Blood group",
                "historical_months": "Observed historical months",
                "historical_average_monthly_units": "Historical monthly average",
                "forecast_months": "Forecast months",
                "forecast_units": "Forecast units",
                "baseline_units": "Historical baseline units",
                "change_units": "Change in units",
                "change_pct": "Change vs baseline (%)",
            }
        )
        st.dataframe(
            comparison_table,
            hide_index=True,
            use_container_width=True,
        )
        st.download_button(
            "Download demand comparison",
            data=comparison_table.to_csv(index=False).encode("utf-8"),
            file_name="blood_demand_comparison.csv",
            mime="text/csv",
        )
        if comparison_summary["baseline_units"].isna().any():
            st.info(
                "Forecasted blood groups without reported demand in the comparison "
                "window are shown without a historical baseline and excluded from "
                "the overall metrics."
            )
