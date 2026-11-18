import unittest

import pandas as pd

from data_utils import aggregate_monthly_trends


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


if __name__ == "__main__":
    unittest.main()
