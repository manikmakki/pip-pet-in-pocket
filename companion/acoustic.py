"""Bounded local sound onset/novelty cues, without speech or sound recognition.

Consumes at most 100 ms of mono 16 kHz s16le PCM per call, then discards it.
Only aggregate level, zero-crossing bands, and bounded habituation survive a
call. These are approximate acoustic changes, never identities or directions.
"""

from array import array
import math
import sys


class AcousticAwareness:
    MAX_BLOCK = 3200
    WARMUP = .8
    COOLDOWN = 2.5

    def __init__(self):
        self.level = 0.
        self.floor = .002
        self.events = 0
        self._clock = None
        self._started = None
        self._last_event = None
        self._hot = False
        self._history = {}

    def pause(self):
        """Discard envelope/calibration across capture gaps; retain bounded habits."""
        self.level = 0.
        self.floor = .002
        self._started = None
        self._hot = False

    def feed(self, pcm, now, *, masked=False):
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise ValueError('Expected a finite explicit timestamp')
        if self._clock is not None and now < self._clock:
            raise ValueError('Acoustic clock must not move backwards')
        dt = .05 if self._clock is None else min(.2, now - self._clock)
        self._clock = now
        if not isinstance(pcm, bytes) or not 0 < len(pcm) <= self.MAX_BLOCK or len(pcm) % 2:
            raise ValueError('Expected at most 100 ms of mono s16le PCM')
        if masked:
            self.pause()
            return None
        samples = array('h')
        samples.frombytes(pcm)
        if sys.byteorder != 'little':
            samples.byteswap()
        self.level = min(1., math.sqrt(sum(value * value for value in samples) / len(samples)) / 32768.)
        crossings = sum((a < 0) != (b < 0) for a, b in zip(samples, samples[1:]))
        zcr = crossings / max(1, len(samples) - 1)
        if self._started is None:
            self._started = now
            self.floor = max(.002, self.level)
        if now - self._started < self.WARMUP:
            self.floor += (self.level - self.floor) * (1 - math.exp(-dt * 3))
            return None
        threshold = max(.025, self.floor * 3.2)
        hot = self.level >= threshold
        rising = hot and not self._hot
        self._hot = hot if self._hot is False else self.level >= max(.012, self.floor * 1.6)
        if not hot:
            # Slow adaptation resists interpreting one loud onset as the room's
            # new baseline; clipping keeps silence numerically well behaved.
            self.floor = max(.001, self.floor + (self.level - self.floor) * (1 - math.exp(-dt * .3)))
        if not rising or (self._last_event is not None and now - self._last_event < self.COOLDOWN):
            return None
        signature = (round(math.log2(max(.001, self.level))), min(9, int(zcr * 10)))
        last, repetitions = self._history.get(signature, (-math.inf, 0))
        repetitions = repetitions + 1 if now - last < 30 else 0
        self._history[signature] = (now, repetitions)
        if len(self._history) > 16:
            oldest = min(self._history, key=lambda key: (self._history[key][0], key))
            del self._history[oldest]
        strength = min(1., .3 + (self.level - threshold) / max(.01, threshold * 4))
        strength /= 1 + repetitions * .8
        self._last_event = now
        if strength < .25:
            return None
        self.events += 1
        return {'at': now, 'strength': round(strength, 4)}
