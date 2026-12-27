import os, shutil, threading, time
from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.animation import Animation
from kivy.metrics import dp
from kivy.graphics import Color, Line
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
import dsp, tts

TEAL, CYAN = (0, .31, .34, 1), (.71, 1, 1, 1)

class Btn(Button):
    def __init__(self, text, action, **kw):
        super().__init__(text=text, background_normal="", background_color=TEAL,
                         color=CYAN, bold=True, **kw)
        self.bind(on_release=lambda *_: action())

    def on_press(self):
        Animation.cancel_all(self)
        self.opacity = .4
        Animation(opacity=1, d=.3).start(self)

class Wave(Widget):
    data, a, b = None, 0, 1

    def draw(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(*CYAN)
            if self.data:
                step = max(1, len(self.data) // 200)
                for i in range(0, len(self.data), step):
                    x = self.x + self.width * i / len(self.data)
                    h = max(map(abs, self.data[i:i + step])) / 32768 * self.height / 2
                    Line(points=[x, self.center_y - h, x, self.center_y + h])
            Color(1, .8, 0, 1)
            for p in (self.a, self.b):
                x = self.x + self.width * p
                Line(points=[x, self.y, x, self.top], width=dp(1.5))

class Studio(App):
    title = "Voiceover Studio"

    def build(self):
        Window.clearcolor = (0, 0, 0, 1)
        Window.softinput_mode = "below_target"
        self.engine = tts.Engine()
        self.raw, self.rate, self.history = None, 22050, []
        self.sound, self.busy, self.s = None, False, {}
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8),
                         size_hint=(None, None))
        root.bind(minimum_height=root.setter("height"))
        add = root.add_widget

        def label(text, h=28):
            w = Label(text=text, color=CYAN, size_hint_y=None, height=dp(h), bold=True)
            add(w)
            return w

        def row(*items):
            r = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
            for text, fn in items:
                r.add_widget(Btn(text, fn))
            add(r)

        def slider(key, name, lo, hi, val, step):
            lab = label(f"{name}: {val:g}", 22)
            s = Slider(min=lo, max=hi, value=val, step=step, size_hint_y=None,
                       height=dp(36), value_track=True, value_track_color=CYAN)

            def changed(_, v):
                lab.text = f"{name}: {round(v, 2):g}"
                if key in ("a", "b"):
                    setattr(self.wave, key, v / 100)
                    self.wave.draw()
            s.bind(value=changed)
            self.s[key] = s
            add(s)

        label("VOICEOVER STUDIO", 40)
        self.text = TextInput(hint_text="Write your script here", size_hint_y=None,
                              height=dp(150), background_color=(.06, .08, .09, 1),
                              foreground_color=CYAN, cursor_color=CYAN)
        add(self.text)
        self.voice = Spinner(text="Default voice", size_hint_y=None, height=dp(44),
                             background_normal="", background_color=TEAL)
        add(self.voice)
        slider("pitch", "Pitch", .75, 1.35, 1, .05)
        slider("speed", "Speed", .6, 1.6, 1, .05)
        slider("gap", "Delay after words (ms)", 0, 800, 0, 50)
        row(("CREATE VOICE", self.create))
        self.status = label("Ready", 40)
        self.wave = Wave(size_hint_y=None, height=dp(90))
        self.wave.bind(pos=self.wave.draw, size=self.wave.draw)
        add(self.wave)
        label("EDIT")
        slider("a", "Selection start %", 0, 100, 0, 1)
        slider("b", "Selection end %", 0, 100, 100, 1)
        row(("Keep", lambda: self.edit(True)), ("Delete", lambda: self.edit(False)),
            ("Undo", self.undo))
        slider("bass", "Bass (dB)", -10, 12, 0, 1)
        slider("clarity", "Clarity (dB)", -8, 10, 0, 1)
        slider("echo", "Room echo %", 0, 80, 0, 5)
        slider("volume", "Volume %", 20, 200, 100, 5)
        slider("fade", "Fade in/out (ms)", 0, 1000, 20, 20)
        row(("Play", self.play), ("Stop", self.stop_sound), ("Download", self.download))

        scroll = ScrollView()
        holder = BoxLayout(orientation="vertical", size_hint_y=None)
        holder.bind(minimum_height=holder.setter("height"))
        root.pos_hint = {"center_x": .5}
        holder.add_widget(root)
        scroll.add_widget(holder)
        scroll.bind(width=lambda _, w: setattr(root, "width", min(w, dp(560))))
        Clock.schedule_once(lambda _: self.work("Loading voices", self.load_voices), 1)
        return scroll

    def work(self, message, job):
        if self.busy:
            return
        self.busy, self.status.text = True, message + "..."

        def run():
            try:
                job()
            except Exception as e:
                self.say(f"Error: {e}")
            finally:
                self.busy = False
                if tts.ANDROID:
                    import jnius
                    jnius.detach()
        threading.Thread(target=run, daemon=True).start()

    @mainthread
    def say(self, text):
        self.status.text = text[:70]

    def load_voices(self):
        names = self.engine.voices()
        Clock.schedule_once(lambda _: setattr(self.voice, "values", names))
        self.say("Ready")

    def create(self):
        text = self.text.text.strip()
        if not text:
            self.say("Write some text first")
            return
        pitch, speed = self.s["pitch"].value, self.s["speed"].value
        gap, voice = self.s["gap"].value, self.voice.text

        def job():
            path = os.path.join(self.user_data_dir, "take.wav")
            # per-word only when a delay is wanted; whole text sounds more natural
            parts = text.split() if gap else [text[i:i + 3500] for i in range(0, len(text), 3500)]
            out = None
            for n, part in enumerate(parts):
                self.say(f"Speaking {n + 1}/{len(parts)}")
                self.engine.synth(part, path, voice, speed / pitch)
                data, rate = dsp.read_wav(path)
                if gap:
                    data = dsp.trim_quiet(data)
                if out is None:
                    out = data
                else:
                    out += dsp.silence(rate, gap * pitch) + data
            self.done(dsp.resample(out, pitch), rate)
        self.work("Creating voice", job)

    @mainthread
    def done(self, data, rate):
        self.raw, self.rate, self.history = data, rate, []
        self.refresh()

    def refresh(self):
        self.wave.data = self.raw
        self.s["a"].value, self.s["b"].value = 0, 100
        self.wave.draw()
        self.status.text = f"{len(self.raw) / self.rate:.1f} seconds ready"

    def edit(self, keep):
        if not self.raw or self.busy:
            return
        a, b = (int(len(self.raw) * self.s[k].value / 100) for k in "ab")
        if a >= b:
            self.say("Start must be before end")
            return
        new = self.raw[a:b] if keep else self.raw[:a] + self.raw[b:]
        if new:
            self.history = self.history[-9:] + [self.raw]
            self.raw = new
            self.refresh()

    def undo(self):
        if self.history and not self.busy:
            self.raw = self.history.pop()
            self.refresh()

    def render(self, then):
        if self.raw is None:
            self.say("Create a voice first")
            return
        opts = {k: self.s[k].value for k in ("bass", "clarity", "echo", "volume", "fade")}
        raw, rate = self.raw, self.rate

        def job():
            path = os.path.join(self.user_data_dir, f"voice_{int(time.time() * 1000)}.wav")
            dsp.write_wav(path, dsp.effects(raw, rate, **opts), rate)
            then(path)
        self.work("Applying effects", job)

    def play(self):
        self.render(self.start_sound)

    @mainthread
    def start_sound(self, path):
        self.stop_sound()
        old = self.sound.source if self.sound else None
        self.sound = SoundLoader.load(path)
        if old and os.path.exists(old):
            os.remove(old)
        if self.sound:
            self.sound.play()
            self.status.text = "Playing"

    def stop_sound(self):
        if self.sound:
            self.sound.stop()

    def download(self):
        self.render(self.save)

    def save(self, path):
        name = os.path.basename(path)
        if not tts.ANDROID:
            folder = os.path.join(os.path.expanduser("~"), "Downloads")
            os.makedirs(folder, exist_ok=True)
            shutil.copy(path, folder)
        else:
            from jnius import autoclass
            if autoclass("android.os.Build$VERSION").SDK_INT >= 29:
                values = autoclass("android.content.ContentValues")()
                values.put("_display_name", name)
                values.put("mime_type", "audio/wav")
                values.put("relative_path", "Download")
                resolver = tts.Activity.mActivity.getContentResolver()
                uri = resolver.insert(autoclass(
                    "android.provider.MediaStore$Downloads").EXTERNAL_CONTENT_URI, values)
                fd = resolver.openFileDescriptor(uri, "w").detachFd()
                with os.fdopen(fd, "wb") as out, open(path, "rb") as src:
                    shutil.copyfileobj(src, out)
            else:
                shutil.copy(path, "/sdcard/Download/")
        self.say(f"Saved to Downloads: {name}")

    def on_start(self):
        if tts.ANDROID:
            from android.permissions import request_permissions, Permission
            from jnius import autoclass
            if autoclass("android.os.Build$VERSION").SDK_INT < 29:
                request_permissions([Permission.WRITE_EXTERNAL_STORAGE])

if __name__ == "__main__":
    Studio().run()
