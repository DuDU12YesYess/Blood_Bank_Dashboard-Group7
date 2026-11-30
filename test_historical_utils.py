"""Tests for historical trend and wastage aggregation."""

import unittest

import pandas as pd

from data_utils import (
    aggregate_monthly_trends,
    aggregate_wastage_comparison,
    build_historical_quantity_history,
    build_historical_shortage_trends,
    build_historical_wastage_trends,
    filter_dashboard_data,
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
