<img src="docs/joe.png" width="120" alt="Joe, a white cat with an orange and grey patch and a tired look">

# Joe

Joe is a small, sarcastic cat who lives on your desktop, on Windows, macOS or Linux. He tells you the weather, plays your music, keeps your to-do
list and your pomodoros, and answers questions with an AI that runs on your own laptop.

He is fan art of **Nyanko-sensei** from *Natsume's Book of Friends* by Yuki Midorikawa. See [Credits](#credits).

<img src="docs/joe.gif" width="500" alt="Joe says you earned him a fish, eats it, is petted, gets a visit from a friend's Joe, and falls asleep">

| The chat | His widget |
|---|---|
| <img src="docs/chat.png" width="600" alt="The big chat window. Joe answers a question about purring, adds a sarcastic remark, and reads along while you type"> | <img src="docs/widget.png" width="230" alt="The widget with a question box, weather, music, pomodoro, calendar and to-do list"> |

Talk with other people who have a Joe, together or in private. Everybody picks an animal, and it does what Joe does: it reads along,
hums while its owner writes, and sleeps when they are offline.

| Global | A private chat |
|---|---|
| <img src="docs/people-global.png" width="430" alt="The global chat. Five other people are online, each with an animal as avatar, and they joke about Joe. A line at the bottom says that grumpy-fox is writing"> | <img src="docs/people-private.png" width="430" alt="A private chat with noor, a panda who hums while writing. The two plan to study together"> |

<img src="docs/people-join.png" width="430" alt="Choosing a name and one of twelve animals before joining, with a notice that Global is public">

There are two of him:

- **Desktop Joe** sits on your desktop, and does everything below.
- **Terminal Joe** (Linux only) appears next to Claude Code, only while you are in its terminal tab. He shows what it is doing, how long
  the chat has been open and your usage limits, and has Allow and Deny buttons for its questions.

## What desktop Joe does

| | |
|---|---|
| **Chat** | A small box in his widget, and a big window with saved chats, files, web search and help with writing |
| **Local AI** | Runs on the processor, without an account. Your questions stay on the laptop, except what you search the web for |
| **Files and scans** | Reads PDF, Word, text, photos and scanned pages in English, French and Arabic, and answers questions about them |
| **Sums, dates and units** | Worked out by code, not guessed by the AI: `12% of 340`, `5 miles in km`, `how many days until 14 March` |
| **Memory** | Remembers what you tell him, and learns from your own sentences when you leave a chat |
| **Music** | Plays your Music folder, and controls your browser or other players |
| **Calendar and to-do** | Reminders in plain words, such as "remind me to call mom at 6pm" |
| **Pomodoro** | 25 to 60 minutes, and an insult if you quit |
| **Weather** | From Open-Meteo |
| **Exam mode** | Quizzes you on your own notes, and asks again just before you would forget |
| **Fish and petting** | A finished pomodoro earns him a fish. Stroke his head and he purrs. Ignore him for three days and he sulks |
| **Visits** | Your Joe hops over to a friend's screen with a message |
| **Global and private chats** | With other people who have a Joe, over the open protocol Nostr. Off until you join. See [Your data](#your-data) |
| **Weekly report** | On Sunday evening, in his own tone |
| **Dark mode** | The **Look** button: light, dark, or dark by itself when the sun is down where you live |
| **Arabic keyboard** | The **ع** button beside the chat box, or Ctrl+K. Click the letters, or type them with your own keys |
| **Voice** | Click the microphone in the big window and speak: Joe writes it in the box, and you correct it before you send it. On this computer only, and for now on Linux |
| **Speaking** | Click the speaker under an answer, and Joe reads it aloud in English, French or Arabic. On this computer only, on Linux |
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
| `/exam` | Questions from the file in this chat. `/exam list` shows your courses |
| `/fish`, `/week` | Feed him, or see your week so far |
| `/friends`, `/friend`, `/visit` | Your code, adding a friend, and sending Joe over |
| `/people`, `/global Hello` | Chat with everybody who has a Joe, or with one person in private |
| `/sounds on` or `off`, `/update` | His noises, and getting the newest version |

A right click on Joe has the fish, the sounds and the update too.

`python3 terminal.py` is the same Joe in a terminal. [AI.md](AI.md) explains the AI in detail: what it is good at, and what not.

## Install

Each installer asks for your name, your city, and whether Joe may be rude. It then downloads an AI that fits your computer.
To update Joe later, right-click him and choose **Update Joe**, or run the same line again. Your chats and settings stay.

### Windows 10 or 11

Open **PowerShell** from the Start menu and paste:

```
irm https://raw.githubusercontent.com/Nanashi101/joemascot/stable/install.ps1 | iex
```

It installs [MSYS2](https://www.msys2.org), which has the parts Joe is built on. Windows asks for permission once. Then open
**Joe** from the desktop or the Start menu.

### macOS (M chip)

Install [Homebrew](https://brew.sh) if you don't have it. Then open **Terminal** and paste:

```
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Nanashi101/joemascot/stable/install.sh)"
```

Then open **Joe** from the Applications folder in your home folder, or with Spotlight. Macs with an Intel chip don't work: the
parts Joe is built on are no longer made for them.

### Ubuntu

Use the same line as for macOS, without Homebrew. Made on Ubuntu 22.04 with GNOME.

### The AI adapts to your computer

| Brain | Download | Chosen for |
|---|---|---|
| `small` | 0.5 GB | Less than 6 GB of memory, or an old processor. He makes many more mistakes |
| `medium` | 1.3 GB | Most laptops |
| `large` | 2.7 GB | 16 GB of memory, with an M chip or a strong processor |

The installer measures how fast he writes, and takes a smaller brain if it is too slow. He uses half of the processor, only
loads the AI when you ask something, and frees the memory after five quiet minutes. To choose yourself:
`python3 brain.py small`

### What works where

| | Linux | Windows | macOS |
|---|---|---|---|
| Chat, memory, web search, to-do, pomodoro, weather, his own music | yes | yes | yes |
| Controls other players, such as Spotify | yes | no | no |
| Terminal Joe, for Claude Code | yes | no | no |

### If something is wrong

Run his self-check in the `joemascot` folder. It says which part fails:

```
C:\msys64\ucrt64\bin\python.exe -X utf8 check.py      # Windows
/opt/homebrew/bin/python3 check.py                    # macOS
python3 check.py                                      # Linux
```

### Optional

- Another name, city or manners: `python3 welcome.py`
- Tavily search: put your key in `~/.config/joemascot/search-key`
- A private copy of your chats on GitHub: `python3 history.py setup` (needs `git` and the `gh` program, logged in)
- Linux: to hear Joe, click the speaker under an answer, or `python3 speaking.py` (450 MB more; on Ubuntu first `sudo apt install python3-venv pulseaudio-utils ffmpeg`)
- Linux: to speak to Joe, `python3 brain.py ears` (1 GB more). He makes mistakes, mostly with names, so read it before you send it
- Linux: French and Arabic spelling with `sudo apt install hunspell-fr hunspell-ar`, terminal Joe with `python3 hook.py install`,
  and eyes that follow the mouse everywhere with the small GNOME extension in `gnome/`

On Windows, write `C:\msys64\ucrt64\bin\python.exe -X utf8` instead of `python3`.

## How it works

Everything is Python with GTK 3. Joe himself is drawn with code, not with pictures.

```
you type ──> desktop.py ──> is it a command, a reminder, a note?  ──> plain code answers
                  │
                  └──> chat.py builds one page of text: rules, personality,
                       the notes that fit, pieces of your files or web results
                                    │
                                    v
                       assistant.py ──> llama-server, on a private socket (*)
                                    │
                                    v
                       checks on the answer ──> the chat, word by word
```

The model is small and forgets everything after each answer, so ordinary code does as much as possible: it decides what the
model reads, checks names and numbers against your text, and handles music, reminders and memory without it. The model
loads with the first question and leaves the memory after five quiet minutes.

GNOME on Wayland blocks clicks on anything behind a window, even behind see-through parts. So Joe and his speech bubble are
two windows, each only as big as what you see.

(*) On Windows, a port that only this computer can reach, with a random password.

| File | Its job |
|---|---|
| `cat.py` | Joe himself: drawing, moods, mouse |
| `desktop.py`, `widget.py`, `window.py`, `face.py` | Desktop Joe, his widget, the big chat window, his face in the chat |
| `assistant.py`, `chat.py` | The model, notes and saved chats |
| `personality.py`, `language.py`, `spelling.py` | His character, your language, red lines |
| `memory.py`, `reflect.py` | What he knows and learns about you |
| `look.py` | The dark mode |
| `keyboard.py` | The Arabic keyboard on the screen |
| `library.py`, `web.py`, `papers.py` | Books, web search, research papers |
| `reckon.py`, `scan.py` | Sums, dates and units; scanned pages and photos |
| `nostr.py`, `people.py`, `meeting.py`, `avatars.py` | Global and private chats |
| `exam.py`, `care.py`, `sounds.py` | Exam mode, fish and the weekly report, his noises |
| `visit.py`, `visitor.py`, `update.py` | Visits to friends, the visiting Joe, the update button |
| `music.py`, `services.py` | Music, weather, to-do list, pomodoro |
| `joe.py`, `hook.py`, `focus.py` | Terminal Joe, and knowing which tab you are in |
| `speaking.py`, `say.py` | His voices, and the program that makes the sound |
| `listening.py` | The microphone, and writing down what you say |
| `system.py`, `brain.py` | What differs between Linux, Windows and macOS, and the choice of AI |
| `welcome.py`, `me.py`, `launcher.py`, `check.py` | The first questions, your name and city, the app icon, the self-check |
| `terminal.py` | Joe in a terminal |
| `history.py`, `autosave.py` | The private copy of your chats, and commits when his code changes |

## Your data

Nothing personal is stored in this folder. It is in `~/.local/share/joemascot` (chats, notes, memory, to-do list) and
`~/.config/joemascot` (your name and city, settings, search key). Joe goes online for the weather, for searches you ask for, once a day to
ask GitHub if there is a newer Joe, and to send your chats to your own private repository if you set that up. He refuses to send them if that repository is public.

**Visits** are off until you write `/friends`. The message waits in a mailbox at [ntfy.sh](https://ntfy.sh), a free public service,
for up to 12 hours. It is encrypted with your friend's code, so ntfy.sh can't read it, but it does see your internet address and
the time. Anyone who has your code can send you a message and read the ones waiting for you, so give it only to friends.
`/friends new` makes a new one.

**Global and private chats** are off until you choose a name in `/people` and press Join. They use [Nostr](https://nostr.com), an open
protocol, over four public relays (the list is at the top of `nostr.py`). There is no account and no server of ours:
- Global is public and nobody moderates it. Relays keep what is written, anybody can read it, and deleting is only a request.
- Your name, avatar and public code are public, and so is when you are online. Don't use your full name.
- Private messages are encrypted for the other person (NIP-44) and wrapped (NIP-17, NIP-59). Relays see who receives a message,
  but not who sent it or what it says. They also see your internet address.
- The encryption passes the official test values, but it was written for this project and no expert has reviewed it. Don't use it
  for secrets that could hurt you.
- Your key and private chats are in `people.json` in Joe's data folder, readable only by your user. Whoever has the key can write as you.
  These chats are never copied to GitHub, and Joe's AI doesn't read them.

## Changing Joe

Joe can commit and push his own code. Switch it on in your copy with `git config joe.autosave true`. He then does it on the
`main` branch, when nothing has changed for five minutes and the tests pass. He stops if a line looks like a key, a password, an email address, or your name or city. New files that aren't Python need
`git add` first.

**Other people get it later.** GitHub tests each new version of `main` on Windows, macOS and Linux. Only when all three pass, it moves the
branch `stable` there, and that is what **Update Joe** and the install lines use.

## Tests

```
python3 -m unittest test_desktop test_people test_hook test_listening test_speaking
```

GitHub also installs and starts Joe on Windows, macOS and Ubuntu whenever the code changes.

## Credits

Joe looks like **Nyanko-sensei** (Madara), the cat from *Natsume's Book of Friends* (*Natsume Yujin-cho*) by **Yuki Midorikawa**.
The character belongs to its author and publishers. This is a free fan project, made for fun. It is not official, not
connected to them, and nobody earns money with it. If you like the cat, read the manga or watch the series.

The AI is [Qwen3.5](https://huggingface.co/Qwen) by Alibaba, run by [llama.cpp](https://github.com/ggml-org/llama.cpp).
He listens with [Qwen3-ASR](https://huggingface.co/ggml-org/Qwen3-ASR-0.6B-GGUF) and speaks with [Piper](https://huggingface.co/rhasspy/piper-voices). His voices come from free recordings:
English from [OpenSLR 83](http://www.openslr.org/83/) (CC BY-SA 4.0), French from [SIWIS](https://datashare.is.ed.ac.uk/handle/10283/2353) (CC BY 4.0) and Arabic from [ClArTTS](https://www.clartts.com/) (CC BY 4.0).
The weather comes from [Open-Meteo](https://open-meteo.com).

## License

The code is free to use, change and share under the [MIT license](LICENSE). That covers the code, not the character: please
don't sell anything with Nyanko-sensei's look.
