#!/usr/bin/env python3
"""Real phone web/search/LLM/audio test with an isolated character and runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    production=Path.home()/'.local/state/pip-phone/character/state.json'
    before=hashlib.sha256(production.read_bytes()).hexdigest()
    report={'isolated':True,'checks':{},'turns':[],'errors':[]};serial=0;app=None
    with tempfile.TemporaryDirectory(prefix='pip-web-character-') as directory:
        state=Path(directory)
        def request(peer,message):
            nonlocal serial
            runtime=Path(json.loads((state/'runtime.json').read_text())['runtime']);serial+=1
            client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('web-test-'+str(serial)+'.sock')
            client.bind(str(local));client.settimeout(1)
            try:
                client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),str(runtime/(peer+'.sock')))
                value=json.loads(client.recv(65536))
                if not value.get('ok'):raise RuntimeError(str(value))
                return value
            finally:client.close();local.unlink(missing_ok=True)
        def wait(predicate,seconds=60):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                try:
                    value=predicate()
                    if value:return value
                except (OSError,ValueError,KeyError):pass
                if app.poll() is not None:raise RuntimeError('App exited')
                time.sleep(.08)
            raise TimeoutError('Test condition timed out')
        def voice():return request('voice',{'command':'status'})
        def turn(text):
            baseline=voice()['turns_completed'];started=time.monotonic()
            request('voice',{'command':'text','text':text});states=[]
            while time.monotonic()-started<85:
                value=voice()
                if not states or states[-1]!=value['state']:states.append(value['state'])
                if value['turns_completed']>baseline:
                    report['turns'].append({'text':text,'reply':value['last_reply'],'sources':value['sources'],
                        'web':value.get('web'),'states':states,'seconds':round(time.monotonic()-started,3)})
                    return value
                time.sleep(.1)
            raise TimeoutError('Conversation turn did not finish')
        try:
            app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),'--state-dir',directory],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait(lambda:(state/'runtime.json').exists(),10)
            wait(lambda:voice()['recognizer_ready'],30);wait(lambda:request('face','status')['active'],10)
            start=request('face','status');start_time=time.monotonic()
            value=turn('Search the web for Fairphone 4 official repair spare parts. Can I replace its battery myself?')
            report['checks']['fast_path_search_and_pages']=bool(value.get('web',{}).get('pages',0)>0 and value['sources'])
            report['checks']['visible_search_progress']='searching' in report['turns'][-1]['states']
            report['checks']['reply_not_connection_fallback']='connection' not in value['last_reply'].lower()
            capture=request('face','capture')
            args.output.with_suffix('.png').write_bytes(Path(capture['path']).read_bytes())
            # A model-selected lookup, rather than the local explicit-search fast path.
            value=turn('I need to verify the currently available spare parts for the Fairphone 4. Please check reliable sources before answering.')
            report['checks']['director_can_request_lookup']=bool(value.get('web') and value['web'].get('query'))
            value=turn('Thanks Pip, that was helpful!')
            report['checks']['ordinary_chat_does_not_search']=not value.get('web') and not value['sources']
            # Interrupt while the guarded tool is actually running, before it can submit evidence.
            request('voice',{'command':'text','text':'Search the web for Ubuntu Touch Fairphone 4 current support.'})
            wait(lambda:voice()['web_running'],5)
            completed=voice()['turns_completed'];begin=time.monotonic();request('voice',{'command':'cancel'})
            report['cancel_seconds']=time.monotonic()-begin
            report['checks']['search_cancel_immediate']=not voice()['web_running'] and report['cancel_seconds']<1
            time.sleep(1)
            report['checks']['cancel_never_speaks']=voice()['turns_completed']==completed
            # Search inside the camera session must not take another photo or leave the mic open.
            request('voice',{'command':'session_start'});wait(lambda:voice()['capturing'],12)
            frames=voice()['session_metrics']['frames']
            value=turn('Search the web for Fairphone 4 official repair guide.')
            report['checks']['camera_search_does_not_capture']=value['session_metrics']['frames']==frames
            report['checks']['camera_search_result_explicit']=bool(value.get('web') and (value['web']['pages']>0 or "can't verify" in value['last_reply']))
            wait(lambda:voice()['capturing'],3)
            request('voice',{'command':'session_close'})
            report['checks']['close_releases_resources']=not voice()['capturing'] and not voice()['web_running'] and not request('face','status')['camera']['open']
            finish=request('face','status');elapsed=time.monotonic()-start_time
            # Metric field names are kept in the report for inspection across frontend revisions.
            report['presentation']={'start':start,'finish':finish,'elapsed_seconds':elapsed}
            report['director']=request('mind',{'command':'status'})['director']
            request('mind',{'command':'flush'})
            saved=(state/'character/state.json').read_text()
            report['checks']['web_evidence_not_in_checkpoint']=all(t['text'] not in saved and t['reply'] not in saved for t in report['turns'])
        except Exception as error:
            report['errors'].append(str(error))
            for peer in ('voice','face','mind'):
                try:report[peer]=request(peer,'status' if peer=='face' else {'command':'status'})
                except Exception:pass
        finally:
            if app and app.poll() is None:
                app.terminate()
                try:app.wait(timeout=10)
                except subprocess.TimeoutExpired:app.kill();app.wait()
            if report['errors'] and (state/'last-session.json').exists():report['diagnostic']=json.loads((state/'last-session.json').read_text())
    report['checks']['production_character_byte_identical']=before==hashlib.sha256(production.read_bytes()).hexdigest()
    report['temporary_state_removed']=not state.exists()
    report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps({k:report[k] for k in ('passed','checks','errors','turns')}),flush=True)


if __name__=='__main__':main()
