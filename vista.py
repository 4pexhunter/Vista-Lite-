import asyncio
import ctypes
import functools
import hashlib
import json
import math
import os
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
import wave
import webbrowser
from ctypes import wintypes
from pathlib import Path

# Run with no console (pyw), there is nowhere to print, so write to a file
if sys.stdout is None:
    sys.stdout = sys.stderr = open(Path(__file__).parent / "vista.log", "w",
                                   buffering=1, encoding="utf-8")

import pystray
import sounddevice as sd
from PIL import (Image, ImageColor, ImageDraw, ImageFilter, ImageFont,
                 ImageGrab)
from vosk import KaldiRecognizer, Model, SetLogLevel

# What you say after "Vista, open" -> the app's name in the Start menu
APPS = {
    "studio": "Roblox Studio",
    "code": "Visual Studio Code",
    "chrome": "Google Chrome",
    "notepad": "Notepad",
}

# What you say after "Vista, open" -> website.
# Names are split into simple words so the voice model understands them.
SITES = {
    "you tube": "https://www.youtube.com",
    "git hub": "https://github.com",
    "linked in": "https://www.linkedin.com",
    "stack overflow": "https://stackoverflow.com",
    "creator hub": "https://create.roblox.com",
    "dev forum": "https://devforum.roblox.com",
}

# What you say after "Vista, close" -> the program's process name
CLOSE = {
    "studio": "RobloxStudioBeta.exe",
    "code": "Code.exe",
    "chrome": "chrome.exe",
    "notepad": "notepad.exe",
}

# Apps that "Vista, work mode" opens together
WORK_APPS = ["Roblox Studio", "Visual Studio Code"]

# Spoken words -> (Windows media key, how many times to press it)
KEYS = {
    "pause": (0xB3, 1),
    "play": (0xB3, 1),
    "next song": (0xB0, 1),
    "volume up": (0xAF, 5),
    "volume down": (0xAE, 5),
    "mute": (0xAD, 1),
}

TIMERS = {"one": 1, "five": 5, "ten": 10, "thirty": 30}

HERE = Path(__file__).parent
FOLDER = HERE / "screenshots"
# Your own character goes in this folder: idle.png, and if you like,
# blink.png, talk.png, sleep.png and happy.png (all the same canvas size)
SPRITES = HERE / "sprites"
SPRITE_SIZE = 200  # how big your character is on screen, in pixels
ORB_SIZE = 132  # size of the built-in orb
ACCENT = (138, 206, 255)
DARK = (20, 22, 28)
BUBBLE_W, BUBBLE_H = 320, 96  # room for the speech bubble
RATE = 16000
DOZE_AFTER = 300  # seconds without mouse or keyboard before it dozes
# What Vista says when you click the floating image
POKES = ["Yes?", "What's up?", "I'm here.", "Hey, that tickles.",
         "Need something?"]

# Natural online voice. Others: en-GB-ThomasNeural, en-US-GuyNeural,
# en-US-AndrewNeural, en-US-AvaNeural (female)
VOICE = "en-GB-RyanNeural"
VOICE_FOLDER = HERE / "voice"  # saved speech, so repeats play instantly
# Different ways of saying the same thing
REPLIES = {
    "Clipped": ["Got it.", "Clipped that for you.", "Saved, nice one."],
    "Going to sleep": ["Alright, I'll be quiet.", "Taking a little nap."],
    "I am awake": ["I'm back.", "Yes, I'm listening."],
    "Time is up": ["Hey, your time's up.", "That's your timer."],
}
# What you call it. Use a real English word so the voice model knows it.
NAME = "Vista"
# Looks. All of these can be changed in config.json.
STYLE = {"background": "#14161c", "text": "#eceff4", "border": "#5a606e",
         "accent": "#8aceff", "font": "segoeui.ttf", "font_size": 14,
         "bubble_seconds": 3.5, "character_size": 200}
# Your own commands. Each can "open" something, press "keys", and "say" a line.
CUSTOM = {
    "save": {"keys": "ctrl+s", "say": "Saved."},
    "play test": {"keys": "f5"},
    "stop test": {"keys": "shift+f5"},
    "open downloads": {"open": "%USERPROFILE%/Downloads"},
}
# True: get out of the way when a game or video is fullscreen
HIDE_IN_FULLSCREEN = False
# False: play sounds. True: speak out loud. Change it in config.json.
TTS = False
# Your own sounds go here as .wav or .mp3, for example clip.wav
SOUNDS = HERE / "sounds"
# The built-in beeps: the notes (in Hz) for each event
NOTES = {"clip": (1320, 1760), "open": (660, 990), "close": (990, 660),
         "sleep": (660, 440), "wake": (440, 660), "timer": (880, 880, 1175),
         "error": (220, 196), "poke": (1047,), "ask": (784, 1047),
         "done": (880,)}
voice_lock = threading.Lock()
talking = threading.Event()

CONFIG_FILE = HERE / "config.json"
NOTES_FILE = HERE / "notes.txt"
REMINDERS = {"one": 1, "five": 5, "ten": 10, "twenty": 20, "thirty": 30,
             "sixty": 60}
# How sure Vista must be (0 to 1). Raise it if he triggers by accident.
CONFIDENCE = 0.8
COOLDOWN = 3  # seconds before the same command can run again
pending = None  # set while Vista is waiting for you to dictate something

audio = queue.Queue()
# Messages from the background threads to the screen
ui = queue.Queue()
sleeping = threading.Event()


def log(text):
    print(text)


def status(text):
    ui.put(("status", text))


def notify(text):
    ui.put(("notify", text))


def set_asleep(value):
    if value:
        sleeping.set()
    else:
        sleeping.clear()
    status("Sleeping" if value else "Listening")
    say("Going to sleep" if value else "I am awake")


def key_code(name):
    """The Windows code for a key name such as ctrl, s or f5."""
    special = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
               "enter": 0x0D, "space": 0x20, "tab": 0x09, "esc": 0x1B}
    if name in special:
        return special[name]
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    if name[:1] == "f" and name[1:].isdigit() and 1 <= int(name[1:]) <= 12:
        return 0x6F + int(name[1:])
    raise ValueError(f"unknown key '{name}'")


def run_custom(action):
    try:
        if "keys" in action:
            names = str(action["keys"]).lower().replace(" ", "").split("+")
            key_combo(*[key_code(name) for name in names])
        if "open" in action:
            target = os.path.expandvars(str(action["open"]))
            if target.startswith(("http://", "https://")):
                webbrowser.open(target)
            else:
                os.startfile(target)
    except (OSError, ValueError) as error:
        log(f"Custom command failed: {error}")
        say("I could not do that.")
        return
    say(str(action.get("say", "Done.")))


def apply_style(settings):
    """Looks, replies and your own commands. A bad value is skipped."""
    global ACCENT, DARK, SPRITE_SIZE, BUBBLE_W, BUBBLE_H
    style = settings.get("style", {})
    if isinstance(style, dict):
        for key, value in style.items():
            try:
                if key in ("background", "text", "border", "accent"):
                    ImageColor.getrgb(value)
                elif key != "font":
                    value = float(value)
                STYLE[key] = value
            except (ValueError, TypeError, AttributeError):
                log(f"Ignored style setting '{key}'")
    ACCENT = ImageColor.getrgb(STYLE["accent"])[:3]
    DARK = ImageColor.getrgb(STYLE["background"])[:3]
    STYLE["font_size"] = int(min(max(STYLE["font_size"], 10), 28))
    SPRITE_SIZE = int(min(max(STYLE["character_size"], 64), 500))
    BUBBLE_W = max(320, STYLE["font_size"] * 23, SPRITE_SIZE + 20)
    BUBBLE_H = 3 * (STYLE["font_size"] + 5) + 39

    replies = settings.get("replies", {})
    if isinstance(replies, dict):
        for key, lines in replies.items():
            if isinstance(lines, list) and lines:
                REPLIES[key] = [str(line) for line in lines]
    pokes = settings.get("pokes")
    if isinstance(pokes, list) and pokes:
        POKES[:] = [str(line) for line in pokes]
    custom = settings.get("commands")
    if isinstance(custom, dict):
        # copy first: on a first run this is the same object as CUSTOM
        new = {phrase.lower().strip(): action
               for phrase, action in custom.items()
               if isinstance(action, dict)}
        CUSTOM.clear()
        CUSTOM.update(new)


def load_config():
    """config.json overrides the settings above. It is created if missing."""
    global NAME, VOICE, CONFIDENCE, COOLDOWN, TTS, HIDE_IN_FULLSCREEN
    tables = {"apps": APPS, "websites": SITES, "close": CLOSE}
    defaults = {"name": NAME, "tts": TTS,
                "hide_in_fullscreen": HIDE_IN_FULLSCREEN, "voice": VOICE, "confidence": CONFIDENCE,
                "cooldown": COOLDOWN, **tables, "work_apps": WORK_APPS,
                "style": STYLE, "replies": REPLIES, "pokes": POKES,
                "commands": CUSTOM}
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(json.dumps(defaults, indent=2),
                               encoding="utf-8")
        return
    try:
        settings = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))
        name = str(settings.get("name", NAME)).strip() or NAME
        tts = settings.get("tts", TTS) is True
        hide = settings.get("hide_in_fullscreen", HIDE_IN_FULLSCREEN) is True
        voice = str(settings.get("voice", VOICE))
        confidence = float(settings.get("confidence", CONFIDENCE))
        cooldown = float(settings.get("cooldown", COOLDOWN))
        new = {name: {k.lower(): str(v) for k, v in settings[name].items()}
               for name in tables if name in settings}
        work = [str(v) for v in settings.get("work_apps", WORK_APPS)]
        missing = [key for key in defaults if key not in settings]
        if missing:
            settings.update({key: defaults[key] for key in missing})
            CONFIG_FILE.write_text(json.dumps(settings, indent=2),
                                   encoding="utf-8")
            log("Added to config.json: " + ", ".join(missing))
    except (OSError, ValueError, TypeError, AttributeError) as error:
        log(f"config.json has a mistake: {error}")
        notify("Your config file has a mistake, so I am using the defaults")
        return
    NAME, VOICE, CONFIDENCE, COOLDOWN, TTS = (name, voice, confidence,
                                              cooldown, tts)
    HIDE_IN_FULLSCREEN = hide
    for name, table in new.items():
        tables[name].clear()
        tables[name].update(table)
    WORK_APPS[:] = work
    apply_style(settings)


def on_audio(data, frames, time_info, status):
    audio.put(bytes(data))


def natural_voice(text):
    """Speak with a natural voice. False if that did not work."""
    try:
        import edge_tts

        VOICE_FOLDER.mkdir(exist_ok=True)
        name = hashlib.md5(f"{VOICE}|{text}".encode()).hexdigest()
        path = VOICE_FOLDER / f"{name}.mp3"
        if not path.exists():
            part = path.with_suffix(".part")
            speech = edge_tts.Communicate(text, VOICE)
            asyncio.run(asyncio.wait_for(speech.save(str(part)), timeout=8))
            part.replace(path)
        play = ctypes.windll.winmm.mciSendStringW
        if play(f'open "{path}" type mpegvideo alias reply', None, 0, None):
            return False
        talking.set()
        failed = play("play reply wait", None, 0, None)
        play("close reply", None, 0, None)
        return not failed
    except Exception as error:
        log(f"Natural voice unavailable: {error}")
        return False


def windows_voice(text):
    """The voice built into Windows, used when offline."""
    safe = text.replace("'", "''")
    script = ("Add-Type -AssemblyName System.Speech; "
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
              f".Speak('{safe}')")
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   creationflags=subprocess.CREATE_NO_WINDOW)


def sound_name(text):
    """Which sound goes with what Vista wants to say."""
    exact = {"Clipped": "clip", "Going to sleep": "sleep",
             "I am awake": "wake", "Time is up": "timer"}
    if text in exact:
        return exact[text]
    if text in POKES:
        return "poke"
    for start, name in (("Reminder:", "timer"), ("Opening", "open"),
                        ("Closing", "close"), ("I could not", "error")):
        if text.startswith(start):
            return name
    return "ask" if text.endswith("?") else "done"


def built_in_sound(name):
    """Make a soft beep file the first time it is needed."""
    VOICE_FOLDER.mkdir(exist_ok=True)
    path = VOICE_FOLDER / f"beep_{name}.wav"
    if not path.exists():
        rate, samples = 22050, bytearray()
        for note in NOTES[name]:
            length = int(rate * 0.11)
            for i in range(length):
                fade = min(1, i / 300) * (1 - i / length)  # no clicks
                value = math.sin(2 * math.pi * note * i / rate)
                samples += int(9000 * fade * value).to_bytes(
                    2, "little", signed=True)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(bytes(samples))
    return path


def play_sound(name):
    own = [SOUNDS / f"{name}{end}" for end in (".wav", ".mp3")]
    path = next((f for f in own if f.exists()), None) or built_in_sound(name)
    play = ctypes.windll.winmm.mciSendStringW
    if play(f'open "{path}" alias effect', None, 0, None):
        log(f"Could not play {path.name}")
        return
    play("play effect wait", None, 0, None)
    play("close effect", None, 0, None)


def say(text, popup=True, private=False):
    sound = sound_name(text)
    text = random.choice(REPLIES.get(text, [text]))
    log(f"{NAME}: {text}")
    if popup:
        notify(text)
    with voice_lock:  # one sentence at a time
        try:
            if not TTS:
                talking.set()
                play_sound(sound)
                time.sleep(0.4)  # let the mouth move a little
                return
            # private text is never sent to the online voice
            if private or not natural_voice(text):
                talking.set()
                windows_voice(text)
        finally:
            talking.clear()


def screenshot():
    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / time.strftime("clip_%Y-%m-%d_%H-%M-%S.png")
    ui.put(("hide", None))  # keep the floating image out of the picture
    time.sleep(0.3)
    try:
        ImageGrab.grab().save(path)
    finally:
        ui.put(("show", None))
    log(f"Saved {path}")
    say("Clipped")


def open_app(name):
    if name == "Notepad":
        os.startfile("notepad.exe")
        say("Opening Notepad")
        return
    for base in (os.environ["APPDATA"], os.environ["PROGRAMDATA"]):
        menu = Path(base) / "Microsoft/Windows/Start Menu/Programs"
        for shortcut in menu.rglob("*.lnk"):
            if shortcut.stem.lower().startswith(name.lower()):
                os.startfile(shortcut)
                say(f"Opening {name}")
                return
    say(f"I could not find {name}")


def press(key, times):
    for _ in range(times):
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)  # key down
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)  # key up


def work_mode():
    for name in WORK_APPS:
        open_app(name)


def start_timer(minutes):
    timer = threading.Timer(minutes * 60, say, ["Time is up"])
    timer.daemon = True
    timer.start()
    say(f"Timer set for {minutes} minutes" if minutes > 1
        else "Timer set for 1 minute")


def tell_time():
    say("It is " + time.strftime("%I:%M %p").lstrip("0"))


def open_site(name, url):
    webbrowser.open(url)
    say(f"Opening {name}")


def close_app(name, process):
    # No force flag, so apps can still ask you to save your work
    result = subprocess.run(["taskkill", "/IM", process],
                            capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    say(f"Closing {name}" if result.returncode == 0
        else f"I could not close {name}")


def ask(question, then):
    """Say a question, then give the next thing you say to 'then'."""
    global pending
    say(question)
    pending = then


def save_note(text):
    with open(NOTES_FILE, "a", encoding="utf-8") as notes:
        notes.write(f"{time.strftime('%Y-%m-%d %H:%M')}  {text}\n")
    say("Noted.")


def open_notes():
    NOTES_FILE.touch()
    os.startfile(NOTES_FILE)
    say("Here are your notes.")


def take_note():
    ask("What should I write?", save_note)


def remind_me(minutes):
    def schedule(text):
        timer = threading.Timer(minutes * 60, say, [f"Reminder: {text}"],
                                {"private": True})
        timer.daemon = True
        timer.start()
        unit = "minute" if minutes == 1 else "minutes"
        say(f"Okay, in {minutes} {unit}.")

    ask("What should I remind you about?", schedule)


def key_combo(*keys):
    """Press several keys together, like a keyboard shortcut."""
    user32 = ctypes.windll.user32
    for key in keys:
        user32.keybd_event(key, user32.MapVirtualKeyW(key, 0), 0, 0)
    time.sleep(0.1)
    for key in reversed(keys):
        user32.keybd_event(key, user32.MapVirtualKeyW(key, 0), 2, 0)


def discord_key(key, what):
    # Ctrl+Shift+F9 / F10: set the same keybinds inside Discord
    key_combo(0x11, 0x10, key)
    say(f"Toggled Discord {what}.")


def startup(turn_on):
    """Add or remove one small file in your Windows Startup folder."""
    bat = (Path(os.environ["APPDATA"])
           / "Microsoft/Windows/Start Menu/Programs/Startup/vista.bat")
    bat.with_name("jarvis.bat").unlink(missing_ok=True)  # the old name
    if turn_on:
        # pythonw runs without a console window
        python = Path(sys.executable).with_name("pythonw.exe")
        bat.write_text(f'@echo off\nstart "" "{python}" '
                       f'"{Path(__file__).resolve()}"\n')
        print("Startup is ON. Created", bat)
    else:
        bat.unlink(missing_ok=True)
        print("Startup is OFF.")


def already_running():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # Kept in a global so the lock lasts as long as the program
    global _lock
    _lock = kernel32.CreateMutexW(None, False, "JarvisAssistant")
    return ctypes.get_last_error() == 183


def show_commands(commands):
    path = HERE / "commands.txt"
    path.write_text("You can say:\n" + "\n".join(commands) + "\n")
    os.startfile(path)
    say("Here is what you can say")


def build_commands():
    commands = {"jarvis clip that": screenshot}
    for spoken, name in APPS.items():
        commands[f"jarvis open {spoken}"] = lambda name=name: open_app(name)
    for spoken, (key, times) in KEYS.items():
        commands[f"jarvis {spoken}"] = lambda k=key, t=times: press(k, t)
    for word, minutes in TIMERS.items():
        commands[f"jarvis {word} minute timer"] = (
            lambda m=minutes: start_timer(m))
    for spoken, url in SITES.items():
        commands[f"jarvis open {spoken}"] = (
            lambda n=spoken, u=url: open_site(n, u))
    for spoken, process in CLOSE.items():
        commands[f"jarvis close {spoken}"] = (
            lambda n=spoken, p=process: close_app(n, p))

    def command_list():
        show_commands(commands)

    commands["jarvis command list"] = command_list
    commands["jarvis what can you do"] = command_list
    commands["jarvis work mode"] = work_mode
    commands["jarvis take a note"] = take_note
    commands["jarvis open my notes"] = open_notes
    for word, minutes in REMINDERS.items():
        unit = "minute" if minutes == 1 else "minutes"
        commands[f"jarvis remind me in {word} {unit}"] = (
            lambda m=minutes: remind_me(m))
    commands["jarvis what time is it"] = tell_time

    commands["jarvis sleep"] = lambda: set_asleep(True)
    commands["jarvis wake up"] = lambda: set_asleep(False)
    commands["jarvis open discord"] = lambda: open_app("Discord")
    commands["jarvis discord mute"] = lambda: discord_key(0x78, "mute")
    commands["jarvis discord deafen"] = lambda: discord_key(0x79, "deafen")

    for spoken, action in CUSTOM.items():
        commands[f"jarvis {spoken}"] = lambda a=action: run_custom(a)

    wake = NAME.lower()
    return {wake + phrase[len("jarvis"):]: action
            for phrase, action in commands.items()}


def heard_command(result, commands):
    """The command that was said, or None if Vista is not sure enough."""
    words = [w for w in result.get("result", []) if w["word"] != "[unk]"]
    phrase = " ".join(w["word"] for w in words)
    # The whole thing must be a command, not just contain one
    if phrase not in commands:
        return None
    sure = sum(w["conf"] for w in words) / len(words)
    if sure < CONFIDENCE:
        log(f"Ignored '{phrase}', only {sure:.0%} sure")
        return None
    return phrase


def listen():
    global pending
    SetLogLevel(-1)
    log("Loading voice model...")
    model = Model(lang="en-us")
    commands = build_commands()

    # Only listen for our commands; everything else counts as unknown
    recognizer = KaldiRecognizer(model, RATE,
                                 json.dumps(list(commands) + ["[unk]"]))
    recognizer.SetWords(True)
    dictation = KaldiRecognizer(model, RATE)  # understands any words
    last_run = {}
    deadline = 0

    def forget():
        """Drop what the mic heard while Vista was talking."""
        with audio.mutex:
            audio.queue.clear()
        recognizer.Reset()
        dictation.Reset()

    with sd.RawInputStream(samplerate=RATE, blocksize=4000, dtype="int16",
                           channels=1, callback=on_audio):
        status("Listening")
        log(f'Ready. Say "{NAME}, what can you do".')
        while True:
            data = audio.get()
            if pending:
                text = ""
                if dictation.AcceptWaveform(data):
                    text = json.loads(dictation.Result())["text"]
                if text or time.time() > deadline:
                    then, pending = pending, None
                    if text and text != "cancel":
                        then(text)
                    else:
                        say("Never mind.")
                    forget()
                continue
            if not recognizer.AcceptWaveform(data):
                continue
            phrase = heard_command(json.loads(recognizer.Result()), commands)
            if phrase is None:
                continue
            if sleeping.is_set() and phrase != f"{NAME.lower()} wake up":
                continue
            if time.time() - last_run.get(phrase, 0) < COOLDOWN:
                continue
            log(f"You: {phrase}")
            ui.put(("flash", None))
            commands[phrase]()
            last_run[phrase] = time.time()
            forget()
            deadline = time.time() + 12


def listen_safely():
    try:
        listen()
    except Exception as error:
        status("Error")
        log(f"Error: {error}")
        notify(f"Error: {error}")


def load_sprites():
    """Your pictures, scaled alike. Empty if you have not added any."""
    files = {name: SPRITES / f"{name}.png"
             for name in ("idle", "blink", "talk", "sleep", "happy")}
    if not files["idle"].exists():
        files["idle"] = HERE / "icon.png"  # the older single picture
    sprites = {}
    for name, path in files.items():
        if path.exists():
            try:
                picture = Image.open(path).convert("RGBA")
                picture.thumbnail((SPRITE_SIZE, SPRITE_SIZE))
                sprites[name] = picture
            except OSError:
                log(f"Could not open {path.name}")
    return sprites if "idle" in sprites else {}


@functools.lru_cache(maxsize=200)
def orb(state, step):
    """One frame of the built-in orb. step runs from 0 to 29."""
    k = 4  # draw large, shrink down, so edges are smooth
    size, t = ORB_SIZE, step / 30
    n = size * k
    c = n / 2
    img = Image.new("RGBA", (n, n))

    def box(r, dy=0):
        return (c - r, c - r + dy, c + r, c + r + dy)

    r = n * 0.34
    shadow = Image.new("RGBA", (n, n))
    ImageDraw.Draw(shadow).ellipse(box(r, 6 * k), fill=(0, 0, 0, 120))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8 * k)))
    draw = ImageDraw.Draw(img)
    draw.ellipse(box(r), fill=DARK + (255,))
    draw.ellipse(box(r), outline=(90, 96, 110, 255), width=k)
    ring = r + 7 * k
    if state == "heard":
        draw.arc(box(ring), 0, 360, fill=ACCENT + (255,), width=2 * k)
    elif state != "asleep":
        draw.arc(box(ring), t * 360, t * 360 + 70,
                 fill=ACCENT + (210,), width=2 * k)
    width, gap = 5 * k, 4 * k
    for i, shape in enumerate((0.45, 0.75, 1.0, 0.75, 0.45)):
        wave = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 3 + i * 0.19))
        if state == "talking":
            height = (6 + 30 * shape * wave) * k
        elif state == "heard":
            height = (8 + 24 * shape) * k
        elif state == "asleep":
            height = width
        else:
            ripple = 0.5 + 0.5 * math.sin(2 * math.pi * (t + i * 0.1))
            height = width + 5 * k * shape * ripple
        x = c + (i - 2) * (width + gap)
        color = (84, 108, 130) if state == "asleep" else ACCENT
        draw.rounded_rectangle(
            (x - width / 2, c - height / 2, x + width / 2, c + height / 2),
            radius=width / 2, fill=color + (255,))
    return img.resize((size, size), Image.LANCZOS)


def load_font(size):
    name = str(STYLE["font"])
    # a font file in this folder, or one installed in Windows
    for choice in (str(HERE / name), name, "segoeui.ttf"):
        try:
            return ImageFont.truetype(choice, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


@functools.lru_cache(maxsize=30)
def bubble(text):
    """A speech bubble with up to three lines of text."""
    k = 3
    size = STYLE["font_size"]
    row = size + 5
    font = load_font(size * k)
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if font.getlength(longer) > (BUBBLE_W - 44) * k and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = longer
    if len(lines) > 3:
        lines = lines[:3]
        lines[2] += " ..."
    width = int(max(font.getlength(line) for line in lines)) + 32 * k
    width = min(width, (BUBBLE_W - 8) * k)
    height = (len(lines) * row + 18) * k
    img = Image.new("RGBA", (width + 8 * k, height + 8 * k))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((4 * k, 4 * k, 4 * k + width, 4 * k + height),
                           radius=14 * k, fill=DARK + (245,),
                           outline=ImageColor.getrgb(STYLE["border"]), width=k)
    for i, line in enumerate(lines):
        draw.text((img.width / 2, (4 + 9 + i * row + row / 2) * k), line,
                  font=font, fill=ImageColor.getrgb(STYLE["text"]),
                  anchor="mm")
    return img.resize((img.width // k, img.height // k), Image.LANCZOS)


def tray_image(picture, state):
    """Tray icon with a small dot that shows the status."""
    image = Image.new("RGBA", (64, 64))
    small = picture.copy()
    small.thumbnail((64, 64))
    image.alpha_composite(small, ((64 - small.width) // 2,
                                  (64 - small.height) // 2))
    color = {"Listening": (34, 197, 94), "Error": (239, 68, 68)}.get(
        state, (148, 163, 184))
    ImageDraw.Draw(image).ellipse((38, 38, 63, 63), fill=color)
    return image


def in_background(action, *args):
    threading.Thread(target=action, args=args, daemon=True).start()


class LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


def idle_seconds():
    info = LastInput()
    info.size = ctypes.sizeof(info)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    ticks = ctypes.windll.kernel32.GetTickCount()
    return ((ticks - info.time) & 0xFFFFFFFF) / 1000


def fullscreen_active():
    """Is the window in front covering the whole main screen?"""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    window = wintypes.HWND(user32.GetForegroundWindow())
    if not window.value:
        return False
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(window, name, 64)
    if name.value in ("Progman", "WorkerW"):  # that is just the desktop
        return False
    # A window with a title bar is maximized at most, not fullscreen
    if user32.GetWindowLongW(window, -16) & 0x00C00000 == 0x00C00000:
        return False
    box = wintypes.RECT()
    user32.GetWindowRect(window, ctypes.byref(box))
    return (box.left <= 0 and box.top <= 0
            and box.right >= user32.GetSystemMetrics(0)
            and box.bottom >= user32.GetSystemMetrics(1))


class BitmapHeader(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG),
                ("height", wintypes.LONG), ("planes", wintypes.WORD),
                ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image_size", wintypes.DWORD), ("xppm", wintypes.LONG),
                ("yppm", wintypes.LONG), ("used", wintypes.DWORD),
                ("important", wintypes.DWORD)]


class Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte),
                ("alpha", ctypes.c_ubyte), ("format", ctypes.c_byte)]


class SmoothWindow:
    """Shows a see-through picture with soft edges (Windows layered window)."""

    def __init__(self, root):
        self.root = root
        self.user32 = ctypes.WinDLL("user32")
        self.gdi32 = ctypes.WinDLL("gdi32")
        u, g = self.user32, self.gdi32
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        u.GetDC.argtypes = [wintypes.HWND]
        u.GetDC.restype = wintypes.HDC
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        u.UpdateLayeredWindow.argtypes = [
            wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
            ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
            ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
            ctypes.POINTER(Blend), wintypes.DWORD]
        u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u.WindowFromPoint.argtypes = [wintypes.POINT]
        u.WindowFromPoint.restype = wintypes.HWND
        u.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT]
        self.warned = False
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteDC.argtypes = [wintypes.HDC]

    def handle(self):
        return self.user32.GetParent(self.root.winfo_id())

    def show(self, image, x, y):
        u, g = self.user32, self.gdi32
        hwnd = self.handle()
        # layered + not in the taskbar + clicking does not steal focus
        wanted = 0x00080000 | 0x00000080 | 0x08000000
        style = u.GetWindowLongW(hwnd, -20)
        if style & wanted != wanted:
            u.SetWindowLongW(hwnd, -20, style | wanted)
        width, height = image.size
        header = BitmapHeader(ctypes.sizeof(BitmapHeader), width, -height,
                              1, 32, 0, 0, 0, 0, 0, 0)
        data = image.tobytes("raw", "BGRa")  # colors premultiplied
        screen = u.GetDC(None)
        memory = g.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        bitmap = g.CreateDIBSection(screen, ctypes.byref(header), 0,
                                    ctypes.byref(bits), None, 0)
        old = g.SelectObject(memory, bitmap)
        ctypes.memmove(bits, data, len(data))
        u.UpdateLayeredWindow(
            hwnd, screen, ctypes.byref(wintypes.POINT(x, y)),
            ctypes.byref(wintypes.SIZE(width, height)), memory,
            ctypes.byref(wintypes.POINT(0, 0)), 0,
            ctypes.byref(Blend(0, 0, 255, 1)), 2)
        g.SelectObject(memory, old)
        g.DeleteObject(bitmap)
        g.DeleteDC(memory)
        u.ReleaseDC(None, screen)

    def raise_top(self):
        """Put the window back above games and other on-top windows."""
        done = self.user32.SetWindowPos(
            self.handle(), wintypes.HWND(-1),
            0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # keep size, place, focus
        if not done and not self.warned:
            self.warned = True
            log("Windows would not let me stay on top")

    def mouse(self):
        """(x, y, left button held, pointer is on the character window)"""
        point = wintypes.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        held = bool(self.user32.GetAsyncKeyState(1) & 0x8000)
        under = self.user32.WindowFromPoint(point)
        over = under in (self.handle(), self.root.winfo_id())
        return point.x, point.y, held, over


class Companion:
    """The character: it breathes, blinks, talks, and can be thrown."""

    def __init__(self, root, window, sprites):
        self.root = root
        self.window = window
        self.sprites = sprites
        self.size = SPRITE_SIZE if sprites else ORB_SIZE
        self.max_x = root.winfo_screenwidth() - self.size
        self.max_y = root.winfo_screenheight() - self.size - 50
        self.x, self.y = self.max_x - 30, self.max_y - 10
        self.speed_x = self.speed_y = 0.0
        self.drag_from = None
        self.moved = False
        self.was_held = False
        self.trail = []
        self.heard_until = self.squash_until = self.bubble_until = 0
        self.text = ""
        self.next_blink = time.time() + 3
        self.dozing = self.fullscreen = self.taking_shot = False
        self.hidden = False
        self.next_check = self.next_raise = 0
        self.drawn = None
        root.overrideredirect(True)  # no border or title bar
        root.attributes("-topmost", True)
        root.geometry(f"{BUBBLE_W}x{BUBBLE_H + self.size}")
        root.update()  # create the window before drawing into it

    def say_bubble(self, text):
        self.text = text
        seconds = 15 if text.startswith("Reminder:") else STYLE["bubble_seconds"]
        self.bubble_until = time.time() + seconds

    def press(self, x, y):
        self.drag_from = (x - self.x, y - self.y)
        self.start = (x, y)
        self.trail = [(time.time(), self.x, self.y)]
        self.speed_x = self.speed_y = 0.0
        self.moved = False

    def drag(self, x, y):
        if abs(x - self.start[0]) > 5 or abs(y - self.start[1]) > 5:
            self.moved = True
        self.x = x - self.drag_from[0]
        self.y = y - self.drag_from[1]
        now = time.time()
        # Remember the last moment of movement, to know how hard you threw
        self.trail = [t for t in self.trail if now - t[0] < 0.1]
        self.trail.append((now, self.x, self.y))

    def release(self):
        self.drag_from = None
        now = time.time()
        if not self.moved:
            self.squash_until = now + 0.25
            in_background(say, random.choice(POKES))
            self.heard()
            return
        recent = [t for t in self.trail if now - t[0] < 0.1]
        if len(recent) > 1:
            span = max(recent[-1][0] - recent[0][0], 0.02)
            self.speed_x = (recent[-1][1] - recent[0][1]) / span * 0.03
            self.speed_y = (recent[-1][2] - recent[0][2]) / span * 0.03

    def heard(self):
        self.heard_until = time.time() + 0.8

    def state(self, now):
        if talking.is_set():
            return "talking"
        if now < self.heard_until:
            return "heard"
        if sleeping.is_set():
            return "asleep"
        if self.dozing:
            return "asleep"
        return "idle"

    def character(self, state, now):
        """The picture for this moment, and a key that says if it changed."""
        step = int(now * 16) % 30
        if not self.sprites:
            return orb(state, step), (state, step)
        name = "idle"
        if state == "asleep":
            name = "sleep"
        elif state == "heard":
            name = "happy"
        elif state == "talking" and int(now * 7) % 2:
            name = "talk"
        if now > self.next_blink:
            if state == "idle":
                name = "blink"
            if now > self.next_blink + 0.15:
                self.next_blink = now + random.uniform(2, 5)
        picture = self.sprites.get(name, self.sprites["idle"])
        dim = state == "asleep" and "sleep" not in self.sprites
        if dim:
            picture = Image.blend(picture,
                                  picture.convert("LA").convert("RGBA"), 0.6)
        # breathing, and a squash when poked; the feet stay where they are
        breathe = 1 + 0.012 * math.sin(now * (1.2 if state == "asleep" else 2.4))
        wide, tall = 1.0, breathe
        if now < self.squash_until:
            wide, tall = 1.08, 0.9
        width = min(int(picture.width * wide), self.size)
        height = min(int(picture.height * tall), self.size)
        frame = Image.new("RGBA", (self.size, self.size))
        frame.alpha_composite(
            picture.resize((width, height), Image.BICUBIC),
            ((self.size - width) // 2, self.size - height))
        return frame, (name, dim, width, height)

    def tick(self):
        now = time.time()
        if now >= self.next_check:  # no need to ask Windows every frame
            self.next_check = now + 1
            self.dozing = idle_seconds() > DOZE_AFTER
            self.fullscreen = fullscreen_active()

        hide = (HIDE_IN_FULLSCREEN and self.fullscreen) or self.taking_shot
        if hide != self.hidden:
            self.hidden = hide
            self.drawn = None
            if hide:
                self.root.withdraw()
            else:
                self.root.deiconify()

        if not hide and now >= self.next_raise:
            self.next_raise = now + 0.2  # games keep jumping in front
            self.window.raise_top()

        x, y, held, over = self.window.mouse()
        if held and not self.was_held and over and not hide:
            self.press(x, y)
        elif held and self.drag_from:
            self.drag(x, y)
        elif not held and self.drag_from:
            self.release()
        self.was_held = held

        if self.drag_from is None:
            self.x += self.speed_x
            self.y += self.speed_y
            # Slow down, and bounce off the screen edges
            self.speed_x *= 0.94
            self.speed_y *= 0.94
            if not 0 <= self.x <= self.max_x:
                self.x = min(max(self.x, 0), self.max_x)
                self.speed_x = -self.speed_x
            if not BUBBLE_H <= self.y <= self.max_y:
                self.y = min(max(self.y, BUBBLE_H), self.max_y)
                self.speed_y = -self.speed_y
        if hide:
            return

        state = self.state(now)
        picture, key = self.character(state, now)
        bob = 0
        if not self.sprites and self.drag_from is None:
            bob = int(math.sin(now * (1 if state == "asleep" else 2)) * 4)
        text = self.text if now < self.bubble_until or talking.is_set() else ""
        left = int(self.x) - (BUBBLE_W - self.size) // 2
        top = int(self.y) - BUBBLE_H + bob
        drawn = (key, text, left, top)
        if drawn == self.drawn:
            return
        self.drawn = drawn
        canvas = Image.new("RGBA", (BUBBLE_W, BUBBLE_H + self.size))
        canvas.alpha_composite(picture, ((BUBBLE_W - self.size) // 2, BUBBLE_H))
        if text:
            speech = bubble(text)
            # keep the bubble on screen when the character is near an edge
            bx = (BUBBLE_W - speech.width) // 2
            screen = self.max_x + self.size
            bx = max(bx, -left)
            bx = min(bx, screen - left - speech.width)
            bx = min(max(bx, 0), BUBBLE_W - speech.width)
            canvas.alpha_composite(speech, (bx, BUBBLE_H - speech.height))
        self.window.show(canvas, left, top)


def run_hidden():
    """Start a copy of Vista with no console. False if that is not possible."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if Path(sys.executable).name.lower() != "python.exe" or not pythonw.exists():
        return False
    kernel32 = ctypes.windll.kernel32
    lock = kernel32.OpenMutexW(0x00100000, False, "JarvisAssistant")
    if lock:
        kernel32.CloseHandle(lock)
        print(f"{NAME} is already running. Quit it from the tray icon first.")
        return True
    with open(HERE / "vista.log", "w") as out:
        subprocess.Popen(
            [str(pythonw), "-u", str(Path(__file__).resolve())],
            stdin=subprocess.DEVNULL, stdout=out, stderr=out,
            creationflags=subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP)
    print(f"{NAME} is running in the background. Look for the tray icon.")
    print("You can close this window.")
    return True


def main():
    if already_running():
        print(f"{NAME} is already running.")
        return

    load_config()
    log(f"Overlay version 2, hide in fullscreen: {HIDE_IN_FULLSCREEN}")
    sprites = load_sprites()
    picture = sprites["idle"] if sprites else orb("idle", 0)
    root = tk.Tk()
    root.update_idletasks()
    pet = Companion(root, SmoothWindow(root), sprites)

    menu = pystray.Menu(
        pystray.MenuItem("Screenshot",
                         lambda icon, item: in_background(screenshot)),
        pystray.MenuItem(
            "Sleep",
            lambda icon, item: in_background(set_asleep,
                                             not sleeping.is_set()),
            checked=lambda item: sleeping.is_set()),
        pystray.MenuItem(
            "Commands",
            lambda icon, item: in_background(show_commands,
                                             build_commands())),
        pystray.MenuItem("Quit", lambda icon, item: ui.put(("quit", None))),
    )
    tray = pystray.Icon("jarvis", tray_image(picture, "Loading"),
                        f"{NAME}: Loading", menu)
    tray.run_detached()

    def refresh():
        while not ui.empty():
            kind, value = ui.get()
            if kind == "quit":
                tray.stop()
                root.destroy()
                return
            if kind == "status":
                tray.icon = tray_image(picture, value)
                tray.title = f"{NAME}: {value}"
                tray.update_menu()
            elif kind == "notify":
                pet.say_bubble(value)
            elif kind == "flash":
                pet.heard()
            elif kind in ("hide", "show"):
                pet.taking_shot = kind == "hide"
        pet.tick()
        root.after(30, refresh)

    refresh()
    in_background(listen_safely)
    try:
        root.mainloop()
    finally:
        tray.stop()


if __name__ == "__main__":
    if sys.argv[1:] == ["startup", "on"]:
        startup(True)
    elif sys.argv[1:] == ["startup", "off"]:
        startup(False)
    # "py vista.py console" keeps it in this window, to see errors
    elif sys.argv[1:] == ["console"] or not run_hidden():
        try:
            main()
        except KeyboardInterrupt:
            print("Stopped.")