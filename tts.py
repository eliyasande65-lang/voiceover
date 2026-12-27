"""Text to WAV: Android TextToSpeech on the phone, pyttsx3 on the PC."""
import os, subprocess, sys, time, threading
from kivy.utils import platform

ANDROID = platform == "android"

if ANDROID:
    from jnius import autoclass, PythonJavaClass, java_method
    TTS = autoclass("android.speech.tts.TextToSpeech")
    Bundle = autoclass("android.os.Bundle")
    File = autoclass("java.io.File")
    Activity = autoclass("org.kivy.android.PythonActivity")

    class OnInit(PythonJavaClass):
        __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
        __javacontext__ = "app"

        def __init__(self):
            super().__init__()
            self.done = threading.Event()
            self.status = -1

        @java_method("(I)V")
        def onInit(self, status):
            self.status = status
            self.done.set()

class Engine:
    def __init__(self):
        if ANDROID:
            self.listener = OnInit()
            self.tts = TTS(Activity.mActivity, self.listener)

    def _ready(self):
        if not self.listener.done.wait(10) or self.listener.status != 0:
            raise RuntimeError("No speech engine. Install Speech Services by Google.")

    def voices(self):
        if ANDROID:
            self._ready()
            found = self.tts.getVoices().toArray()
            return sorted(v.getName() for v in found
                          if v.getName()[:2] in ("en", "sw")
                          and not v.isNetworkConnectionRequired())
        import pyttsx3
        return [v.name for v in pyttsx3.init().getProperty("voices")]

    def synth(self, text, path, voice, rate):
        if os.path.exists(path):
            os.remove(path)
        if not ANDROID:
            # separate process: pyttsx3 hangs when reused inside a GUI
            subprocess.run([sys.executable, __file__, path, voice, str(rate)],
                           input=text.encode("utf-8"), check=True, timeout=180)
            return
        self._ready()
        for v in self.tts.getVoices().toArray():
            if v.getName() == voice:
                self.tts.setVoice(v)
        self.tts.setSpeechRate(float(rate))
        if self.tts.synthesizeToFile(text, Bundle(), File(path), "vo") != 0:
            raise RuntimeError("Speech engine refused the text")
        for _ in range(1800):  # header is written when synthesis finishes
            if os.path.exists(path):
                with open(path, "rb") as f:
                    if f.read(4) == b"RIFF":
                        return
            time.sleep(0.1)
        raise RuntimeError("Voice generation timed out")

if __name__ == "__main__":
    import pyttsx3
    path, voice, rate = sys.argv[1:4]
    e = pyttsx3.init()
    for v in e.getProperty("voices"):
        if v.name == voice:
            e.setProperty("voice", v.id)
    e.setProperty("rate", int(175 * float(rate)))
    e.save_to_file(sys.stdin.buffer.read().decode("utf-8"), path)
    e.runAndWait()
