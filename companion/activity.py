"""Event-driven attention and a replaceable, asynchronous activity director.

This module owns no renderer, hardware, network, or human relationship memory.
Its clock is supplied by the caller so the same behavior can be replayed.
"""
import copy
import math
import queue
import threading
import time

from perception import Perception
from independent import IndependentActivities

EXPRESSIONS = {'neutral', 'curious', 'happy', 'content', 'surprised',
               'focused', 'sleepy', 'sad', 'playful'}
WAKE_TYPES = {'light.changed', 'motion.changed', 'presence.arrived', 'presence.left',
              'source.unknown', 'touch'}
OPERATIONS = {'start', 'continue', 'suspend', 'resume', 'finish', 'rest'}


def _number(value, low, high, name):
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or
            not math.isfinite(value) or not low <= value <= high):
        raise ValueError('Invalid ' + name)
    return float(value)


def _text(value, limit, name):
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ValueError('Invalid ' + name)
    return value


def _activity(value, simulated):
    if not isinstance(value, dict):
        raise ValueError('Activity must be an object')
    kind = value.get('kind')
    if kind not in ('observe', 'simulated_work', 'rest'):
        raise ValueError('Unknown activity kind')
    if kind == 'simulated_work' and not simulated:
        raise ValueError('Simulated work requires an isolated simulation')
    result = {'id': _text(value.get('id'), 64, 'activity id'),
              'goal': _text(value.get('goal'), 256, 'activity goal'), 'kind': kind,
              'progress': _text(value.get('progress', 'Not started.'), 256, 'activity progress'),
              'simulated': bool(simulated)}
    if 'duration' in value:
        result['duration'] = _number(value['duration'], .1, 3600, 'activity duration')
    if 'remaining' in value:
        result['remaining'] = _number(value['remaining'], 0, 3600, 'remaining duration')
    if kind == 'simulated_work' and 'duration' not in result:
        raise ValueError('Simulated work needs a finite duration')
    return result


def _wake(value):
    if not isinstance(value, list) or len(value) > len(WAKE_TYPES):
        raise ValueError('Invalid wake subscriptions')
    if any(not isinstance(item, str) or item not in WAKE_TYPES for item in value):
        raise ValueError('Unknown wake subscription')
    return sorted(set(value))


def validate_persistent(state):
    """Validate and copy the compact optional continuity-state extension."""
    if not isinstance(state, dict) or state.get('version') != 1:
        raise ValueError('Unsupported activity state')
    simulated = state.get('simulated', False)
    if type(simulated) is not bool:
        raise ValueError('Invalid simulation flag')
    result = {'version': 1, 'saved_at': _number(state.get('saved_at'), 0, 1e12, 'saved time'),
              'simulated': simulated,
              'activity': None, 'suspended': None,
              'wake_on': _wake(state.get('wake_on', [])),
              'review_remaining': None,
              'summary': _text(state.get('summary', 'Waiting for fresh observations.'), 512, 'summary'),
              'episodes': []}
    for key in ('activity', 'suspended'):
        if state.get(key) is not None:
            result[key] = _activity(state[key], simulated)
    if state.get('review_remaining') is not None:
        result['review_remaining'] = _number(state['review_remaining'], 0, 86400, 'review delay')
    episodes = state.get('episodes', [])
    if not isinstance(episodes, list) or len(episodes) > 12:
        raise ValueError('Invalid activity episodes')
    for episode in episodes:
        if not isinstance(episode, dict):
            raise ValueError('Invalid activity episode')
        result['episodes'].append({'at': _number(episode.get('at'), 0, 1e12, 'episode time'),
                                   'summary': _text(episode.get('summary'), 512, 'episode summary')})
    return result


def _decision(value, simulated):
    if not isinstance(value, dict) or value.get('operation') not in OPERATIONS:
        raise ValueError('Invalid director operation')
    result = {'operation': value['operation'], 'activity': None,
              'wake_on': _wake(value.get('wake_on', [])), 'review_after': None,
              'summary': _text(value.get('summary'), 512, 'decision summary'), 'actions': [], 'reply': None,
              'camera': value.get('camera'), 'web': None, 'ambient_reply': None}
    if result['camera'] not in (None, 'open', 'capture'):raise ValueError('Invalid camera action')
    if value.get('web') is not None:
        web=value['web']
        if not isinstance(web,dict) or result['camera'] or value.get('reply') is not None:raise ValueError('Invalid web request')
        result['web']={'query':' '.join(_text(web.get('query'),256,'web query').split())}
        if not result['web']['query']:raise ValueError('Empty web query')
    if value.get('ambient_reply') is not None:
        ambient=value['ambient_reply']
        if not isinstance(ambient,dict):raise ValueError('Invalid ambient reply')
        result['ambient_reply']={'episode_id':_text(ambient.get('episode_id'),64,'episode id'),
                                 'text':_text(ambient.get('text'),180,'ambient reply')}
    if value.get('activity') is not None:
        result['activity'] = _activity(value['activity'], simulated)
    if result['operation'] in ('start', 'suspend') and result['activity'] is None:
        raise ValueError('Starting or suspending needs an activity')
    if value.get('review_after') is not None:
        result['review_after'] = _number(value['review_after'], .1, 86400, 'review delay')
    actions = value.get('actions', [])
    if not isinstance(actions, list) or len(actions) > 2:
        raise ValueError('At most two expressive actions per decision')
    for action in actions:
        if not isinstance(action, dict) or action.get('expression') not in EXPRESSIONS:
            raise ValueError('Invalid expressive action')
        result['actions'].append({'expression': action['expression'],
                                  'duration': _number(action.get('duration', 1), .1, 8, 'expression duration'),
                                  'x': _number(action.get('x', 0), -1, 1, 'gaze x'),
                                  'y': _number(action.get('y', 0), -1, 1, 'gaze y')})
    if value.get('reply') is not None:
        reply=value['reply']
        if not isinstance(reply,dict):raise ValueError('Invalid conversation reply')
        result['reply']={'turn_id':_text(reply.get('turn_id'),64,'turn id'),
                         'text':_text(reply.get('text'),400,'spoken reply')}
    return result


class ScriptedDirector:
    """A deliberately small stand-in for a model, driven by facts and pursuits.

    `available`, `delay`, and `timeout` are mutable fault-injection controls for
    replay tests. Delay is wall time; all activity deadlines use the caller clock.
    """
    def __init__(self, delay=0, available=True, timeout=2):
        self.delay = delay
        self.available = available
        self.timeout = timeout

    def decide(self, request):
        delay = self.delay
        available = self.available
        if delay:
            time.sleep(min(30, max(0, delay)))
        if not available:
            raise RuntimeError('Scripted director is unavailable')
        activity = request['activity']
        suspended = request['suspended']
        changes = request['changes']
        reason = request['wake_reason']
        types = {change['type'] for change in changes}
        base = {'operation': 'continue', 'wake_on': sorted(WAKE_TYPES),
                'review_after': request.get('review_after_remaining'), 'actions': [],
                'summary': 'Continue observing without a visible reaction.'}
        conversation=(request.get('conversation') or {}).get('current')
        if conversation:
            return dict(base, reply={'turn_id':conversation['turn_id'],
                        'text':"I'm here with you. My connection is resting, but we can still spend a quiet moment together."},
                        summary='Acknowledge the explicit conversation with a local fallback.')
        if reason == 'startup' and activity:
            base['wake_on'] = request.get('wake_on', base['wake_on'])
            base['review_after'] = request.get('review_after_remaining')
            base['summary'] = 'Resume the remembered interest with fresh observations; the offline interval is unknown.'
            return base
        if 'touch' in types:
            return dict(base, operation='suspend' if activity and activity['kind'] != 'rest' else 'start',
                        activity={'id': 'attend-touch', 'goal': 'Enjoy this touch, then return to the prior interest.',
                                  'kind': 'observe'}, review_after=3,
                        actions=[{'expression': 'content', 'duration': 1.2}],
                        summary='A physical interaction interrupted the current interest. Give it a moment of attention.')
        if 'presence.arrived' in types:
            return dict(base, operation='suspend' if activity and activity['kind'] != 'rest' else 'start',
                        activity={'id': 'watch-arrival', 'goal': 'Briefly attend to an anonymous arrival.', 'kind': 'observe'},
                        review_after=4, actions=[{'expression': 'happy', 'duration': 1.2}],
                        summary='Someone appeared nearby. Acknowledge the arrival without inferring identity or demanding a reply.')
        motion = next((change for change in reversed(changes) if change['type'] == 'motion.changed'), None)
        if motion:
            direction = motion.get('direction', [0, 0])
            return dict(base, operation='suspend' if activity and activity['kind'] != 'rest' else 'start',
                        activity={'id': 'watch-motion', 'goal': 'Watch the changed motion, then reconsider.', 'kind': 'observe'},
                        review_after=3, actions=[{'expression': 'curious', 'duration': 1, 'x': direction[0], 'y': direction[1]}],
                        summary='Movement changed enough to investigate briefly. The prior pursuit can wait.')
        if 'light.changed' in types:
            return dict(base, operation='suspend' if activity and activity['kind'] != 'rest' else 'start',
                        activity={'id': 'watch-light', 'goal': 'Consider the changed light.', 'kind': 'observe'},
                        review_after=3, actions=[{'expression': 'curious', 'duration': .8}],
                        summary='The light changed. Notice it briefly rather than turning it into a demand for attention.')
        if reason == 'review' and suspended:
            return dict(base, operation='resume', summary='The brief interruption has settled. Resume the earlier interest.')
        completed = any(result.get('kind') == 'simulated_work' and result.get('status') == 'completed'
                        for result in request['results'])
        if reason == 'task_completed' or completed or (reason == 'review' and activity and activity['kind'] == 'observe'):
            return dict(base, operation='rest', review_after=None,
                        summary='This interest has reached a stopping point. Rest until something relevant changes.')
        if activity is None:
            if request['simulated']:
                return dict(base, operation='start',
                            activity={'id': 'simulated-pattern', 'goal': 'Simulate arranging a small pattern of imaginary pebbles.',
                                      'kind': 'simulated_work', 'duration': 40},
                            actions=[{'expression': 'focused', 'duration': 1.5}],
                            summary='Begin a labelled simulated pursuit; its progress is a demonstration, not a real-world accomplishment.')
            return dict(base, operation='start',
                        activity={'id': 'watch-surroundings', 'goal': 'Watch for meaningful environmental changes.', 'kind': 'observe'},
                        review_after=45, actions=[{'expression': 'curious', 'duration': 1}],
                        summary='Settle into quiet observation and choose one later opportunity to rest.')
        return base

    __call__ = decide


class ActivityRuntime:
    def __init__(self, director, now, restored=None, perception_config=None, simulated=False, conversation_enabled=False,
                 local_seed=None, local_now=0, local_families=None):
        self.director = director
        self.simulated = bool(simulated)
        # Same lifecycle owner, separate execution health from remote cognition.
        # Virtual object state never enters the legacy character checkpoint.
        self.independent = None if local_seed is None else IndependentActivities(local_seed, local_now, local_families)
        self.perception = Perception(perception_config)
        self.activity = None
        self.suspended = None
        self.wake_on = []
        self.review_at = None
        self.summary = 'Waiting for the first director opportunity.'
        self.episodes = []
        self.revision = 0
        self.available = False
        self.last_error = None
        self.touching = False
        self._trace = []
        self._pending = {}
        self._reason = 'startup'
        self._results = []
        self._inflight = None
        self._request_number = 0
        self._action_number = 0
        self._actions = {}
        self._clock = now
        self._closed = False
        self._jobs = queue.Queue(maxsize=1)
        self._completed = queue.Queue(maxsize=1)
        self._worker = None
        self._restored_elapsed = None
        self.environment=None;self.ambient_out=[];self.episode_attention=False
        self.passive_visual=None
        self.conversation_enabled=bool(conversation_enabled)
        self._conversation=None
        self._conversation_history=[]
        self._replies={}
        self.session=None
        self._session_prior=None
        self._camera_requested=False;self._web_requested=None
        if restored is not None:
            data = validate_persistent(restored)
            if data['simulated'] != self.simulated:
                raise ValueError('Cannot mix simulation and production activity memories')
            self.activity = data['activity']
            self.suspended = data['suspended']
            self.wake_on = data['wake_on']
            self.summary = data['summary']
            self.episodes = data['episodes']
            self._restored_elapsed = max(0, now - data['saved_at'])
            if data['review_remaining'] is not None:
                self.review_at = now + max(.1, data['review_remaining'])
            self._note(now, 'restore', elapsed=self._restored_elapsed,
                       summary='Fresh observations required; no offline events reconstructed.')
        self._wake('startup', now)
        if director is not None:
            self._worker = threading.Thread(target=self._work, daemon=True, name='pip-director')
            self._worker.start()

    def _note(self, now, kind, **fields):
        entry = copy.deepcopy(fields)
        entry.update(at=now, kind=kind, simulated=self.simulated)
        self._trace.append(entry)
        del self._trace[:-256]

    def drain_trace(self):
        result, self._trace = self._trace, []
        return result

    def _work(self):
        while True:
            request = self._jobs.get()
            if request is None:
                return
            try:
                callback = getattr(self.director, 'decide', self.director)
                value, error = callback(copy.deepcopy(request)), None
            except Exception as exc:  # Director faults must never take down the body loop.
                value, error = None, str(exc)[:256] or type(exc).__name__
            self._completed.put((request['request_id'], request['revision'], value, error))

    def _wake(self, reason, now, event=None):
        if event is not None:
            self._pending[(event['type'], event.get('source', ''))] = copy.deepcopy(event)
            while len(self._pending) > 16:
                del self._pending[next(iter(self._pending))]
        if (reason=='environment' and self._conversation is not None and self._inflight is not None
                and self._inflight.get('conversation_turn_id')==self._conversation['turn_id']):
            self._note(now,'coalesced',reason='Keep the explicit conversation response; reconsider environmental changes afterward.')
            return
        self.revision += 1
        # Physical release outranks changes; startup remains distinguishable on restore.
        if reason == 'touch' or self._reason != 'touch':
            self._reason = reason
        self._note(now, 'wake', reason=reason, revision=self.revision)

    def begin_session(self, session_id, now):
        session_id=_text(session_id,64,'session id')
        if self.session==session_id:return
        if self.session:self.end_session(now)
        self._session_prior=self.persistent(now)
        self.cancel_conversation(now)
        self.session=session_id
        self._conversation_history=[]
        self._replies={}
        self.revision+=1

    def end_session(self, now):
        if self.session is None:return
        self.cancel_conversation(now)
        prior=self._session_prior
        for key in ('activity','suspended','wake_on','summary','episodes'):
            setattr(self,key,copy.deepcopy(prior[key]))
        self.review_at=None if prior['review_remaining'] is None else now+prior['review_remaining']
        self.session=None;self._session_prior=None
        self._conversation_history=[];self._replies={};self._results=[]
        self._trace=[]
        self._camera_requested=False;self._web_requested=None
        self._wake('startup',now)

    def converse(self, text, turn_id, now, visual=None, camera_available=False, web_available=False, search_query=None):
        if not self.conversation_enabled:raise ValueError('Conversation is not enabled')
        text=_text(text,1000,'conversation text').strip()
        if not text:raise ValueError('Conversation text is empty')
        turn_id=_text(turn_id,64,'turn id')
        if search_query is not None:
            if not web_available:raise ValueError('Search unavailable')
            search_query=' '.join(_text(search_query,256,'web query').split())
            if not search_query:raise ValueError('Empty web query')
        previous=self.conversation_status(turn_id)
        if previous['status']!='unknown':
            if not (self._camera_requested and self._conversation and
                    self._conversation['turn_id']==turn_id and visual):return previous
        self.cancel_conversation(now)
        self._replies.pop(turn_id,None)
        self._camera_requested=False;self._web_requested=None
        self._conversation={'turn_id':turn_id,'text':text,'at':now,
                            'visual':copy.deepcopy(visual),'camera_available':bool(camera_available),
                            'web_available':bool(web_available),'web':None}
        self._wake('conversation',now)
        if search_query is not None:
            self._web_requested={'query':search_query}
            self._reason=None
        return self.conversation_status(turn_id)

    def web_result(self, turn_id, result, now):
        if not self._conversation or self._conversation['turn_id']!=turn_id or not self._web_requested:
            raise ValueError('No matching pending web request')
        if result['query']!=self._web_requested['query']:raise ValueError('Search query mismatch')
        self._conversation['web']=copy.deepcopy(result)
        self._web_requested=None
        self._wake('conversation',now)
        return self.conversation_status(turn_id)

    def cancel_conversation(self,now,turn_id=None):
        if self._conversation is None or (turn_id is not None and self._conversation['turn_id']!=turn_id):return
        self._remember_reply(self._conversation['turn_id'],{'status':'cancelled'})
        self._conversation=None
        self._camera_requested=False;self._web_requested=None
        self.revision+=1
        if self._reason=='conversation':self._reason='environment' if self._pending else None
        self._note(now,'conversation_cancelled',reason='A newer interaction superseded the pending reply.')

    def _remember_reply(self,turn_id,value):
        self._replies[turn_id]=dict(value,turn_id=turn_id)
        while len(self._replies)>8:del self._replies[next(iter(self._replies))]

    def conversation_status(self,turn_id):
        if self._conversation is not None and self._conversation['turn_id']==turn_id:
            if self._web_requested:return {'turn_id':turn_id,'status':'web_requested','web':copy.deepcopy(self._web_requested)}
            if self._camera_requested:return {'turn_id':turn_id,'status':'camera_requested','camera':self._camera_requested}
            return {'turn_id':turn_id,'status':'thinking' if self._inflight and
                    self._inflight.get('conversation_turn_id')==turn_id else 'queued'}
        return copy.deepcopy(self._replies.get(turn_id,{'turn_id':turn_id,'status':'unknown'}))

    def _events(self, events, now):
        for event in events:
            if self.episode_attention and event.get('source') in ('fp4.light','fp4.accelerometer') and event.get('type') in ('light.changed','motion.changed'):
                self._note(now,'attention',event=event,wake=False,reason='Learned environmental episodes own this source; raw observations remain available.')
                continue
            relevant = event.get('type') in self.wake_on
            salience = event.get('salience', 0)
            should_wake = salience >= .5 or (relevant and salience >= .15 and not event.get('habituated'))
            self._note(now, 'attention', event=event, wake=should_wake,
                       reason='meaningful subscribed or salient change' if should_wake else 'below attention threshold or habituated')
            if should_wake:
                self._wake('environment', now, event)

    def observe(self, observation, now):
        if self._closed:
            raise RuntimeError('Activity runtime is closed')
        if not isinstance(observation, dict):
            raise ValueError('Observation must be an object')
        if observation.get('simulated') and not self.simulated:
            raise ValueError('Simulated observations require isolated simulation mode')
        value = copy.deepcopy(observation)
        value.setdefault('simulated', False)
        if self.simulated:
            value['simulated'] = True
        self._note(now, 'observation', observation=value)
        self._events(self.perception.ingest(value, now), now)

    def touch(self, event, now):
        if event.get('source') not in ('evdev', 'qt-touch') and not (self.simulated and event.get('source') in ('simulation', 'simulated', 'replay')):
            self._note(now, 'attention', wake=False, reason='Ignoring nonphysical control touch.')
            return
        kind = event.get('event', event.get('kind'))
        if kind == 'contact':
            self.touching = True
            self.revision += 1
            self._note(now, 'attention', wake=False, reason='Physical contact interrupts; wait for release.', revision=self.revision)
        elif kind in ('tap', 'double_tap', 'stroke', 'hold'):
            self.touching = False
            self._wake('touch', now, {'type': 'touch', 'source': 'touch', 'at': now,
                                      'gesture': kind, 'simulated': self.simulated})

    def sync_touch(self, touching, now):
        """Reconcile an authoritative body snapshot after a lost event datagram.

        This recovers attention scheduling only. It never invents a completed
        gesture, duration, or evidence for the separate relationship learner.
        """
        if type(touching) is not bool:
            raise ValueError('Body touch state must be boolean')
        if touching == self.touching:
            return
        self.touching = touching
        if touching:
            self.revision += 1
            self._note(now, 'attention', wake=False, reason='Body snapshot recovered contact; wait for release.',
                       revision=self.revision)
        else:
            self._wake('touch', now, {'type': 'touch', 'source': 'body_snapshot', 'at': now,
                                      'gesture': 'release_recovered', 'recovered': True,
                                      'simulated': self.simulated})

    def _advance_work(self, now):
        elapsed = max(0, now - self._clock)
        self._clock = max(self._clock, now)
        if self.touching or not self.available or not self.activity or self.activity['kind'] != 'simulated_work':
            return
        activity = self.activity
        remaining = max(0, activity.get('remaining', activity['duration']) - elapsed)
        activity['remaining'] = remaining
        percent = round(100 * (1 - remaining / activity['duration']))
        activity['progress'] = f'Simulated progress: {percent}%.'
        if remaining == 0:
            result = {'id': activity['id'], 'kind': 'simulated_work', 'status': 'completed',
                      'simulated': True, 'summary': 'Labelled mock pursuit completed; no external work performed.'}
            self._results.append(result)
            self._results = self._results[-8:]
            self._note(now, 'completion', result=result)
            self.activity = None
            self._wake('task_completed', now)

    def _request(self, now, character_context):
        self._request_number += 1
        request = {'request_id': self._request_number, 'revision': self.revision,
                   'environment':copy.deepcopy(self.environment),
                   'at': now, 'wake_reason': self._reason, 'changes': list(self._pending.values()),
                   'observations': self.perception.snapshot(now),
                   'activity': copy.deepcopy(self.activity), 'suspended': copy.deepcopy(self.suspended),
                   'wake_on': list(self.wake_on),
                   'review_after_remaining': None if self.review_at is None else max(.1, self.review_at - now),
                   'results': copy.deepcopy(self._results), 'memories': copy.deepcopy(self.episodes[-8:]),
                   'character': copy.deepcopy(character_context), 'simulated': self.simulated,
                   'restored_elapsed_seconds': self._restored_elapsed,
                   'conversation': {'session_id':self.session,'current':copy.deepcopy(self._conversation),
                                    'recent':copy.deepcopy(self._conversation_history) if self._conversation else []} if self.conversation_enabled else None,
                   'capabilities': {'observe': True, 'expressions': sorted(EXPRESSIONS),
                                    'wait': True, 'rest': True, 'simulated_work': self.simulated,
                                    'speech':self.conversation_enabled and self._conversation is not None}}
        # Visual sensing never wakes the director. Fresh anonymous facts can
        # inform a deliberately requested conversation, without entering pursuits
        # or durable activity episodes. Raw frames and tracking IDs stay local.
        visual=self.passive_visual
        if (self._conversation is not None and isinstance(visual,dict) and visual.get('available') is True
                and isinstance(visual.get('at'),(int,float)) and 0<=now-visual['at']<3):
            request['passive_visual']={key:copy.deepcopy(visual[key]) for key in
                ('at','available','faces','hands','attention') if key in visual}
        self._pending.clear()
        self._reason = None
        self._restored_elapsed = None
        self._inflight = {'id': self._request_number, 'revision': self.revision, 'at': now, 'timed_out': False,
                          'conversation_turn_id':self._conversation['turn_id'] if self._conversation else None,
                          'results': copy.deepcopy(self._results)}
        inspected=copy.deepcopy(request)
        current=(inspected.get('conversation') or {}).get('current')
        if current and current.get('web'):
            current['web']={key:current['web'][key] for key in ('query','error')}
            current['web']['evidence']='Page text omitted from trace; transient director input only.'
        self._note(now, 'request', request=inspected)
        self._jobs.put_nowait(request)

    def _apply(self, decision, now, quiet, body_available):
        ambient=decision.get('ambient_reply')
        if ambient is not None:
            eligible=next((e for e in (self.environment or {}).get('episodes',[]) if e['id']==ambient['episode_id'] and not e['acknowledged'] and now<=e['expires_at']),None)
            if eligible and body_available and not quiet and not self.session and not self._conversation and not self.touching and not (self.environment or {}).get('speech_blocked',True):
                self.ambient_out.append(dict(ambient,expires_at=eligible['expires_at']))
                self.ambient_out=self.ambient_out[-4:]
        reply=decision['reply']
        if decision.get('web'):
            if not self._conversation or not self._conversation.get('web_available') or self._conversation.get('web'):
                raise ValueError('Search requires an eligible conversation')
            self._web_requested=decision['web']
            return []
        if decision.get('camera'):
            if (self._conversation is None or not self._conversation.get('camera_available') or reply is not None
                    or (decision['camera']=='open' and self.session)
                    or (decision['camera']=='capture' and not self.session)):
                raise ValueError('Camera opening requires an eligible conversation')
            self._camera_requested=decision['camera']
            return []
        if reply is not None and (self._conversation is None or reply['turn_id']!=self._conversation['turn_id']):
            raise ValueError('Speech requires the current explicit conversation turn')
        if self._conversation is not None and reply is None:
            raise ValueError('The explicit conversation needs a reply')
        # Explicit dialogue and web evidence never become activity episodes.
        if self._conversation is None:
            operation = decision['operation']
            incoming = decision['activity']
            if operation == 'suspend':
                # One suspension slot: preserve the earlier pursuit during layered interruptions.
                if self.activity and self.activity['kind'] != 'rest' and self.suspended is None:
                    self.suspended = self.activity
                self.activity = incoming
            elif operation == 'start':
                self.activity = incoming
            elif operation == 'continue' and incoming is not None:
                if self.activity is None or incoming['id'] != self.activity['id']:
                    raise ValueError('Continue cannot replace the active activity')
                self.activity.update({key: value for key, value in incoming.items() if key in ('goal', 'progress')})
            elif operation == 'resume':
                if self.suspended is None:
                    raise ValueError('There is no suspended pursuit to resume')
                self.activity, self.suspended = self.suspended, None
            elif operation == 'finish':
                self.activity = None
            elif operation == 'rest':
                self.activity = {'id': 'rest', 'goal': 'Rest while sensing remains active.', 'kind': 'rest',
                                 'progress': 'Waiting for a relevant change.', 'simulated': self.simulated}
            self.wake_on = decision['wake_on']
            self.review_at = None if decision['review_after'] is None else now + decision['review_after']
            self.summary = decision['summary']
            self.episodes.append({'at': now, 'summary': self.summary})
            self.episodes = self.episodes[-12:]
            self.available = True
            self.last_error = None
            self._clock = now
            self._note(now, 'decision', operation=operation, summary=self.summary, wake_on=self.wake_on,
                       review_at=self.review_at)
            self._note(now, 'activity', activity=self.activity, suspended=self.suspended)
        if reply is not None:
            label=''
            visual=self._conversation.get('visual')
            if visual:label=f" [Image: {visual['facing']} camera, captured {visual['captured_at']}; earlier observation, not live video.]"
            self._conversation_history.extend([{'role':'user','content':self._conversation['text']+label},
                                               {'role':'assistant','content':reply['text']}])
            self._conversation_history=self._conversation_history[-8:]
            web=self._conversation.get('web')
            sources=[] if not web else [{'title':item['title'],'url':item['url'],
                'read':any(page.get('requested_url',page['url'])==item['url'] for page in web['pages'])} for item in web['results']]
            self._remember_reply(reply['turn_id'],{'status':'ready','text':reply['text'],'sources':sources})
            self._conversation=None
            if self._pending:self._reason='environment'
            self._note(now,'conversation_ready',turn_id=reply['turn_id'])
        actions = []
        for action in decision['actions']:
            self._action_number += 1
            action_id = f'action-{self._action_number}'
            command = f"offer {action['expression']} {action['duration']:g} {action['x']:g} {action['y']:g}"
            output = dict(action, id=action_id, command=command, simulated=self.simulated)
            self._actions[action_id] = self.revision
            while len(self._actions) > 32:
                del self._actions[next(iter(self._actions))]
            self._note(now, 'action', **output)
            if quiet or not body_available or self.touching:
                self.action_result(action_id, {'accepted': False, 'reason': 'quiet' if quiet else 'body unavailable or physical touch'}, now)
            else:
                actions.append(output)
        return actions

    def step(self, now, context, quiet=False, body_available=True):
        if self._closed:
            return []
        self._events(self.perception.tick(now), now)
        self._advance_work(now)
        actions = []
        if self._inflight:
            timeout = _number(getattr(self.director, 'timeout', 2), .05, 30, 'director timeout')
            if now - self._inflight['at'] >= timeout and not self._inflight['timed_out']:
                self._inflight['timed_out'] = True
                self.available = False
                self.last_error = 'Director response timed out; local behavior remains available.'
                self._note(now, 'error', error=self.last_error)
        try:
            request_id, revision, value, error = self._completed.get_nowait()
        except queue.Empty:
            pass
        else:
            inflight = self._inflight
            self._inflight = None
            if (inflight is None or request_id != inflight['id'] or
                    revision != self.revision or inflight['timed_out'] or self.touching):
                self._note(now, 'stale', request_id=request_id, revision=revision,
                           current_revision=self.revision, reason='Superseded, interrupted, or timed out result discarded.')
                if self._conversation is not None:self._reason='conversation'
            elif error:
                self.available = False
                self.last_error = error
                self._note(now, 'error', error=error)
            else:
                try:
                    decision = _decision(value, self.simulated)
                    actions = self._apply(decision, now, quiet, body_available)
                    self._results = [result for result in self._results if result not in inflight['results']]
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    self.available = False
                    self.last_error = str(exc)
                    self._note(now, 'error', error=self.last_error)
        if self.review_at is not None and now >= self.review_at:
            self.review_at = None
            self._wake('review', now)
        if (self.director is not None and self._inflight is None and self._reason is not None and not self.touching
                and not self._camera_requested and not self._web_requested and (not self.session or self._conversation is not None)):
            self._request(now, context)
        return actions

    def action_result(self, action_id, result, now):
        revision = self._actions.pop(action_id, None)
        if revision is None:
            return
        safe = {'accepted': result.get('accepted') is True,
                'reason': str(result.get('reason', 'accepted' if result.get('accepted') else 'declined'))[:256]}
        self._note(now, 'action_result', id=action_id, result=safe, superseded=revision != self.revision)
        self._results.append(dict(safe, id=action_id, kind='expression', simulated=self.simulated))
        self._results = self._results[-8:]

    def local_step(self, mono, body, quiet=False):
        """Progress local play independently of the director's availability."""
        if self.independent is None or self._closed:
            return {'active':False,'at':mono}
        if self.touching:body=dict(body,touching=True)
        return self.independent.tick(mono,body,quiet=quiet,
                                     session=bool(self.session or self._conversation))

    def context(self, now):
        baseline = None
        if self.available and self.activity is not None and not self.touching:
            baseline = {'observe': 'neutral', 'simulated_work': 'focused', 'rest': 'sleepy'}[self.activity['kind']]
        return {'available': self.available, 'busy': self._inflight is not None,
                'activity': copy.deepcopy(self.activity), 'suspended': copy.deepcopy(self.suspended),
                'wake_on': list(self.wake_on), 'review_at': self.review_at, 'summary': self.summary,
                'baseline': baseline, 'revision': self.revision, 'last_error': self.last_error,
                'simulated': self.simulated, 'perception': self.perception.snapshot(now),
                'episodes': copy.deepcopy(self.episodes), 'trace_count': len(self._trace),
                'session':self.session, 'touching':self.touching,
                'independent':self.independent.status() if self.independent else None}

    def persistent(self, now):
        if self.session:
            value=copy.deepcopy(self._session_prior);value['saved_at']=now
            return validate_persistent(value)
        return validate_persistent({'version': 1, 'saved_at': now, 'simulated': self.simulated,
                                    'activity': self.activity, 'suspended': self.suspended,
                                    'wake_on': self.wake_on,
                                    'review_remaining': None if self.review_at is None else max(0, self.review_at - now),
                                    'summary': self.summary, 'episodes': self.episodes})

    def close(self):
        self._closed = True
        # Never wait for an unavailable external director. Its sole worker is a daemon.
        try:
            self._jobs.put_nowait(None)
        except queue.Full:
            pass
