"""Device-local DDGS search and bounded public-page reading.

Only text queries leave the device. Run as a disposable guarded subprocess;
its owner enforces the whole-tool deadline and cancels it with the turn.
"""
import argparse
import http.client
import ipaddress
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import socket
import sys
import time
import urllib.parse

MAX_OUTPUT=30000


def public_url(url):
    if not isinstance(url,str) or not 0<len(url)<=2048:raise ValueError('Invalid page URL')
    p=urllib.parse.urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:
        raise ValueError('Expected a public HTTP(S) URL')
    if p.port not in (None,80 if p.scheme=='http' else 443):raise ValueError('Nonstandard page port')
    if any(ord(c)<33 for c in url):raise ValueError('Invalid URL characters')
    return urllib.parse.urlunsplit((p.scheme,p.netloc,p.path or '/',p.query,''))


class PageText(HTMLParser):
    """Extract readable text without executing scripts or loading subresources."""
    SKIP={'script','style','noscript','svg','template','nav','footer','form'}
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=[];self.main_parts=[];self.main_tag=None;self.in_main=False
    def handle_starttag(self,tag,attrs):
        if tag in ('main','article') and self.main_tag is None:
            self.main_tag=tag;self.in_main=True
        if tag in self.SKIP:self.hidden.append(tag)
        elif tag in ('p','div','br','li','h1','h2','h3','article','section'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if self.hidden and tag==self.hidden[-1]:self.hidden.pop()
        if tag==self.main_tag:self.in_main=False
        if not self.hidden:self.parts.append(' ')
    def handle_data(self,data):
        if not self.hidden:
            self.parts.append(data)
            if self.in_main:self.main_parts.extend([data,' '])
    def text(self):return re.sub(r'\s+',' ',''.join(self.main_parts or self.parts)).strip()


def read_page(url,timeout=4):
    """Resolve once, reject nonpublic addresses, pin that IP, validate redirects."""
    requested_url=public_url(url)
    for _ in range(4):
        url=public_url(url);p=urllib.parse.urlsplit(url);port=p.port or (443 if p.scheme=='https' else 80)
        addresses=socket.getaddrinfo(p.hostname,port,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast or ipaddress.ip_address(a[4][0]).is_reserved for a in addresses):
            raise ValueError('Page address is not public')
        ip=addresses[0][4][0]
        cls=http.client.HTTPSConnection if p.scheme=='https' else http.client.HTTPConnection
        conn=cls(p.hostname,port,timeout=timeout)
        # HTTPSConnection still uses the original hostname for SNI/certificate checks.
        conn._create_connection=lambda address,timeout,source_address=None: socket.create_connection((ip,port),timeout,source_address)
        try:
            conn.request('GET',urllib.parse.urlunsplit(('','',p.path or '/',p.query,'')),
                headers={'User-Agent':'PipCompanion/0.1 (page reader)','Accept':'text/html,text/plain','Accept-Encoding':'identity'})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                location=response.getheader('Location')
                if not location:raise ValueError('Missing redirect location')
                url=urllib.parse.urljoin(url,location);continue
            if response.status!=200:raise ValueError('Page returned HTTP '+str(response.status))
            content_type=response.getheader('Content-Type','').lower()
            if not any(kind in content_type for kind in ('text/html','text/plain','application/xhtml+xml')):
                raise ValueError('Page is not readable text')
            if response.getheader('Content-Encoding','identity')!='identity':raise ValueError('Unsupported page encoding')
            size=response.getheader('Content-Length')
            if size and int(size)>512*1024:raise ValueError('Page exceeds byte limit')
            raw=response.read(512*1024+1)
            if len(raw)>512*1024:raise ValueError('Page exceeds byte limit')
            match=re.search(r'charset=["\']?([\w-]+)',content_type)
            try:text=raw.decode(match.group(1) if match else 'utf-8',errors='replace')
            except LookupError:text=raw.decode('utf-8',errors='replace')
            if 'html' in content_type:
                parser=PageText();parser.feed(text);text=parser.text()
            text=re.sub(r'\s+',' ',text).strip()[:5000]
            if not text:raise ValueError('Page contains no readable text')
            return {'url':url,'requested_url':requested_url,'content':text,'kind':'page','retrieved_at':time.time()}
        finally:conn.close()
    raise ValueError('Too many page redirects')


def validate_result(value):
    if not isinstance(value,dict):raise ValueError('Invalid search result')
    query=value.get('query')
    if not isinstance(query,str) or not 0<len(query)<=256:raise ValueError('Invalid search query')
    safe={'query':query,'results':[],'pages':[],'error':str(value.get('error') or '')[:160] or None}
    for key,limit in (('results',4),('pages',2)):
        items=value.get(key,[])
        if not isinstance(items,list) or len(items)>limit:raise ValueError('Too many web results')
        for item in items:
            if not isinstance(item,dict):raise ValueError('Invalid web evidence')
            url=public_url(item.get('url'))
            if key=='results':
                safe[key].append({'url':url,'title':str(item.get('title',''))[:160],
                    'snippet':str(item.get('snippet',''))[:400],'kind':'search_snippet'})
            else:
                text=item.get('content')
                if not isinstance(text,str) or not text or len(text)>5000:raise ValueError('Invalid page text')
                stamp=item.get('retrieved_at')
                if type(stamp) not in (int,float) or not 0<stamp<1e12:raise ValueError('Invalid retrieval time')
                requested=public_url(item.get('requested_url',url))
                if requested not in {hit['url'] for hit in safe['results']}:raise ValueError('Page was not a search result')
                safe[key].append({'url':url,'requested_url':requested,'content':text,'kind':'page','retrieved_at':stamp})
    if len(json.dumps(safe,ensure_ascii=False).encode())>MAX_OUTPUT:raise ValueError('Web evidence exceeds limit')
    return safe


def configure_yahoo(client):
    """Compatibility adapter for pinned DDGS 9.16.1; no vendor files changed.

    Its random tracking-path URLs returned empty results on the live provider,
    while the canonical query URL worked. Restrict fields to each item's first
    title/snippet so a nested result wrapper cannot merge neighboring results.
    """
    engine=client._get_engines('text','yahoo')[0]
    original=engine.build_payload
    def payload(*args,**kwargs):
        values=original(*args,**kwargs)
        engine.search_url='https://search.yahoo.com/search'
        return values
    engine.build_payload=payload
    engine.elements_xpath={'title':'(.//h3)[1]//text()',
        'href':"(.//div[contains(@class, 'Title')]//a)[1]/@href",
        'body':"(.//div[contains(@class, 'Text')])[1]//text()"}
    return client


def ddgs_client(timeout=4):
    from ddgs import DDGS
    DDGS.threads=2
    client=configure_yahoo(DDGS(timeout=timeout))
    import primp
    client._get_engines('text','yahoo')[0].http_client.client=primp.Client(
        timeout=timeout,impersonate='chrome',impersonate_os='windows',verify=True)
    return client


def search(query,ddgs_factory=None,reader=read_page,progress=lambda phase:None):
    query=' '.join(query.split())
    if not 0<len(query)<=256:raise ValueError('Expected a 1–256 character search query')
    if ddgs_factory is None:ddgs_factory=ddgs_client
    result={'query':query,'results':[],'pages':[],'error':None}
    try:
        # Explicit engines avoid a broad/unpredictable fan-out across all providers.
        client=ddgs_factory(timeout=4)
        try:hits=client.text(query,max_results=4,backend='duckduckgo,yahoo,mojeek,startpage',safesearch='moderate')
        except Exception:
            # One bounded retry for transient provider/transport errors. The
            # owning process still enforces the whole 18-second deadline.
            hits=client.text(query,max_results=4,backend='yahoo',safesearch='moderate')
        for hit in hits[:4]:
            try:url=public_url(hit.get('href'))
            except ValueError:continue
            result['results'].append({'url':url,'title':str(hit.get('title',''))[:160],
                                       'snippet':str(hit.get('body',''))[:400]})
        progress('reading')
        for hit in result['results'][:2]:
            try:result['pages'].append(reader(hit['url']))
            except Exception:pass
        if not result['results']:result['error']='No search results available'
        elif not result['pages']:result['error']='Page reading unavailable; search snippets only'
    except Exception:result['error']='Search unavailable; no verified web evidence'
    return validate_result(result)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--assets',type=Path,required=True)
    args=parser.parse_args();sys.path.insert(0,str(args.assets/'web/python'))
    value=json.loads(sys.stdin.buffer.read(2048));query=value.get('query','')
    def progress(phase):print(json.dumps({'phase':phase}),flush=True)
    print(json.dumps({'result':search(query,progress=progress)},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
