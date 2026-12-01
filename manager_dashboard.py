import pandas as pd
import streamlit as st

from data_utils import (
    aggregate_monthly_trends,
    aggregate_wastage_comparison,
    build_facility_level_comparison,
    build_historical_quantity_history,
    build_historical_wastage_trends,
    build_inventory_summary,
    profile_data,
    total_expired_units,
)
from demand_planning import render_demand_planning

STAFF_SECTIONS = (
    "Summary",
    "Historical collection and transfusion trends",
    "Filtered inventory and availability",
)

MANAGER_SECTIONS = (
    "Summary",
    "Filtered inventory",
    "Facility-level supply comparison",
    "Blood product availability",
    "Historical blood wastage trends",
    "Blood wastage comparison",
    "Monthly blood demand forecast",
    "Historical collection and transfusion quantities",
    "Units requested by blood group",
    "Shortages by product category",
    "Data inspection and cleaning report",
    "Download filtered data",
)


def _render_stock_status(filtered_data: pd.DataFrame) -> None:
    availability_counts = filtered_data["availability_state"].value_counts()
    empty_records = int(availability_counts.get("Empty", 0))
    low_stock_records = int(availability_counts.get("Low stock", 0))
    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
    expired_units = total_expired_units(filtered_data)

    with st.container(border=True):
        st.markdown("#### Stock status")
        status_chart, status_metrics = st.columns([1.2, 1])
        with status_chart:
            st.bar_chart(
                pd.DataFrame(
                    {
                        "Available": [int(availability_counts.get("Available", 0))],
                        "Low stock": [low_stock_records],
                        "Empty": [empty_records],
                    }
                ),
                color=["#1c9b8a", "#e29b43", "#b12a40"],
            )
        with status_metrics:
            availability_columns = st.columns(3)
            availability_columns[0].metric(
                "Available",
                f"{int(availability_counts.get('Available', 0)):,}",
            )
            availability_columns[1].metric("Low stock", f"{low_stock_records:,}")
            availability_columns[2].metric("Empty", f"{empty_records:,}")
            if empty_records:
                st.error(f"{empty_records:,} selected records show no stock.")
            elif low_stock_records:
                st.warning(f"{low_stock_records:,} selected records are low stock.")
            elif shortage_rate >= 50:
                st.warning(f"{shortage_rate:.1f}% report a recent shortage.")
            else:
                st.success("No low-stock or empty records in this selection.")
            if shortage_rate >= 50 and (empty_records or low_stock_records):
                st.warning(f"{shortage_rate:.1f}% report a recent shortage.")
            if expired_units:
                st.warning(f"{expired_units:,} expired units are in this selection.")


def _render_staff_summary(filtered_data: pd.DataFrame) -> None:
    if filtered_data.empty:
        st.warning("No records match the selected filters.")
        return

    metric_columns = st.columns(5)
    metric_columns[0].metric(
        "Units requested",
        f"{int(filtered_data['units_requested_month'].sum()):,}",
    )
    metric_columns[1].metric(
        "Units collected",
        f"{int(filtered_data['units_collected_month'].sum()):,}",
    )
    metric_columns[2].metric(
        "Units transfused",
        f"{int(filtered_data['units_transfused'].sum()):,}",
    )
    metric_columns[3].metric(
        "Expired units",
        f"{total_expired_units(filtered_data):,}",
    )
    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
    metric_columns[4].metric("Shortage reports", f"{shortage_rate:.1f}%")
    st.caption(f"Snapshot includes {len(filtered_data):,} selected facility records.")
    _render_staff_trends(filtered_data)
    _render_stock_status(filtered_data)


def _render_staff_trends(filtered_data: pd.DataFrame) -> None:
    st.subheader("Historical collection and transfusion trends")
    trend_data = aggregate_monthly_trends(filtered_data)
    if trend_data.empty:
        st.info("No valid year and month values are available for the trend charts.")
        return

    supply_chart, demand_chart = st.columns(2)
    with supply_chart:
        st.markdown("**Monthly collection and transfusion**")
        st.line_chart(
            trend_data[["units_collected_month", "units_transfused"]].rename(
                columns={
                    "units_collected_month": "Units collected",
                    "units_transfused": "Units transfused",
                }
            )
        )
    with demand_chart:
        st.markdown("**Monthly supply and demand**")
        st.line_chart(
            trend_data[["units_collected_month", "units_requested_month"]].rename(
                columns={
                    "units_collected_month": "Units collected",
                    "units_requested_month": "Units requested",
                }
            )
        )


def _render_inventory(filtered_data: pd.DataFrame, *, staff_view: bool = False) -> None:
    inventory_summary = build_inventory_summary(filtered_data)
    if inventory_summary.empty:
        st.info("No inventory rows match the selected filters.")
        return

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
    if staff_view:
        return

    chart_data = inventory_summary.groupby(
        ["blood_group", "product_name"],
        as_index=False,
    ).agg(
        Units_collected=("units_collected", "sum"),
        Units_requested=("units_requested", "sum"),
        Units_transfused=("units_transfused", "sum"),
    )
    chart_data["Blood inventory"] = (
        chart_data["blood_group"] + " - " + chart_data["product_name"]
    )
    st.bar_chart(
        chart_data.set_index("Blood inventory")[
            ["Units_collected", "Units_requested", "Units_transfused"]
        ]
    )


def render_staff_dashboard(
    filtered_data: pd.DataFrame,
    selected_section: str = "Summary",
) -> None:
    if selected_section == "Summary":
        _render_staff_summary(filtered_data)
    elif selected_section == "Historical collection and transfusion trends":
        if filtered_data.empty:
            st.warning("No records match the selected filters.")
        else:
            _render_staff_trends(filtered_data)
    elif selected_section == "Filtered inventory and availability":
        if filtered_data.empty:
            st.warning("No records match the selected filters.")
        else:
            _render_inventory(filtered_data, staff_view=True)


def _render_manager_summary(filtered_data: pd.DataFrame) -> None:
    if filtered_data.empty:
        st.warning("No records match the selected filters.")
        st.metric("Expired units", f"{total_expired_units(filtered_data):,}")
        return

    metric_columns = st.columns(5)
    metric_columns[0].metric(
        "Units requested",
        f"{int(filtered_data['units_requested_month'].sum()):,}",
    )
    metric_columns[1].metric(
        "Units collected",
        f"{int(filtered_data['units_collected_month'].sum()):,}",
    )
    metric_columns[2].metric(
        "Units transfused",
        f"{int(filtered_data['units_transfused'].sum()):,}",
    )
    metric_columns[3].metric("Expired units", f"{total_expired_units(filtered_data):,}")
    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
    metric_columns[4].metric("Shortage reports", f"{shortage_rate:.1f}%")
    st.caption(f"Snapshot includes {len(filtered_data):,} selected facility records.")

    st.subheader("Supply and demand activity")
    trend_data = aggregate_monthly_trends(filtered_data)
    if trend_data.empty:
        st.info("No valid year and month values are available for the trend charts.")
    else:
        supply_chart, comparison_chart = st.columns(2)
        with supply_chart:
            st.markdown("**Blood supply activity over time**")
            st.line_chart(
                trend_data[
                    ["units_collected_month", "units_transfused", "units_expired"]
                ].rename(
                    columns={
                        "units_collected_month": "Units collected",
                        "units_transfused": "Units transfused",
                        "units_expired": "Units expired",
                    }
                )
            )
        with comparison_chart:
            st.markdown("**Supply vs. demand over time**")
            st.line_chart(
                trend_data[["units_collected_month", "units_requested_month"]].rename(
                    columns={
                        "units_collected_month": "Units collected",
                        "units_requested_month": "Units requested",
                    }
                )
            )
    _render_stock_status(filtered_data)


def _render_facility_comparison(filtered_data: pd.DataFrame) -> None:
    comparison = build_facility_level_comparison(filtered_data)
    if comparison.empty:
        st.info("No facility-level records are available for comparison.")
        return
    columns = st.columns(len(comparison))
    for position, (_, row) in enumerate(comparison.iterrows()):
        level_name = str(row["facility_level"]).replace("_", " ").title()
        with columns[position]:
            st.metric(
                level_name,
                f"{int(row['units_collected']):,} collected",
                f"{row['units_transfused']:,} transfused",
            )
            st.caption(
                f"{row['facilities']} facilities | {row['available_rate']:.1f}% "
                f"availability | {row['shortage_rate']:.1f}% shortage rate"
            )
    chart = comparison.set_index("facility_level")[
        ["units_collected", "units_requested", "units_transfused", "units_expired"]
    ].rename(
        columns={
            "units_collected": "Collected",
            "units_requested": "Requested",
            "units_transfused": "Transfused",
            "units_expired": "Expired",
        }
    )
    st.bar_chart(chart)
    st.dataframe(
        comparison.rename(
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
        ),
        hide_index=True,
        use_container_width=True,
    )


def _render_historical_wastage(filtered_data: pd.DataFrame) -> None:
    by_group, by_facility, ranking = build_historical_wastage_trends(filtered_data)
    has_group_data = by_group["units_expired"].notna().any()
    has_facility_data = by_facility["units_expired"].notna().any()
    if not has_group_data and not has_facility_data:
        st.info("No historical wastage data is available for the selected filters.")
        return
    group_chart, facility_chart = st.columns(2)
    with group_chart:
        st.markdown("**Monthly expired units by blood group**")
        if has_group_data:
            st.line_chart(
                by_group.pivot(
                    index="period",
                    columns="blood_group",
                    values="units_expired",
                ).sort_index()
            )
        else:
            st.info("No blood-group wastage data is available.")
    with facility_chart:
        st.markdown("**Monthly expired units by facility**")
        if has_facility_data:
            top_ids = ranking.head(10)["facility_id"]
            facility_trends = by_facility.loc[
                by_facility["facility_id"].isin(top_ids)
            ]
            st.caption("Showing the 10 facilities with the highest total wastage.")
            st.line_chart(
                facility_trends.pivot(
                    index="period",
                    columns="facility_id",
                    values="units_expired",
                ).sort_index()
            )
        else:
            st.info("No facility-level wastage data is available.")
    if ranking.empty:
        st.info("No facility-level wastage totals are available for ranking.")
    else:
        st.dataframe(
            ranking.head(10).rename(
                columns={
                    "rank": "Rank",
                    "facility_id": "Facility",
                    "units_expired": "Expired units",
                }
            ),
            hide_index=True,
            use_container_width=True,
        )


def _render_wastage_comparison(filtered_data: pd.DataFrame) -> None:
    granularity = st.selectbox(
        "Compare by time period",
        ("Month", "Quarter", "Year"),
        key="wastage_comparison_period",
    )
    comparison = aggregate_wastage_comparison(
        filtered_data,
        period_granularity=granularity,
    )
    chart = comparison.set_index("period")[
        ["units_expired", "units_discarded_tti"]
    ].rename(
        columns={
            "units_expired": "Expired units",
            "units_discarded_tti": "Discarded units (TTI)",
        }
    )
    if chart.notna().any().any():
        st.line_chart(chart)
        table = comparison.copy()
        if granularity == "Quarter":
            table["period"] = (
                table["period"].dt.to_period("Q").astype(str).str.replace(
                    "Q", " Q", regex=False
                )
            )
        elif granularity == "Year":
            table["period"] = table["period"].dt.year.astype(str)
        else:
            table["period"] = table["period"].dt.strftime("%Y-%m")
        st.dataframe(
            table.rename(
                columns={
                    "period": "Period",
                    "units_expired": "Expired units",
                    "units_discarded_tti": "Discarded units (TTI)",
                }
            ),
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("No expired or discarded quantity data is available for this period.")
    if "units_discarded_tti" not in filtered_data.columns:
        st.info("This dataset does not include TTI-related discarded-unit quantities.")
    elif not comparison["units_discarded_tti"].notna().any():
        st.info("No TTI-related discarded-unit quantities are available for this period.")


def _render_historical_quantities(filtered_data: pd.DataFrame) -> None:
    history = build_historical_quantity_history(filtered_data)
    if history.empty:
        st.info("No valid historical collection or transfusion quantities are available.")
        return
    collection, transfusion = st.columns(2)
    with collection:
        st.metric(
            "Total units collected",
            f"{int(history['units_collected_month'].sum(min_count=1)):,.0f}",
        )
        st.line_chart(
            history.set_index("period")[["units_collected_month"]].rename(
                columns={"units_collected_month": "Units collected"}
            )
        )
    with transfusion:
        st.metric(
            "Total units transfused",
            f"{int(history['units_transfused'].sum(min_count=1)):,.0f}",
        )
        st.line_chart(
            history.set_index("period")[["units_transfused"]].rename(
                columns={"units_transfused": "Units transfused"}
            )
        )
    table = history.copy()
    table["period"] = table["period"].dt.strftime("%Y-%m")
    st.dataframe(
        table.rename(
            columns={
                "period": "Period",
                "units_collected_month": "Units collected",
                "units_transfused": "Units transfused",
            }
        ),
        hide_index=True,
    )


def _render_manager_section(
    section: str,
    filtered_data: pd.DataFrame,
    data: pd.DataFrame,
    cleaning_summary: dict[str, int],
) -> None:
    if filtered_data.empty:
        st.warning("No records match the selected filters.")
        return
    if section == "Filtered inventory":
        st.caption(
            "Inventory quantities filtered by blood group, product, year, and month."
        )
        _render_inventory(filtered_data)
    elif section == "Facility-level supply comparison":
        _render_facility_comparison(filtered_data)
    elif section == "Blood product availability":
        summary = (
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
        st.dataframe(summary, hide_index=True)
    elif section == "Historical blood wastage trends":
        _render_historical_wastage(filtered_data)
    elif section == "Blood wastage comparison":
        _render_wastage_comparison(filtered_data)
    elif section == "Monthly blood demand forecast":
        render_demand_planning(filtered_data)
    elif section == "Historical collection and transfusion quantities":
        _render_historical_quantities(filtered_data)
    elif section == "Units requested by blood group":
        demand = (
            filtered_data.groupby("blood_group")["units_requested_month"]
            .sum()
            .sort_values(ascending=False)
        )
        st.bar_chart(demand)
    elif section == "Shortages by product category":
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
    elif section == "Data inspection and cleaning report":
        st.write(
            f"Rows: {cleaning_summary['rows_before']:,} before cleaning, "
            f"{cleaning_summary['rows_after']:,} after; "
            f"{cleaning_summary['duplicates_removed']:,} duplicates removed; "
            f"{cleaning_summary['columns_renamed']:,} column labels normalized."
        )
        st.subheader("Column profile")
        st.dataframe(profile_data(data), hide_index=True)
        st.subheader("Cleaned data preview")
        st.dataframe(data.head(100), hide_index=True)
    elif section == "Download filtered data":
        st.download_button(
            "Download filtered data",
            data=filtered_data.to_csv(index=False).encode("utf-8"),
            file_name="blood_supply_filtered.csv",
            mime="text/csv",
        )


def render_manager_dashboard(
    filtered_data: pd.DataFrame,
    data: pd.DataFrame,
    cleaning_summary: dict[str, int],
    selected_section: str = "Summary",
) -> None:
    if selected_section == "Summary":
        _render_manager_summary(filtered_data)
    else:
        _render_manager_section(
            selected_section,
            filtered_data,
            data,
            cleaning_summary,
        )
