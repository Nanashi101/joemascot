# Joe's AI: what it's good for and what it isn't

Desktop Joe has an **Ask Joe** box at the top of his widget. Behind it is a small language
model, Qwen3.5 2B, that runs entirely on this laptop.

**In short:** use it for words (rewriting, translating, simple explanations, ideas).
Don't trust it for facts, and don't use it for anything important without checking.

## How to use it

1. Click Joe, type in the box, and press Enter or **Ask**.
2. The first answer takes longer, because the model has to load.
3. **Stop** ends an answer early. If you close the widget, Joe tells you when the answer is ready.

He remembers your last 3 questions, until he restarts. Rewriting and translating requests start fresh.

## Commands: always reliable

Ordinary code handles these, not the AI. They are instant and work even without the model.

| Type this | What happens |
|---|---|
| `remind me to call mom at 6pm` | Adds a reminder. "at 6" means the next 6 o'clock |
| `remind me to stretch in 10 minutes` | Adds a reminder 10 minutes from now |
| `remind me to pay rent tomorrow` | Reminds you tomorrow at 9:00 |
| `remind me to buy milk` | Adds it to the list without a time |
| `rappelle-moi de manger à 20h30` | The same, in French |
| `what do I have today` / `tomorrow` | Reads your to-do list |
| `start 45 minutes` | Starts the pomodoro (25, 30, 35, 40, 45 or 60) |
| `pause` | Pauses the pomodoro |
| `17*23+4`, `12% of 340` | Works it out |
| `5 miles in km`, `70 f to c` | Converts it |
| `how many days until 14 March` | Counts. Also `what day is it in 100 days` and `what day was 6 June 1944` |
| `how long is it from 22:45 to 06:10` | 7 hours and 25 minutes |
| `how many r in strawberry` | Counts letters, which AI models are bad at |

Start the sentence like the examples. "Could you maybe remind me..." goes to the AI, which
cannot set reminders, even if it says it did.

## Teaching Joe about you

| Type this | What happens |
|---|---|
| `remember that my exam is on 15 January` | Saves a note |
| `what do you remember` | Reads out all your notes |
| `forget my exam` | Deletes that note. If several fit, Joe asks which one |

`remember to buy milk` is different: with **to**, it goes on your to-do list.

The notes are in `~/.local/share/joemascot/notes.md`, one per line. You can edit the file
yourself, and Joe uses the change from the next question on. Lines that start with `#` are
headings, which he skips.

Before each question, Joe looks for notes that share a word with it, and the AI sees at most 8.
Saving and reading notes is exact. When the AI answers from them, it can still misread one.
So write short, complete notes, one fact each: "my physics exam is on 15 January" works better
than "exam 15". Ask in the language of the note. The file isn't encrypted, so don't put
passwords in it.

**Never rely on it for allergies, medicine or anything where a mistake could hurt you.** In
testing, one version ignored a peanut allergy in the notes. The final version answered
correctly three times out of three, but that is not a guarantee.

## Where the AI is best

These are real answers from tests on this laptop (30 December 2026).

| Task | Asked | Answered |
|---|---|---|
| Polite rewriting | send me the file now | Could you please send me the file at your earliest convenience? |
| English to French | I will be late tomorrow | Je serai en retard demain. |
| Simple explanations | explain photosynthesis simply | A clear, correct short paragraph |
| Ideas | 3 birthday gifts for my mother | Photo album, cutting board, spice set |
| Everyday questions in French | a quick dinner idea | Pasta with vegetables and a salad |

Start with **rewrite**, **rephrase**, **correct**, **fix** or **translate**: these words switch
Joe to a stricter mode that returns only the new text.

## Where it is worst

| Task | What happened |
|---|---|
| **Facts, names, dates, scores** | Said the United States won the 1998 World Cup 3-0 against France. France won it, 3-0 against Brazil |
| **Logic puzzles** | Contradicted itself for a whole paragraph on the bat and ball puzzle |
| **Moroccan Darija** | Asked what to cook for dinner, it offered to order a glass of milk |
| **Grammar details** | "Corrected" a sentence to "I have gone to the market yesterday" (it should be "I went") |
| **Code** | Asked for a line of Python, it described the answer instead of writing the line |

Standard Arabic is in between. Short questions and translations can be fine, but an early
test named Marrakech as Morocco's capital. Better instructions fixed that one, not the
weakness behind it.

**Sums told in words** ("a jacket is 450 dirhams with 30% off, what do I pay?") are worked out in short steps, so you can follow
them. In a test with 21 such questions that raised the 2B model from 11 right answers to 17, about as fast as before. Code checks the
arithmetic in each step and warns you about a slip, but it can't see when the steps themselves are the wrong ones. Check what matters.

It can't open programs or see your screen, and it only sees the words in a picture. It only goes online or reads a file
when you ask it to.

**The danger is that it sounds just as sure when it is wrong.** Don't rely on it for health,
money, legal or school answers. Check those, or ask a bigger AI.

## The big window, files and the terminal

Click the corner arrows at the top of Joe's widget for the big window. It has saved chats, longer
answers, files and web search. **Ctrl+N** starts a new chat, **Shift+Enter** makes a new line.

**Files:** text, code, CSV, PDF, Word (.docx) and pictures, up to 20 MB. Scanned pages and photos of text
are read by Tesseract, on your computer, in English, French and Arabic. That takes a few seconds a page, for at most 60 pages.
It handles printed text well, also from a photo lying on its side. Handwriting, formulas and tables come out wrong. The
model reads slowly, so for a long file Joe picks the parts that share words with your question, and
tells you how much he read. Ask about something specific: "summarise this" only sees the start of
a long file.

**Terminal:** `askjoe` starts a talk, `askjoe "a question"` gives one answer, and `/help` lists the
commands. The chats are the same as in the big window. Reminders and the pomodoro only work on
the desktop.

Chats are saved in `~/.local/share/joemascot/chats`, including the text of added files.

## Writing, thesis work and the library

Switch on **Writing** in the big window, or start with `/write`. Joe then acts as an editor. He looks
up the advice that fits in your library, and tells you which book he used.

| Good uses | Example |
|---|---|
| Feedback | `/write Give me feedback on this introduction: ...` |
| Tightening | `/write Make this more concise and academic: ...` |
| Outlines | `/write Turn these points into a chapter outline: ...` |
| Advice | `/write How do I structure my literature review?` |
| Creative work | `/write What is weak in this dialogue: ...` |

Work on one paragraph or one page at a time, and put your text after a colon. A long answer can take
a minute. Tell him about your project once, with `remember that my thesis is about ...`.

**The library** is the folder `~/.local/share/joemascot/library` (the **Library** button opens it). Drop in
books, articles or your university's rules as PDF, Word or text (no scans), and Joe uses them from the next
question on. This is looking things up, not training: he reads a passage or two per question, not the
whole book. It starts with:

- `Writing guidelines.md`: short advice on every part of a thesis, on style and on stories. Edit it freely.
  Joe picks sections by the words in their titles.
- Three public-domain books from Project Gutenberg: *The Elements of Style* (Strunk, 1918), *How to Write
  Clearly* (Abbott) and *On the Art of Writing* (Quiller-Couch). They are old, so some of their rules are too.

**Papers:** `/papers sleep and memory in students` lists real papers from OpenAlex or Crossref, with links.
The AI doesn't write that list. It is free and needs no key.

**Rules for a thesis**

- **He invents things.** In a test, asked only for feedback, he wrote a new introduction with a made-up method
  and made-up findings. Another test outline came with an invented survey of
  200 students. Feedback and outlines now have stricter rules, and a red box lists citations, years and numbers
  that weren't in your text. It can't notice an invented idea or claim, so compare every rewrite with your own.
- **Never cite from him.** Use `/papers`, open the paper and read it.
- **Ask your supervisor what AI help is allowed**, and whether you must declare it.
- Let him question and tighten your writing. The argument has to be yours.

## Music

Joe plays the songs in your Music folder himself, without opening another program.

| Type this | What happens |
|---|---|
| `/music` | Lists your songs with numbers |
| `/music` and a name or number | Plays it, then the rest in random order. Small spelling mistakes are fine |
| `/music-play` | Continues, or starts a random mix |
| `/music-pause` | Pauses |
| `/music-forward` / `/music-previous` | Next or previous song |
| `/music-stop` | Stops |

If a browser or another player is playing, the commands control that one. The buttons in the widget
control Joe's music too. In the terminal, desktop Joe has to be running.

## Languages

Joe answers in the language you write in. Code recognises the language and tells the model which one to use; after a
short "ok" he stays in the language you used before. "Translate ... to French" still gives you French.

English is his best language. French, Spanish and Arabic work, but his jokes there are clumsier and he makes more mistakes.
He doesn't understand Darija written in Latin letters, and says so instead of guessing. His fixed messages, such as
"Playing: ...", stay in English.

## Opening Joe

Joe is among your apps: press the Super key and type "Joe". If he is already running, this opens the big window.
To keep him in the dock, right-click his icon there and choose "Add to Favorites".

If you move this folder, run `python3 launcher.py` in it once more.

## Joe in the chat

In the big window, Joe's face replaces his name. The small widget has a smaller Joe who does the same.

- **You type:** he looks over the edge of the box, on the right, and his eyes follow each letter.
- **He thinks, reads or searches:** he looks up, with thought bubbles.
- **He writes:** he hums with his eyes closed.

If animations are switched off in the system settings, he sits still.

## A copy of your chats on GitHub

Each time you close the big window, your chats are saved to a **private** GitHub repository, `joemascot-chats`, one readable
page per chat. Joe checks that the repository is still private before he sends anything.

- Of files you add to a chat, only the names are kept, not what is in them.
- Questions in the small widget aren't saved.
- If you delete a chat, its page goes too, but GitHub still has it in the history of the repository.
- Without internet he keeps the changes here and sends them the next time.
- Save now: `python3 history.py`. Stop doing it: delete `~/.local/share/joemascot/history`.

## Spelling

Misspelled words get a red line in both chat boxes. Right-click one for corrections, or to add it to the dictionary.
It follows the language you write in. English works right away. For French and Arabic, install their dictionaries once:

`sudo apt install hunspell-fr hunspell-ar`

## Joe's memory

`/memory`, or **What Joe knows** in the big window, shows one page with everything he knows about you: a short
summary, the facts in your own words, and how you like answers. It is built from your notes and from what he learned,
and updated when you leave a chat.

The AI writes the summary, so it can be wrong. Sentences with a name or number you never mentioned are removed.
**Answers only use your own words, not the summary**, and only when they fit the question. When the whole memory was
always present in tests, he brought up a supervisor in answers that had nothing to do with it.

The page is `~/.local/share/joemascot/memory.md`. Joe rewrites it, so to change something say `forget ...`, or edit
`notes.md` or `learned.md`.

## Joe's personality

Joe is a tired, sarcastic friend who read the whole internet and got stuck with you. He has two ways of talking:

- **Normal conversation:** he speaks freely. His own opinions, swearing, dark jokes, roasting. No lectures, and no
  special gentle voice when you had a bad day. The only rule is not to make up facts.
- **Questions about facts**, and `/write`, files, web searches and papers: careful, plain answers. After a normal
  answer he adds one ready-made remark from `~/.local/share/joemascot/personality.md`. **Add your own there**, one per line.

Code decides which one it is, from how the message is written, and it is sometimes wrong. "What do you think of..." and
statements are talk; "What is..." and "Can you explain..." are questions about facts.

The model has its own habits from its training, so he may still be politer than you want, or refuse something. And he is
small: don't take facts from a conversation, ask a real question instead.

`/personality off` and `/personality on`, or the **Sarcasm** button, switch both off and on.

One exception: if you write that you may hurt yourself, he doesn't use the AI, and points you to people who can help.

## Learning from your chats

When you leave a chat (a new one, another one, or closing the window), Joe thinks it over, and
tells you if he learned something. He learns two things:

- **How you want answers:** "too long", "I prefer examples". He is reminded of the last 5 before every answer
  except web searches.
- **Who you are:** your studies, people, plans. He uses these like your notes, when a question fits.

The model is too small to draw its own conclusions: in tests it invented some. So it only **chooses** among
sentences that you wrote, and they are saved word for word. He can miss something, but he can't make
something up. Pasted text, web searches and lines that mention a password are left out.

- `/learned` shows everything he learned.
- `forget` and a few words of it removes it.
- The file is `~/.local/share/joemascot/learned.md`. Edit it as you like.

This doesn't make the model itself smarter. It makes him know you better.

## Web search

Start with `/web_search`, or switch on **Web search** in the big window. An answer takes about
25 to 35 seconds. Only your question is sent, never your notes, files or chats.

**He can search in two steps.** If the first pages don't have the answer, he picks a name from them and looks once more. So "When was
the director of Inception born?" leads him from the film to Christopher Nolan. That second look takes about 20 seconds more, and
only happens when it's needed.

**It is better than asking without it, but not reliable.** Finding pages works well. The small
model then sometimes misreads them. In tests on 30 December 2026:

| Question | Answer | Right? |
|---|---|---|
| How tall is the Eiffel Tower? | 330 metres | Yes |
| Who wrote Season of Migration to the North? | Tayeb Salih | Yes |
| When did Morocco become independent? | 1956 | Yes |
| Who discovered penicillin and when? | Alexander Fleming, 1928 | Yes |
| Who won the 1998 World Cup? | Brazil 3-0, though the page says France | **No** |
| Latest Ubuntu LTS version? | A different wrong mix of versions each time | **No** |

So every web answer also shows **"The page itself says"**, copied word for word by ordinary code,
and links to the sources. **When the two disagree, believe the page.** If the quote doesn't
settle it, open the link.

### Wikipedia or Tavily

| | Good for |
|---|---|
| **Wikipedia** | Established facts, history, science. Free and needs no key |
| **Tavily** | News, prices, recent versions, anything not in an encyclopedia. Pages can be poor or out of date |

- In the big window, click the button beside **Web search** to switch. Joe remembers your choice.
- In the terminal, type `/engine`.
- For one question only, start with `/wiki` or `/tavily`. This works everywhere.

With a Tavily key, Joe searches the whole web (1,000 free searches a month). Without one, or if you delete
`~/.config/joemascot/search-key`, he uses Wikipedia, which is free and has no limit that matters here.
The tests above used Wikipedia. To save a new key from https://app.tavily.com:

    read -rs K && (umask 077; mkdir -p ~/.config/joemascot; printf %s "$K" > ~/.config/joemascot/search-key)

Paste the key, then press Enter. Your searches then go to Tavily instead of Wikipedia.

## Tips for better answers

- Ask one short thing at a time.
- Give it the text to work on, instead of asking what it knows.
- Prefer English or French when you can.
- If the answer is odd, rephrase the question instead of arguing with it.

## Speed, memory and privacy

| | |
|---|---|
| Speed | About 10 tokens a second. Short answers take 2 to 15 seconds |
| First question | 5 to 12 extra seconds to load |
| Memory | About 2 GB while in use, freed after 5 quiet minutes |
| Disk | 1.3 GB |
| Privacy | Questions stay on this laptop, except the ones you search the web for and the copy of your chats in your private GitHub repository. The engine uses a private socket file, not the network |

If less than 1.3 GB of memory is free, Joe won't load the model and asks you to close some
browser tabs.

## Changing or removing it

- Settings such as `UNLOAD_AFTER` and `NEEDS_MB` are at the top of `assistant.py`.
- The model is `~/.local/share/joemascot/ai/model.gguf`. You can replace it with another chat
  model in GGUF format. A bigger one is smarter, but slower and needs more memory.
- To remove the AI, delete `~/.local/share/joemascot/ai`. The commands above keep working.

Restart Joe after a change.

## Dark mode

The **Look** button, at the left in the big window, changes the colours of the chats:

- **light** and **dark** stay like that.
- **auto** is dark while the sun is down where you live, and light during the day. Joe works that out from the place you gave him for the weather,
  without internet.

## Arabic keyboard

The **ع** button beside the chat box, in the big window and in the People window, opens a keyboard on the screen. **Ctrl+K** does the same.

- **With the mouse:** click the letters, and they appear at the cursor. **⇧** has the vowel marks and more signs, for one key at a time.
- **With your own keys:** while it is open, they write Arabic too. What counts is the place of a key, not what is printed on it: the first
  letter key (Q, or A on a French keyboard) is the first Arabic letter. The key you press lights up on the screen. Hold Shift for the vowel marks.
- **abc** gives your keys their own letters back while the keyboard stays open. Shortcuts such as Ctrl+C always work.

## Arabic commands

Arabic often looks broken in a terminal, so this part is easier to read in VS Code or in
Joe's own widget. Joe understands the text itself without a problem.

Remind me to call my mother at 6:

ذكرني أن أتصل بأمي الساعة 6

What do I have today?

ماذا عندي اليوم؟

What do I have tomorrow?

ماذا عندي غدا؟

## Exam mode

Add your notes to a chat with **+ File** and write `/exam`. Joe asks up to ten questions at a time. Each one is a sentence from
your own text with an important word left out, and a hint with its first letter. Small spelling mistakes are fine. `?` means
you don't know, and `stop` ends it.

- **When a question comes back:** after a right answer in 1, 3, 7, 16, 35 and then 80 days. After a wrong one, tomorrow.
- **The AI doesn't write the questions**, plain code does. So they can't contain something that isn't in your notes, but some
  will be dull or odd. Notes with whole sentences work best. Lists and formulas don't. Scanned pages can have reading mistakes.
- `/exam` alone repeats what is waiting, `/exam biology` asks about one course, `/exam forget biology` deletes it.

## Fish, petting and the weekly report

- You get one fish for each finished pomodoro, and he keeps nine at most. Give him one with a right click, or with `/fish`.
- Move the mouse back and forth over his head to pet him.
- After three days without you he sulks and looks away. A fish or some petting fixes it.
- On Sunday at 18:00, or the next time he runs, he tells you how your week went. `/week` shows it at any time. The numbers are in
  `~/.local/share/joemascot/care.json`, only on this computer.
- `/sounds off` makes him silent. He is always silent while he plays music.

## Talking with other people

Write `/people`, or press People in the big window. Choose a name and one of the animals, then press Join.

- **Global** (`/global`) is one room for everybody who has a Joe. The list on the left shows who is online. `/global Hello` says
  something without opening the window.
- **Private**: press somebody in the list, or their name above a message, and write. Your first message is a question. They can
  accept it, delete it or block you, and until then you can send three.
- **Finding somebody**: the search field takes a part of a name, the short code like `#1a2b3c4d`, or the whole code that starts with
  `npub1`. Two people can have the same name, so compare the code.
- **Your own code** is in your profile. Press your name at the top left.
- **The animals** do what Joe does: they read along while you write, hum while the other one writes, hop when you send something, and
  sleep when somebody is offline. When a private message arrives and the window is closed, their animal visits your Joe with it.
- **Block** hides somebody for you everywhere. **Leave for good**, in your profile, deletes your key and chats and takes you off the list.

A message waits about a week for somebody who is offline. README.md explains who can see what.

## Visits

1. Both of you write `/friends` to get your code.
2. Send each other the codes, for example in a private message.
3. Write `/friend Sam joe-...` with their code.
4. Write `/visit Sam Bring snacks!` and Joe hops over to their screen.

If your friend is offline, the message waits for up to 12 hours. `/friends off` stops all visits. README.md explains who can see what.
