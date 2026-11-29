
## connect to streamlit and load the data

import calendar
import urllib.error

import pandas as pd
import streamlit as st

from data_utils import (
    aggregate_monthly_trends,
    clean_data,
    filter_dashboard_data,
    load_remote_data,
    load_uploaded_data,
    profile_data,
    validate_dashboard_columns,
)

st.set_page_config(page_title="Blood Supply Dashboard", page_icon="🩸", layout="wide")


@st.cache_data(ttl=3600, show_spinner="Loading blood supply data...")
def cached_remote_data() -> pd.DataFrame:
    return load_remote_data()


@st.cache_data(show_spinner=False)
def cached_uploaded_data(file_contents: bytes) -> pd.DataFrame:
    from io import BytesIO

    return load_uploaded_data(BytesIO(file_contents))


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
    facility_ids = sorted(data["facility_id"].dropna().unique().tolist())
    blood_groups = sorted(data["blood_group"].dropna().unique().tolist())
    product_names = sorted(data["product_name"].dropna().unique().tolist())

    if reset_filters:
        st.session_state["filter_year"] = years
        st.session_state["filter_month"] = months
        st.session_state["filter_facility"] = facility_ids
        st.session_state["filter_blood_group"] = blood_groups
        st.session_state["filter_blood_product"] = product_names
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

# Apply every filter together. Empty selections intentionally produce an empty result.
filtered_data = filter_dashboard_data(
    data,
    facility_ids=selected_facility_ids,
    blood_groups=selected_blood_groups,
    product_names=selected_product_names,
    years=selected_years,
    months=selected_months,
)

if filtered_data.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# The cards summarize only rows that passed every selected filter.
requested_units = int(filtered_data["units_requested_month"].sum())
collected_units = int(filtered_data["units_collected_month"].sum())
transfused_units = int(filtered_data["units_transfused"].sum())
expired_units = int(filtered_data["units_expired"].sum())
shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100

metric_columns = st.columns(5)
metric_columns[0].metric("Records", f"{len(filtered_data):,}")
metric_columns[1].metric("Units collected", f"{collected_units:,}")
metric_columns[2].metric("Units transfused", f"{transfused_units:,}")
metric_columns[3].metric("Expired units", f"{expired_units:,}")
metric_columns[4].metric("Units requested", f"{requested_units:,}")
st.metric("Records reporting a shortage", f"{shortage_rate:.1f}%")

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
