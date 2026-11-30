"""Tests for demand forecasting, supply comparison, and collection planning."""

import unittest

import pandas as pd

from data_utils import (
    build_blood_collection_priorities,
    build_blood_collection_recommendations,
    build_blood_group_shortage_alerts,
    build_blood_product_shortage_alerts,
    build_demand_supply_comparison,
    build_monthly_demand_comparison,
    build_monthly_demand_forecast,
    build_monthly_facility_demand_forecast,
    build_monthly_product_demand_forecast,
    filter_dashboard_data,
)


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


class BloodCollectionRecommendationTests(unittest.TestCase):
    def test_recommends_only_forecast_demand_not_met_by_supply(self) -> None:
        shortage_alerts = pd.DataFrame(
            {
                "blood_group": ["O_pos", "A_pos", "B_pos"],
                "forecast_demand_units": [180, 80, 50],
                "estimated_supply_units": [120, 100, None],
            }
        )

        recommendations = build_blood_collection_recommendations(shortage_alerts)
        by_group = recommendations.set_index("blood_group")

        self.assertEqual(by_group.loc["O_pos", "recommended_collection_units"], 60)
        self.assertEqual(
            by_group.loc["O_pos", "planning_guidance"],
            "Collect the recommended quantity",
        )
        self.assertEqual(by_group.loc["A_pos", "recommended_collection_units"], 0)
        self.assertEqual(
            by_group.loc["A_pos", "planning_guidance"],
            "No additional collection indicated",
        )
        self.assertTrue(pd.isna(by_group.loc["B_pos", "recommended_collection_units"]))
        self.assertEqual(
            by_group.loc["B_pos", "planning_guidance"],
            "Review supply estimate",
        )
        self.assertEqual(recommendations.iloc[0]["blood_group"], "O_pos")

    def test_requires_forecast_demand_and_supply_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "estimated_supply_units"):
            build_blood_collection_recommendations(
                pd.DataFrame(
                    {
                        "blood_group": ["O_pos"],
                        "forecast_demand_units": [100],
                    }
                )
            )

    def test_empty_shortage_alerts_return_empty_recommendations(self) -> None:
        empty_alerts = pd.DataFrame(
            columns=[
                "blood_group",
                "forecast_demand_units",
                "estimated_supply_units",
            ]
        )

        recommendations = build_blood_collection_recommendations(empty_alerts)

        self.assertTrue(recommendations.empty)
        self.assertIn("recommended_collection_units", recommendations.columns)


class BloodCollectionPriorityTests(unittest.TestCase):
    def test_orders_by_severity_then_collection_gap(self) -> None:
        shortage_alerts = pd.DataFrame(
            {
                "blood_group": [
                    "O_pos",
                    "B_pos",
                    "A_pos",
                    "AB_pos",
                    "O_neg",
                ],
                "forecast_demand_units": [80, 500, 100, 200, 150],
                "estimated_supply_units": [120, 100, 50, 100, None],
                "severity": [
                    "Adequate",
                    "High",
                    "Critical",
                    "Critical",
                    "Insufficient data",
                ],
            }
        )

        priorities = build_blood_collection_priorities(shortage_alerts)

        self.assertEqual(
            priorities["blood_group"].tolist(),
            ["AB_pos", "A_pos", "B_pos", "O_pos", "O_neg"],
        )
        self.assertEqual(
            priorities["collection_priority"].tolist(),
            [
                "P1 - Immediate",
                "P1 - Immediate",
                "P2 - High",
                "P4 - Routine",
                "Review supply data",
            ],
        )
        self.assertEqual(
            priorities["recommended_collection_units"].tolist()[:4],
            [100, 50, 400, 0],
        )
        self.assertTrue(
            pd.isna(priorities.iloc[-1]["recommended_collection_units"])
        )

    def test_missing_severity_is_reported(self) -> None:
        with self.assertRaisesRegex(ValueError, "severity"):
            build_blood_collection_priorities(
                pd.DataFrame(
                    {
                        "blood_group": ["O_pos"],
                        "forecast_demand_units": [100],
                        "estimated_supply_units": [50],
                    }
                )
            )

    def test_empty_shortage_alerts_return_prioritized_empty_results(self) -> None:
        empty_alerts = pd.DataFrame(
            columns=[
                "blood_group",
                "forecast_demand_units",
                "estimated_supply_units",
                "severity",
            ]
        )

        priorities = build_blood_collection_priorities(empty_alerts)

        self.assertTrue(priorities.empty)
        self.assertIn("collection_priority", priorities.columns)
