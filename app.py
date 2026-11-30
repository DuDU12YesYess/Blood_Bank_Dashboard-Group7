
## connect to streamlit and load the data

import calendar
import os
import urllib.error

import pandas as pd
import streamlit as st

from data_utils import (
    aggregate_wastage_comparison,
    aggregate_monthly_trends,
    authenticate_dashboard,
    build_blood_product_shortage_alerts,
    build_demand_supply_comparison,
    build_monthly_demand_comparison,
    build_facility_level_comparison,
    build_monthly_facility_demand_forecast,
    build_historical_quantity_history,
    build_historical_shortage_trends,
    build_historical_wastage_trends,
    build_inventory_summary,
    build_monthly_demand_forecast,
    build_monthly_product_demand_forecast,
    clean_data,
    filter_dashboard_data,
    load_remote_data,
    load_uploaded_data,
    profile_data,
    total_expired_units,
    validate_dashboard_columns,
)

st.set_page_config(page_title="Blood Supply Dashboard", page_icon="🩸", layout="wide")

try:
    dashboard_secrets = st.secrets["dashboard"]
    expected_username = str(dashboard_secrets.get("username", ""))
    expected_password = str(dashboard_secrets.get("password", ""))
except Exception:
    expected_username = os.getenv("DASHBOARD_USERNAME", "")
    expected_password = os.getenv("DASHBOARD_PASSWORD", "")

if "dashboard_authenticated" not in st.session_state:
    st.session_state["dashboard_authenticated"] = False

if not st.session_state["dashboard_authenticated"]:
    st.title("Blood Supply & Demand Dashboard")
    st.subheader("Sign in")
    if not expected_username or not expected_password:
        st.error("Dashboard access is not configured. Contact the administrator.")
        st.stop()

    with st.form("dashboard_login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")

    if submitted:
        if authenticate_dashboard(
            username,
            password,
            expected_username,
            expected_password,
        ):
            st.session_state["dashboard_authenticated"] = True
            st.rerun()
        else:
            st.error("Unauthorized: invalid username or password.")
    st.stop()

dashboard_view = st.sidebar.radio(
    "Dashboard interface",
    ("Blood Bank Manager", "Supply Chain Team"),
    key="dashboard_view",
)


@st.cache_data(ttl=3600, show_spinner="Loading blood supply data...")
def cached_remote_data() -> pd.DataFrame:
    return load_remote_data()


@st.cache_data(show_spinner=False)
def cached_uploaded_data(file_contents: bytes) -> pd.DataFrame:
    from io import BytesIO

    return load_uploaded_data(BytesIO(file_contents))


if dashboard_view == "Supply Chain Team":
    st.title("Supply Chain Shortage History")
    st.caption("Review recurring shortage reports and days across the selected data.")
else:
    st.title("Blood Supply & Demand Dashboard")
    st.caption("Inspect, clean, and explore monthly blood supply indicators.")

with st.sidebar:
    st.header("Data source")
    source = st.radio(
        "Choose a data source",
        ("Hugging Face dataset", "Upload a CSV"),
    )
    uploaded_file = (
        st.file_uploader("Choose a CSV file", type=["csv"])
        if source == "Upload a CSV"
        else None
    )

if source == "Upload a CSV" and uploaded_file is None:
    st.info("Upload a CSV with the blood supply dataset columns to continue.")
    st.stop()

try:
    if source == "Hugging Face dataset":
        raw_data = cached_remote_data()
    else:
        if uploaded_file is None:
            st.stop()
        raw_data = cached_uploaded_data(uploaded_file.getvalue())

    data, cleaning_summary = clean_data(raw_data)
    validate_dashboard_columns(data)
except (OSError, ValueError, pd.errors.ParserError, urllib.error.URLError) as error:
    st.error(f"Could not load or prepare the data: {error}")
    st.stop()

with st.sidebar:
    st.header("Filters")
    reset_filters = st.button("Reset filters", use_container_width=True)

    years = sorted(data["year"].dropna().unique().tolist())
    months = list(range(1, 13))
    facility_levels = [
        "national_blood_centre",
        "district_hospital",
        "rural_hospital",
    ]
    facility_ids = sorted(data["facility_id"].dropna().unique().tolist())
    blood_groups = sorted(data["blood_group"].dropna().unique().tolist())
    product_names = sorted(data["product_name"].dropna().unique().tolist())
    availability_states = ["Available", "Low stock", "Empty"]

    if reset_filters:
        st.session_state["filter_year"] = years
        st.session_state["filter_month"] = months
        st.session_state["filter_facility_level"] = facility_levels
        st.session_state["filter_facility"] = facility_ids
        st.session_state["filter_blood_group"] = blood_groups
        st.session_state["filter_blood_product"] = product_names
        st.session_state["filter_availability"] = availability_states
        st.rerun()

    selected_years = st.multiselect(
        "Year",
        years,
        default=years,
        key="filter_year",
    )
    selected_months = st.multiselect(
        "Month",
        months,
        default=months,
        format_func=lambda month: calendar.month_name[month],
        key="filter_month",
    )
    selected_facility_levels = st.multiselect(
        "Facility level",
        facility_levels,
        default=facility_levels,
        format_func=lambda level: level.replace("_", " ").title(),
        key="filter_facility_level",
    )
    selected_facility_ids = st.multiselect(
        "Facility",
        facility_ids,
        default=facility_ids,
        key="filter_facility",
    )
    selected_blood_groups = st.multiselect(
        "Blood group",
        blood_groups,
        default=blood_groups,
        key="filter_blood_group",
    )
    selected_product_names = st.multiselect(
        "Blood product",
        product_names,
        default=product_names,
        key="filter_blood_product",
    )
    selected_availability_states = st.multiselect(
        "Availability",
        availability_states,
        default=availability_states,
        key="filter_availability",
    )

# Apply every filter together. Empty selections intentionally produce an empty result.
filtered_data = filter_dashboard_data(
    data,
    facility_levels=selected_facility_levels,
    facility_ids=selected_facility_ids,
    blood_groups=selected_blood_groups,
    product_names=selected_product_names,
    availability_states=selected_availability_states,
    years=selected_years,
    months=selected_months,
)

if dashboard_view == "Supply Chain Team":
    st.subheader("Historical shortage occurrences and shortage days")
    st.caption(
        "Occurrences count records reporting a shortage. Shortage days are summed "
        "across the filtered records for each period."
    )
    if filtered_data.empty:
        st.info("No records match the selected filters.")
        st.stop()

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
    st.stop()

expired_units = total_expired_units(filtered_data)
if filtered_data.empty:
    st.warning("No records match the selected filters.")
    st.metric("Expired units", f"{expired_units:,}")
    st.subheader("Blood wastage comparison")
    st.info("No wastage records match the selected filters.")
    st.subheader("Monthly blood demand forecast")
    st.info("No historical demand matches the selected filters.")
    st.stop()

# The cards summarize only rows that passed every selected filter.
requested_units = int(filtered_data["units_requested_month"].sum())
collected_units = int(filtered_data["units_collected_month"].sum())
transfused_units = int(filtered_data["units_transfused"].sum())
shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100

metric_columns = st.columns(5)
metric_columns[0].metric("Records", f"{len(filtered_data):,}")
metric_columns[1].metric("Units collected", f"{collected_units:,}")
metric_columns[2].metric("Units transfused", f"{transfused_units:,}")
metric_columns[3].metric("Expired units", f"{expired_units:,}")
metric_columns[4].metric("Units requested", f"{requested_units:,}")
st.metric("Records reporting a shortage", f"{shortage_rate:.1f}%")

st.subheader("Filtered inventory")
st.caption(
    "Inventory quantities filtered by blood group, blood product, and selected "
    "year and month period."
)
inventory_summary = build_inventory_summary(filtered_data)
if inventory_summary.empty:
    st.info("No inventory rows match the selected filters.")
else:
    inventory_table = inventory_summary.rename(
        columns={
            "period": "Period",
            "blood_group": "Blood group",
            "product_name": "Blood product",
            "records": "Records",
            "units_collected": "Units collected",
            "units_requested": "Units requested",
            "units_transfused": "Units transfused",
            "units_expired": "Units expired",
            "availability_rate": "Availability (%)",
            "shortage_rate": "Shortage (%)",
            "Available": "Available records",
            "Low stock": "Low-stock records",
            "Empty": "Empty records",
        }
    )
    st.dataframe(inventory_table, hide_index=True, use_container_width=True)

    inventory_chart_data = inventory_summary.groupby(
        ["blood_group", "product_name"],
        as_index=False,
    ).agg(
        Units_collected=("units_collected", "sum"),
        Units_requested=("units_requested", "sum"),
        Units_transfused=("units_transfused", "sum"),
    )
    inventory_chart_data["Blood inventory"] = (
        inventory_chart_data["blood_group"]
        + " - "
        + inventory_chart_data["product_name"]
    )
    st.bar_chart(
        inventory_chart_data.set_index("Blood inventory")[
            ["Units_collected", "Units_requested", "Units_transfused"]
        ]
    )

st.subheader("Facility-level supply comparison")
st.caption(
    "Compare national, district, and rural blood supply performance using "
    "the same active dashboard filters."
)
facility_comparison = build_facility_level_comparison(filtered_data)

if facility_comparison.empty:
    st.info("No facility-level records are available for comparison.")
else:
    level_columns = st.columns(len(facility_comparison))
    for position, (_, level_row) in enumerate(facility_comparison.iterrows()):
        level_name = str(level_row["facility_level"]).replace("_", " ").title()
        with level_columns[position]:
            st.metric(
                level_name,
                f"{int(level_row['units_collected']):,} collected",
                f"{level_row['units_transfused']:,} transfused",
            )
            st.caption(
                f"{level_row['facilities']} facilities | "
                f"{level_row['available_rate']:.1f}% availability | "
                f"{level_row['shortage_rate']:.1f}% shortage rate"
            )

    comparison_chart = facility_comparison.set_index("facility_level")[
        ["units_collected", "units_requested", "units_transfused", "units_expired"]
    ].rename(
        columns={
            "units_collected": "Collected",
            "units_requested": "Requested",
            "units_transfused": "Transfused",
            "units_expired": "Expired",
        }
    )
    st.bar_chart(comparison_chart)

    comparison_table = facility_comparison.rename(
        columns={
            "facility_level": "Facility level",
            "facilities": "Facilities",
            "records": "Records",
            "units_collected": "Units collected",
            "units_requested": "Units requested",
            "units_transfused": "Units transfused",
            "units_expired": "Units expired",
            "available_rate": "Available (%)",
            "shortage_rate": "Shortage (%)",
            "demand_fulfillment_pct": "Demand fulfilled (%)",
            "units_collected_vs_national": "Collected vs national (%)",
            "units_requested_vs_national": "Requested vs national (%)",
            "units_transfused_vs_national": "Transfused vs national (%)",
        }
    )
    st.dataframe(comparison_table, hide_index=True, use_container_width=True)

availability_counts = filtered_data["availability_state"].value_counts()
availability_columns = st.columns(3)
availability_columns[0].metric("Available records", f"{int(availability_counts.get('Available', 0)):,}")
availability_columns[1].metric("Low-stock records", f"{int(availability_counts.get('Low stock', 0)):,}")
availability_columns[2].metric("Empty records", f"{int(availability_counts.get('Empty', 0)):,}")

st.subheader("Blood product availability")
availability_summary = (
    filtered_data.groupby(
        ["product_name", "blood_group", "availability_state"],
        as_index=False,
    )
    .agg(
        records=("availability_state", "size"),
        units_available=("available_on_survey_day", "sum"),
        units_requested=("units_requested_month", "sum"),
    )
    .sort_values(
        ["availability_state", "product_name", "blood_group"],
        ascending=[True, True, True],
    )
)
st.dataframe(availability_summary, hide_index=True)

st.subheader("Historical trends")
st.caption("Monthly totals from the selected data source and dashboard filters.")
trend_data = aggregate_monthly_trends(filtered_data)

if trend_data.empty:
    st.info("No valid year and month values are available for the trend charts.")
else:
    supply_chart, comparison_chart = st.columns(2)
    with supply_chart:
        st.markdown("**Blood supply activity over time**")
        st.caption("Monthly units collected, transfused, and expired.")
        supply_trends = trend_data[
            ["units_collected_month", "units_transfused", "units_expired"]
        ].rename(
            columns={
                "units_collected_month": "Units collected",
                "units_transfused": "Units transfused",
                "units_expired": "Units expired",
            }
        )
        st.line_chart(supply_trends)

    with comparison_chart:
        st.markdown("**Supply vs. demand over time**")
        st.caption("Monthly units collected compared with units requested.")
        supply_demand_trends = trend_data[
            ["units_collected_month", "units_requested_month"]
        ].rename(
            columns={
                "units_collected_month": "Units collected",
                "units_requested_month": "Units requested",
            }
        )
        st.line_chart(supply_demand_trends)

st.subheader("Historical blood wastage trends")
st.caption(
    "Monthly expired units by blood group and facility. The selected Year and "
    "Month filters in the sidebar apply to these trends and rankings."
)
(
    wastage_by_blood_group,
    wastage_by_facility,
    facility_wastage_ranking,
) = build_historical_wastage_trends(filtered_data)

has_blood_group_wastage = wastage_by_blood_group["units_expired"].notna().any()
has_facility_wastage = wastage_by_facility["units_expired"].notna().any()
if not has_blood_group_wastage and not has_facility_wastage:
    st.info("No historical wastage data is available for the selected filters.")
else:
    blood_group_chart, facility_chart = st.columns(2)
    with blood_group_chart:
        st.markdown("**Monthly expired units by blood group**")
        if has_blood_group_wastage:
            blood_group_trends = wastage_by_blood_group.pivot(
                index="period",
                columns="blood_group",
                values="units_expired",
            ).sort_index()
            st.line_chart(blood_group_trends)
        else:
            st.info("No blood-group wastage data is available for these filters.")

    with facility_chart:
        st.markdown("**Monthly expired units by facility**")
        if not has_facility_wastage:
            st.info("No facility-level wastage data is available for these filters.")
        else:
            top_facility_ids = facility_wastage_ranking.head(10)["facility_id"]
            facility_trends = wastage_by_facility.loc[
                wastage_by_facility["facility_id"].isin(top_facility_ids)
            ]
            st.caption("Showing the 10 facilities with the highest total wastage.")
            facility_chart_data = facility_trends.pivot(
                index="period",
                columns="facility_id",
                values="units_expired",
            ).sort_index()
            st.line_chart(facility_chart_data)

    if facility_wastage_ranking.empty:
        st.info("No facility-level wastage totals are available for ranking.")
    else:
        st.markdown("**Facilities ranked by total expired units**")
        ranking_table = facility_wastage_ranking.head(10).rename(
            columns={
                "rank": "Rank",
                "facility_id": "Facility",
                "units_expired": "Expired units",
            }
        )
        st.dataframe(ranking_table, hide_index=True, use_container_width=True)

st.subheader("Blood wastage comparison")
st.caption(
    "Compare expired units with TTI-related discarded units. Sidebar Year and "
    "Month filters select the records included in each period."
)
period_granularity = st.selectbox(
    "Compare by time period",
    ("Month", "Quarter", "Year"),
    key="wastage_comparison_period",
)
wastage_comparison = aggregate_wastage_comparison(
    filtered_data,
    period_granularity=period_granularity,
)

comparison_series = wastage_comparison.set_index("period")[
    ["units_expired", "units_discarded_tti"]
].rename(
    columns={
        "units_expired": "Expired units",
        "units_discarded_tti": "Discarded units (TTI)",
    }
)
if comparison_series.notna().any().any():
    st.line_chart(comparison_series)
    comparison_table = wastage_comparison.copy()
    if period_granularity == "Quarter":
        comparison_table["period"] = (
            comparison_table["period"]
            .dt.to_period("Q")
            .astype(str)
            .str.replace("Q", " Q", regex=False)
        )
    elif period_granularity == "Year":
        comparison_table["period"] = comparison_table["period"].dt.year.astype(str)
    else:
        comparison_table["period"] = comparison_table["period"].dt.strftime("%Y-%m")
    comparison_table = comparison_table.rename(
        columns={
            "period": "Period",
            "units_expired": "Expired units",
            "units_discarded_tti": "Discarded units (TTI)",
        }
    )
    st.dataframe(comparison_table, hide_index=True, use_container_width=True)
else:
    st.info("No expired or discarded quantity data is available for this period.")

if "units_discarded_tti" not in filtered_data.columns:
    st.info(
        "This dataset does not include TTI-related discarded-unit quantities."
    )
elif not wastage_comparison["units_discarded_tti"].notna().any():
    st.info("No TTI-related discarded-unit quantities are available for this period.")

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

st.subheader("Historical collection and transfusion quantities")
st.caption(
    "Time-period review for the selected facilities, blood groups, products, "
    "availability states, and months."
)
history = build_historical_quantity_history(filtered_data)

if history.empty:
    st.info("No valid historical collection or transfusion quantities are available.")
else:
    historical_collection = history.set_index("period")[["units_collected_month"]].rename(
        columns={"units_collected_month": "Units collected"}
    )
    historical_transfusion = history.set_index("period")[["units_transfused"]].rename(
        columns={"units_transfused": "Units transfused"}
    )

    collection_column, transfusion_column = st.columns(2)
    with collection_column:
        st.markdown("**Historical blood collection**")
        st.metric(
            "Total units collected",
            f"{int(history['units_collected_month'].sum(min_count=1)):,.0f}",
        )
        st.line_chart(historical_collection)

    with transfusion_column:
        st.markdown("**Historical blood transfusion**")
        st.metric(
            "Total units transfused",
            f"{int(history['units_transfused'].sum(min_count=1)):,.0f}",
        )
        st.line_chart(historical_transfusion)

    history_table = history.copy()
    history_table["period"] = history_table["period"].dt.strftime("%Y-%m")
    history_table = history_table.rename(
        columns={
            "period": "Period",
            "units_collected_month": "Units collected",
            "units_transfused": "Units transfused",
        }
    )
    st.dataframe(history_table, hide_index=True)

st.subheader("Units requested by blood group")
blood_group_demand = (
    filtered_data.groupby("blood_group")["units_requested_month"]
    .sum()
    .sort_values(ascending=False)
)
st.bar_chart(blood_group_demand)

st.subheader("Shortages by product category")
shortages = (
    filtered_data.groupby("product_category", as_index=False)
    .agg(
        shortage_rate=("shortage_in_last_month", "mean"),
        records=("shortage_in_last_month", "size"),
    )
    .sort_values("shortage_rate", ascending=False)
)
shortages["shortage_rate"] = (shortages["shortage_rate"] * 100).round(1)
st.dataframe(shortages, hide_index=True)

with st.expander("Data inspection and cleaning report"):
    st.write(
        f"Rows: {cleaning_summary['rows_before']:,} before cleaning, "
        f"{cleaning_summary['rows_after']:,} after; "
        f"{cleaning_summary['duplicates_removed']:,} exact duplicate rows removed; "
        f"{cleaning_summary['columns_renamed']:,} column labels normalized."
    )
    st.subheader("Column profile")
    st.dataframe(profile_data(data), hide_index=True)
    st.subheader("Cleaned data preview")
    st.dataframe(data.head(100), hide_index=True)

st.download_button(
    "Download filtered data",
    data=filtered_data.to_csv(index=False).encode("utf-8"),
    file_name="blood_supply_filtered.csv",
    mime="text/csv",
)
