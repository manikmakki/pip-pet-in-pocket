#!/usr/bin/env python3
"""Exercise production streaming PCM and camera lease sampling with the cached Kotlin JVM compiler."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent
CACHE=Path(os.environ.get('GRADLE_USER_HOME',Path.home()/'.gradle'))/'caches/modules-2/files-2.1'
def jar(name):
    matches=list((CACHE/'org.jetbrains.kotlin'/name/'2.2.10').glob('*/*.jar'))
    if len(matches)!=1:raise SystemExit('Build the Android app first: missing/ambiguous '+name)
    return str(matches[0])
compiler=[jar(n) for n in ['kotlin-compiler-embeddable','kotlin-stdlib','kotlin-script-runtime','kotlin-daemon-embeddable','kotlin-reflect']]
compiler+=list(map(str,(CACHE/'org.jetbrains.kotlinx/kotlinx-coroutines-core-jvm').glob('*/*/*.jar')))
annotations=list(map(str,(CACHE/'org.jetbrains/annotations').glob('*/*/*.jar')));compiler+=annotations
java=str(Path(os.environ['JAVA_HOME'])/'bin/java') if 'JAVA_HOME' in os.environ else 'java'
stdlib=jar('kotlin-stdlib')
with tempfile.TemporaryDirectory(prefix='pip-voice-stream-') as tmp:
    subprocess.run([java,'-cp',os.pathsep.join(compiler),'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',
        '-no-stdlib','-no-reflect','-classpath',os.pathsep.join([stdlib,*annotations]),'-d',tmp,
        str(ROOT/'app/src/main/java/org/pipcompanion/android/VoiceStream.kt'),
        str(ROOT/'app/src/main/java/org/pipcompanion/android/CameraLeaseSample.kt'),str(ROOT/'VoiceStreamTest.kt')],check=True)
    subprocess.run([java,'-cp',os.pathsep.join([tmp,stdlib]),'org.pipcompanion.android.VoiceStreamTestKt'],check=True)
