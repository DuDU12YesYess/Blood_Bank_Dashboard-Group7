##This file contains unit tests for the aggregate_monthly_trends function, which sums records by month and sorts them chronologically. The tests check that the function correctly aggregates data and ignores invalid months.

import unittest

import pandas as pd

from data_utils import (
    aggregate_wastage_comparison,
    aggregate_monthly_trends,
    authenticate_dashboard,
    build_blood_group_shortage_alerts,
    build_blood_product_shortage_alerts,
    build_demand_supply_comparison,
    build_monthly_demand_comparison,
    build_facility_level_comparison,
    build_historical_quantity_history,
    build_historical_shortage_trends,
    build_historical_wastage_trends,
    build_monthly_facility_demand_forecast,
    build_inventory_summary,
    build_monthly_demand_forecast,
    build_monthly_product_demand_forecast,
    classify_availability,
    filter_dashboard_data,
    total_expired_units,
)


class AggregateMonthlyTrendsTests(unittest.TestCase):
    def test_sums_records_by_month_and_sorts_chronologically(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2025, 2024, 2024, 2024],
                "month": [1, 2, 1, 1],
                "units_collected_month": [30, 20, 10, 5],
                "units_requested_month": [28, 18, 9, 4],
                "units_transfused": [25, 15, 8, 3],
                "units_expired": [3, 2, 1, 1],
            }
        )

        trends = aggregate_monthly_trends(data)

        self.assertEqual(
            trends.index.tolist(),
            [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01"), pd.Timestamp("2025-01-01")],
        )
        self.assertEqual(
            trends.loc[pd.Timestamp("2024-01-01")].to_dict(),
            {
                "units_collected_month": 15,
                "units_requested_month": 13,
                "units_transfused": 11,
                "units_expired": 2,
            },
        )

    def test_ignores_invalid_months(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024],
                "month": [1, 13],
                "units_collected_month": [10, 100],
                "units_requested_month": [9, 90],
                "units_transfused": [8, 80],
                "units_expired": [1, 10],
            }
        )

        trends = aggregate_monthly_trends(data)

        self.assertEqual(trends.index.tolist(), [pd.Timestamp("2024-01-01")])
        self.assertEqual(trends["units_collected_month"].tolist(), [10])


class HistoricalQuantityHistoryTests(unittest.TestCase):
    def test_builds_separate_monthly_collection_and_transfusion_totals(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024, 2025],
                "month": [2, 2, 1],
                "units_collected_month": [10, 15, 30],
                "units_transfused": [8, 9, 25],
            }
        )

        history = build_historical_quantity_history(data)

        self.assertEqual(
            history["period"].tolist(),
            [
                pd.Timestamp("2024-02-01"),
                pd.Timestamp("2025-01-01"),
            ],
        )
        self.assertEqual(history["units_collected_month"].tolist(), [25, 30])
        self.assertEqual(history["units_transfused"].tolist(), [17, 25])

    def test_ignores_invalid_period_and_quantity_values(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024, 2024],
                "month": [1, 13, 2],
                "units_collected_month": [10, 100, "invalid"],
                "units_transfused": [8, 80, -5],
            }
        )

        history = build_historical_quantity_history(data)

        self.assertEqual(len(history), 1)
        self.assertEqual(history.iloc[0]["units_collected_month"], 10)
        self.assertEqual(history.iloc[0]["units_transfused"], 8)


class HistoricalShortageTrendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "year": [2024, 2024, 2024, 2024, 2024],
                "month": [1, 1, 2, 2, 3],
                "shortage_in_last_month": [1, 0, 1, 1, 0],
                "shortage_days_last_month": [3, 0, 2, 4, 0],
            }
        )

    def test_sums_shortage_occurrences_and_days_by_month(self) -> None:
        trends = build_historical_shortage_trends(self.data)

        self.assertEqual(
            trends["period"].tolist(),
            pd.to_datetime(
                ["2024-01-01", "2024-02-01", "2024-03-01"]
            ).tolist(),
        )
        self.assertEqual(trends["shortage_occurrences"].tolist(), [1, 2, 0])
        self.assertEqual(trends["shortage_days"].tolist(), [3, 6, 0])

    def test_aggregates_shortage_history_by_quarter_and_year(self) -> None:
        quarterly = build_historical_shortage_trends(
            self.data,
            period_granularity="Quarter",
        )
        yearly = build_historical_shortage_trends(
            self.data,
            period_granularity="Year",
        )

        self.assertEqual(quarterly["period"].tolist(), [pd.Timestamp("2024-01-01")])
        self.assertEqual(quarterly.iloc[0]["shortage_occurrences"], 3)
        self.assertEqual(quarterly.iloc[0]["shortage_days"], 9)
        self.assertEqual(yearly["shortage_occurrences"].tolist(), [3])
        self.assertEqual(yearly["shortage_days"].tolist(), [9])

    def test_invalid_reports_are_ignored_and_missing_days_stay_unavailable(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024, 2024],
                "month": [1, 13, 2],
                "shortage_in_last_month": [1, 1, "invalid"],
            }
        )

        trends = build_historical_shortage_trends(data)

        self.assertEqual(trends["shortage_occurrences"].iloc[0], 1)
        self.assertTrue(pd.isna(trends["shortage_occurrences"].iloc[1]))
        self.assertEqual(len(trends), 2)
        self.assertTrue(trends["shortage_days"].isna().all())

    def test_rejects_unknown_period_granularity_and_missing_shortage_flag(self) -> None:
        with self.assertRaisesRegex(ValueError, "granularity"):
            build_historical_shortage_trends(
                self.data,
                period_granularity="Week",
            )
        with self.assertRaisesRegex(ValueError, "shortage_in_last_month"):
            build_historical_shortage_trends(
                self.data.drop(columns=["shortage_in_last_month"])
            )


class HistoricalWastageTrendTests(unittest.TestCase):
    def test_sidebar_time_filters_limit_the_wastage_trends(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024],
                "month": [1, 2],
                "blood_group": ["O_pos", "O_pos"],
                "facility_id": ["BB_001", "BB_001"],
                "units_expired": [3, 8],
            }
        )
        filtered = filter_dashboard_data(data, years=[2024], months=[2])

        by_group, by_facility, ranking = build_historical_wastage_trends(filtered)

        self.assertEqual(by_group["period"].tolist(), [pd.Timestamp("2024-02-01")])
        self.assertEqual(by_group["units_expired"].tolist(), [8])
        self.assertEqual(by_facility["units_expired"].tolist(), [8])
        self.assertEqual(ranking["units_expired"].tolist(), [8])

    def test_builds_monthly_trends_by_blood_group_and_facility(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2025, 2024, 2024, 2024],
                "month": [1, 2, 1, 1],
                "blood_group": ["O_pos", "A_pos", "O_pos", "O_pos"],
                "facility_id": ["BB_002", "BB_001", "BB_001", "BB_001"],
                "units_expired": [5, 3, 2, 4],
            }
        )

        by_group, by_facility, ranking = build_historical_wastage_trends(data)

        self.assertEqual(
            by_group[["period", "blood_group", "units_expired"]].to_dict("records"),
            [
                {
                    "period": pd.Timestamp("2024-01-01"),
                    "blood_group": "O_pos",
                    "units_expired": 6,
                },
                {
                    "period": pd.Timestamp("2024-02-01"),
                    "blood_group": "A_pos",
                    "units_expired": 3,
                },
                {
                    "period": pd.Timestamp("2025-01-01"),
                    "blood_group": "O_pos",
                    "units_expired": 5,
                },
            ],
        )
        self.assertEqual(
            by_facility[["period", "facility_id", "units_expired"]].to_dict("records"),
            [
                {
                    "period": pd.Timestamp("2024-01-01"),
                    "facility_id": "BB_001",
                    "units_expired": 6,
                },
                {
                    "period": pd.Timestamp("2024-02-01"),
                    "facility_id": "BB_001",
                    "units_expired": 3,
                },
                {
                    "period": pd.Timestamp("2025-01-01"),
                    "facility_id": "BB_002",
                    "units_expired": 5,
                },
            ],
        )
        self.assertEqual(ranking["facility_id"].tolist(), ["BB_001", "BB_002"])
        self.assertEqual(ranking["units_expired"].tolist(), [9, 5])
        self.assertEqual(ranking["rank"].tolist(), [1, 2])

    def test_ignores_invalid_periods_and_preserves_zero_wastage(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024],
                "month": [1, 13],
                "blood_group": ["O_pos", "A_pos"],
                "facility_id": ["BB_001", "BB_002"],
                "units_expired": [0, 7],
            }
        )

        by_group, by_facility, ranking = build_historical_wastage_trends(data)

        self.assertEqual(len(by_group), 1)
        self.assertEqual(len(by_facility), 1)
        self.assertEqual(by_group.iloc[0]["units_expired"], 0)
        self.assertEqual(ranking["facility_id"].tolist(), ["BB_001"])
        self.assertEqual(ranking.iloc[0]["units_expired"], 0)

    def test_returns_empty_trends_when_no_valid_history_exists(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024],
                "month": [13],
                "blood_group": ["O_pos"],
                "facility_id": ["BB_001"],
                "units_expired": [3],
            }
        )

        by_group, by_facility, ranking = build_historical_wastage_trends(data)

        self.assertTrue(by_group.empty)
        self.assertTrue(by_facility.empty)
        self.assertTrue(ranking.empty)

    def test_requires_historical_wastage_columns(self) -> None:
        with self.assertRaisesRegex(ValueError, "units_expired"):
            build_historical_wastage_trends(pd.DataFrame())


class MonthlyDemandForecastTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "year": [2023, 2023, 2023, 2023, 2023, 2024, 2024, 2024],
                "month": [1, 1, 2, 3, 4, 1, 2, 2],
                "facility_id": [
                    "BB_001",
                    "BB_002",
                    "BB_001",
                    "BB_001",
                    "BB_001",
                    "BB_001",
                    "BB_001",
                    "BB_001",
                ],
                "blood_group": [
                    "O_pos",
                    "O_pos",
                    "O_pos",
                    "O_pos",
                    "O_pos",
                    "O_pos",
                    "O_pos",
                    "A_pos",
                ],
                "product_name": [
                    "whole_blood",
                    "whole_blood",
                    "whole_blood",
                    "whole_blood",
                    "whole_blood",
                    "whole_blood",
                    "whole_blood",
                    "packed_RBC",
                ],
                "units_requested_month": [10, 5, 20, 30, 40, 15, 25, 50],
            }
        )

    def test_aggregates_history_and_forecasts_by_blood_group(self) -> None:
        history, forecast = build_monthly_demand_forecast(
            self.data,
            forecast_horizon=2,
        )

        january_history = history.loc[
            history["period"].eq(pd.Timestamp("2023-01-01"))
            & history["blood_group"].eq("O_pos"),
            "units_requested_month",
        ]
        self.assertEqual(january_history.tolist(), [15])
        self.assertEqual(
            forecast[["period", "blood_group", "forecast_units"]].to_dict("records"),
            [
                {
                    "period": pd.Timestamp("2024-03-01"),
                    "blood_group": "O_pos",
                    "forecast_units": 30,
                },
                {
                    "period": pd.Timestamp("2024-04-01"),
                    "blood_group": "O_pos",
                    "forecast_units": 40,
                },
            ],
        )

    def test_selected_blood_groups_and_periods_limit_forecast_history(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            blood_groups=["O_pos"],
            years=[2023, 2024],
        )

        history, forecast = build_monthly_demand_forecast(
            filtered,
            forecast_horizon=2,
        )

        self.assertTrue(history["blood_group"].eq("O_pos").all())
        self.assertEqual(forecast["forecast_units"].tolist(), [30, 40])

    def test_builds_monthly_product_forecast(self) -> None:
        history, forecast = build_monthly_product_demand_forecast(
            self.data,
            forecast_horizon=2,
        )

        self.assertIn("product_name", history.columns)
        self.assertEqual(
            forecast[["period", "product_name", "forecast_units"]].to_dict("records"),
            [
                {
                    "period": pd.Timestamp("2024-03-01"),
                    "product_name": "whole_blood",
                    "forecast_units": 30,
                },
                {
                    "period": pd.Timestamp("2024-04-01"),
                    "product_name": "whole_blood",
                    "forecast_units": 40,
                },
            ],
        )

    def test_builds_monthly_forecast_for_each_facility_level(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2023] * 3 + [2023] * 3 + [2024] * 3,
                "month": [3] * 3 + [4] * 3 + [2] * 3,
                "facility_level": [
                    "national_blood_centre",
                    "district_hospital",
                    "rural_hospital",
                ]
                * 3,
                "units_requested_month": [9, 30, 5, 12, 40, 7, 0, 0, 0],
            }
        )

        history, forecast = build_monthly_facility_demand_forecast(
            data,
            forecast_horizon=2,
        )

        self.assertEqual(
            set(history["facility_level"]),
            {"national_blood_centre", "district_hospital", "rural_hospital"},
        )
        self.assertEqual(
            forecast[["period", "facility_level", "forecast_units"]].to_dict("records"),
            [
                {
                    "period": pd.Timestamp("2024-03-01"),
                    "facility_level": "district_hospital",
                    "forecast_units": 30,
                },
                {
                    "period": pd.Timestamp("2024-03-01"),
                    "facility_level": "national_blood_centre",
                    "forecast_units": 9,
                },
                {
                    "period": pd.Timestamp("2024-03-01"),
                    "facility_level": "rural_hospital",
                    "forecast_units": 5,
                },
                {
                    "period": pd.Timestamp("2024-04-01"),
                    "facility_level": "district_hospital",
                    "forecast_units": 40,
                },
                {
                    "period": pd.Timestamp("2024-04-01"),
                    "facility_level": "national_blood_centre",
                    "forecast_units": 12,
                },
                {
                    "period": pd.Timestamp("2024-04-01"),
                    "facility_level": "rural_hospital",
                    "forecast_units": 7,
                },
            ],
        )

    def test_facility_level_filter_and_horizon_limit_forecast(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2023, 2023, 2024, 2024],
                "month": [3, 3, 2, 2],
                "facility_level": [
                    "national_blood_centre",
                    "district_hospital",
                    "national_blood_centre",
                    "district_hospital",
                ],
                "units_requested_month": [9, 30, 0, 0],
            }
        )
        filtered = filter_dashboard_data(
            data,
            facility_levels=["national_blood_centre"],
        )

        _, forecast = build_monthly_facility_demand_forecast(
            filtered,
            forecast_horizon=1,
        )

        self.assertEqual(len(forecast), 1)
        self.assertEqual(forecast.iloc[0]["facility_level"], "national_blood_centre")
        self.assertEqual(forecast.iloc[0]["forecast_units"], 9)

    def test_facility_filter_limits_product_forecast_data(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            facility_ids=["BB_001"],
            product_names=["whole_blood"],
        )

        history, forecast = build_monthly_product_demand_forecast(
            filtered,
            forecast_horizon=2,
        )

        january_history = history.loc[
            history["period"].eq(pd.Timestamp("2023-01-01")),
            "units_requested_month",
        ]
        self.assertEqual(january_history.tolist(), [10])
        self.assertTrue(forecast["product_name"].eq("whole_blood").all())
        self.assertEqual(forecast["forecast_units"].tolist(), [30, 40])

    def test_empty_history_returns_empty_forecast_frames(self) -> None:
        history, forecast = build_monthly_demand_forecast(self.data.iloc[0:0])

        self.assertTrue(history.empty)
        self.assertTrue(forecast.empty)

    def test_returns_empty_forecast_when_prior_year_months_are_unavailable(self) -> None:
        recent_history = self.data.loc[
            self.data["year"].eq(2024) & self.data["month"].le(2)
        ]

        history, forecast = build_monthly_demand_forecast(
            recent_history,
            forecast_horizon=2,
        )

        self.assertFalse(history.empty)
        self.assertTrue(forecast.empty)

    def test_ignores_invalid_periods_and_negative_demand(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2023, 2023, 2023],
                "month": [1, 13, 2],
                "blood_group": ["O_pos", "O_pos", "O_pos"],
                "units_requested_month": [10, 90, -5],
            }
        )

        history, forecast = build_monthly_demand_forecast(data)

        self.assertEqual(len(history), 1)
        self.assertEqual(history.iloc[0]["units_requested_month"], 10)
        self.assertTrue(forecast.empty)

    def test_rejects_nonpositive_forecast_horizon(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least one"):
            build_monthly_demand_forecast(self.data, forecast_horizon=0)

    def test_requires_monthly_demand_columns(self) -> None:
        with self.assertRaisesRegex(ValueError, "units_requested_month"):
            build_monthly_demand_forecast(pd.DataFrame())


class MonthlyDemandComparisonTests(unittest.TestCase):
    def test_compares_forecast_with_the_trailing_12_month_average(self) -> None:
        history = pd.DataFrame(
            {
                "period": pd.to_datetime(
                    ["2023-12-01", "2024-01-01", "2024-02-01", "2024-12-01"]
                ),
                "blood_group": ["O_pos", "O_pos", "O_pos", "O_pos"],
                "units_requested_month": [100, 10, 20, 30],
            }
        )
        forecast = pd.DataFrame(
            {
                "period": pd.to_datetime(["2025-01-01", "2025-02-01"]),
                "blood_group": ["O_pos", "O_pos"],
                "forecast_units": [40, 50],
            }
        )

        chart, summary = build_monthly_demand_comparison(history, forecast)

        self.assertEqual(
            chart.index.tolist(),
            pd.to_datetime(
                ["2024-01-01", "2024-02-01", "2024-12-01", "2025-01-01", "2025-02-01"]
            ).tolist(),
        )
        self.assertEqual(summary.iloc[0]["historical_months"], 3)
        self.assertEqual(summary.iloc[0]["historical_average_monthly_units"], 20)
        self.assertEqual(summary.iloc[0]["forecast_units"], 90)
        self.assertEqual(summary.iloc[0]["baseline_units"], 40)
        self.assertEqual(summary.iloc[0]["change_units"], 50)
        self.assertEqual(summary.iloc[0]["change_pct"], 125)

    def test_percentage_change_is_undefined_for_zero_historical_baseline(self) -> None:
        history = pd.DataFrame(
            {
                "period": pd.to_datetime(["2024-12-01"]),
                "blood_group": ["A_pos"],
                "units_requested_month": [0],
            }
        )
        forecast = pd.DataFrame(
            {
                "period": pd.to_datetime(["2025-01-01"]),
                "blood_group": ["A_pos"],
                "forecast_units": [10],
            }
        )

        _, summary = build_monthly_demand_comparison(history, forecast)

        self.assertEqual(summary.iloc[0]["change_units"], 10)
        self.assertTrue(pd.isna(summary.iloc[0]["change_pct"]))

    def test_empty_forecast_returns_empty_comparison_frames(self) -> None:
        history = pd.DataFrame(
            columns=["period", "blood_group", "units_requested_month"]
        )
        forecast = pd.DataFrame(
            columns=["period", "blood_group", "forecast_units"]
        )

        chart, summary = build_monthly_demand_comparison(history, forecast)

        self.assertTrue(chart.empty)
        self.assertTrue(summary.empty)


class BloodGroupShortageAlertTests(unittest.TestCase):
    def setUp(self) -> None:
        records = []
        for blood_group in ("O_pos", "A_pos", "B_pos"):
            for month in range(1, 13):
                if blood_group == "O_pos":
                    supply = 50 if month in (1, 2) else 100
                    shortage = int(month <= 6)
                elif blood_group == "A_pos":
                    supply = 130 if month in (1, 2) else 100
                    shortage = 0
                else:
                    supply = None if month in (1, 2) else 100
                    shortage = 0
                records.append(
                    {
                        "year": 2023,
                        "month": month,
                        "blood_group": blood_group,
                        "product_name": (
                            "packed_RBC" if blood_group == "B_pos" else "whole_blood"
                        ),
                        "units_requested_month": 100,
                        "units_collected_month": supply,
                        "shortage_in_last_month": shortage,
                    }
                )
        self.data = pd.DataFrame(records)
        self.demand_forecast = build_monthly_demand_forecast(
            self.data,
            forecast_horizon=2,
        )[1]

    def test_identifies_severity_from_supply_coverage_and_shortage_history(self) -> None:
        alerts = build_blood_group_shortage_alerts(self.data, self.demand_forecast)
        by_group = alerts.set_index("blood_group")

        self.assertEqual(by_group.loc["O_pos", "estimated_supply_units"], 100)
        self.assertEqual(by_group.loc["O_pos", "forecast_demand_units"], 200)
        self.assertEqual(by_group.loc["O_pos", "projected_shortage_units"], 100)
        self.assertEqual(by_group.loc["O_pos", "supply_coverage_pct"], 50)
        self.assertEqual(by_group.loc["O_pos", "historical_shortage_rate_pct"], 50)
        self.assertEqual(by_group.loc["O_pos", "severity"], "Critical")
        self.assertEqual(by_group.loc["A_pos", "severity"], "Adequate")
        self.assertEqual(by_group.loc["B_pos", "severity"], "Insufficient data")
        self.assertEqual(
            by_group.loc["B_pos", "status"],
            "Review supply estimate",
        )

    def test_classifies_high_and_watch_supply_coverage(self) -> None:
        data = self.data.copy()
        data["shortage_in_last_month"] = 0
        data.loc[
            data["blood_group"].eq("O_pos") & data["month"].isin([1, 2]),
            "units_collected_month",
        ] = 95
        data.loc[
            data["blood_group"].eq("A_pos") & data["month"].isin([1, 2]),
            "units_collected_month",
        ] = 105
        demand_forecast = build_monthly_demand_forecast(data, forecast_horizon=2)[1]

        alerts = build_blood_group_shortage_alerts(data, demand_forecast)
        by_group = alerts.set_index("blood_group")

        self.assertEqual(by_group.loc["O_pos", "severity"], "High")
        self.assertEqual(by_group.loc["A_pos", "severity"], "Watch")

    def test_recent_shortages_raise_severity_when_supply_exceeds_demand(self) -> None:
        data = self.data.copy()
        data.loc[
            data["blood_group"].eq("O_pos") & data["month"].isin([1, 2]),
            "units_collected_month",
        ] = 130
        demand_forecast = build_monthly_demand_forecast(data, forecast_horizon=2)[1]

        alerts = build_blood_group_shortage_alerts(data, demand_forecast)
        o_positive = alerts.set_index("blood_group").loc["O_pos"]

        self.assertGreater(
            o_positive["estimated_supply_units"],
            o_positive["forecast_demand_units"],
        )
        self.assertEqual(o_positive["historical_shortage_rate_pct"], 50)
        self.assertEqual(o_positive["severity"], "Critical")

    def test_builds_prioritized_shortage_risks_by_blood_product(self) -> None:
        product_forecast = build_monthly_product_demand_forecast(
            self.data,
            forecast_horizon=2,
        )[1]

        risks = build_blood_product_shortage_alerts(self.data, product_forecast)
        by_product = risks.set_index("product_name")

        self.assertEqual(by_product.loc["whole_blood", "forecast_demand_units"], 400)
        self.assertEqual(by_product.loc["whole_blood", "estimated_supply_units"], 360)
        self.assertEqual(by_product.loc["whole_blood", "severity"], "High")
        self.assertEqual(by_product.loc["packed_RBC", "severity"], "Insufficient data")

    def test_comparison_chart_and_totals_use_only_complete_supply_estimates(self) -> None:
        chart, summary = build_demand_supply_comparison(
            self.data,
            self.demand_forecast,
        )
        by_group = summary.set_index("blood_group")

        self.assertEqual(
            chart.index.tolist(),
            pd.to_datetime(["2024-01-01", "2024-02-01"]).tolist(),
        )
        self.assertEqual(chart.loc[pd.Timestamp("2024-01-01"), "Forecast demand"], 200)
        self.assertEqual(chart.loc[pd.Timestamp("2024-01-01"), "Estimated supply"], 180)
        self.assertEqual(
            by_group.loc["B_pos", "severity"],
            "Insufficient data",
        )

    def test_empty_forecast_returns_empty_comparison_chart_and_summary(self) -> None:
        chart, summary = build_demand_supply_comparison(
            self.data,
            self.demand_forecast.iloc[0:0],
        )

        self.assertTrue(chart.empty)
        self.assertTrue(summary.empty)

    def test_requires_supply_and_shortage_history_columns(self) -> None:
        with self.assertRaisesRegex(ValueError, "units_collected_month"):
            build_blood_group_shortage_alerts(
                self.data.drop(columns=["units_collected_month"]),
                self.demand_forecast,
            )

    def test_empty_forecast_returns_empty_alerts(self) -> None:
        empty_forecast = self.demand_forecast.iloc[0:0]

        alerts = build_blood_group_shortage_alerts(self.data, empty_forecast)

        self.assertTrue(alerts.empty)


class WastageComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "year": [2024, 2024, 2024, 2025],
                "month": [1, 2, 3, 1],
                "units_expired": [2, 4, 6, 8],
                "units_discarded_tti": [1, 3, 5, 7],
            }
        )

    def test_compares_expired_and_discarded_units_by_month(self) -> None:
        comparison = aggregate_wastage_comparison(self.data)

        self.assertEqual(
            comparison["period"].tolist(),
            [
                pd.Timestamp("2024-01-01"),
                pd.Timestamp("2024-02-01"),
                pd.Timestamp("2024-03-01"),
                pd.Timestamp("2025-01-01"),
            ],
        )
        self.assertEqual(comparison["units_expired"].tolist(), [2, 4, 6, 8])
        self.assertEqual(comparison["units_discarded_tti"].tolist(), [1, 3, 5, 7])

    def test_aggregates_comparison_by_quarter_and_year(self) -> None:
        quarterly = aggregate_wastage_comparison(
            self.data,
            period_granularity="Quarter",
        )
        yearly = aggregate_wastage_comparison(
            self.data,
            period_granularity="Year",
        )

        self.assertEqual(
            quarterly["period"].tolist(),
            [pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01")],
        )
        self.assertEqual(quarterly["units_expired"].tolist(), [12, 8])
        self.assertEqual(quarterly["units_discarded_tti"].tolist(), [9, 7])
        self.assertEqual(
            yearly["period"].tolist(),
            [pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01")],
        )
        self.assertEqual(yearly["units_expired"].tolist(), [12, 8])
        self.assertEqual(yearly["units_discarded_tti"].tolist(), [9, 7])

    def test_applies_existing_year_and_month_filters(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            years=[2024],
            months=[2, 3],
        )

        comparison = aggregate_wastage_comparison(filtered)

        self.assertEqual(comparison["units_expired"].tolist(), [4, 6])
        self.assertEqual(comparison["units_discarded_tti"].tolist(), [3, 5])

    def test_handles_missing_discard_data_without_fabricating_zeroes(self) -> None:
        data = self.data.drop(columns=["units_discarded_tti"])

        comparison = aggregate_wastage_comparison(data)

        self.assertEqual(comparison["units_expired"].tolist(), [2, 4, 6, 8])
        self.assertTrue(comparison["units_discarded_tti"].isna().all())

    def test_returns_empty_comparison_for_empty_filtered_data(self) -> None:
        data = self.data.iloc[0:0]

        comparison = aggregate_wastage_comparison(data)

        self.assertTrue(comparison.empty)
        self.assertEqual(
            comparison.columns.tolist(),
            ["period", "units_expired", "units_discarded_tti"],
        )

    def test_ignores_invalid_months_and_preserves_zero_values(self) -> None:
        data = pd.DataFrame(
            {
                "year": [2024, 2024],
                "month": [1, 13],
                "units_expired": [0, 9],
                "units_discarded_tti": [0, 5],
            }
        )

        comparison = aggregate_wastage_comparison(data)

        self.assertEqual(len(comparison), 1)
        self.assertEqual(comparison.iloc[0]["units_expired"], 0)
        self.assertEqual(comparison.iloc[0]["units_discarded_tti"], 0)

    def test_rejects_unknown_period_granularity(self) -> None:
        with self.assertRaisesRegex(ValueError, "granularity"):
            aggregate_wastage_comparison(self.data, period_granularity="Week")


class FacilityLevelComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "facility_level": [
                    "national_blood_centre",
                    "national_blood_centre",
                    "district_hospital",
                    "rural_hospital",
                ],
                "facility_id": ["N1", "N2", "D1", "R1"],
                "units_collected_month": [100, 100, 50, 10],
                "units_requested_month": [120, 80, 80, 20],
                "units_transfused": [100, 80, 40, 5],
                "units_expired": [10, 10, 20, 5],
                "available_on_survey_day": [1, 1, 1, 0],
                "shortage_in_last_month": [0, 0, 1, 1],
            }
        )

    def test_summarizes_all_facility_levels(self) -> None:
        comparison = build_facility_level_comparison(self.data)

        self.assertEqual(
            comparison["facility_level"].tolist(),
            [
                "national_blood_centre",
                "district_hospital",
                "rural_hospital",
            ],
        )
        national = comparison.iloc[0]
        district = comparison.iloc[1]
        rural = comparison.iloc[2]
        self.assertEqual(national["units_collected"], 200)
        self.assertEqual(district["units_collected"], 50)
        self.assertEqual(rural["units_collected"], 10)
        self.assertEqual(national["facilities"], 2)

    def test_highlights_difference_from_national_baseline(self) -> None:
        comparison = build_facility_level_comparison(self.data)
        rural = comparison.iloc[2]

        self.assertEqual(rural["units_collected_vs_national"], -95.0)
        self.assertEqual(rural["units_transfused_vs_national"], -97.2)


class InventorySummaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "year": [2024, 2024, 2025, 2024],
                "month": [1, 1, 2, 1],
                "blood_group": ["O_pos", "O_pos", "A_pos", "O_pos"],
                "product_name": [
                    "whole_blood",
                    "whole_blood",
                    "packed_RBC",
                    "packed_RBC",
                ],
                "units_collected_month": [100, 50, 30, 20],
                "units_requested_month": [120, 60, 40, 25],
                "units_transfused": [90, 40, 25, 15],
                "units_expired": [5, 3, 2, 1],
                "available_on_survey_day": [1, 1, 0, 1],
                "shortage_in_last_month": [0, 1, 1, 0],
            }
        )

    def test_filters_inventory_by_blood_group_product_and_period(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            blood_groups=["O_pos"],
            product_names=["whole_blood"],
            years=[2024],
            months=[1],
        )
        summary = build_inventory_summary(filtered)

        self.assertEqual(len(summary), 1)
        self.assertEqual(summary.iloc[0]["period"], "2024-01")
        self.assertEqual(summary.iloc[0]["units_collected"], 150)
        self.assertEqual(summary.iloc[0]["units_requested"], 180)

    def test_reset_selection_returns_unfiltered_inventory(self) -> None:
        summary = build_inventory_summary(
            filter_dashboard_data(self.data)
        )
        self.assertEqual(len(summary), 3)


class ExpiredUnitsTotalTests(unittest.TestCase):
    def test_sums_expired_units_from_filtered_inventory(self) -> None:
        data = pd.DataFrame(
            {
                "facility_id": ["BB_001", "BB_002"],
                "units_expired": [4, 7],
            }
        )
        filtered = filter_dashboard_data(data, facility_ids=["BB_001"])

        self.assertEqual(total_expired_units(filtered), 4)

    def test_empty_inventory_reports_zero_expired_units(self) -> None:
        data = pd.DataFrame({"units_expired": pd.Series(dtype="float64")})

        self.assertEqual(total_expired_units(data), 0)

    def test_no_matching_filters_report_zero_expired_units(self) -> None:
        data = pd.DataFrame(
            {
                "facility_id": ["BB_001"],
                "units_expired": [5],
            }
        )
        filtered = filter_dashboard_data(data, facility_ids=[])

        self.assertEqual(total_expired_units(filtered), 0)

    def test_zero_and_invalid_expiry_values_report_zero(self) -> None:
        data = pd.DataFrame({"units_expired": [0, None, "invalid"]})

        self.assertEqual(total_expired_units(data), 0)

    def test_missing_expiry_column_raises_a_clear_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "units_expired"):
            total_expired_units(pd.DataFrame())


class FilterDashboardDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = pd.DataFrame(
            {
                "facility_id": ["BB_001", "BB_001", "BB_002"],
                "blood_group": ["O_pos", "A_pos", "O_pos"],
                "product_name": ["whole_blood", "packed_RBC", "whole_blood"],
                "year": [2023, 2024, 2024],
                "month": [10, 1, 10],
                "units_requested_month": [243, 100, 150],
                "available_on_survey_day": [1, 1, 0],
                "shortage_in_last_month": [0, 1, 1],
            }
        )

    def test_default_none_selections_return_all_data(self) -> None:
        filtered = filter_dashboard_data(self.data)
        self.assertEqual(len(filtered), 3)

    def test_combines_facility_blood_group_product_and_time_filters(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            facility_ids=["BB_001"],
            blood_groups=["O_pos"],
            product_names=["whole_blood"],
            years=[2023],
            months=[10],
        )

        self.assertEqual(filtered["units_requested_month"].tolist(), [243])

    def test_empty_selection_returns_no_results(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            facility_ids=[],
            blood_groups=["O_pos"],
            product_names=["whole_blood"],
            years=[2024],
            months=[10],
        )
        self.assertTrue(filtered.empty)

    def test_availability_states_are_filtered_and_combined(self) -> None:
        filtered = filter_dashboard_data(
            self.data,
            blood_groups=["O_pos"],
            availability_states=["Low stock"],
        )
        self.assertTrue(filtered.empty)

        low_stock = filter_dashboard_data(
            self.data,
            availability_states=["Low stock"],
        )
        self.assertEqual(low_stock["units_requested_month"].tolist(), [100])


class AvailabilityAndAuthorizationTests(unittest.TestCase):
    def test_availability_classification(self) -> None:
        self.assertEqual(classify_availability(1, 0), "Available")
        self.assertEqual(classify_availability(1, 1), "Low stock")
        self.assertEqual(classify_availability(0, 1), "Empty")

    def test_authorized_and_unauthorized_credentials(self) -> None:
        self.assertTrue(
            authenticate_dashboard("admin", "secret", "admin", "secret")
        )
        self.assertFalse(
            authenticate_dashboard("guest", "secret", "admin", "secret")
        )
        self.assertFalse(
            authenticate_dashboard("admin", "wrong", "admin", "secret")
        )

    def test_missing_auth_configuration_denies_access(self) -> None:
        self.assertFalse(authenticate_dashboard("admin", "secret", "", ""))


if __name__ == "__main__":
    unittest.main()
