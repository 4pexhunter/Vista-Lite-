# Vista

<img src="sprites/idle.png" alt="Vista" width="240">

A little Open Sourced and Free to use desktop buddy for Windows that does things when you ask. Say "Vista, clip that" and it grabs a screenshot. Say "Vista, work mode" and your tools open up.

It listens on your own PC, so you don't need an account, an API key or a paid AI service.

## What it can do

- Take screenshots
- Open and close apps, and open your usual websites
- Pause, skip and change the volume
- Set timers and reminders
- Take quick notes
- Float on your desktop, blink, doze off, and bounce around when you throw it

## Getting started

You'll need Windows, a microphone and [Python](https://www.python.org/downloads/).

Open a terminal in this folder and run:

```
py -m pip install -r requirements.txt
py vista.py
```

The first launch downloads a small speech model (about 40 MB), so give it a minute. After that, look for the icon next to your clock. Right-click it to take a screenshot, put Vista to sleep, see the commands or quit.

If something isn't working, run `py vista.py console` to see what's going on.

## Things to say

Start with "Vista", then:

| Say | What happens |
|---|---|
| clip that | Takes a screenshot |
| open studio, code, chrome or notepad | Opens the app |
| close studio, code, chrome or notepad | Closes it |
| open you tube, git hub or linked in | Opens the site |
| open stack overflow, creator hub or dev forum | Opens the site |
| work mode | Opens Roblox Studio and VS Code |
| pause, play or next song | Controls your music |
| volume up, volume down or mute | Changes the volume |
| five minute timer | Starts a timer (1, 5, 10 or 30) |
| remind me in ten minutes | Asks what about, then reminds you |
| take a note | Writes down what you say next |
| open my notes | Shows your notes |
| what time is it | Tells you the time |
| sleep / wake up | Stops or resumes listening for commands |
| what can you do | Lists everything |

## Discord

| Say "Vista, ..." | What happens |
|---|---|
| open discord | Opens Discord |
| discord mute / discord deafen | Toggles your mic or sound |

- **Mute and deafen:** in Discord, go to Settings > Keybinds, add "Toggle Mute" as Ctrl+Shift+F9 and "Toggle Deafen" as Ctrl+Shift+F10.

## Make it yours

**Settings.** A `config.json` file appears after the first run. You can change the name, apps, websites and how picky it is about what it hears. Restart Vista after editing.

**Looks.** Under `style`, change the bubble's `background`, `text` and `border` colors, the orb's `accent`, the `font` (such as `comic.ttf`, or a font file in this folder), `font_size`, `bubble_seconds` and `character_size`.

**What it says.** Edit `replies` and `pokes` (what it says when clicked).

**Your own commands.** Under `commands`, add a phrase with `open` (a website, file or folder), `keys` (a shortcut such as `ctrl+s`) and, if you like, `say`:

```json
"commands": {
  "open music": {"open": "https://music.youtube.com", "say": "Enjoy."},
  "undo that": {"keys": "ctrl+z"}
}
```

Use ordinary English words. Shortcuts go to whichever window is in front. Only use a `config.json` you trust, because commands can open programs.

**Voice or sounds.** Vista beeps by default. Set `"tts": true` if you'd like it to talk.

**Your own sounds.** Put `.wav` or `.mp3` files in a `sounds` folder, named `clip`, `open`, `close`, `sleep`, `wake`, `timer`, `error`, `poke`, `ask` or `done`.

**Your own character.** Add transparent PNGs to a `sprites` folder. Only `idle.png` is required. `blink.png`, `talk.png`, `sleep.png` and `happy.png` bring it to life. Keep them all the same size.

**Start with Windows.** Run `py vista.py startup on`. To undo it, run `py vista.py startup off`.

| Idle | Blink | Happy | Sleep | Talk |
| :---: | :---: | :---: | :---: | :---: |
| <img src="sprites/idle.png" alt="Idle" width="120"> | <img src="sprites/blink.png" alt="Blink" width="120"> | <img src="sprites/happy.png" alt="Happy" width="120"> | <img src="sprites/sleep.png" alt="Sleep" width="120"> | <img src="sprites/talk.png" alt="Talk" width="120"> |

## Privacy

- While Vista is running, your mic is on, even when it's "asleep" (it's waiting for "wake up").
- Speech is recognised on your PC. Your audio isn't uploaded.
- If you turn the voice on, the words Vista says are sent to Microsoft to generate speech. Reminders are always read by the offline Windows voice.
- Screenshots and notes stay in this folder. If you use Git, keep them out of it:

```
screenshots/
voice/
notes.txt
vista.log
commands.txt
```

## Good to know

- Save your work before asking Vista to close an app.
- Timers and reminders are forgotten if you quit.
- The speech model is small, so it sometimes mishears, especially in notes.
