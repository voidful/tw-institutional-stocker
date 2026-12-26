import json
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import update_all as updater
from build_stock_three_inst_latest import build_snapshot, RATIOS


class CalendarTests(unittest.TestCase):
    def setUp(self):
        updater.market_closures.cache_clear()
        self.addCleanup(updater.market_closures.cache_clear)

    def test_open_markers_holidays_and_delayed_runs(self):
        calendar = {"stat": "ok", "data": [
            ["2026-02-11", "農曆春節前最後交易日", ""],
            ["2026-02-12", "市場無交易，僅辦理結算交割作業", ""],
            ["2026-02-23", "農曆春節後開始交易日", ""],
            ["2026-12-25", "行憲紀念日", ""],
        ]}
        with patch.object(updater, "http_get_bytes", return_value=json.dumps(calendar)) as get:
            self.assertEqual(list(updater.iter_trading_days(date(2026, 2, 11), date(2026, 2, 12))),
                             [date(2026, 2, 11)])
            self.assertTrue(updater.is_trading_day(date(2026, 2, 23)))
            for now, expected in [(datetime(2026, 12, 26, 19), 24),
                                  (datetime(2026, 12, 28, 1), 24),
                                  (datetime(2026, 12, 28, 19), 28)]:
                with patch.object(updater, "datetime") as clock:
                    clock.now.return_value = now
                    self.assertEqual(updater.get_target_trade_date(), date(2026, 12, expected))
            get.assert_called_once()

    def test_missing_calendar_does_not_excuse_a_missing_weekday(self):
        with patch.object(updater, "http_get_bytes", return_value=b"<html>"):
            self.assertTrue(updater.is_trading_day(date(2026, 12, 24)))


class SnapshotTests(unittest.TestCase):
    def test_each_code_uses_latest_date_and_keeps_previous_output_on_failure(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "timeseries"
            folder.mkdir()
            src = folder / "0050.json"
            newest = {"date": "2026-12-24", **dict.fromkeys(RATIOS, 0)}
            src.write_text(json.dumps([newest, {"date": "2026-12-22"}]))
            build_snapshot(tmp)
            output = Path(tmp) / "stock_three_inst_latest.json"
            rows = json.loads(output.read_text())
            self.assertEqual(rows[0]["code"], "0050")
            self.assertEqual(rows[0]["date"], newest["date"])
            self.assertEqual(rows[0]["out_of_range"], [])
            for bad in ([], [{"date": "2026-12-23"}], [dict(newest, foreign_ratio=float("nan"))]):
                src.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    build_snapshot(tmp)
                self.assertEqual(json.loads(output.read_text()), rows)


    def test_snapshot_flags_suspect_ratios_without_clipping(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "timeseries"
            folder.mkdir()
            raw = {"date": "2026-12-24", "foreign_ratio": 100, "dealer_ratio": 0,
                   "trust_ratio": -0.001, "three_inst_ratio": 105}
            (folder / "2000.json").write_text(json.dumps([raw]))
            build_snapshot(tmp)
            row, = json.loads((Path(tmp) / "stock_three_inst_latest.json").read_text())
            self.assertEqual(row["out_of_range"], ["trust_ratio", "three_inst_ratio"])
            for key in RATIOS:
                self.assertEqual(row[key], raw[key])


class BaselineTests(unittest.TestCase):
    def test_zero_baseline_is_different_from_no_baseline(self):
        rows = updater.pd.DataFrame([
            dict(date=day, code="0050", market="TWSE", trust_net=flow,
                 dealer_net=0, total_shares=1000, foreign_ratio=10)
            for day, flow in [("2026-12-23", 9), ("2026-12-24", 5)]
        ])
        base = updater.pd.DataFrame([dict(date="2026-12-23", code="0050",
                                          trust_shares_base=0, dealer_shares_base=0)])
        self.assertEqual(updater.build_estimated_holdings(rows, rows)["trust_shares_est"].tolist(), [9, 14])
        result = updater.build_estimated_holdings(rows, rows, base)
        self.assertEqual(result["trust_shares_est"].tolist(), [0, 5])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            updater.build_estimated_holdings(rows, rows, updater.pd.concat([base, base]))


class UnitTests(unittest.TestCase):
    def test_share_totals_are_computed_before_rounding(self):
        rows = updater.pd.DataFrame([
            dict(date="2026-12-18", code="0050", name="Example", market="TWSE",
                 foreign_net=-37580677, trust_net=15480266, dealer_net=-94032852)
        ])
        with TemporaryDirectory() as directory:
            updater.export_netbuy_rankings(rows, [1], directory)
            for direction in ("up", "down"):
                path = Path(directory) / f"top_three_inst_netbuy_1_{direction}.json"
                item, = json.loads(path.read_text())["data"]
                self.assertEqual(item["total"], -116133)
                self.assertEqual(item["foreign"] + item["trust"] + item["dealer"], -116134)
                shares = item["shares"]
                self.assertEqual(shares["total"], -116133263)
                self.assertEqual(shares["foreign"] + shares["trust"] + shares["dealer"], shares["total"])
