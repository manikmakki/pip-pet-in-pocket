#!/usr/bin/env python3
"""Exercise the production clock adapter on the JVM, without Android or sensors.

Requires the JDK and pinned Kotlin compiler cache populated by an Android build.
This stays separate from the portable core's compiler-only host test runner.
"""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent
CACHE=Path(os.environ.get('GRADLE_USER_HOME',Path.home()/'.gradle'))/'caches/modules-2/files-2.1'
def jar(group,name,version):
    matches=list((CACHE/group/name/version).glob('*/*.jar'))
    if len(matches)!=1:raise SystemExit(f'Build the Android app first: missing/ambiguous cached {name} {version}')
    return str(matches[0])

kotlin='2.2.10'
compiler=[jar('org.jetbrains.kotlin',name,kotlin) for name in ['kotlin-compiler-embeddable','kotlin-stdlib','kotlin-script-runtime','kotlin-daemon-embeddable','kotlin-reflect']]
compiler+=list(map(str,(CACHE/'org.jetbrains.kotlinx/kotlinx-coroutines-core-jvm').glob('*/*/*.jar')))
annotations=list(map(str,(CACHE/'org.jetbrains/annotations').glob('*/*/*.jar')))
compiler+=annotations
java=str(Path(os.environ['JAVA_HOME'])/'bin/java') if 'JAVA_HOME' in os.environ else 'java'
stdlib=jar('org.jetbrains.kotlin','kotlin-stdlib',kotlin)
with tempfile.TemporaryDirectory(prefix='pip-sensor-timing-') as tmp:
    subprocess.run([java,'-cp',os.pathsep.join(compiler),'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',
        '-no-stdlib','-no-reflect','-classpath',os.pathsep.join([stdlib,*annotations]),'-d',tmp,
        str(ROOT/'app/src/main/java/org/pipcompanion/android/SensorTiming.kt'),str(ROOT/'SensorTimingTest.kt')],check=True)
    subprocess.run([java,'-cp',os.pathsep.join([tmp,stdlib]),'org.pipcompanion.android.SensorTimingTestKt'],check=True)
