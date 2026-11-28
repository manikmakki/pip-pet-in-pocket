#!/usr/bin/env python3
"""Deterministic unit checks for factual sensing and selective attention."""

import json
import math
import unittest

from perception import Perception


def obs(at, value, source="lamp", kind="light", **extra):
    result = {"source": source, "kind": kind, "at": at, "confidence": 1.,
              "value": value, "simulated": True}
    result.update(extra)
    return result


class PerceptionTests(unittest.TestCase):
    def test_baseline_and_noise_update_facts(self):
        p = Perception()
        self.assertEqual([], p.ingest(obs(0, .5), 0))
        self.assertEqual([], p.ingest(obs(1, .54), 1))
        self.assertEqual(.54, p.snapshot(1)["lamp"]["value"])
        self.assertEqual([], p.tick(2))

    def test_stable_candidate_and_hysteresis(self):
        p = Perception({"lamp": {"persist_seconds": 1}})
        p.ingest(obs(0, .1), 0)
        self.assertEqual([], p.ingest(obs(1, .5), 1))
        self.assertEqual([], p.ingest(obs(1.4, .11), 1.4))
        self.assertEqual([], p.tick(2.1))
        p.ingest(obs(3, .5), 3)
        # Stable small jitter does not restart the persistence timer.
        p.ingest(obs(3.8, .52), 3.8)
        event, = p.tick(4)
        self.assertEqual("light.changed", event["type"])
        self.assertEqual(.52, event["value"])

    def test_candidate_must_be_stable_and_cooldown_defers(self):
        p = Perception({"lamp": {"persist_seconds": 1, "cooldown_seconds": 5}})
        p.ingest(obs(0, .1), 0)
        p.ingest(obs(1, .5), 1)
        p.ingest(obs(1.8, .9), 1.8)
        self.assertEqual([], p.tick(2))
        first, = p.tick(2.8)
        self.assertEqual(.9, first["value"])
        p.ingest(obs(3, .1), 3)
        self.assertEqual([], p.tick(7))
        self.assertEqual(.1, p.snapshot(7)["lamp"]["value"])
        second, = p.tick(7.8)
        self.assertEqual(.1, second["value"])

    def test_new_evidence_at_deadline_cancels_candidate(self):
        p = Perception({"lamp": {"persist_seconds": 1}})
        p.ingest(obs(0, .1), 0)
        p.ingest(obs(1, .9), 1)
        self.assertEqual([], p.ingest(obs(2, .1), 2))
        self.assertEqual([], p.tick(3))

    def test_confidence_age_order_and_future(self):
        p = Perception()
        p.ingest(obs(100, .2), 100)
        for reading, now in [(obs(101, .8, confidence=.1), 101),
                             (obs(100, .9), 101), (obs(105, .9), 101),
                             (obs(79, .9), 101)]:
            self.assertEqual([], p.ingest(reading, now))
        self.assertEqual(.2, p.snapshot(101)["lamp"]["value"])
        reasons = [t["reason"] for t in p.drain_trace() if t["type"] == "filter"]
        self.assertEqual(4, len(reasons))
        self.assertEqual([], p.drain_trace())

    def test_habituation_retains_events_and_facts_then_recovers(self):
        p = Perception({"lamp": {"persist_seconds": 0, "cooldown_seconds": 0,
                                  "stale_seconds": 100, "habituation_seconds": 10}})
        p.ingest(obs(0, .1), 0)
        first, = p.ingest(obs(1, .9), 1)
        p.ingest(obs(2, .1), 2)
        repeated, = p.ingest(obs(3, .9), 3)
        self.assertTrue(repeated["habituated"])
        self.assertLess(repeated["salience"], first["salience"])
        self.assertEqual(.9, p.snapshot(3)["lamp"]["value"])
        p.ingest(obs(14, .1), 14)
        fresh, = p.ingest(obs(15, .9), 15)
        self.assertFalse(fresh["habituated"])
        self.assertEqual(first["salience"], fresh["salience"])

    def test_stale_unknown_once_then_reconnection_baseline(self):
        p = Perception({"lamp": {"stale_seconds": 2, "persist_seconds": 0}})
        p.ingest(obs(0, .1), 0)
        self.assertFalse(p.snapshot(3)["lamp"]["known"])
        unknown, = p.tick(3)
        self.assertEqual("source.unknown", unknown["type"])
        self.assertEqual([], p.tick(4))
        self.assertEqual([], p.ingest(obs(5, .9), 5))
        self.assertTrue(p.snapshot(5)["lamp"]["known"])
        disconnected, = p.ingest(obs(6, None, connected=False), 6)
        self.assertEqual("source.unknown", disconnected["type"])
        self.assertFalse(p.snapshot(6)["lamp"]["known"])
        self.assertEqual([], p.ingest(obs(7, .1), 7))

    def test_presence_and_motion(self):
        p = Perception({"person": {"persist_seconds": 0, "cooldown_seconds": 0},
                        "imu": {"persist_seconds": 0, "cooldown_seconds": 0}})
        p.ingest(obs(0, False, source="person", kind="presence"), 0)
        arrival, = p.ingest(obs(1, True, source="person", kind="presence"), 1)
        departure, = p.ingest(obs(2, False, source="person", kind="presence"), 2)
        self.assertEqual("presence.arrived", arrival["type"])
        self.assertEqual("presence.left", departure["type"])
        p.ingest(obs(0, {"x": 0, "y": 0, "strength": 0}, source="imu", kind="motion"), 0)
        motion, = p.ingest(obs(1, {"x": -.8, "y": .2, "strength": .8},
                              source="imu", kind="motion"), 1)
        self.assertEqual("motion.changed", motion["type"])
        self.assertEqual([-.8, .2], motion["direction"])

    def test_invalid_values_and_bounded_state(self):
        p = Perception()
        for value in [math.nan, math.inf, -.1, 1.1, True, "bright", 10 ** 1000]:
            self.assertEqual([], p.ingest(obs(0, value), 0))
        for reading in [obs(0, 1, kind="presence"),
                        obs(0, {"x": 0, "y": 0}, kind="motion"),
                        obs(0, .1, source=""), obs(0, .1, simulated="yes")]:
            self.assertEqual([], p.ingest(reading, 0))
        self.assertEqual({}, p.snapshot(0))
        for i in range(40):
            p.ingest(obs(i, .1, source="source%d" % i), i)
        self.assertEqual(32, len(p.snapshot(40)))
        for i in range(300):
            p.ingest(obs(0, math.nan), 40)
        self.assertEqual(256, len(p.drain_trace()))
        for settings in [{"delta": 0}, {"stale_seconds": -1},
                         {"min_confidence": 2}, {"unknown": 1}]:
            with self.assertRaises(ValueError):
                Perception({"lamp": settings})

    def test_results_are_copies_and_trace_deterministic(self):
        def run():
            p = Perception({"lamp": {"persist_seconds": 0}})
            p.ingest(obs(0, .1), 0)
            event, = p.ingest(obs(1, .9), 1)
            event["value"] = 0
            snapshot = p.snapshot(1)
            snapshot["lamp"]["value"] = 0
            self.assertEqual(.9, p.snapshot(1)["lamp"]["value"])
            return json.dumps(p.drain_trace(), sort_keys=True, allow_nan=False)
        self.assertEqual(run(), run())


if __name__ == "__main__":
    unittest.main()
