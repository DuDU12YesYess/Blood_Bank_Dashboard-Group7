import pandas as pd
import streamlit as st

from data_utils import (
    build_facility_collection_recommendations,
    build_historical_shortage_trends,
    build_monthly_facility_demand_forecast,
)


def render_supply_chain_dashboard(filtered_data: pd.DataFrame) -> None:
    st.subheader("Shortage activity")
    st.caption(
        "Occurrences count records reporting a shortage. Shortage days are summed "
        "across the filtered records for each period."
    )
    if filtered_data.empty:
        st.info("No records match the selected filters.")
        return

    shortage_period = st.selectbox(
        "Shortage trend period",
        ("Month", "Quarter", "Year"),
        key="supply_chain_shortage_period",
    )
    shortage_history = build_historical_shortage_trends(
        filtered_data,
        period_granularity=shortage_period,
    )
    if shortage_history.empty:
        st.info("No valid historical shortage periods are available.")
    else:
        total_occurrences = shortage_history["shortage_occurrences"].sum(min_count=1)
        total_shortage_days = shortage_history["shortage_days"].sum(min_count=1)
        periods_with_shortages = int(
            shortage_history["shortage_occurrences"].gt(0).sum()
        )
        summary_columns = st.columns(3)
        summary_columns[0].metric(
            "Reported shortage occurrences",
            f"{int(total_occurrences):,}" if pd.notna(total_occurrences) else "N/A",
        )
        summary_columns[1].metric(
            "Reported shortage days",
            f"{total_shortage_days:,.0f}" if pd.notna(total_shortage_days) else "N/A",
        )
        summary_columns[2].metric(
            "Periods with shortages",
            f"{periods_with_shortages:,}",
        )
        if periods_with_shortages:
            st.warning(
                f"Shortages were reported in {periods_with_shortages:,} selected periods. "
                "Review the trend and collection plan below."
            )
        else:
            st.success("No shortage reports appear in the selected periods.")

        occurrence_chart, days_chart = st.columns(2)
        with occurrence_chart:
            st.markdown("**Shortage occurrences**")
            st.line_chart(
                shortage_history.set_index("period")[["shortage_occurrences"]].rename(
                    columns={"shortage_occurrences": "Occurrences"}
                )
            )
        with days_chart:
            st.markdown("**Reported shortage days**")
            if shortage_history["shortage_days"].notna().any():
                st.line_chart(
                    shortage_history.set_index("period")[["shortage_days"]].rename(
                        columns={"shortage_days": "Shortage days"}
                    )
                )
            else:
                st.info(
                    "The selected data does not include shortage_days_last_month."
                )

        shortage_table = shortage_history.copy()
        if shortage_period == "Quarter":
            shortage_table["period"] = (
                shortage_table["period"].dt.year.astype(str)
                + "-Q"
                + (((shortage_table["period"].dt.month - 1) // 3) + 1).astype(str)
            )
        elif shortage_period == "Year":
            shortage_table["period"] = shortage_table["period"].dt.year.astype(str)
        else:
            shortage_table["period"] = shortage_table["period"].dt.strftime("%Y-%m")
        shortage_table = shortage_table.rename(
            columns={
                "period": "Period",
                "shortage_occurrences": "Shortage occurrences",
                "shortage_days": "Reported shortage days",
            }
        )
        st.dataframe(
            shortage_table,
            hide_index=True,
            use_container_width=True,
        )

    st.subheader("Recommended collection by facility level")
    st.caption(
        "Demand is forecast by facility level for the selected horizon. Estimated "
        "supply uses collected units from the same months one year earlier. "
        "Recommendations cover the forecast gap only and do not include a "
        "safety-stock buffer. Summary totals include only levels with complete "
        "supply estimates; incomplete levels are marked for review."
    )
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
    collection_recommendations = build_facility_collection_recommendations(
        filtered_data,
        facility_forecast,
    )
    if collection_recommendations.empty:
        st.info(
            "No facility-level demand forecasts are available for collection planning."
        )
        return

    estimable_recommendations = collection_recommendations.dropna(
        subset=["recommended_collection_units"]
    )
    review_levels = int(
        collection_recommendations["planning_guidance"]
        .eq("Review supply estimate")
        .sum()
    )
    recommended_total = float(
        estimable_recommendations["recommended_collection_units"].sum()
    )
    alert_messages = []
    if recommended_total > 0:
        alert_messages.append(
            f"The forecast shows a {recommended_total:,.0f}-unit collection gap."
        )
    if review_levels:
        alert_messages.append(
            f"{review_levels} facility level(s) need a supply-estimate review."
        )
    if alert_messages:
        st.warning(" ".join(alert_messages))
    elif not estimable_recommendations.empty:
        st.success("The forecast shows no collection gap for the selected horizon.")

    if estimable_recommendations.empty:
        st.info(
            "Collection quantities cannot be estimated until matching historical "
            "supply is available for each forecast month."
        )
    else:
        summary_columns = st.columns(4)
        summary_columns[0].metric(
            "Forecast demand",
            f"{estimable_recommendations['forecast_demand_units'].sum():,.0f} units",
        )
        summary_columns[1].metric(
            "Estimated supply",
            f"{estimable_recommendations['estimated_supply_units'].sum():,.0f} units",
        )
        summary_columns[2].metric(
            "Recommended collection",
            f"{recommended_total:,.0f} units",
        )
        summary_columns[3].metric("Facility levels to review", review_levels)

        collection_chart = estimable_recommendations.loc[
            estimable_recommendations["recommended_collection_units"] > 0,
            ["facility_level", "recommended_collection_units"],
        ].set_index("facility_level").rename(
            columns={"recommended_collection_units": "Units to collect"}
        )
        if collection_chart.empty:
            st.info(
                "No positive facility-level collection gaps are currently projected."
            )
        else:
            st.bar_chart(collection_chart)

    recommendation_table = collection_recommendations.rename(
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
    recommendation_table["Facility level"] = recommendation_table[
        "Facility level"
    ].str.replace("_", " ").str.title()
    for column in (
        "Forecast demand (units)",
        "Estimated supply (units)",
        "Recommended collection (units)",
    ):
        recommendation_table[column] = recommendation_table[column].map(
            lambda value: f"{value:,.0f}" if pd.notna(value) else "N/A"
        )
    recommendation_table["Supply coverage (%)"] = recommendation_table[
        "Supply coverage (%)"
    ].map(lambda value: f"{value:.1f}%" if pd.notna(value) else "N/A")
    st.dataframe(
        recommendation_table,
        hide_index=True,
        use_container_width=True,
    )
