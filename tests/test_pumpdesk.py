#!/usr/bin/env python3
"""Regression tests for Desk (pumpdesk) outcome pricing.

These cover the crash that stopped pumpdesk.yml: outcome_cat divided by a
missing evaluation price (ev_px is None) after a no_price KILL later got a
live quote. Paper-only; no network calls.
"""
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "bots", "pumpdesk"))
import pumpdesk_bot as desk  # noqa: E402

WATCH = os.path.join(ROOT, "bots", "pumpdesk", "watch.json")


class OutcomeCatTests(unittest.TestCase):
    def test_ev_px_none_with_valid_last_does_not_raise(self):
        cat = desk.outcome_cat(None, 1.0, 2.0, 1.5)
        self.assertIn(cat, ("dumped", "flat", "up2x"))

    def test_ev_px_zero_with_valid_last_does_not_raise(self):
        cat = desk.outcome_cat(0, 1.0, 2.0, 1.5)
        self.assertIn(cat, ("dumped", "flat", "up2x"))

    def test_last_none_does_not_raise(self):
        cat = desk.outcome_cat(1.0, 1.0, 1.0, None)
        self.assertEqual(cat, "dumped")

    def test_valid_prices_dumped(self):
        self.assertEqual(desk.outcome_cat(1.0, 0.4, 1.1, 0.4), "dumped")

    def test_valid_prices_flat(self):
        self.assertEqual(desk.outcome_cat(1.0, 0.9, 1.1, 1.05), "flat")

    def test_valid_prices_up2x(self):
        self.assertEqual(desk.outcome_cat(1.0, 1.0, 2.1, 1.8), "up2x")

    def test_tracked_watch_achisey_shape_does_not_raise(self):
        # Frozen copy of the live crash: KILL no_price, then a later quote filled last/lo/hi.
        v = {
            "sym": "Achisey",
            "dec": "KILL",
            "why": "no_price",
            "ev": {"px": None},
            "lo": 5.98152923860664e-07,
            "hi": 1.2588381012396012e-06,
            "last": 5.98152923860664e-07,
            "miss": 0,
        }
        last = v.get("last") if v.get("miss", 0) < 3 else 0
        cat = desk.outcome_cat(v["ev"]["px"], v.get("lo"), v.get("hi"), last)
        self.assertIn(cat, ("dumped", "flat", "up2x"))

    def test_live_watch_null_px_entries_do_not_raise(self):
        with open(WATCH) as fh:
            watch = json.load(fh)
        self.assertIsInstance(watch, dict)
        self.assertGreater(len(watch), 0, "Desk watch history should stay intact")
        for mint, v in watch.items():
            if not isinstance(v, dict) or "ev" not in v:
                continue
            ev = v["ev"] if isinstance(v.get("ev"), dict) else {}
            last = v.get("last") if v.get("miss", 0) < 3 else 0
            cat = desk.outcome_cat(ev.get("px"), v.get("lo"), v.get("hi"), last)
            self.assertIn(cat, ("dumped", "flat", "up2x"), msg=mint)

    def test_usable_px_rejects_none_zero_and_negative(self):
        self.assertFalse(desk.usable_px(None))
        self.assertFalse(desk.usable_px(0))
        self.assertFalse(desk.usable_px(-1))
        self.assertTrue(desk.usable_px(1.23e-6))


if __name__ == "__main__":
    unittest.main()
