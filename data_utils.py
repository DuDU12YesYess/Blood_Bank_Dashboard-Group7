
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
DATA_URLS = {
    "national_blood_centre": DATA_URL,
    "district_hospital": (
        "https://huggingface.co/datasets/xyz4013/blood-bank-supply-management/"
        "resolve/main/data/blood_district_hospital_bb.csv"
    ),
    "rural_hospital": (
        "https://huggingface.co/datasets/xyz4013/blood-bank-supply-management/"
        "resolve/main/data/blood_rural_hospital_bb.csv"
    ),
}

REQUIRED_COLUMNS = {
    "facility_id",
    "facility_level",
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
    """Load all facility-level scenarios and combine them for comparison."""
    frames = []
    for facility_level, url in DATA_URLS.items():
        frame = pd.read_csv(url)
        frame["facility_level"] = facility_level
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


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
    facility_levels: list[object] | None = None,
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
        ("facility_level", facility_levels),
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


def build_historical_shortage_trends(
    data: pd.DataFrame,
    period_granularity: str = "Month",
) -> pd.DataFrame:
    """Aggregate shortage-report occurrences and reported shortage days by period."""
    required_columns = {"year", "month", "shortage_in_last_month"}
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot build historical shortage trends; missing columns: "
            + ", ".join(missing)
        )
    if period_granularity not in {"Month", "Quarter", "Year"}:
        raise ValueError("Period granularity must be Month, Quarter, or Year.")

    shortages = data.loc[
        :, ["year", "month", "shortage_in_last_month"]
    ].copy()
    if "shortage_days_last_month" in data.columns:
        shortages["shortage_days_last_month"] = data["shortage_days_last_month"]
    else:
        shortages["shortage_days_last_month"] = pd.NA

    for column in (
        "year",
        "month",
        "shortage_in_last_month",
        "shortage_days_last_month",
    ):
        shortages[column] = pd.to_numeric(shortages[column], errors="coerce")

    shortages.loc[
        ~shortages["shortage_in_last_month"].isin([0, 1]),
        "shortage_in_last_month",
    ] = pd.NA
    shortages.loc[shortages["shortage_days_last_month"] < 0, "shortage_days_last_month"] = pd.NA
    shortages["shortage_occurrences"] = shortages["shortage_in_last_month"].replace(
        {0: 0, 1: 1}
    )
    shortages["period"] = pd.to_datetime(
        dict(
            year=shortages["year"],
            month=shortages["month"],
            day=1,
        ),
        errors="coerce",
    )
    shortages = shortages.dropna(subset=["period"])

    if period_granularity == "Quarter":
        quarter_month = ((shortages["period"].dt.month - 1) // 3) * 3 + 1
        shortages["period"] = pd.to_datetime(
            dict(
                year=shortages["period"].dt.year,
                month=quarter_month,
                day=1,
            )
        )
    elif period_granularity == "Year":
        shortages["period"] = pd.to_datetime(
            dict(
                year=shortages["period"].dt.year,
                month=1,
                day=1,
            )
        )

    trends = (
        shortages.groupby("period")
        .agg(
            shortage_occurrences=(
                "shortage_occurrences",
                lambda values: values.sum(min_count=1),
            ),
            shortage_days=(
                "shortage_days_last_month",
                lambda values: values.sum(min_count=1),
            ),
        )
        .sort_index()
        .reset_index()
    )
    trends["shortage_occurrences"] = trends["shortage_occurrences"].astype("Int64")
    return trends


def aggregate_wastage_comparison(
    data: pd.DataFrame,
    period_granularity: str = "Month",
) -> pd.DataFrame:
    """Compare expired and TTI-discarded units by month, quarter, or year."""
    required_columns = {"year", "month", "units_expired"}
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot compare blood wastage; missing columns: " + ", ".join(missing)
        )
    if period_granularity not in {"Month", "Quarter", "Year"}:
        raise ValueError(
            "Period granularity must be Month, Quarter, or Year."
        )

    comparison = data.loc[:, ["year", "month", "units_expired"]].copy()
    if "units_discarded_tti" in data.columns:
        comparison["units_discarded_tti"] = data["units_discarded_tti"]
    else:
        comparison["units_discarded_tti"] = pd.NA

    for column in ("year", "month", "units_expired", "units_discarded_tti"):
        comparison[column] = pd.to_numeric(comparison[column], errors="coerce")

    comparison["period"] = pd.to_datetime(
        dict(
            year=comparison["year"],
            month=comparison["month"],
            day=1,
        ),
        errors="coerce",
    )
    comparison = comparison.dropna(subset=["period"])

    if period_granularity == "Quarter":
        period_month = ((comparison["period"].dt.month - 1) // 3) * 3 + 1
        comparison["period"] = pd.to_datetime(
            dict(
                year=comparison["period"].dt.year,
                month=period_month,
                day=1,
            )
        )
    elif period_granularity == "Year":
        comparison["period"] = pd.to_datetime(
            dict(
                year=comparison["period"].dt.year,
                month=1,
                day=1,
            )
        )

    return (
        comparison.groupby("period", as_index=False)[
            ["units_expired", "units_discarded_tti"]
        ]
        .sum(min_count=1)
        .sort_values("period")
        .reset_index(drop=True)
    )


def build_historical_wastage_trends(
    data: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build monthly expired-unit trends and rank facilities by total wastage."""
    required_columns = {
        "year",
        "month",
        "blood_group",
        "facility_id",
        "units_expired",
    }
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot build historical wastage trends; missing columns: "
            + ", ".join(missing)
        )

    wastage = data.loc[
        :, ["year", "month", "blood_group", "facility_id", "units_expired"]
    ].copy()
    for column in ("year", "month", "units_expired"):
        wastage[column] = pd.to_numeric(wastage[column], errors="coerce")

    wastage["period"] = pd.to_datetime(
        dict(
            year=wastage["year"],
            month=wastage["month"],
            day=1,
        ),
        errors="coerce",
    )
    wastage = wastage.dropna(subset=["period"])

    group_trends = (
        wastage.groupby(
            ["period", "blood_group"],
            as_index=False,
            dropna=True,
        )["units_expired"]
        .sum(min_count=1)
        .sort_values(["period", "blood_group"])
        .reset_index(drop=True)
    )
    facility_trends = (
        wastage.groupby(
            ["period", "facility_id"],
            as_index=False,
            dropna=True,
        )["units_expired"]
        .sum(min_count=1)
        .sort_values(["period", "facility_id"])
        .reset_index(drop=True)
    )
    facility_ranking = (
        facility_trends.groupby("facility_id", as_index=False)["units_expired"]
        .sum(min_count=1)
        .dropna(subset=["units_expired"])
        .sort_values(
            ["units_expired", "facility_id"],
            ascending=[False, True],
        )
        .reset_index(drop=True)
    )
    facility_ranking.insert(0, "rank", range(1, len(facility_ranking) + 1))
    return group_trends, facility_trends, facility_ranking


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


def _build_monthly_demand_forecast(
    data: pd.DataFrame,
    breakdown_column: str,
    forecast_horizon: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate demand and forecast each breakdown value from last year's months."""
    required_columns = {
        "year",
        "month",
        breakdown_column,
        "units_requested_month",
    }
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot forecast monthly demand; missing columns: "
            + ", ".join(missing)
        )
    if forecast_horizon < 1:
        raise ValueError("Forecast horizon must be at least one month.")

    history = data.loc[
        :, ["year", "month", breakdown_column, "units_requested_month"]
    ].copy()
    for column in ("year", "month", "units_requested_month"):
        history[column] = pd.to_numeric(history[column], errors="coerce")
    history.loc[history["units_requested_month"] < 0, "units_requested_month"] = pd.NA
    history["period"] = pd.to_datetime(
        dict(
            year=history["year"],
            month=history["month"],
            day=1,
        ),
        errors="coerce",
    )
    history = history.dropna(
        subset=["period", breakdown_column, "units_requested_month"]
    )

    monthly_history = (
        history.groupby(
            ["period", breakdown_column],
            as_index=False,
            dropna=True,
        )["units_requested_month"]
        .sum(min_count=1)
        .sort_values(["period", breakdown_column])
        .reset_index(drop=True)
    )
    forecast_columns = [
        "period",
        breakdown_column,
        "forecast_units",
        "reference_period",
    ]
    if monthly_history.empty:
        return monthly_history, pd.DataFrame(columns=forecast_columns)

    latest_period = monthly_history["period"].max()
    future_periods = pd.date_range(
        start=latest_period + pd.offsets.MonthBegin(1),
        periods=forecast_horizon,
        freq="MS",
    )
    forecast_grid = pd.MultiIndex.from_product(
        [
            monthly_history[breakdown_column].drop_duplicates(),
            future_periods,
        ],
        names=[breakdown_column, "period"],
    ).to_frame(index=False)
    forecast_grid["reference_period"] = (
        forecast_grid["period"] - pd.DateOffset(years=1)
    )

    forecasts = forecast_grid.merge(
        monthly_history.rename(
            columns={
                "period": "reference_period",
                "units_requested_month": "forecast_units",
            }
        ),
        on=["reference_period", breakdown_column],
        how="left",
    )
    forecasts = (
        forecasts.dropna(subset=["forecast_units"])
        .sort_values(["period", breakdown_column])
        .reset_index(drop=True)
    )
    return monthly_history, forecasts[forecast_columns]


def build_monthly_demand_forecast(
    data: pd.DataFrame,
    forecast_horizon: int = 3,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Forecast monthly demand by blood group from last year's months."""
    return _build_monthly_demand_forecast(
        data,
        breakdown_column="blood_group",
        forecast_horizon=forecast_horizon,
    )


def build_monthly_facility_demand_forecast(
    data: pd.DataFrame,
    forecast_horizon: int = 3,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Forecast monthly demand by facility level from last year's months."""
    return _build_monthly_demand_forecast(
        data,
        breakdown_column="facility_level",
        forecast_horizon=forecast_horizon,
    )


def build_monthly_product_demand_forecast(
    data: pd.DataFrame,
    forecast_horizon: int = 3,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Forecast monthly demand by blood product from last year's months."""
    return _build_monthly_demand_forecast(
        data,
        breakdown_column="product_name",
        forecast_horizon=forecast_horizon,
    )


def build_shortage_risk_levels(
    data: pd.DataFrame,
    demand_forecast: pd.DataFrame,
    *,
    breakdown_column: str,
) -> pd.DataFrame:
    """Compare forecast demand with seasonal supply for one inventory dimension."""
    if breakdown_column not in {"blood_group", "product_name"}:
        raise ValueError(
            "Shortage risk breakdown must be 'blood_group' or 'product_name'."
        )

    required_data_columns = {
        "year",
        "month",
        breakdown_column,
        "units_collected_month",
        "shortage_in_last_month",
    }
    required_forecast_columns = {
        "period",
        breakdown_column,
        "forecast_units",
        "reference_period",
    }
    missing = sorted(
        required_data_columns.difference(data.columns)
        | required_forecast_columns.difference(demand_forecast.columns)
    )
    if missing:
        raise ValueError(
            "Cannot build shortage risk levels; missing columns: "
            + ", ".join(missing)
        )

    alert_columns = [
        breakdown_column,
        "forecast_months",
        "forecast_demand_units",
        "estimated_supply_units",
        "supply_months_available",
        "projected_shortage_units",
        "supply_coverage_pct",
        "historical_shortage_records",
        "historical_shortage_rate_pct",
        "status",
        "severity",
    ]
    if demand_forecast.empty:
        return pd.DataFrame(columns=alert_columns)

    records = data.loc[
        :,
        [
            "year",
            "month",
            breakdown_column,
            "units_collected_month",
            "shortage_in_last_month",
        ],
    ].copy()
    records["year"] = pd.to_numeric(records["year"], errors="coerce")
    records["month"] = pd.to_numeric(records["month"], errors="coerce")
    records["units_collected_month"] = pd.to_numeric(
        records["units_collected_month"],
        errors="coerce",
    )
    records["shortage_in_last_month"] = pd.to_numeric(
        records["shortage_in_last_month"],
        errors="coerce",
    )
    records.loc[records["units_collected_month"] < 0, "units_collected_month"] = pd.NA
    records.loc[
        ~records["shortage_in_last_month"].isin([0, 1]),
        "shortage_in_last_month",
    ] = pd.NA
    records["period"] = pd.to_datetime(
        dict(
            year=records["year"],
            month=records["month"],
            day=1,
        ),
        errors="coerce",
    )
    records = records.dropna(subset=["period", breakdown_column])

    supply_history = (
        records.groupby(["period", breakdown_column])["units_collected_month"]
        .sum(min_count=1)
        .rename("estimated_supply_units")
        .reset_index()
    )
    supply_forecast = demand_forecast.loc[
        :, ["period", breakdown_column, "reference_period", "forecast_units"]
    ].merge(
        supply_history.rename(columns={"period": "reference_period"}),
        on=["reference_period", breakdown_column],
        how="left",
    )

    first_forecast_period = demand_forecast["period"].min()
    history_start = first_forecast_period - pd.DateOffset(months=12)
    recent_history = records.loc[
        records["period"].ge(history_start)
        & records["period"].lt(first_forecast_period)
    ]
    shortage_history = recent_history.dropna(
        subset=["shortage_in_last_month"]
    ).groupby(breakdown_column).agg(
        historical_shortage_records=("shortage_in_last_month", "count"),
        historical_shortage_rate_pct=(
            "shortage_in_last_month",
            lambda values: values.mean() * 100,
        ),
    )

    alerts = (
        demand_forecast.groupby(breakdown_column)
        .agg(
            forecast_months=("period", "nunique"),
            forecast_demand_units=("forecast_units", "sum"),
        )
        .join(
            supply_forecast.groupby(breakdown_column).agg(
                supply_months_available=("estimated_supply_units", "count"),
                estimated_supply_units=(
                    "estimated_supply_units",
                    lambda values: values.sum(min_count=1),
                ),
            )
        )
        .join(shortage_history, how="left")
    )
    alerts["estimated_supply_units"] = alerts["estimated_supply_units"].where(
        alerts["supply_months_available"].eq(alerts["forecast_months"])
    )
    alerts["projected_shortage_units"] = (
        alerts["forecast_demand_units"] - alerts["estimated_supply_units"]
    ).clip(lower=0)
    alerts["supply_coverage_pct"] = (
        alerts["estimated_supply_units"]
        .div(alerts["forecast_demand_units"])
        .mul(100)
        .where(alerts["forecast_demand_units"] > 0)
    )
    alerts["historical_shortage_records"] = alerts[
        "historical_shortage_records"
    ].astype("Int64")

    def classify_alert(row: pd.Series) -> tuple[str, str]:
        if pd.isna(row["estimated_supply_units"]):
            return "Review supply estimate", "Insufficient data"

        forecast_demand = row["forecast_demand_units"]
        coverage = (
            row["estimated_supply_units"] / forecast_demand * 100
            if forecast_demand > 0
            else 100
        )
        shortage_rate = (
            row["historical_shortage_rate_pct"]
            if pd.notna(row["historical_shortage_rate_pct"])
            else 0
        )
        if coverage < 80 or shortage_rate >= 50:
            return "Potential shortage", "Critical"
        if coverage < 100 or shortage_rate >= 25:
            return "Potential shortage", "High"
        if coverage < 110 or shortage_rate > 0:
            return "Potential shortage", "Watch"
        return "No projected shortage", "Adequate"

    classifications = alerts.apply(classify_alert, axis=1)
    alerts["status"] = classifications.map(lambda result: result[0])
    alerts["severity"] = classifications.map(lambda result: result[1])
    return (
        alerts.reset_index()
        .reindex(columns=alert_columns)
        .sort_values(breakdown_column)
        .reset_index(drop=True)
    )


def build_blood_group_shortage_alerts(
    data: pd.DataFrame,
    demand_forecast: pd.DataFrame,
) -> pd.DataFrame:
    """Build shortage alerts grouped by blood group."""
    return build_shortage_risk_levels(
        data,
        demand_forecast,
        breakdown_column="blood_group",
    )


def build_blood_product_shortage_alerts(
    data: pd.DataFrame,
    demand_forecast: pd.DataFrame,
) -> pd.DataFrame:
    """Build shortage alerts grouped by blood product."""
    return build_shortage_risk_levels(
        data,
        demand_forecast,
        breakdown_column="product_name",
    )


def build_blood_collection_recommendations(
    shortage_alerts: pd.DataFrame,
) -> pd.DataFrame:
    """Recommend collection quantities to cover forecast demand not met by supply."""
    required_columns = {
        "blood_group",
        "forecast_demand_units",
        "estimated_supply_units",
    }
    missing = sorted(required_columns.difference(shortage_alerts.columns))
    if missing:
        raise ValueError(
            "Cannot recommend blood collection quantities; missing columns: "
            + ", ".join(missing)
        )

    recommendation_columns = [
        "blood_group",
        "forecast_demand_units",
        "estimated_supply_units",
        "recommended_collection_units",
        "planning_guidance",
    ]
    recommendations = shortage_alerts.loc[
        :, ["blood_group", "forecast_demand_units", "estimated_supply_units"]
    ].copy()
    recommendations["forecast_demand_units"] = pd.to_numeric(
        recommendations["forecast_demand_units"],
        errors="coerce",
    )
    recommendations["estimated_supply_units"] = pd.to_numeric(
        recommendations["estimated_supply_units"],
        errors="coerce",
    )
    recommendations["recommended_collection_units"] = (
        recommendations["forecast_demand_units"]
        - recommendations["estimated_supply_units"]
    ).clip(lower=0)
    recommendations["planning_guidance"] = recommendations.apply(
        lambda row: (
            "Review supply estimate"
            if pd.isna(row["forecast_demand_units"])
            or pd.isna(row["estimated_supply_units"])
            else (
                "Collect the recommended quantity"
                if row["recommended_collection_units"] > 0
                else "No additional collection indicated"
            )
        ),
        axis=1,
    )
    return (
        recommendations.reindex(columns=recommendation_columns)
        .sort_values(
            ["recommended_collection_units", "blood_group"],
            ascending=[False, True],
            na_position="last",
        )
        .reset_index(drop=True)
    )


def build_facility_collection_recommendations(
    data: pd.DataFrame,
    demand_forecast: pd.DataFrame,
) -> pd.DataFrame:
    """Recommend collection quantities by facility level for a forecast horizon."""
    required_data_columns = {
        "year",
        "month",
        "facility_level",
        "units_collected_month",
    }
    required_forecast_columns = {
        "period",
        "reference_period",
        "facility_level",
        "forecast_units",
    }
    missing = sorted(
        required_data_columns.difference(data.columns)
        | required_forecast_columns.difference(demand_forecast.columns)
    )
    if missing:
        raise ValueError(
            "Cannot recommend facility-level collection quantities; missing columns: "
            + ", ".join(missing)
        )

    recommendation_columns = [
        "facility_level",
        "forecast_months",
        "supply_months_available",
        "forecast_demand_units",
        "estimated_supply_units",
        "supply_coverage_pct",
        "recommended_collection_units",
        "planning_guidance",
    ]
    if demand_forecast.empty:
        return pd.DataFrame(columns=recommendation_columns)

    supply_history = data.loc[
        :, ["year", "month", "facility_level", "units_collected_month"]
    ].copy()
    for column in ("year", "month", "units_collected_month"):
        supply_history[column] = pd.to_numeric(
            supply_history[column],
            errors="coerce",
        )
    supply_history.loc[
        supply_history["units_collected_month"] < 0,
        "units_collected_month",
    ] = pd.NA
    supply_history["period"] = pd.to_datetime(
        dict(
            year=supply_history["year"],
            month=supply_history["month"],
            day=1,
        ),
        errors="coerce",
    )
    supply_history = supply_history.dropna(subset=["period", "facility_level"])
    supply_history = (
        supply_history.groupby(["period", "facility_level"])[
            "units_collected_month"
        ]
        .sum(min_count=1)
        .rename("estimated_supply_units")
        .reset_index()
    )

    forecasts = demand_forecast.loc[
        :, ["period", "reference_period", "facility_level", "forecast_units"]
    ].copy()
    forecasts["period"] = pd.to_datetime(forecasts["period"], errors="coerce")
    forecasts["reference_period"] = pd.to_datetime(
        forecasts["reference_period"],
        errors="coerce",
    )
    forecasts["forecast_units"] = pd.to_numeric(
        forecasts["forecast_units"],
        errors="coerce",
    )
    forecasts.loc[forecasts["forecast_units"] < 0, "forecast_units"] = pd.NA
    forecasts = forecasts.dropna(
        subset=["period", "reference_period", "facility_level", "forecast_units"]
    )
    if forecasts.empty:
        return pd.DataFrame(columns=recommendation_columns)

    monthly_estimates = forecasts.merge(
        supply_history.rename(columns={"period": "reference_period"}),
        on=["reference_period", "facility_level"],
        how="left",
    )
    recommendations = (
        monthly_estimates.groupby("facility_level", as_index=False)
        .agg(
            forecast_months=("period", "nunique"),
            supply_months_available=("estimated_supply_units", "count"),
            forecast_demand_units=(
                "forecast_units",
                lambda values: values.sum(min_count=1),
            ),
            estimated_supply_units=(
                "estimated_supply_units",
                lambda values: values.sum(min_count=1),
            ),
        )
        .reindex(
            columns=[
                "facility_level",
                "forecast_months",
                "supply_months_available",
                "forecast_demand_units",
                "estimated_supply_units",
            ]
        )
    )
    recommendations["estimated_supply_units"] = recommendations[
        "estimated_supply_units"
    ].where(
        recommendations["supply_months_available"].eq(
            recommendations["forecast_months"]
        )
    )
    recommendations["recommended_collection_units"] = (
        recommendations["forecast_demand_units"]
        - recommendations["estimated_supply_units"]
    ).clip(lower=0)
    recommendations["supply_coverage_pct"] = (
        recommendations["estimated_supply_units"]
        .div(recommendations["forecast_demand_units"])
        .mul(100)
        .where(recommendations["forecast_demand_units"] > 0)
    )
    recommendations["planning_guidance"] = recommendations.apply(
        lambda row: (
            "Review supply estimate"
            if pd.isna(row["estimated_supply_units"])
            else (
                "Collect the recommended quantity"
                if row["recommended_collection_units"] > 0
                else "No additional collection indicated"
            )
        ),
        axis=1,
    )
    facility_order = {
        "national_blood_centre": 0,
        "district_hospital": 1,
        "rural_hospital": 2,
    }
    recommendations["_facility_order"] = recommendations["facility_level"].map(
        facility_order
    ).fillna(len(facility_order))
    return (
        recommendations.sort_values(
            [
                "recommended_collection_units",
                "_facility_order",
                "facility_level",
            ],
            ascending=[False, True, True],
            na_position="last",
        )
        .reindex(columns=recommendation_columns)
        .reset_index(drop=True)
    )


def build_blood_collection_priorities(
    shortage_alerts: pd.DataFrame,
) -> pd.DataFrame:
    """Rank collection recommendations by shortage severity and forecast gap."""
    if "severity" not in shortage_alerts.columns:
        raise ValueError(
            "Cannot prioritize blood collection; missing columns: severity"
        )

    priority_labels = {
        "Critical": "P1 - Immediate",
        "High": "P2 - High",
        "Watch": "P3 - Monitor",
        "Adequate": "P4 - Routine",
        "Insufficient data": "Review supply data",
    }
    priority_order = {
        severity: order for order, severity in enumerate(priority_labels)
    }
    recommendations = build_blood_collection_recommendations(shortage_alerts)
    priorities = recommendations.merge(
        shortage_alerts.loc[:, ["blood_group", "severity"]],
        on="blood_group",
        how="left",
        validate="one_to_one",
    )
    priorities["severity"] = priorities["severity"].where(
        priorities["severity"].isin(priority_order),
        "Insufficient data",
    )
    priorities["collection_priority"] = priorities["severity"].map(priority_labels)
    priorities["_priority_order"] = priorities["severity"].map(priority_order)

    columns = [
        "blood_group",
        "collection_priority",
        "severity",
        "forecast_demand_units",
        "estimated_supply_units",
        "recommended_collection_units",
        "planning_guidance",
    ]
    return (
        priorities.sort_values(
            [
                "_priority_order",
                "recommended_collection_units",
                "blood_group",
            ],
            ascending=[True, False, True],
            na_position="last",
        )
        .reindex(columns=columns)
        .reset_index(drop=True)
    )


def build_demand_supply_comparison(
    data: pd.DataFrame,
    demand_forecast: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build monthly totals and group alerts for comparable demand and supply."""
    alerts = build_blood_group_shortage_alerts(data, demand_forecast)
    chart_columns = ["Forecast demand", "Estimated supply"]
    empty_chart = pd.DataFrame(
        columns=chart_columns,
        index=pd.DatetimeIndex([], name="period"),
    )
    if alerts.empty:
        return empty_chart, alerts

    comparable_groups = alerts.loc[
        alerts["estimated_supply_units"].notna(),
        "blood_group",
    ]
    if comparable_groups.empty:
        return empty_chart, alerts

    supply = data.loc[
        :,
        ["year", "month", "blood_group", "units_collected_month"],
    ].copy()
    supply["year"] = pd.to_numeric(supply["year"], errors="coerce")
    supply["month"] = pd.to_numeric(supply["month"], errors="coerce")
    supply["units_collected_month"] = pd.to_numeric(
        supply["units_collected_month"],
        errors="coerce",
    )
    supply.loc[supply["units_collected_month"] < 0, "units_collected_month"] = pd.NA
    supply["period"] = pd.to_datetime(
        dict(year=supply["year"], month=supply["month"], day=1),
        errors="coerce",
    )
    supply_history = (
        supply.dropna(subset=["period", "blood_group"])
        .groupby(["period", "blood_group"])["units_collected_month"]
        .sum(min_count=1)
        .rename("estimated_supply_units")
        .reset_index()
    )
    monthly_comparison = demand_forecast.loc[
        :, ["period", "blood_group", "forecast_units", "reference_period"]
    ].merge(
        supply_history.rename(columns={"period": "reference_period"}),
        on=["reference_period", "blood_group"],
        how="left",
    )
    monthly_comparison = monthly_comparison.loc[
        monthly_comparison["blood_group"].isin(comparable_groups)
    ]
    chart_data = (
        monthly_comparison.groupby("period")
        .agg(
            **{
                chart_columns[0]: ("forecast_units", "sum"),
                chart_columns[1]: ("estimated_supply_units", "sum"),
            }
        )
        .sort_index()
    )
    chart_data.index.name = "period"
    return chart_data, alerts


def build_monthly_demand_comparison(
    demand_history: pd.DataFrame,
    demand_forecast: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare forecast demand with the trailing 12-month historical baseline."""
    history_columns = {"period", "blood_group", "units_requested_month"}
    forecast_columns = {"period", "blood_group", "forecast_units"}
    missing_history = sorted(history_columns.difference(demand_history.columns))
    missing_forecast = sorted(forecast_columns.difference(demand_forecast.columns))
    if missing_history or missing_forecast:
        missing = sorted(set(missing_history + missing_forecast))
        raise ValueError(
            "Cannot compare monthly demand; missing columns: " + ", ".join(missing)
        )

    chart_columns = ["Historical demand", "Forecast demand"]
    summary_columns = [
        "blood_group",
        "historical_months",
        "historical_average_monthly_units",
        "forecast_months",
        "forecast_units",
        "baseline_units",
        "change_units",
        "change_pct",
    ]
    if demand_forecast.empty:
        return (
            pd.DataFrame(columns=chart_columns, index=pd.DatetimeIndex([], name="period")),
            pd.DataFrame(columns=summary_columns),
        )

    first_forecast_period = demand_forecast["period"].min()
    window_start = first_forecast_period - pd.DateOffset(months=12)
    comparison_history = demand_history.loc[
        demand_history["period"].ge(window_start)
        & demand_history["period"].lt(first_forecast_period)
    ]

    historical_monthly = (
        comparison_history.groupby("period")["units_requested_month"]
        .sum(min_count=1)
        .rename(chart_columns[0])
    )
    forecast_monthly = (
        demand_forecast.groupby("period")["forecast_units"]
        .sum(min_count=1)
        .rename(chart_columns[1])
    )
    chart_data = pd.concat([historical_monthly, forecast_monthly], axis=1).sort_index()
    chart_data.index.name = "period"

    historical_summary = (
        comparison_history.groupby("blood_group")
        .agg(
            historical_months=("period", "nunique"),
            historical_units=("units_requested_month", "sum"),
        )
    )
    historical_summary["historical_average_monthly_units"] = (
        historical_summary["historical_units"]
        / historical_summary["historical_months"]
    )
    forecast_summary = (
        demand_forecast.groupby("blood_group")
        .agg(
            forecast_months=("period", "nunique"),
            forecast_units=("forecast_units", "sum"),
        )
    )
    summary = forecast_summary.join(historical_summary, how="left")
    summary["historical_months"] = summary["historical_months"].astype("Int64")
    summary["baseline_units"] = (
        summary["historical_average_monthly_units"] * summary["forecast_months"]
    )
    summary["change_units"] = summary["forecast_units"] - summary["baseline_units"]
    summary["change_pct"] = (
        summary["change_units"] / summary["baseline_units"] * 100
    ).where(summary["baseline_units"] > 0)
    summary = (
        summary.reset_index()
        .reindex(columns=summary_columns)
        .sort_values("blood_group")
        .reset_index(drop=True)
    )
    return chart_data, summary


def build_facility_level_comparison(data: pd.DataFrame) -> pd.DataFrame:
    """Summarize and compare blood supply indicators by facility level."""
    required_columns = {
        "facility_level",
        "facility_id",
        "units_collected_month",
        "units_requested_month",
        "units_transfused",
        "units_expired",
        "available_on_survey_day",
        "shortage_in_last_month",
    }
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot compare facility levels; missing columns: "
            + ", ".join(missing)
        )

    comparison = data.loc[:, list(required_columns)].copy()
    numeric_columns = required_columns.difference(
        {"facility_level", "facility_id"}
    )
    for column in numeric_columns:
        comparison[column] = pd.to_numeric(comparison[column], errors="coerce")

    summary = (
        comparison.groupby("facility_level", as_index=False)
        .agg(
            facilities=("facility_id", "nunique"),
            records=("facility_id", "size"),
            units_collected=("units_collected_month", "sum"),
            units_requested=("units_requested_month", "sum"),
            units_transfused=("units_transfused", "sum"),
            units_expired=("units_expired", "sum"),
            available_rate=("available_on_survey_day", "mean"),
            shortage_rate=("shortage_in_last_month", "mean"),
        )
        .sort_values("facility_level")
        .reset_index(drop=True)
    )

    summary["available_rate"] = (summary["available_rate"] * 100).round(1)
    summary["shortage_rate"] = (summary["shortage_rate"] * 100).round(1)
    summary["demand_fulfillment_pct"] = (
        summary["units_transfused"].div(summary["units_requested"])
        .mul(100)
        .where(summary["units_requested"].ne(0))
        .fillna(0)
        .round(1)
    )

    level_order = [
        "national_blood_centre",
        "district_hospital",
        "rural_hospital",
    ]
    summary["facility_level"] = pd.Categorical(
        summary["facility_level"],
        categories=level_order,
        ordered=True,
    )
    summary = summary.sort_values("facility_level")
    summary["facility_level"] = summary["facility_level"].astype(str)

    if "national_blood_centre" in summary["facility_level"].values:
        national = summary.loc[
            summary["facility_level"].eq("national_blood_centre")
        ].iloc[0]
        for column in ("units_collected", "units_requested", "units_transfused"):
            baseline = float(national[column])
            if baseline == 0:
                baseline = pd.NA
            summary[f"{column}_vs_national"] = (
                summary[column].sub(national[column])
                .div(baseline)
                .mul(100)
                .fillna(0)
                .round(1)
            )

    return summary


def build_inventory_summary(data: pd.DataFrame) -> pd.DataFrame:
    """Summarize inventory records by blood group and blood product."""
    required_columns = {
        "year",
        "month",
        "blood_group",
        "product_name",
        "units_collected_month",
        "units_requested_month",
        "units_transfused",
        "units_expired",
        "available_on_survey_day",
        "shortage_in_last_month",
    }
    missing = sorted(required_columns.difference(data.columns))
    if missing:
        raise ValueError(
            "Cannot build inventory summary; missing columns: "
            + ", ".join(missing)
        )

    inventory = data.copy()
    for column in required_columns.difference(
        {"blood_group", "product_name"}
    ):
        inventory[column] = pd.to_numeric(inventory[column], errors="coerce")

    inventory["period"] = pd.to_datetime(
        dict(
            year=pd.to_numeric(inventory["year"], errors="coerce"),
            month=pd.to_numeric(inventory["month"], errors="coerce"),
            day=1,
        ),
        errors="coerce",
    ).dt.strftime("%Y-%m")
    inventory = inventory.dropna(subset=["period"])

    summary = (
        inventory.groupby(
            ["period", "blood_group", "product_name"],
            as_index=False,
            dropna=True,
        )
        .agg(
            records=("blood_group", "size"),
            units_collected=("units_collected_month", "sum"),
            units_requested=("units_requested_month", "sum"),
            units_transfused=("units_transfused", "sum"),
            units_expired=("units_expired", "sum"),
            availability_records=("available_on_survey_day", "sum"),
            shortage_records=("shortage_in_last_month", "sum"),
        )
        .sort_values(["period", "blood_group", "product_name"])
        .reset_index(drop=True)
    )
    summary["availability_rate"] = (
        summary["availability_records"].div(summary["records"]).mul(100).round(1)
    )
    summary["shortage_rate"] = (
        summary["shortage_records"].div(summary["records"]).mul(100).round(1)
    )

    if "availability_state" not in inventory.columns:
        inventory["availability_state"] = [
            classify_availability(available, shortage)
            for available, shortage in zip(
                inventory["available_on_survey_day"],
                inventory["shortage_in_last_month"],
            )
        ]
    state_counts = (
        inventory.groupby(
            ["period", "blood_group", "product_name", "availability_state"],
            as_index=False,
        )
        .size()
        .pivot(
            index=["period", "blood_group", "product_name"],
            columns="availability_state",
            values="size",
        )
        .fillna(0)
        .reset_index()
    )
    summary = summary.merge(
        state_counts,
        on=["period", "blood_group", "product_name"],
        how="left",
    )
    for state in ("Available", "Low stock", "Empty"):
        if state not in summary.columns:
            summary[state] = 0
    return summary


def total_expired_units(data: pd.DataFrame) -> int:
    """Return the total expired units, treating missing or invalid values as zero."""
    if "units_expired" not in data.columns:
        raise ValueError(
            "Cannot calculate expired units; missing column: units_expired"
        )
    return int(pd.to_numeric(data["units_expired"], errors="coerce").sum())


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
