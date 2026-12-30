import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import sounddevice as sd
from PIL import ImageGrab
from vosk import KaldiRecognizer, Model, SetLogLevel

# What you say after "Jarvis, open" -> the app's name in the Start menu
APPS = {
    "studio": "Roblox Studio",
    "code": "Visual Studio Code",
    "chrome": "Google Chrome",
    "notepad": "Notepad",
}

# What you say after "Jarvis, open" -> website.
# Names are split into simple words so the voice model understands them.
SITES = {
    "you tube": "https://www.youtube.com",
    "git hub": "https://github.com",
    "linked in": "https://www.linkedin.com",
    "stack overflow": "https://stackoverflow.com",
    "creator hub": "https://create.roblox.com",
    "dev forum": "https://devforum.roblox.com",
}

# What you say after "Jarvis, close" -> the program's process name
CLOSE = {
    "studio": "RobloxStudioBeta.exe",
    "code": "Code.exe",
    "chrome": "chrome.exe",
    "notepad": "notepad.exe",
}

# Apps that "Jarvis, work mode" opens together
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

FOLDER = Path(__file__).parent / "screenshots"
RATE = 16000

audio = queue.Queue()


def on_audio(data, frames, time_info, status):
    audio.put(bytes(data))


def say(text):
    """Speak using the voice built into Windows."""
    print("Jarvis:", text)
    script = ("Add-Type -AssemblyName System.Speech; "
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
              f".Speak('{text}')")
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   creationflags=subprocess.CREATE_NO_WINDOW)


def screenshot():
    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / time.strftime("clip_%Y-%m-%d_%H-%M-%S.png")
    ImageGrab.grab().save(path)
    print("Saved", path)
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


def startup(turn_on):
    """Add or remove one small file in your Windows Startup folder."""
    bat = (Path(os.environ["APPDATA"])
           / "Microsoft/Windows/Start Menu/Programs/Startup/jarvis.bat")
    if turn_on:
        # Starts minimized, so you can see it in the taskbar and close it
        bat.write_text(f'@echo off\nstart "Jarvis" /min "{sys.executable}" '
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


def main():
    if already_running():
        print("Jarvis is already running.")
        return
    SetLogLevel(-1)
    print("Loading voice model...")
    model = Model(lang="en-us")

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
        print("You can say:")
        for phrase in commands:
            print("  ", phrase)
        say("I can take screenshots, open and close apps, open websites, "
            "control music and set timers. The full list is on screen.")

    commands["jarvis command list"] = command_list
    commands["jarvis what can you do"] = command_list
    commands["jarvis work mode"] = work_mode
    commands["jarvis what time is it"] = tell_time

    asleep = False

    def set_asleep(value):
        nonlocal asleep
        asleep = value
        say("Going to sleep" if value else "I am awake")

    commands["jarvis sleep"] = lambda: set_asleep(True)
    commands["jarvis wake up"] = lambda: set_asleep(False)

    # Only listen for our commands; everything else counts as unknown
    recognizer = KaldiRecognizer(model, RATE,
                                 json.dumps(list(commands) + ["[unk]"]))

    with sd.RawInputStream(samplerate=RATE, blocksize=4000, dtype="int16",
                           channels=1, callback=on_audio):
        print("Listening. Press Ctrl+C to stop. You can say:")
        for phrase in commands:
            print("  ", phrase)
        while True:
            if not recognizer.AcceptWaveform(audio.get()):
                continue
            text = json.loads(recognizer.Result())["text"]
            for phrase, action in commands.items():
                if phrase in text:
                    if asleep and phrase != "jarvis wake up":
                        break
                    action()
                    # Forget what the mic heard while Jarvis was talking
                    with audio.mutex:
                        audio.queue.clear()
                    recognizer.Reset()
                    break


if __name__ == "__main__":
    if sys.argv[1:] == ["startup", "on"]:
        startup(True)
    elif sys.argv[1:] == ["startup", "off"]:
        startup(False)
    else:
        try:
            main()
        except KeyboardInterrupt:
            print("Stopped.")