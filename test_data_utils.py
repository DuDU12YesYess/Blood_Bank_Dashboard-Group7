##This file contains unit tests for the aggregate_monthly_trends function, which sums records by month and sorts them chronologically. The tests check that the function correctly aggregates data and ignores invalid months.

import unittest

import pandas as pd

from data_utils import (
    aggregate_monthly_trends,
    authenticate_dashboard,
    build_facility_level_comparison,
    build_historical_quantity_history,
    build_inventory_summary,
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
