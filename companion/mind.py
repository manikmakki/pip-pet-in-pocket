#!/usr/bin/env python3
"""Run the local continuity layer. Rendering continues if this process is stopped."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import select
import secrets
import signal
import socket
import time

from continuity import Character, Store, load_profile
from activity import ActivityRuntime, ScriptedDirector


class Body:
    def __init__(self, address, directory):
        self.address = str(address)
        self.directory = Path(directory)
        self.client = None
        self.path = None
        self.counter = 0
        self.last_error = None

    def close(self):
        if self.client:
            self.client.close()
            self.client = None
        if self.path:
            self.path.unlink(missing_ok=True)
            self.path = None

    def request(self, command):
        try:
            if self.client is None:
                self.counter += 1
                self.path = self.directory/f'mind-{Path(self.address).stem}-{os.getpid()}-{self.counter}.sock'
                self.client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                self.client.settimeout(.18)
                self.client.bind(str(self.path))
                os.chmod(self.path, 0o600)
            self.client.sendto(command.encode(), self.address)
            result = json.loads(self.client.recv(32768))
            self.last_error = None
            return result
        except (OSError, ValueError) as error:
            self.last_error = str(error)
            self.close()
            return None


def environmental_reaction(environment, reaction, body, voice, now, mono, allowed):
    """One accepted expression may offer a fresh local call, never ambient TTS."""
    episode=environment.episodes.get(reaction['episode_id'])
    if episode is None or now>episode['expires_at']:return
    offered=body.request('offer '+reaction['expression']+' 1.5 0 0') if allowed else None
    # Claim even an unmapped/declined reaction now: it cannot become delayed speech.
    if not environment.claim(episode['id'],now,'local'):return
    accepted=False
    call='curiosity' if episode['kind']=='brightened' else (
        'surprise' if episode['kind'] in ('pickup','movement') and reaction['expression']=='surprised' else None)
    if call and offered and offered.get('accepted') is True:
        result=voice.request(json.dumps({'command':'vocal','call':call,'source':'environment',
            'event_id':episode['id'],'triggered_at':mono,'expires_at':mono+.5}))
        accepted=bool(result and result.get('accepted') is True)
    episode['delivery']='vocal' if accepted else 'silent'


def run(args):
    os.umask(0o077)
    path = Path(args.socket)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = open(str(path)+'.lock', 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    path.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server.bind(str(path))
    os.chmod(path, 0o600)
    server.setblocking(False)
    store = Store(args.state_dir)
    state_lock = open(store.directory/'writer.lock', 'a')
    fcntl.flock(state_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    character = Character(load_profile(args.profile), store.load(time.time()), time.time())
    director = None
    if args.director == 'llm':
        from llm import LLMDirector
        director=LLMDirector(args.llm_base_url,args.llm_model,args.llm_timeout,image_root=path.parent)
    elif args.director == 'scripted':
        director=ScriptedDirector()
    perception_config = json.loads(Path(args.perception_config).read_text()) if args.perception_config else None
    attention = ActivityRuntime(director, time.time(),
                                restored=character.state.get('attention'),
                                perception_config=perception_config, simulated=args.simulation,
                                conversation_enabled=getattr(args,'conversation',False),
                                local_seed=secrets.randbits(128), local_now=time.monotonic())
    attention.independent.development = character.development
    attention.independent.simulated = args.simulation
    character.development.isolated = args.simulation
    environment=None;calibration_error=None
    calibration_path=Path(args.environment_state) if getattr(args,'environment_state',None) else None
    if calibration_path:
        from environment import Environment
        restored=None
        try:
            if calibration_path.exists():restored=json.loads(calibration_path.read_text())
            policy_path=getattr(args,'environment_policy',None)
            policy=json.loads(Path(policy_path).read_text()) if policy_path else None
            environment=Environment(restored,policy)
        except (ValueError,TypeError,KeyError,OSError) as error:
            calibration_error=str(error)[:160];environment=Environment()
    if attention:attention.episode_attention=environment is not None
    store.save(character.state)
    ambient_voice=Body(path.parent/'voice.sock',path.parent)
    body = Body(args.body_socket, path.parent)
    running = True
    last_save = time.monotonic()
    next_status = 0
    next_body = 0
    next_vocal_quiet = 0
    last_baseline = None
    last_baseline_sent = 0
    body_state = None
    body_sampled_at = 0
    started = time.monotonic()
    notes_seen = 0
    observations = {'received': 0, 'accepted_touch_events': 0, 'ignored': 0}
    attention_trace = []
    attention_signature = None
    local_presenting = False

    def checkpoint():
        if attention:
            character.state['attention'] = attention.persistent(time.time())
        store.save(character.state)
        if environment and calibration_path:
            calibration_path.parent.mkdir(parents=True,exist_ok=True)
            temporary=calibration_path.with_suffix('.new')
            temporary.write_text(json.dumps(environment.persistent(),allow_nan=False)+'\n')
            os.replace(temporary,calibration_path)

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def status():
        return {'environment':environment.context() if environment else None,'calibration_error':calibration_error,
                'ok': True, 'continuity': character.context(time.time()),
                'storage': str(store.directory), 'storage_recovery': store.recovery,
                'body_connected': body_state is not None, 'body_error': body.last_error,
                'body': body_state, 'recent_decisions': character.notes[-10:],
                'observations': observations.copy(),
                'attention': attention.context(time.time()) if attention else None,
                'director':director.status() if attention and hasattr(director,'status') else {'kind':args.director},
                'simulation': args.simulation,
                'body_snapshot_age_seconds': round(max(0, time.time()-body_sampled_at), 3) if body_sampled_at else None}

    def cancel_play(reason, terminate=False):
        nonlocal local_presenting
        mono=time.monotonic()
        attention.independent.pause(mono, reason, terminate)
        if local_presenting or terminate:
            packet=({'active':False,'at':mono} if terminate or reason=='Deliberate session' else
                    attention.independent.paused_snapshot(mono,body_state or {}))
            result=body.request('activity '+json.dumps(packet))
            local_presenting=bool(result and result.get('presented'))

    def command(message):
        nonlocal running
        cmd = message.get('command')
        now = time.time()
        if cmd == 'status':
            return status()
        if cmd == 'development':
            return {'ok':True, **character.development.inspect()}
        if cmd == 'development_learning':
            if type(message.get('enabled')) is not bool:raise ValueError('enabled must be boolean')
            character.development.enabled=message['enabled']
            return {'ok':True, **character.development.inspect()}
        if cmd == 'memory':
            return {'ok': True, 'identity': character.state['id'],
                    'memory': character.state['recent'], 'preferences': character.preferences(),
                    'counts': character.state['counts'], 'encounters': character.state['encounters']}
        if cmd == 'profile':
            return {'ok': True, 'profile': character.profile}
        if cmd == 'attention':
            return {'ok': True, 'attention': attention.context(now) if attention else None,
                    'simulation': args.simulation}
        if cmd == 'trace':
            records = attention_trace[-64:]
            while records and len(json.dumps(records).encode()) > 48000:
                records = records[1:]
            return {'ok': True, 'trace': records, 'simulation': args.simulation,
                    'omitted': len(attention_trace)-len(records)}
        if cmd == 'independent':
            return {'ok':True, 'independent':attention.independent.status(trace=True)}
        if cmd=='environment':return {'ok':True,'environment':environment.context() if environment else None,
            'trace':list(environment.trace) if environment else []}
        if cmd=='power':
            if environment:environment.set_power(message.get('online'),now)
            return {'ok':True}
        if cmd == 'observe':
            if attention is None:
                raise ValueError('Observation ingestion requires a director')
            observation = message.get('observation')
            if not isinstance(observation, dict):
                raise ValueError('Expected an observation object')
            if observation.get('simulated', False) and not args.simulation:
                raise ValueError('Use an isolated replay for simulated observations')
            attention.observe(observation, now)
            if environment:environment.observe(observation,now)
            return {'ok': True, 'attention': attention.context(now)}
        if cmd in ('converse','conversation','cancel_conversation','session_start','session_close','web_result'):
            if attention is None or not attention.conversation_enabled:
                raise ValueError('Conversation is not enabled')
            if cmd=='converse':
                # Recheck current capture permission for deliberate context use;
                # the periodic body cache may predate an opt-out or backgrounding.
                current_body=body.request('status')
                attention.passive_visual=current_body.get('passive_visual') if current_body and current_body.get('ok') else None
                visual=message.get('visual')
                if visual is not None:
                    from llm import validate_visual
                    visual=validate_visual(visual,path.parent)
                    if visual['session_id']!=attention.session:raise ValueError('Visual session mismatch')
                result=attention.converse(message.get('text'),message.get('turn_id'),now,
                    visual=visual,camera_available=message.get('camera_available') is True,
                    web_available=message.get('web_available') is True,search_query=message.get('search_query'))
            elif cmd=='web_result':
                from web_tool import validate_result
                result=attention.web_result(message.get('turn_id'),validate_result(message.get('result')),now)
            elif cmd=='session_start':
                cancel_play('Deliberate session')
                attention.begin_session(message.get('session_id'),now);result={'status':'started'}
            elif cmd=='session_close':
                attention.end_session(now)
                attention_trace.clear()
                (path.parent/'mind-status.json').unlink(missing_ok=True)
                result={'status':'closed'}
            elif cmd=='cancel_conversation':
                attention.cancel_conversation(now,message.get('turn_id'))
                result={'status':'cancelled'}
            else:
                turn_id=message.get('turn_id')
                if not isinstance(turn_id,str) or not 0<len(turn_id)<=64:raise ValueError('Invalid turn id')
                result=attention.conversation_status(turn_id)
            return dict(result,ok=True)
        if cmd == 'quiet':
            minutes = message.get('minutes', 30)
            if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 1 <= minutes <= 1440:
                raise ValueError('Quiet duration must be 1..1440 minutes')
            character.state['quiet_until'] = now+minutes*60
            cancel_play('Quiet: resting', terminate=True)
            ambient_voice.request(json.dumps({'command':'vocal_quiet','quiet':True,
                                             'expires_at':time.monotonic()+1}))
            character.pending_welcome = None
            character.dirty = True
            character.note(now, 'quiet', 'Spontaneous gestures paused by explicit request.', minutes=minutes)
        elif cmd == 'resume':
            character.state['quiet_until'] = 0
            character.next_cue = now+character._interval(character.mood(now) == 'resting')
            character.dirty = True
        elif cmd == 'flush':
            character.advance(now)
            checkpoint()
            character.dirty = False
        elif cmd == 'stop':
            running = False
        else:
            raise ValueError('Unknown command')
        return {'ok': True}

    store.journal({'at': time.time(), 'kind': 'startup', 'reason': store.recovery,
                   'identity': character.state['id']})
    print(json.dumps({'ready': True, 'name': character.profile['name'], 'state_dir': str(store.directory),
                      'recovery': store.recovery}), flush=True)
    try:
        while running and (not args.duration or time.monotonic()-started < args.duration):
            readable, _, _ = select.select([server], [], [], .1)
            if readable:
                # Bound work so input floods cannot starve persistence or decision making.
                for _ in range(64):
                    try:
                        data, peer = server.recvfrom(65536)
                    except BlockingIOError:
                        break
                    reply = None
                    try:
                        message = json.loads(data)
                        if not isinstance(message, dict):
                            raise ValueError('Expected an object')
                        if 'event' in message:
                            observations['received'] += 1
                            accepted = False if args.simulation else character.interaction(message, time.time())
                            observations['accepted_touch_events' if accepted else 'ignored'] += 1
                            if attention and message.get('source') in ('evdev', 'qt-touch'):
                                cancel_play('Physical touch')
                                attention.touch(message, time.time())
                        else:
                            reply = command(message)
                    except (ValueError, KeyError, TypeError, OverflowError) as error:
                        reply = {'ok': False, 'error': str(error)}
                    if peer and reply is not None:
                        try:
                            server.sendto(json.dumps(reply, allow_nan=False).encode(), peer)
                        except OSError:
                            pass
            if not running:
                break
            now, mono = time.time(), time.monotonic()
            character.advance(now)
            if mono >= next_body:
                body_state = body.request('status')
                body_sampled_at = now
                next_body = mono+(.25 if attention.independent.world else 1.)
                if attention and body_state is not None and type(body_state.get('touching')) is bool:
                    attention.sync_touch(body_state['touching'], now)
                if body_state is None:
                    last_baseline = None
                elif body_state.get('touching') and not character.touching:
                    # Recover a contact-start notification missed during a mind restart.
                    character.touching = True
                elif not body_state.get('touching'):
                    character.touching = False
            quiet = character.quiet_hours(now) or now < character.state['quiet_until']
            if mono>=next_vocal_quiet:
                ambient_voice.request(json.dumps({'command':'vocal_quiet','quiet':quiet,'expires_at':mono+1}))
                next_vocal_quiet=mono+.3
            if environment:
                active=bool(body_state and body_state.get('active') and body_state.get('visible'))
                blocked=bool(not body_state or body_state.get('following_hand') or body_state.get('voice_state')!='idle' or (body_state.get('camera') or {}).get('open') or (attention and attention._conversation))
                environment.controls(now,active,blocked,quiet)
                environment.tick(now)
                for reaction in environment.take_reactions():
                    episode=environment.episodes.get(reaction['episode_id'])
                    if episode is None:continue
                    cancel_play('Environmental attention')
                    if attention:
                        kind=episode['kind'];source='fp4.light' if kind in ('darkened','brightened') else 'fp4.accelerometer'
                        attention._wake('environment',now,{'type':'light.changed' if source=='fp4.light' else 'motion.changed',
                            'source':source,'episode_id':episode['id'],'at':episode['at'],'salience':.8})
                    environmental_reaction(environment,reaction,body,ambient_voice,now,mono,
                                           active and not quiet and not blocked)
                if attention:attention.environment=environment.context()
            if attention:
                actions = attention.step(now, character.context(now), quiet=quiet or attention.independent.occupied,
                                         body_available=body_state is not None)
                for action in actions:
                    result = body.request(action['command']) if body_state is not None else None
                    attention.action_result(action['id'], result or {'ok': False, 'accepted': False,
                                            'error': 'Body unavailable'}, time.time())
                while attention.ambient_out:
                    remark=attention.ambient_out.pop(0)
                    if environment:environment.claim(remark['episode_id'],now,'silent')
                for entry in attention.drain_trace():
                    attention_trace.append(entry)
                attention_trace[:] = attention_trace[-128:]
            # One authoritative local simulation. Presentation acknowledgement
            # commits outcomes; this path never wakes the cognitive director.
            packet=attention.local_step(mono,body_state or {},quiet=quiet)
            if packet['active'] or packet.get('visible'):
                result=body.request('activity '+json.dumps(packet))
                vocal=attention.independent.presented(result,time.monotonic())
                local_presenting=bool(result and (result.get('presented') or result.get('accepted')))
                if vocal:
                    ambient_voice.request(json.dumps(dict(vocal,command='vocal')))
                if not local_presenting or (packet['active'] and not result.get('accepted')):next_body=0
            elif local_presenting:
                body.request('activity '+json.dumps(packet));local_presenting=False
            while attention.independent.experiences:
                if character.development.bout(attention.independent.experiences.popleft()):
                    character.dirty=True
            activity_state = attention.context(now) if attention else None
            if activity_state and not activity_state.get('session'):
                signature = json.dumps({k: activity_state.get(k) for k in
                                        ('activity', 'suspended', 'wake_on', 'review_at', 'summary')}, sort_keys=True)
                if signature != attention_signature:
                    attention_signature = signature
                    character.dirty = True
                    store.journal({'at': now, 'kind': 'activity', 'summary': activity_state.get('summary'),
                                   'activity': activity_state.get('activity'), 'simulation': args.simulation})
            baseline = (activity_state.get('baseline') if activity_state else None) or character.baseline(now)
            if body_state is not None and (baseline != last_baseline or mono-last_baseline_sent >= 3):
                durations=character.development.durations()
                body.request('social_style '+str(durations['stroke'])+' '+str(durations['hold']))
                reply = body.request('baseline '+baseline)
                if reply and reply.get('ok'):
                    last_baseline = baseline
                    last_baseline_sent = mono
            if body_state is not None and not attention.independent.occupied and not (activity_state and activity_state.get('available') and activity_state.get('activity')):
                intent = character.intent(now)
                if intent:
                    reply = body.request(intent['command'])
                    if reply and reply.get('accepted'):
                        character.accepted(intent, now)
            # Notes are consumed into the bounded journal, with a small in-memory review window.
            for note in character.notes[notes_seen:]:
                store.journal(note)
                print(json.dumps(note), flush=True)
            notes_seen = len(character.notes)
            if notes_seen >= 48:
                character.notes = character.notes[-16:]
                notes_seen = len(character.notes)
            if (character.dirty and mono-last_save >= 2) or mono-last_save >= 120:
                checkpoint()
                character.dirty = False
                last_save = mono
            if mono >= next_status:
                temporary = path.parent/'mind-status.json.new'
                temporary.write_text(json.dumps(status(), indent=2, allow_nan=False)+'\n')
                os.replace(temporary, path.parent/'mind-status.json')
                next_status = mono+2
    finally:
        cancel_play('Shutdown', terminate=True)
        character.advance(time.time())
        try:
            checkpoint()
        finally:
            ambient_voice.request(json.dumps({'command':'vocal_cancel'}))
            if attention:
                attention.close()
            body.request('baseline auto')
            body.close()
            ambient_voice.close()
            server.close()
            path.unlink(missing_ok=True)
            state_lock.close()
            lock.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default=str(Path(__file__).parent/'personality.json'))
    parser.add_argument('--state-dir', default=str(Path(os.environ.get('XDG_STATE_HOME', Path.home()/'.local/state'))/'companion'))
    parser.add_argument('--socket', default='/tmp/companion/mind.sock')
    parser.add_argument('--body-socket', default='/tmp/companion/face.sock')
    parser.add_argument('--duration', type=float, default=0)
    parser.add_argument('--director', choices=['scripted', 'llm', 'none'], default='scripted')
    parser.add_argument('--llm-base-url',default='http://127.0.0.1:8000/v1')
    parser.add_argument('--llm-model',default='your-model-id')
    parser.add_argument('--llm-timeout',type=float,default=20)
    parser.add_argument('--conversation',action='store_true',help='Enable explicit, bounded conversation turns')
    parser.add_argument('--environment-state',help='Separate phone calibration file; enables local environmental reactions')
    parser.add_argument('--environment-policy',help='Optional bounded environmental attention settings')
    parser.add_argument('--perception-config', help='JSON map of source calibration settings')
    parser.add_argument('--simulation', action='store_true', help='Requires an isolated state directory; disables touch learning')
    args = parser.parse_args()
    if not (args.duration >= 0 and args.duration < float('inf')):
        parser.error('Duration must be finite and nonnegative')
    production_state = Path(os.environ.get('XDG_STATE_HOME', Path.home()/'.local/state'))/'companion'
    if args.simulation and (Path(args.state_dir).resolve() == production_state.resolve() or
                            production_state.resolve() in Path(args.state_dir).resolve().parents):
        parser.error('Simulation requires --state-dir outside the production character directory')
    run(args)
