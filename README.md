# Vista

A small voice assistant for Windows with a floating Protogen on your desktop.

## Setup and Installations

1. Install [Python](https://www.python.org/downloads/).
2. In this folder, run:

   ```
   py -m pip install -r requirements.txt
   py jarvis.py
   ```

The first run downloads the speech model. Use `py jarvis.py console` to see errors.

## Commands

Start each with "Vista" for default, you can change the name if you wanted to.

| Say | What happens |
|---|---|
| clip that | Takes a screenshot |
| open studio / code / chrome / notepad | Opens the app |
| open you tube / git hub / linked in | Opens the website |
| close studio / code / chrome / notepad | Closes the app |
| pause, play, next song, volume up, volume down, mute | Media controls |
| five minute timer | Starts a timer |
| take a note | Writes down what you say next |
| open my notes | Opens your notes |
| remind me in ten minutes | Reminds you of what you say next |
| what time is it | Tells the time |
| work mode | Opens your work apps |
| sleep / wake up | Ignores or accepts commands |
| what can you do | Shows every command |

## Settings

`config.json` is created on the first run. Edit it to change apps, websites, the
voice, or how strict listening is, then restart Vista.

## Sounds and voice

Vista plays sounds by default. Set `"tts": true` in `config.json` to make him talk.

To use your own sounds, add `.wav` or `.mp3` files to a `sounds` folder, named
`clip`, `open`, `close`, `sleep`, `wake`, `timer`, `error`, `poke`, `ask` or `done`.

## Your own character

Put transparent PNGs in a `sprites` folder: `idle.png`, and optionally
`blink.png`, `talk.png`, `sleep.png` and `happy.png`, all the same canvas size.

## Start with Windows

`py jarvis.py startup on` (undo with `py jarvis.py startup off`).

## Privacy

- Speech recognition runs on your PC.
- The natural voice uses `edge-tts`, which sends the words Vista says to Microsoft.
  Reminder text is spoken with the offline Windows voice.
- Screenshots and notes are saved in this folder. Keep them out of Git with this `.gitignore`:

  ```
  screenshots/
  voice/
  notes.txt
  jarvis.log
  commands.txt
  ```
