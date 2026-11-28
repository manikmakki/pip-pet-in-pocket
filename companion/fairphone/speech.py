"""Local speech engines. All audio stays local; no Python add-on packages."""
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import wave


def bind(library,name,result,*arguments):
    function=getattr(library,name);function.restype=result;function.argtypes=list(arguments)
    return function


class Vosk:
    def __init__(self,root):
        root=Path(root)
        atomic=root/'runtime/libatomic.so.1'
        if atomic.exists():C.CDLL(str(atomic),mode=C.RTLD_GLOBAL)
        self.library=C.CDLL(str(root/'runtime/libvosk.so'))
        bind(self.library,'vosk_set_log_level',None,C.c_int)(-1)
        self.load=bind(self.library,'vosk_model_new',C.c_void_p,C.c_char_p)
        self.free=bind(self.library,'vosk_model_free',None,C.c_void_p)
        self.new=bind(self.library,'vosk_recognizer_new',C.c_void_p,C.c_void_p,C.c_float)
        self.accept=bind(self.library,'vosk_recognizer_accept_waveform',C.c_int,C.c_void_p,C.c_char_p,C.c_int)
        self.result=bind(self.library,'vosk_recognizer_result',C.c_char_p,C.c_void_p)
        self.final=bind(self.library,'vosk_recognizer_final_result',C.c_char_p,C.c_void_p)
        self.free_recognizer=bind(self.library,'vosk_recognizer_free',None,C.c_void_p)
        self.partial=bind(self.library,'vosk_recognizer_partial_result',C.c_char_p,C.c_void_p)
        self.model=self.load(os.fsencode(root/'runtime/vosk-model-small-en-us-0.15'))
        if not self.model:raise RuntimeError('Local speech model did not load')

    def recognize(self,pcm):
        if not isinstance(pcm,bytes) or len(pcm)>16000*2*15 or len(pcm)%2:
            raise ValueError('Expected at most 15 seconds of mono s16le PCM')
        recognizer=self.new(self.model,16000)
        if not recognizer:raise RuntimeError('Recognizer creation failed')
        started=time.monotonic();segments=[]
        try:
            for offset in range(0,len(pcm),8000):
                block=pcm[offset:offset+8000]
                accepted=self.accept(recognizer,block,len(block))
                if accepted<0:raise RuntimeError('Speech decoding failed')
                if accepted:segments.append(json.loads(self.result(recognizer)))
            segments.append(json.loads(self.final(recognizer)))
        finally:self.free_recognizer(recognizer)
        return {'text':' '.join(x.get('text','') for x in segments).strip()[:1000],
                'audio_seconds':len(pcm)/32000,'decode_seconds':time.monotonic()-started,
                'engine':'vosk-small-en-us-0.15'}

    def close(self):
        if self.model:self.free(self.model);self.model=None

    def stream(self):return VoskStream(self)


class VoskStream:
    """One bounded utterance decoder; feed/finalize only on the speech worker."""
    def __init__(self,engine):
        self.engine=engine;self.handle=engine.new(engine.model,16000)
        if not self.handle:raise RuntimeError('Streaming recognizer creation failed')
    def feed(self,pcm,final=False):
        texts=[]
        for offset in range(0,len(pcm),4000):
            block=pcm[offset:offset+4000]
            accepted=self.engine.accept(self.handle,block,len(block))
            if accepted<0:raise RuntimeError('Streaming recognition failed')
            if accepted:texts.append(json.loads(self.engine.result(self.handle)).get('text',''))
        if final:texts.append(json.loads(self.engine.final(self.handle)).get('text',''))
        return {'text':' '.join(x for x in texts if x).strip()[:1000],
                'partial':json.loads(self.engine.partial(self.handle)).get('partial','')[:1000] if not final else '',
                'final':final}
    def __del__(self):
        if getattr(self,'handle',None):self.engine.free_recognizer(self.handle);self.handle=None


class ESpeak:
    def __init__(self,root):
        self.root=Path(root)/'tts'
        self.library=self.root/'usr/lib/aarch64-linux-gnu'
        self.environment=dict(os.environ,LD_LIBRARY_PATH=str(self.library))

    def synthesize(self,text,output):
        if not isinstance(text,str) or not text.strip() or len(text)>400:
            raise ValueError('Expected bounded spoken text')
        started=time.monotonic()
        result=subprocess.run([str(self.root/'usr/bin/espeak-ng'),'--path='+str(self.library),
            '-v','en-us','-s','155','-w',str(output),'--stdin'],input=text,
            text=True,capture_output=True,env=self.environment,timeout=8)
        if result.returncode:raise RuntimeError(result.stderr[:200] or 'Voice synthesis failed')
        with wave.open(str(output),'rb') as audio:seconds=audio.getnframes()/audio.getframerate()
        return {'engine':'espeak-ng','synthesis_seconds':time.monotonic()-started,'audio_seconds':seconds}


class Piper:
    """An extracted neural voice, explicitly using one CPU inference thread."""
    def __init__(self,root):
        root=Path(root)/'neural'
        sys.path.insert(0,str(root/'python'))
        os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
        import onnxruntime
        from piper.voice import PiperVoice
        from piper.config import PiperConfig
        model=root/'model/en_US-amy-low.onnx'
        options=onnxruntime.SessionOptions()
        options.intra_op_num_threads=1;options.inter_op_num_threads=1
        options.log_severity_level=3
        self.voice=PiperVoice(config=PiperConfig.from_dict(json.loads(model.with_suffix('.onnx.json').read_text())),
            session=onnxruntime.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider']))

    def synthesize(self,text,output):
        if not isinstance(text,str) or not text.strip() or len(text)>400:raise ValueError('Expected bounded spoken text')
        started=time.monotonic()
        with wave.open(str(output),'wb') as audio:self.voice.synthesize_wav(text,audio)
        with wave.open(str(output),'rb') as audio:seconds=audio.getnframes()/audio.getframerate()
        return {'engine':'piper-amy-low','synthesis_seconds':time.monotonic()-started,
                'audio_seconds':seconds,'inference_threads':1,'provider':'CPUExecutionProvider'}


class Voice:
    def __init__(self,root):
        self.fallback=ESpeak(root);self.primary=None;self.load_error=None
        if (Path(root)/'neural/model/en_US-amy-low.onnx').exists():
            try:self.primary=Piper(root)
            except Exception as error:self.load_error=str(error)[:256]

    def synthesize(self,text,output):
        error=self.load_error
        if self.primary:
            try:return self.primary.synthesize(text,output)
            except Exception as failure:error=str(failure)[:256]
        result=self.fallback.synthesize(text,output)
        if error:result['fallback_reason']=error
        return result
