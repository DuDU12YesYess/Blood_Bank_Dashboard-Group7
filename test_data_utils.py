##This file contains unit tests for the aggregate_monthly_trends function, which sums records by month and sorts them chronologically. The tests check that the function correctly aggregates data and ignores invalid months.

import unittest

import pandas as pd

from data_utils import aggregate_monthly_trends, filter_dashboard_data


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


if __name__ == "__main__":
    unittest.main()
