#!/usr/bin/env python3
"""Synthetic PCM only: local onset, novelty, habituation, and bounded state."""

import math
import struct
import unittest

from acoustic import AcousticAwareness


def tone(level=.3, hz=400):
    return b''.join(struct.pack('<h', round(math.sin(i * 2 * math.pi * hz / 16000)
                                          * level * 32767)) for i in range(800))


class AcousticTests(unittest.TestCase):
    def warm(self, policy, level=0.):
        for i in range(20):
            self.assertIsNone(policy.feed(tone(level), i / 20))

    def test_onset_responds_once_and_keeps_no_pcm(self):
        policy = AcousticAwareness()
        self.warm(policy)
        onset = policy.feed(tone(), 1.)
        self.assertGreater(onset['strength'], 0)
        self.assertLessEqual(onset['strength'], 1)
        for i in range(1, 100):
            self.assertIsNone(policy.feed(tone(), 1 + i / 20))
        self.assertEqual(1, policy.events)
        self.assertFalse(any(isinstance(value, (bytes, bytearray, list)) for value in vars(policy).values()))

    def test_constant_room_noise_and_warmup_do_not_produce_events(self):
        policy = AcousticAwareness()
        for i in range(100):
            self.assertIsNone(policy.feed(tone(.04), i / 20))
        self.assertEqual(0, policy.events)

    def test_repeated_sound_habituates_without_erasing_level(self):
        policy = AcousticAwareness()
        self.warm(policy)
        events = []
        for index in range(8):
            now = 1 + index * 3
            policy.feed(tone(0), now)
            event = policy.feed(tone(), now + .05)
            if event:
                events.append(event)
        self.assertGreater(len(events), 1)
        self.assertLess(len(events), 8)
        self.assertLess(events[1]['strength'], events[0]['strength'])
        self.assertGreater(policy.level, 0)

    def test_quiet_interval_restores_novelty(self):
        policy = AcousticAwareness()
        self.warm(policy)
        first = policy.feed(tone(), 1.)
        policy.feed(tone(0), 4.)
        repeated = policy.feed(tone(), 4.05)
        policy.feed(tone(0), 40.)
        recovered = policy.feed(tone(), 40.05)
        self.assertLess(repeated['strength'], first['strength'])
        self.assertEqual(first['strength'], recovered['strength'])

    def test_masked_self_noise_never_produces_events(self):
        policy = AcousticAwareness()
        self.warm(policy)
        for i in range(30):
            self.assertIsNone(policy.feed(tone(.8), 1 + i / 20, masked=True))
        self.assertEqual(0, policy.events)
        self.assertEqual(0, policy.level)

    def test_invalid_audio_and_time_are_rejected(self):
        for pcm in (b'', b'x', bytes(3202), 'not audio'):
            with self.assertRaises(ValueError):
                AcousticAwareness().feed(pcm, 0)
        policy = AcousticAwareness()
        policy.feed(bytes(1600), 1)
        for now in (.5, math.nan, math.inf, True):
            with self.assertRaises(ValueError):
                policy.feed(bytes(1600), now)


if __name__ == '__main__':
    unittest.main()
