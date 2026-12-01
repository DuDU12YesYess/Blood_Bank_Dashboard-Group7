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


def render_staff_dashboard(filtered_data: pd.DataFrame) -> None:
    if filtered_data.empty:
        st.warning("No records match the selected filters.")
        return

    expired_units = total_expired_units(filtered_data)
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
    metric_columns[3].metric("Expired units", f"{expired_units:,}")
    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
    metric_columns[4].metric("Shortage reports", f"{shortage_rate:.1f}%")
    st.caption(f"Snapshot includes {len(filtered_data):,} selected facility records.")

    st.subheader("Historical collection and transfusion trends")
    trend_data = aggregate_monthly_trends(filtered_data)
    if trend_data.empty:
        st.info("No valid year and month values are available for the trend charts.")
    else:
        supply_chart, demand_chart = st.columns(2)
        with supply_chart:
            st.markdown("**Monthly collection and transfusion**")
            st.line_chart(
                trend_data[
                    ["units_collected_month", "units_transfused"]
                ].rename(
                    columns={
                        "units_collected_month": "Units collected",
                        "units_transfused": "Units transfused",
                    }
                )
            )
        with demand_chart:
            st.markdown("**Monthly supply and demand**")
            st.line_chart(
                trend_data[
                    ["units_collected_month", "units_requested_month"]
                ].rename(
                    columns={
                        "units_collected_month": "Units collected",
                        "units_requested_month": "Units requested",
                    }
                )
            )

    availability_counts = filtered_data["availability_state"].value_counts()
    empty_records = int(availability_counts.get("Empty", 0))
    low_stock_records = int(availability_counts.get("Low stock", 0))
    shortage_rate = filtered_data["shortage_in_last_month"].mean() * 100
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
                    },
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
                st.error(
                    f"{empty_records:,} selected product/facility records show no stock."
                )
            elif low_stock_records:
                st.warning(
                    f"{low_stock_records:,} selected product/facility records are low stock."
                )
            elif shortage_rate >= 50:
                st.warning(
                    f"{shortage_rate:.1f}% of selected records report a recent shortage."
                )
            else:
                st.success("No low-stock or empty records in the current selection.")
            if shortage_rate >= 50 and (empty_records or low_stock_records):
                st.warning(
                    f"{shortage_rate:.1f}% of selected records report a recent shortage."
                )
            if expired_units:
                st.warning(
                    f"{expired_units:,} expired units are included in this selection."
                )

    st.subheader("Filtered inventory and availability")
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

def render_manager_dashboard(
    filtered_data: pd.DataFrame,
    data: pd.DataFrame,
    cleaning_summary: dict[str, int],
) -> None:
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
    metric_columns[0].metric("Units requested", f"{requested_units:,}")
    metric_columns[1].metric("Units collected", f"{collected_units:,}")
    metric_columns[2].metric("Units transfused", f"{transfused_units:,}")
    metric_columns[3].metric("Expired units", f"{expired_units:,}")
    metric_columns[4].metric("Shortage reports", f"{shortage_rate:.1f}%")
    st.caption(f"Snapshot includes {len(filtered_data):,} selected facility records.")

    availability_counts = filtered_data["availability_state"].value_counts()
    empty_records = int(availability_counts.get("Empty", 0))
    low_stock_records = int(availability_counts.get("Low stock", 0))
    st.subheader("Supply and demand activity")
    trend_data = aggregate_monthly_trends(filtered_data)
    if trend_data.empty:
        st.info("No valid year and month values are available for the trend charts.")
    else:
        supply_chart, comparison_chart = st.columns(2)
        with supply_chart:
            st.markdown("**Blood supply activity over time**")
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
            supply_demand_trends = trend_data[
                ["units_collected_month", "units_requested_month"]
            ].rename(
                columns={
                    "units_collected_month": "Units collected",
                    "units_requested_month": "Units requested",
                }
            )
            st.line_chart(supply_demand_trends)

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
                    },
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
                st.error(
                    f"{empty_records:,} selected product/facility records show no stock."
                )
            elif low_stock_records:
                st.warning(
                    f"{low_stock_records:,} selected product/facility records are low stock."
                )
            elif shortage_rate >= 50:
                st.warning(
                    f"{shortage_rate:.1f}% of selected records report a recent shortage."
                )
            else:
                st.success("No low-stock or empty records in the current selection.")
            if shortage_rate >= 50 and (empty_records or low_stock_records):
                st.warning(
                    f"{shortage_rate:.1f}% of selected records report a recent shortage."
                )
            if expired_units:
                st.warning(
                    f"{expired_units:,} expired units are included in this selection."
                )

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

    render_demand_planning(filtered_data)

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
