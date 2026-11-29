
##use dataset from huggingface to load the data
from __future__ import annotations

import hmac
import re
from typing import BinaryIO

import pandas as pd

DATA_URL = (
    "https://huggingface.co/datasets/xyz4013/blood-bank-supply-management/"
    "resolve/main/data/blood_national_blood_centre.csv"
)

REQUIRED_COLUMNS = {
    "facility_id",
    "year",
    "month",
    "units_collected_month",
    "units_requested_month",
    "units_transfused",
    "units_expired",
    "blood_group",
    "product_name",
    "product_category",
    "region_type",
    "shortage_in_last_month",
    "available_on_survey_day",
}

MONTHLY_TREND_COLUMNS = (
    "units_collected_month",
    "units_requested_month",
    "units_transfused",
    "units_expired",
)

NUMERIC_COLUMNS = {
    "id",
    "has_component_separation",
    "has_nat_testing",
    "has_blood_bank_fridge",
    "has_platelet_agitator",
    "blood_bank_staff_count",
    "storage_temp_c",
    "shelf_life_days",
    "unit_cost_usd",
    "year",
    "month",
    "units_collected_month",
    "units_requested_month",
    "units_crossmatched",
    "units_transfused",
    "tti_screened_pct",
    "tti_positive_pct",
    "units_discarded_tti",
    "units_expired",
    "available_on_survey_day",
    "shortage_in_last_month",
    "shortage_days_last_month",
    "crossmatch_turnaround_hours",
    "transfusion_reactions_month",
    "maternal_deaths_no_blood",
    "surgical_cancellations_no_blood",
    "cold_chain_maintained",
    "report_submitted",
}


def classify_availability(available_on_survey_day: object, shortage_last_month: object) -> str:
    """Classify a blood product row as available, low stock, or empty."""
    available = pd.to_numeric(available_on_survey_day, errors="coerce")
    shortage = pd.to_numeric(shortage_last_month, errors="coerce")
    if available == 0:
        return "Empty"
    if shortage == 1:
        return "Low stock"
    return "Available"


def authenticate_dashboard(
    username: str,
    password: str,
    expected_username: str,
    expected_password: str,
) -> bool:
    """Authenticate dashboard credentials using constant-time string comparisons."""
    if not expected_username or not expected_password:
        return False
    return hmac.compare_digest(username, expected_username) and hmac.compare_digest(
        password,
        expected_password,
    )


def load_remote_data() -> pd.DataFrame:
    """Load the public CSV over HTTPS without requiring Hugging Face adapters."""
    return pd.read_csv(DATA_URL)


def load_uploaded_data(file: BinaryIO) -> pd.DataFrame:
    """Read an uploaded CSV file."""
    return pd.read_csv(file)


def clean_data(raw_data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Normalize labels and text, convert known numeric fields, and drop exact duplicates."""
    cleaned = raw_data.copy()
    original_columns = list(cleaned.columns)
    cleaned.columns = [
        re.sub(r"[^a-zA-Z0-9]+", "_", str(column).strip()).strip("_").lower()
        for column in cleaned.columns
    ]
    if cleaned.columns.has_duplicates:
        raise ValueError("Column names are duplicated after normalization.")

    for column in cleaned.select_dtypes(include=["object", "string"]).columns:
        cleaned[column] = cleaned[column].map(
            lambda value: value.strip() if isinstance(value, str) else value
        )
        cleaned[column] = cleaned[column].replace("", pd.NA)

    for column in NUMERIC_COLUMNS.intersection(cleaned.columns):
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    if {"available_on_survey_day", "shortage_in_last_month"}.issubset(cleaned.columns):
        cleaned["availability_state"] = [
            classify_availability(available, shortage)
            for available, shortage in zip(
                cleaned["available_on_survey_day"],
                cleaned["shortage_in_last_month"],
            )
        ]

    rows_before = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    summary = {
        "rows_before": rows_before,
        "rows_after": len(cleaned),
        "duplicates_removed": rows_before - len(cleaned),
        "columns_renamed": sum(
            original != normalized
            for original, normalized in zip(original_columns, cleaned.columns)
        ),
    }
    return cleaned, summary


def validate_dashboard_columns(data: pd.DataFrame) -> None:
    missing = sorted(REQUIRED_COLUMNS.difference(data.columns))
    if missing:
        raise ValueError(
            "The CSV is missing columns required by this dashboard: "
            + ", ".join(missing)
        )


def filter_dashboard_data(
    data: pd.DataFrame,
    *,
    facility_ids: list[object] | None = None,
    blood_groups: list[object] | None = None,
    product_names: list[object] | None = None,
    availability_states: list[object] | None = None,
    years: list[object] | None = None,
    months: list[object] | None = None,
) -> pd.DataFrame:
    """Apply dashboard filters together using the intersection of every selection."""
    filtered = data.copy()
    if "availability_state" not in filtered.columns:
        if {"available_on_survey_day", "shortage_in_last_month"}.issubset(filtered.columns):
            filtered["availability_state"] = [
                classify_availability(available, shortage)
                for available, shortage in zip(
                    filtered["available_on_survey_day"],
                    filtered["shortage_in_last_month"],
                )
            ]
    selections = (
        ("facility_id", facility_ids),
        ("blood_group", blood_groups),
        ("product_name", product_names),
        ("availability_state", availability_states),
        ("year", years),
        ("month", months),
    )

    for column, selected_values in selections:
        if selected_values is None:
            continue
        if column not in filtered.columns:
            raise ValueError(f"Cannot filter dashboard data; missing column: {column}")
        filtered = filtered.loc[filtered[column].isin(selected_values)]

    return filtered


def aggregate_monthly_trends(data: pd.DataFrame) -> pd.DataFrame:
    """Sum monthly indicators across records and return them in date order."""
    required_columns = {"year", "month", *MONTHLY_TREND_COLUMNS}
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot build monthly trends; missing columns: " + ", ".join(missing)
        )

    monthly_data = (
        data.groupby(["year", "month"], as_index=False)[list(MONTHLY_TREND_COLUMNS)]
        .sum(min_count=1)
        .sort_values(["year", "month"])
    )
    monthly_data["period"] = pd.to_datetime(
        dict(year=monthly_data["year"], month=monthly_data["month"], day=1),
        errors="coerce",
    )
    return (
        monthly_data.dropna(subset=["period"])
        .set_index("period")[list(MONTHLY_TREND_COLUMNS)]
        .sort_index()
    )


def build_historical_quantity_history(data: pd.DataFrame) -> pd.DataFrame:
    """Build separate monthly collection and transfusion totals for history review."""
    required_columns = {
        "year",
        "month",
        "units_collected_month",
        "units_transfused",
    }
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot build historical quantities; missing columns: "
            + ", ".join(missing)
        )

    history = data.loc[:, list(required_columns)].copy()
    history["year"] = pd.to_numeric(history["year"], errors="coerce")
    history["month"] = pd.to_numeric(history["month"], errors="coerce")
    history["units_collected_month"] = pd.to_numeric(
        history["units_collected_month"],
        errors="coerce",
    )
    history["units_transfused"] = pd.to_numeric(
        history["units_transfused"],
        errors="coerce",
    )
    history.loc[history["units_collected_month"] < 0, "units_collected_month"] = pd.NA
    history.loc[history["units_transfused"] < 0, "units_transfused"] = pd.NA
    history = history.dropna(
        subset=["units_collected_month", "units_transfused"],
        how="all",
    )

    valid_period = history["year"].between(1, 9999) & history["month"].between(1, 12)
    history = history.loc[valid_period]
    history["period"] = pd.to_datetime(
        dict(
            year=history["year"].astype("int64"),
            month=history["month"].astype("int64"),
            day=1,
        ),
        errors="coerce",
    )

    return (
        history.dropna(subset=["period"])
        .groupby("period", as_index=False)
        .agg(
            units_collected_month=("units_collected_month", "sum"),
            units_transfused=("units_transfused", "sum"),
        )
        .sort_values("period")
        .reset_index(drop=True)
    )


def profile_data(data: pd.DataFrame) -> pd.DataFrame:
    """Return a compact per-column inspection table."""
    return pd.DataFrame(
        {
            "column": data.columns,
            "dtype": [str(dtype) for dtype in data.dtypes],
            "missing": data.isna().sum().to_numpy(),
            "missing_%": (data.isna().mean() * 100).round(2).to_numpy(),
            "unique_values": data.nunique(dropna=False).to_numpy(),
        }
    )
