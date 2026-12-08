#!/usr/bin/env python3
"""Compile actual native Android web contracts on JVM; public local HTTP/TLS fixtures only."""
import os,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CACHE=Path(os.environ.get('GRADLE_USER_HOME',Path.home()/'.gradle'))/'caches/modules-2/files-2.1'
def jar(name):
    matches=list((CACHE/'org.jetbrains.kotlin'/name/'2.2.10').glob('*/*.jar'))
    if len(matches)!=1:raise SystemExit('Missing cached Kotlin compiler: '+name)
    return str(matches[0])
compiler=[jar(n) for n in ['kotlin-compiler-embeddable','kotlin-stdlib','kotlin-script-runtime','kotlin-daemon-embeddable','kotlin-reflect']]
compiler+=list(map(str,(CACHE/'org.jetbrains.kotlinx/kotlinx-coroutines-core-jvm').glob('*/*/*.jar')))
annotations=list(map(str,(CACHE/'org.jetbrains/annotations').glob('*/*/*.jar')));compiler+=annotations
java=str(Path(os.environ['JAVA_HOME'])/'bin/java') if 'JAVA_HOME' in os.environ else 'java'
stdlib=jar('kotlin-stdlib');parser=str(ROOT/'app/build/web/jsoup.jar')
subprocess.run(['python3',str(ROOT/'prepare-web-assets.py'),'--output',str(ROOT/'app/build')],check=True)
with tempfile.TemporaryDirectory(prefix='pip-web-contracts-') as temp:
    tmp=Path(temp)
    names='public.test,html.duckduckgo.com,search.yahoo.com,www.mojeek.com,www.startpage.com,one.pip-public.example'.split(',')
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(tmp/'key.pem'),'-out',str(tmp/'cert.pem'),'-days','1','-subj','/CN=public.test','-addext','subjectAltName='+','.join('DNS:'+n for n in names)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run(['openssl','pkcs12','-export','-out',str(tmp/'fixture.p12'),'-inkey',str(tmp/'key.pem'),'-in',str(tmp/'cert.pem'),'-passout','pass:fixture'],check=True)
    subprocess.run([java,'-cp',os.pathsep.join(compiler),'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler','-no-stdlib','-no-reflect','-classpath',os.pathsep.join([stdlib,parser,*annotations]),'-d',temp,
        *[str(ROOT/'app/src/main/java/org/pipcompanion/android'/name) for name in ['WebPolicy.kt','WebHttp.kt','WebSearch.kt','WebCookies.kt']],str(ROOT/'WebContractsTest.kt')],check=True)
    subprocess.run([java,'-cp',os.pathsep.join([temp,stdlib,parser]),'org.pipcompanion.android.WebContractsTestKt',str(tmp/'fixture.p12')],check=True,timeout=35)
