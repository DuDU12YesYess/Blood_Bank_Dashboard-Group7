import pandas as pd
import streamlit as st

from data_utils import build_historical_shortage_trends


def render_supply_chain_dashboard(filtered_data: pd.DataFrame) -> None:
    st.subheader("Historical shortage occurrences and shortage days")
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
