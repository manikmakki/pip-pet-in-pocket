#!/usr/bin/env python3
"""Bounded, deterministic environmental attention; no hardware or I/O.

Configuration is a source-keyed mapping of threshold overrides. Defaults:
               delta  persistence  cooldown  stale  confidence  habituation
    light       .15       .6          5       20       .5          60
    motion      .22       .15         1        5       .5          20
    presence     1        .7          2       10       .6          60
Times are seconds. Motion distance is the greater of orientation distance
(Euclidean x/y, capped at one) and change in strength. Presence is categorical.

Trusted readings always update the factual snapshot. Semantic changes require
a stable candidate; the lower hysteresis boundary is 65% of delta. Cooldown
delays a still-relevant candidate, rather than losing it. Repeated change
signatures reduce salience, never erase an event. Source disconnection or
staleness produces one unknown event; its next reading establishes a baseline.
Timestamps older than stale_seconds, over one second into the future, or not
newer than the source's last reading are ignored. No offline events are inferred.
"""

import copy
import math
from collections import deque


DEFAULTS = {
    "light": dict(delta=.15, persist_seconds=.6, cooldown_seconds=5.,
                  stale_seconds=20., min_confidence=.5, habituation_seconds=60.),
    "motion": dict(delta=.22, persist_seconds=.15, cooldown_seconds=1.,
                   stale_seconds=5., min_confidence=.5, habituation_seconds=20.),
    "presence": dict(delta=1., persist_seconds=.7, cooldown_seconds=2.,
                     stale_seconds=10., min_confidence=.6, habituation_seconds=60.),
}


def _number(value, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("expected a finite number")
    try:
        value = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("expected a finite number") from exc
    if not math.isfinite(value) or (low is not None and value < low) or (
            high is not None and value > high):
        raise ValueError("number outside allowed range")
    return value


def _value(kind, value):
    if kind == "presence":
        if not isinstance(value, bool):
            raise ValueError("presence value must be boolean")
        return value
    if kind == "light":
        return _number(value, 0, 1)
    if not isinstance(value, dict) or set(value) != {"x", "y", "strength"}:
        raise ValueError("motion needs x, y and strength")
    return {"x": _number(value["x"], -1, 1),
            "y": _number(value["y"], -1, 1),
            "strength": _number(value["strength"], 0, 1)}


def _distance(kind, a, b):
    if kind == "presence":
        return float(a != b)
    if kind == "light":
        return abs(a - b)
    return max(min(1., math.hypot(a["x"] - b["x"], a["y"] - b["y"])),
               abs(a["strength"] - b["strength"]))


class Perception:
    """Accept calibrated observations and expose meaningful attention events.

    Methods take an explicit epoch clock; no method reads wall time. All returned
    objects are copies. Invalid observations return no new observation event and
    appear in drain_trace(); tick-generated stale events may still be returned.
    Configuration errors raise ValueError at construction. Sources are capped
    at 32 and trace entries at 256; motion signature history is bounded as well.
    """

    def __init__(self, config=None):
        if config is None:
            config = {}
        if not isinstance(config, dict) or len(config) > 32:
            raise ValueError("configuration must map at most 32 sources")
        self.config = copy.deepcopy(config)
        for source, override in self.config.items():
            if not self._source_name(source) or not isinstance(override, dict):
                raise ValueError("invalid source configuration")
            for key, value in override.items():
                if key not in DEFAULTS["light"]:
                    raise ValueError("unknown attention setting: " + str(key))
                _number(value, 0, 1 if key == "min_confidence" else None)
                if key in ("delta", "stale_seconds") and value <= 0:
                    raise ValueError(key + " must be positive")
        self.sources = {}
        self.trace = deque(maxlen=256)

    @staticmethod
    def _source_name(source):
        return isinstance(source, str) and 0 < len(source) <= 64 and not any(
            ord(c) < 32 for c in source)

    def _trace(self, trace_type, now, source=None, **details):
        entry = {"type": trace_type, "at": now}
        if source is not None:
            entry["source"] = source
        entry.update(copy.deepcopy(details))
        self.trace.append(entry)

    def _settings(self, source, kind):
        settings = dict(DEFAULTS[kind])
        settings.update(self.config.get(source, {}))
        return settings

    def ingest(self, observation, now):
        now = _number(now)
        source = observation.get("source") if isinstance(observation, dict) else None
        # Apply this reading before maturing its candidate: a reading arriving
        # exactly at the persistence deadline may disprove that candidate.
        events = self._tick(now, skip_source=source)
        try:
            if not isinstance(observation, dict) or not self._source_name(source):
                raise ValueError("invalid observation/source")
            kind = observation.get("kind")
            if kind not in DEFAULTS:
                raise ValueError("unknown observation kind")
            settings = self._settings(source, kind)
            at = _number(observation.get("at"))
            confidence = _number(observation.get("confidence"), 0, 1)
            simulated = observation.get("simulated")
            connected = observation.get("connected", True)
            if not isinstance(simulated, bool) or not isinstance(connected, bool):
                raise ValueError("simulated/connected must be boolean")
            value = _value(kind, observation.get("value")) if connected else None
            if at > now + 1:
                raise ValueError("future observation")
            if at < now - settings["stale_seconds"]:
                raise ValueError("old observation")
            state = self.sources.get(source)
            if state and state["kind"] != kind:
                raise ValueError("source kind cannot change")
            if state and at <= state["last_received_at"]:
                raise ValueError("out-of-order observation")
            if confidence < settings["min_confidence"] and connected:
                raise ValueError("low confidence")
            if state is None and len(self.sources) >= 32:
                raise ValueError("source capacity reached")
        except (ValueError, TypeError) as exc:
            self._trace("filter", now, source if self._source_name(source) else None,
                        reason=str(exc))
            return events

        self._trace("observation", now, source, kind=kind, observed_at=at,
                    confidence=confidence, value=value, simulated=simulated,
                    connected=connected)
        if state is None:
            state = {"source": source, "kind": kind, "known": False,
                     "value": None, "at": at, "confidence": 0.,
                     "simulated": simulated, "reference": None,
                     "candidate": None, "last_event_at": None,
                     "last_received_at": at, "signatures": {}}
            self.sources[source] = state
        elif state["known"] and now - state["at"] > settings["stale_seconds"]:
            self._trace("disconnect", now, source, reason="stale")
            events.append(self._unknown(state, now))
        state["last_received_at"] = at
        if not connected:
            state["at"] = at
            state["simulated"] = simulated
            self._trace("disconnect", now, source)
            if state["known"]:
                events.append(self._unknown(state, now))
            return events

        was_known = state["known"]
        state.update(known=True, value=value, at=at, confidence=confidence,
                     simulated=simulated)
        features=observation.get('features')
        if isinstance(features,dict):state['self_haptic']=features.get('self_haptic') is True
        if not was_known:
            state["reference"] = copy.deepcopy(value)
            state["candidate"] = None
            # A new connection starts fresh attention history, not stale habits.
            state["signatures"] = {}
            state["last_event_at"] = None
            self._trace("baseline", now, source, value=value, simulated=simulated)
            return events

        distance = _distance(kind, state["reference"], value)
        candidate = state["candidate"]
        threshold = settings["delta"] if kind != "presence" else 1.
        if distance < threshold * .65:
            if candidate:
                self._trace("filter", now, source, reason="candidate returned to baseline")
            state["candidate"] = None
        elif distance >= threshold or candidate:
            if candidate is None or _distance(kind, candidate["anchor"], value) > threshold * .5:
                state["candidate"] = {"since": now, "anchor": copy.deepcopy(value),
                                      "value": copy.deepcopy(value)}
                self._trace("candidate", now, source, value=value)
            else:
                candidate["value"] = copy.deepcopy(value)
        else:
            self._trace("filter", now, source, reason="below change threshold")
        event = self._mature(state, now)
        if event:
            events.append(event)
        return events

    def _unknown(self, state, now):
        state.update(known=False, value=None, confidence=0., candidate=None,
                     reference=None)
        event = {"type": "source.unknown", "source": state["source"],
                 "at": now, "confidence": 0., "value": None, "salience": .35,
                 "habituated": False, "simulated": state["simulated"]}
        self._trace("event", now, state["source"], event=event)
        return event

    def _mature(self, state, now):
        candidate = state["candidate"]
        if not state["known"] or not candidate:
            return None
        settings = self._settings(state["source"], state["kind"])
        if now - candidate["since"] + 1e-9 < settings["persist_seconds"]:
            return None
        if state["last_event_at"] is not None and (
                now - state["last_event_at"] + 1e-9 < settings["cooldown_seconds"]):
            return None
        kind, value, before = state["kind"], candidate["value"], state["reference"]
        if kind == "presence":
            event_type, signature, salience = (
                "presence.arrived" if value else "presence.left", str(value), .8)
        elif kind == "light":
            event_type = "light.changed"
            signature = "brighter" if value > before else "darker"
            salience = min(1., .5 * _distance(kind, before, value) / settings["delta"])
        else:
            event_type = "motion.changed"
            dx, dy = value["x"] - before["x"], value["y"] - before["y"]
            direction = [value["x"], value["y"]]
            signature = "%d:%d:%d" % (round(dx * 2), round(dy * 2),
                                        round((value["strength"] - before["strength"]) * 2))
            salience = min(1., .5 * _distance(kind, before, value) / settings["delta"])
        history = state["signatures"]
        previous = history.get(signature)
        repeated = (previous[1] + 1 if previous and
                    now - previous[0] < settings["habituation_seconds"] else 0)
        history[signature] = (now, repeated)
        if len(history) > 16:
            oldest = min(history, key=lambda key: (history[key][0], key))
            del history[oldest]
        if repeated:
            salience *= max(.15, 1. / (1. + repeated * .9))
            self._trace("habituation", now, state["source"], signature=signature,
                        repetitions=repeated, salience=salience)
        event = {"type": event_type, "source": state["source"], "at": now,
                 "confidence": state["confidence"], "value": copy.deepcopy(value),
                 "salience": round(salience * state["confidence"], 6),
                 "habituated": bool(repeated), "simulated": state["simulated"]}
        if kind == "motion":
            event["direction"] = direction
        state["reference"] = copy.deepcopy(value)
        state["candidate"] = None
        state["last_event_at"] = now
        self._trace("event", now, state["source"], event=event)
        return event

    def tick(self, now):
        return self._tick(now)

    def _tick(self, now, skip_source=None):
        now = _number(now)
        events = []
        for source in sorted(self.sources):
            if source == skip_source:
                continue
            state = self.sources[source]
            if not state["known"]:
                continue
            settings = self._settings(source, state["kind"])
            if now - state["at"] > settings["stale_seconds"]:
                self._trace("disconnect", now, source, reason="stale")
                events.append(self._unknown(state, now))
            else:
                event = self._mature(state, now)
                if event:
                    events.append(event)
        return events

    def snapshot(self, now):
        """Return facts without draining/emitting events; stale facts read unknown.

        Call tick(now) to deliver the corresponding unknown event to subscribers.
        """
        now = _number(now)
        result = {}
        for source in sorted(self.sources):
            state = self.sources[source]
            known = state["known"] and now - state["at"] <= self._settings(
                source, state["kind"])["stale_seconds"]
            result[source] = {"source": source, "kind": state["kind"],
                              "value": copy.deepcopy(state["value"]) if known else None,
                              "known": bool(known), "at": state["at"],
                              "confidence": state["confidence"] if known else 0.,
                              "simulated": state["simulated"]}
            if "self_haptic" in state:
                result[source]["self_haptic"] = bool(known and state["self_haptic"])
        return result

    def drain_trace(self):
        result = copy.deepcopy(list(self.trace))
        self.trace.clear()
        return result
