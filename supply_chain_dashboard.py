import pandas as pd
import streamlit as st

from data_utils import (
    aggregate_monthly_trends,
    build_facility_collection_recommendations,
    build_historical_shortage_trends,
    build_monthly_facility_demand_forecast,
)

SUPPLY_CHAIN_SECTIONS = (
    "Summary",
    "Shortage activity",
    "Recommended collection by facility level",
)


def _render_summary(filtered_data: pd.DataFrame) -> None:
    if filtered_data.empty:
        st.warning("No records match the selected filters.")
        return

    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
    availability_counts = filtered_data["availability_state"].value_counts()
    empty_records = int(availability_counts.get("Empty", 0))
    low_stock_records = int(availability_counts.get("Low stock", 0))
    metrics = st.columns(4)
    metrics[0].metric(
        "Units requested",
        f"{int(filtered_data['units_requested_month'].sum()):,}",
    )
    metrics[1].metric(
        "Units collected",
        f"{int(filtered_data['units_collected_month'].sum()):,}",
    )
    metrics[2].metric("Shortage reports", f"{shortage_rate:.1f}%")
    metrics[3].metric("Low or empty stock", f"{low_stock_records + empty_records:,}")

    if empty_records:
        st.error(f"{empty_records:,} selected product/facility records show no stock.")
    elif low_stock_records:
        st.warning(f"{low_stock_records:,} selected records are low stock.")
    elif shortage_rate >= 50:
        st.warning(f"{shortage_rate:.1f}% of selected records report shortages.")
    else:
        st.success("No low-stock or empty records in the current selection.")

    trends = aggregate_monthly_trends(filtered_data)
    if trends.empty:
        st.info("No valid year and month values are available for the trend charts.")
        return
    supply_chart, demand_chart = st.columns(2)
    with supply_chart:
        st.markdown("**Monthly collection and transfusion**")
        st.line_chart(
            trends[["units_collected_month", "units_transfused"]].rename(
                columns={
                    "units_collected_month": "Units collected",
                    "units_transfused": "Units transfused",
                }
            )
        )
    with demand_chart:
        st.markdown("**Monthly supply and demand**")
        st.line_chart(
            trends[["units_collected_month", "units_requested_month"]].rename(
                columns={
                    "units_collected_month": "Units collected",
                    "units_requested_month": "Units requested",
                }
            )
        )


def _render_shortage_activity(filtered_data: pd.DataFrame) -> None:
    if filtered_data.empty:
        st.info("No records match the selected filters.")
        return
    shortage_period = st.selectbox(
        "Shortage trend period",
        ("Month", "Quarter", "Year"),
        key="supply_chain_shortage_period",
    )
    history = build_historical_shortage_trends(
        filtered_data,
        period_granularity=shortage_period,
    )
    if history.empty:
        st.info("No valid historical shortage periods are available.")
        return

    total_occurrences = history["shortage_occurrences"].sum(min_count=1)
    total_shortage_days = history["shortage_days"].sum(min_count=1)
    periods_with_shortages = int(history["shortage_occurrences"].gt(0).sum())
    metrics = st.columns(3)
    metrics[0].metric(
        "Reported shortage occurrences",
        f"{int(total_occurrences):,}" if pd.notna(total_occurrences) else "N/A",
    )
    metrics[1].metric(
        "Reported shortage days",
        f"{total_shortage_days:,.0f}" if pd.notna(total_shortage_days) else "N/A",
    )
    metrics[2].metric("Periods with shortages", f"{periods_with_shortages:,}")
    if periods_with_shortages:
        st.warning(
            f"Shortages were reported in {periods_with_shortages:,} selected periods."
        )
    else:
        st.success("No shortage reports appear in the selected periods.")

    occurrences, days = st.columns(2)
    with occurrences:
        st.markdown("**Shortage occurrences**")
        st.line_chart(
            history.set_index("period")[["shortage_occurrences"]].rename(
                columns={"shortage_occurrences": "Occurrences"}
            )
        )
    with days:
        st.markdown("**Reported shortage days**")
        if history["shortage_days"].notna().any():
            st.line_chart(
                history.set_index("period")[["shortage_days"]].rename(
                    columns={"shortage_days": "Shortage days"}
                )
            )
        else:
            st.info("The selected data does not include shortage_days_last_month.")

    table = history.copy()
    if shortage_period == "Quarter":
        table["period"] = (
            table["period"].dt.year.astype(str)
            + "-Q"
            + (((table["period"].dt.month - 1) // 3) + 1).astype(str)
        )
    elif shortage_period == "Year":
        table["period"] = table["period"].dt.year.astype(str)
    else:
        table["period"] = table["period"].dt.strftime("%Y-%m")
    st.dataframe(
        table.rename(
            columns={
                "period": "Period",
                "shortage_occurrences": "Shortage occurrences",
                "shortage_days": "Reported shortage days",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )


def _render_collection_recommendations(filtered_data: pd.DataFrame) -> None:
    forecast_horizon = st.selectbox(
        "Collection planning horizon",
        (3, 6, 12),
        format_func=lambda months: f"{months} months",
        key="supply_chain_collection_horizon",
    )
    _, facility_forecast = build_monthly_facility_demand_forecast(
        filtered_data,
        forecast_horizon=forecast_horizon,
    )
    recommendations = build_facility_collection_recommendations(
        filtered_data,
        facility_forecast,
    )
    if recommendations.empty:
        st.info("No facility-level demand forecasts are available for collection planning.")
        return

    estimable = recommendations.dropna(subset=["recommended_collection_units"])
    review_levels = int(
        recommendations["planning_guidance"].eq("Review supply estimate").sum()
    )
    recommended_total = float(estimable["recommended_collection_units"].sum())
    alerts = []
    if recommended_total > 0:
        alerts.append(f"The forecast shows a {recommended_total:,.0f}-unit collection gap.")
    if review_levels:
        alerts.append(f"{review_levels} facility level(s) need a supply-estimate review.")
    if alerts:
        st.warning(" ".join(alerts))
    elif not estimable.empty:
        st.success("The forecast shows no collection gap for the selected horizon.")

    if estimable.empty:
        st.info(
            "Collection quantities cannot be estimated until matching historical "
            "supply is available for each forecast month."
        )
    else:
        metrics = st.columns(4)
        metrics[0].metric("Forecast demand", f"{estimable['forecast_demand_units'].sum():,.0f} units")
        metrics[1].metric("Estimated supply", f"{estimable['estimated_supply_units'].sum():,.0f} units")
        metrics[2].metric("Recommended collection", f"{recommended_total:,.0f} units")
        metrics[3].metric("Facility levels to review", review_levels)
        chart = estimable.loc[
            estimable["recommended_collection_units"] > 0,
            ["facility_level", "recommended_collection_units"],
        ].set_index("facility_level").rename(
            columns={"recommended_collection_units": "Units to collect"}
        )
        if chart.empty:
            st.info("No positive facility-level collection gaps are currently projected.")
        else:
            st.bar_chart(chart)

    table = recommendations.rename(
        columns={
            "facility_level": "Facility level",
            "forecast_months": "Forecast months",
            "supply_months_available": "Supply months available",
            "forecast_demand_units": "Forecast demand (units)",
            "estimated_supply_units": "Estimated supply (units)",
            "supply_coverage_pct": "Supply coverage (%)",
            "recommended_collection_units": "Recommended collection (units)",
            "planning_guidance": "Planning guidance",
        }
    )
    table["Facility level"] = table["Facility level"].str.replace("_", " ").str.title()
    for column in (
        "Forecast demand (units)",
        "Estimated supply (units)",
        "Recommended collection (units)",
    ):
        table[column] = table[column].map(
            lambda value: f"{value:,.0f}" if pd.notna(value) else "N/A"
        )
    table["Supply coverage (%)"] = table["Supply coverage (%)"].map(
        lambda value: f"{value:.1f}%" if pd.notna(value) else "N/A"
    )
    st.dataframe(table, hide_index=True, use_container_width=True)


def render_supply_chain_dashboard(
    filtered_data: pd.DataFrame,
    selected_section: str = "Summary",
) -> None:
    if selected_section == "Summary":
        _render_summary(filtered_data)
    elif selected_section == "Shortage activity":
        _render_shortage_activity(filtered_data)
    elif selected_section == "Recommended collection by facility level":
        if filtered_data.empty:
            st.warning("No records match the selected filters.")
        else:
            _render_collection_recommendations(filtered_data)
