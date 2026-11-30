
## connect to streamlit and load the data

import calendar
import os
import urllib.error

import pandas as pd
import streamlit as st

from data_utils import (
    authenticate_dashboard,
    clean_data,
    filter_dashboard_data,
    load_remote_data,
    load_uploaded_data,
    validate_dashboard_columns,
)
from demand_planning import render_demand_planning
from manager_dashboard import render_manager_dashboard
from supply_chain_dashboard import render_supply_chain_dashboard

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
    render_supply_chain_dashboard(filtered_data)
else:
    render_manager_dashboard(filtered_data, data, cleaning_summary)
