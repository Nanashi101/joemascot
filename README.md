<img src="docs/joe.png" width="120" alt="Joe, a white cat with an orange and grey patch and a tired look">

# Joe

Joe is a small, sarcastic cat who lives on a Linux desktop. He tells you the weather, plays your music, keeps your to-do
list and your pomodoros, and answers questions with an AI that runs on your own laptop.

There are two of him:

- **Desktop Joe** sits on your desktop, and does everything below.
- **Terminal Joe** appears next to Claude Code, only while you are in its terminal tab. He shows what it is doing, how long
  the chat has been open and your usage limits, and has Allow and Deny buttons for its questions.

## What desktop Joe does

| | |
|---|---|
| **Chat** | A small box in his widget, and a big window with saved chats, files, web search and help with writing |
| **Local AI** | Runs on the processor, without an account. Your questions stay on the laptop, except what you search the web for |
| **Memory** | Remembers what you tell him, and learns from your own sentences when you leave a chat |
| **Music** | Plays your Music folder, and controls your browser or other players |
| **Calendar and to-do** | Reminders in plain words, such as "remind me to call mom at 6pm" |
| **Pomodoro** | 25 to 60 minutes, and an insult if you quit |
| **Weather** | From Open-Meteo |
| **Languages** | Answers in the language you write in. Spelling mistakes get a red line |

He looks up while he thinks, hums while he writes, and falls asleep when nothing happens.

## Commands

| Command | What it does |
|---|---|
| `/web_search`, `/wiki`, `/tavily` | Search the web |
| `/write` | Help with writing, using the books in his library |
| `/papers` | Find research papers |
| `/music`, `/music-play`, `/music-pause`, `/music-forward`, `/music-previous`, `/music-stop` | Music |
| `/memory`, `/learned` | What he knows about you |
| `/personality on` or `off` | His sarcasm |

`python3 terminal.py` is the same Joe in a terminal. [AI.md](AI.md) explains the AI in detail: what it is good at, and what not.

## Install

Joe is made for Linux with GNOME (built and tested on Ubuntu 22.04). There is no native version for Windows or macOS: he
uses GTK, D-Bus and Linux's accessibility service. There he runs inside a Linux system, as described below.

### Linux

**1. Joe**

```
sudo apt install git python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-atspi-2.0 gir1.2-gstreamer-1.0 \
                 gstreamer1.0-plugins-good gstreamer1.0-pulseaudio libenchant-2-2 hunspell-en-us
git clone https://github.com/Nanashi101/joemascot.git ~/joemascot && cd ~/joemascot
python3 launcher.py        # adds Joe to your apps
python3 hook.py install    # optional: terminal Joe, for Claude Code
```

**2. The AI** (1.3 GB to download, and about 2 GB of memory while he thinks)

```
mkdir -p ~/.local/share/joemascot/ai/engine && cd ~/.local/share/joemascot/ai
curl -L https://github.com/ggml-org/llama.cpp/releases/download/b13810/llama-b13810-bin-ubuntu-x64.tar.gz | tar xz --strip-components=1 -C engine
curl -L -o model.gguf https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf
```

On an ARM processor, write `arm64` instead of `x64`. Without this step everything works except the chat.

**3. You.** Tell Joe your name and city in `~/.config/joemascot/me.json`:

```
{"name": "Sam", "city": "Rabat", "latitude": 34.02, "longitude": -6.84}
```

### Windows

*Not tested yet.* You need Windows 11, or Windows 10 build 19044 or newer. Windows can show Linux programs next to its own
through [WSL](https://learn.microsoft.com/windows/wsl/tutorials/gui-apps).

1. Open PowerShell as administrator, run this, and restart the computer:
   ```
   wsl --install -d Ubuntu-22.04
   ```
   If you already have WSL, run `wsl --update` first.
2. Open **Ubuntu** from the Start menu and follow the three Linux steps above.
3. Start Joe there with `python3 ~/joemascot/desktop.py`
4. For your music: `ln -s /mnt/c/Users/YOUR-NAME/Music ~/Music`

Expect differences: Joe may not stay on top of Windows programs, his see-through parts may not be see-through, and he can't
control Windows music players or notice which terminal tab you are in.

### macOS

*Not tested yet.* Joe runs in a virtual machine with Ubuntu, so he lives in that window and not on the Mac's own desktop.

1. Install [UTM](https://mac.getutm.app), which is free.
2. Make an Ubuntu 22.04 machine with the desktop, following [UTM's guide](https://docs.getutm.app/guides/ubuntu/). Give it at
   least 4 GB of memory and 20 GB of disk.
3. In that Ubuntu, follow the three Linux steps above. On a Mac with an M chip, use `arm64` for the AI.

### Optional

- French and Arabic spelling: `sudo apt install hunspell-fr hunspell-ar`
- Tavily search: put your key in `~/.config/joemascot/search-key`
- A private copy of your chats on GitHub: `python3 history.py setup` (needs the `gh` program, logged in)
- His eyes follow the mouse everywhere: install the small GNOME extension in `gnome/`

## How it works

Everything is Python with GTK 3. Joe himself is drawn with code, not with pictures.

```
you type ──> desktop.py ──> is it a command, a reminder, a note?  ──> plain code answers
                  │
                  └──> chat.py builds one page of text: rules, personality,
                       the notes that fit, pieces of your files or web results
                                    │
                                    v
                       assistant.py ──> llama-server, on a private socket
                                    │
                                    v
                       checks on the answer ──> the chat, word by word
```

The model is small and forgets everything after each answer, so ordinary code does as much as possible: it decides what the
model reads, checks names and numbers against your text, and handles music, reminders and memory without it. The model
loads with the first question and leaves the memory after five quiet minutes.

GNOME on Wayland blocks clicks on anything behind a window, even behind see-through parts. So Joe and his speech bubble are
two windows, each only as big as what you see.

| File | Its job |
|---|---|
| `cat.py` | Joe himself: drawing, moods, mouse |
| `desktop.py`, `widget.py`, `window.py`, `face.py` | Desktop Joe, his widget, the big chat window, his face in the chat |
| `assistant.py`, `chat.py` | The model, notes and saved chats |
| `personality.py`, `language.py`, `spelling.py` | His character, your language, red lines |
| `memory.py`, `reflect.py` | What he knows and learns about you |
| `library.py`, `web.py`, `papers.py` | Books, web search, research papers |
| `music.py`, `services.py` | Music, weather, to-do list, pomodoro |
| `joe.py`, `hook.py`, `focus.py` | Terminal Joe, and knowing which tab you are in |
| `terminal.py`, `launcher.py`, `me.py` | Joe in a terminal, the app icon, your name and city |
| `history.py`, `autosave.py` | The private copy of your chats, and commits when his code changes |

## Your data

Nothing personal is stored in this folder. It is in `~/.local/share/joemascot` (chats, notes, memory, to-do list) and
`~/.config/joemascot` (your name and city, settings, search key). Joe goes online for the weather, for searches you ask for, and to send your
chats to your own private repository if you set that up. He refuses to send them if that repository is public.

## Changing Joe

Joe can commit and push his own code. Switch it on in your copy with `git config joe.autosave true`. He then does it on the
`main` branch, when nothing has changed for five minutes and the tests pass. He stops if a line looks like a key, a password, an email address, or your name or city. New files that aren't Python need
`git add` first.

## Tests

```
python3 -m unittest test_desktop test_hook
```
