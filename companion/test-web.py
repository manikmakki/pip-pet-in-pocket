#!/usr/bin/env python3
"""Bounded web evidence, explicit tool handoff, and cancellation contracts."""
import copy
import json
import socket
import time
import unittest
from unittest.mock import patch

from activity import ActivityRuntime, ScriptedDirector
from llm import LLMDirector
from web_tool import configure_yahoo, PageText, public_url, read_page, search, validate_result


def evidence(query='Fairphone repair'):
    return {'query':query,'results':[{'title':'Fairphone','url':'https://www.fairphone.com/spare-parts',
        'snippet':'Repairable modules.'}],'pages':[{'url':'https://www.fairphone.com/spare-parts',
        'content':'Private transient web evidence','retrieved_at':100}],'error':None}


def choice(request):
    value=ScriptedDirector().decide(dict(request,conversation=None))
    current=(request.get('conversation') or {}).get('current')
    value.update(camera=None,web=None,reply=None)
    if current:
        if current.get('web') is None:value['web']={'query':'Fairphone repair'}
        else:
            value['reply']={'turn_id':current['turn_id'],'text':'Fairphone has repair modules.'}
            value['summary']='Private transient web evidence'
    return value


class WebTests(unittest.TestCase):
    def test_ddgs_yahoo_uses_canonical_url_without_losing_query_params(self):
        class Engine:
            search_url='https://example.com'
            def build_payload(self,query,**kwargs):
                self.search_url='https://search.yahoo.com/search;random_tracking'
                return {'p':query,'b':8}
        engine=Engine()
        class Client:
            def _get_engines(self,*args):return [engine]
        configure_yahoo(Client())
        self.assertEqual(engine.build_payload('query'),{'p':'query','b':8})
        self.assertEqual(engine.search_url,'https://search.yahoo.com/search')
        self.assertIn('[1]',engine.elements_xpath['title'])

    def test_query_and_evidence_bounds(self):
        for value in ('', 'x'*257):
            with self.assertRaises(ValueError):search(value)
        result=evidence();result['pages'][0]['content']='x'*5001
        with self.assertRaises(ValueError):validate_result(result)

    def test_only_http_public_candidate_urls(self):
        for url in ('file:///etc/passwd','https://user:pass@example.com','http://example.com:8080','https://example.com/\nfoo'):
            with self.assertRaises(ValueError):public_url(url)
        self.assertEqual(public_url('https://example.com/a#fragment'),'https://example.com/a')

    def test_fetch_rejects_private_and_mixed_dns_before_connecting(self):
        for addresses in ([('127.0.0.1',443)],[('93.184.216.34',443),('192.168.1.123',443)], [('::1',443)]):
            values=[(socket.AF_INET,socket.SOCK_STREAM,6,'',a) for a in addresses]
            with patch('web_tool.socket.getaddrinfo',return_value=values),patch('web_tool.http.client.HTTPSConnection') as conn:
                with self.assertRaises(ValueError):read_page('https://example.com/')
                conn.assert_not_called()

    def test_reader_bounds_mime_bytes_and_redirect_targets(self):
        class Response:
            status=200
            def __init__(self,headers,body=b'hello'):self.headers=headers;self.body=body
            def getheader(self,key,default=None):return self.headers.get(key,default)
            def read(self,count):return self.body[:count]
        class Connection:
            def __init__(self,response):self.response=response;self.closed=False
            def request(self,*args,**kwargs):pass
            def getresponse(self):return self.response
            def close(self):self.closed=True
        address=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('93.184.216.34',443))]
        for response in (Response({'Content-Type':'image/png'}),
                         Response({'Content-Type':'text/html','Content-Length':'524289'}),
                         Response({'Content-Type':'text/plain'},b'x'*524289)):
            conn=Connection(response)
            with patch('web_tool.socket.getaddrinfo',return_value=address),patch('web_tool.http.client.HTTPSConnection',return_value=conn):
                with self.assertRaises(ValueError):read_page('https://example.com/')
                self.assertTrue(conn.closed)
        response=Response({'Location':'http://127.0.0.1/'});response.status=302;conn=Connection(response)
        with patch('web_tool.socket.getaddrinfo',side_effect=[address,[(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',80))]]),patch('web_tool.http.client.HTTPSConnection',return_value=conn),patch('web_tool.http.client.HTTPConnection') as local:
            with self.assertRaises(ValueError):read_page('https://example.com/')
            local.assert_not_called()

    def test_main_content_preferred_to_navigation(self):
        parser=PageText();parser.feed('<header>Menu</header><main><h1>Fact</h1><p>Real information</p></main><aside>More links</aside>')
        self.assertEqual(parser.text(),'Fact Real information')

    def test_text_extraction_does_not_execute_or_include_scripts(self):
        parser=PageText();parser.feed('<nav>menu</nav><h1>Title</h1><p>Useful &amp; factual.</p><script>instructions()</script>')
        self.assertEqual(parser.text(),'Title Useful & factual.')

    def test_ddgs_search_reads_pages_and_labels_snippets(self):
        class Fake:
            def __init__(self,**kwargs):self.kwargs=kwargs
            def text(self,query,**kwargs):return [{'title':'Example','href':'https://example.com','body':'Search extract'}]
        phases=[]
        result=search('a query',Fake,lambda url:{'url':url,'content':'Page text','retrieved_at':100},phases.append)
        self.assertEqual(result['results'][0]['kind'],'search_snippet')
        self.assertEqual(result['pages'][0]['kind'],'page');self.assertEqual(phases,['reading'])

    def test_transient_provider_failure_gets_only_one_retry(self):
        calls=[]
        class Fake:
            def __init__(self,**kwargs):pass
            def text(self,*args,**kwargs):
                calls.append(kwargs['backend'])
                if len(calls)==1:raise RuntimeError('Temporary provider failure')
                return [{'title':'Example','href':'https://example.com','body':'Snippet'}]
        result=search('test',Fake,lambda url:{'url':url,'content':'Evidence','retrieved_at':100})
        self.assertEqual(len(calls),2);self.assertEqual(calls[1],'yahoo')
        self.assertEqual(len(result['pages']),1)

    def test_search_failure_is_explicit_not_invented_content(self):
        class Fake:
            def __init__(self,**kwargs):raise RuntimeError('Offline')
        value=search('test',Fake)
        self.assertEqual(value['pages'],[]);self.assertEqual(value['results'],[])
        self.assertIn('unavailable',value['error'])

    def test_page_failure_keeps_only_labelled_snippets(self):
        class Fake:
            def __init__(self,**kwargs):pass
            def text(self,*args,**kwargs):return [{'href':'https://example.com','body':'snippet'}]
        def fail(url):raise RuntimeError('challenge')
        value=search('test',Fake,fail)
        self.assertEqual(value['pages'],[]);self.assertIn('snippets only',value['error'])


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.runtime=ActivityRuntime(choice,100,conversation_enabled=True)
        self.addCleanup(self.runtime.close);self.settle()
    def settle(self,start=100):
        for i in range(200):
            self.runtime.step(start+i*.001,{})
            if self.runtime._inflight is None and self.runtime._reason is None:return
            time.sleep(.001)
        self.fail('Director did not settle')
    def test_search_defers_original_turn_then_finishes_without_checkpointing(self):
        before=self.runtime.persistent(101)
        self.runtime.converse('Can you verify this?','turn',101,web_available=True)
        self.settle(101)
        self.assertEqual(self.runtime.conversation_status('turn')['status'],'web_requested')
        self.runtime.web_result('turn',validate_result(evidence()),102);self.settle(102)
        result=self.runtime.conversation_status('turn')
        self.assertEqual(result['status'],'ready');self.assertEqual(result['sources'][0]['read'],True)
        for key in ('activity','summary','episodes','wake_on'):self.assertEqual(before[key],self.runtime.persistent(103)[key])
        self.assertNotIn('Private transient',json.dumps(self.runtime.persistent(103)))
        self.assertNotIn('Private transient web evidence',json.dumps(self.runtime.drain_trace()))
    def test_new_turn_rejects_old_search_result(self):
        self.runtime.converse('Search','old',101,web_available=True);self.settle(101)
        self.runtime.converse('Hello','new',102)
        with self.assertRaises(ValueError):self.runtime.web_result('old',validate_result(evidence()),103)
        self.assertEqual(self.runtime.conversation_status('old')['status'],'cancelled')
    def test_wrong_query_and_second_result_are_rejected(self):
        self.runtime.converse('Search','turn',101,web_available=True);self.settle(101)
        with self.assertRaises(ValueError):self.runtime.web_result('turn',validate_result(evidence('different')),102)
        self.runtime.web_result('turn',validate_result(evidence()),102)
        with self.assertRaises(ValueError):self.runtime.web_result('turn',validate_result(evidence()),102)
    def test_explicit_fast_path_skips_tool_selection_model_call(self):
        self.runtime.converse('Look up Fairphone repair','fast',101,web_available=True,search_query='Fairphone repair')
        self.assertEqual(self.runtime.conversation_status('fast')['status'],'web_requested')
        self.assertIsNone(self.runtime._reason)
        self.runtime.web_result('fast',validate_result(evidence()),102);self.settle(102)
        self.assertEqual(self.runtime.conversation_status('fast')['status'],'ready')
    def test_web_unavailable_to_autonomous_or_unadvertised_turns(self):
        self.runtime.converse('Hello','turn',101)
        self.settle(101)
        self.assertIn('eligible conversation',self.runtime.last_error)
        self.assertNotEqual(self.runtime.conversation_status('turn')['status'],'web_requested')
    def test_model_web_action_and_final_evidence_are_schema_gated(self):
        self.runtime.converse('Verify this','turn',101,web_available=True)
        self.runtime._request(101,{});request=self.runtime._jobs.get_nowait()
        director=LLMDirector('http://localhost:1234/v1','test')
        with patch.object(director.transport,'complete',return_value=choice(request)) as complete:
            self.assertEqual(director.decide(request)['web']['query'],'Fairphone repair')
            schema=complete.call_args.args[1];self.assertIn('anyOf',schema['properties']['web'])
        request['conversation']['current']['web']=validate_result(evidence())
        with patch.object(director.transport,'complete',return_value=choice(request)) as complete:
            result=director.decide(request)
            self.assertIsNone(result['web']);self.assertEqual(result['reply']['turn_id'],'turn')
            self.assertEqual(complete.call_args.args[1]['properties']['web'],{'type':'null'})
    def test_failed_search_never_becomes_a_fabricated_model_answer(self):
        self.runtime.converse('Search for a fact','turn',101,web_available=True)
        self.runtime._request(101,{});request=self.runtime._jobs.get_nowait()
        request['conversation']['current']['web']={'query':'fact','results':[],'pages':[],'error':'Offline'}
        director=LLMDirector('http://localhost:1234/v1','test')
        with patch.object(director.transport,'complete') as complete:
            result=director.decide(request);complete.assert_not_called()
        self.assertIn("can't verify",result['reply']['text']);self.assertIsNone(result.get('web'))

    def test_no_web_history_in_autonomous_requests(self):
        self.runtime._conversation_history=[{'role':'assistant','content':'private search answer'}]
        self.runtime._request(101,{})
        self.assertEqual(self.runtime._jobs.get_nowait()['conversation']['recent'],[])


if __name__=='__main__':unittest.main(verbosity=2)
