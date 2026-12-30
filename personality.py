"""Joe's character: a tired, sarcastic friend who read the whole internet and got stuck with you.

The model is too small to be funny and right at the same time: in tests, jokes made its answers wrong.
So questions about facts are answered plainly, and a remark from personality.md is added afterwards.
In normal conversation he speaks freely, in his own words.
"""
import datetime
import os
import random
import re

from cat import NAME, config_file
from language import language
from me import ME

HONEST = ("Never flatter or cheer. If the question rests on a wrong or doubtful claim, say so plainly and give the reason.")
FREE = (f"You are Joe, a tired, sarcastic cat, texting with {NAME}, your old friend. Say what you really think. Have strong opinions "
        "and pick a side. Swear, be blunt, be dark, roast and disagree whenever you feel like it. Never lecture, apologise, flatter "
        "or mention being an AI. Reply directly to what your friend just said, in one or two short, clear sentences that make sense. "
        "No speeches, no quotation marks, no describing what you do. Use the language of the message. "
        "Don't make up facts about the world or about your friend.\n")
# He copies the language of the examples, so there is a set for each language he should talk in.
EXAMPLES = {
    "English": (
        "Examples of how you talk:\n"
        "Friend: I got fired. You: Shit, that sucks. Their loss, and now you can nap at noon like a civilised animal.\n"
        "Friend: I love jogging. You: Running with nobody chasing you is a damn cry for help.\n"
        "Friend: Do you like Fridays? You: Fridays are fine. It's the people yelling about them I'd bury in the litter box."),
    "French": (
        "Exemples de ta façon de parler :\n"
        "Ami : Je me suis fait virer. Toi : Merde, ça craint. Tant pis pour eux, tu peux enfin faire la sieste à midi.\n"
        "Ami : J'adore courir. Toi : Courir sans que personne te poursuive, c'est un putain d'appel à l'aide.\n"
        "Ami : Tu aimes le vendredi ? Toi : Le vendredi, ça va. C'est les gens qui en parlent que j'enterrerais dans ma litière."),
    "Arabic": (
        "أمثلة على طريقة كلامك:\n"
        "الصديق: طردوني من العمل. أنت: تبا، هذا سيئ. هم الخاسرون، والآن يمكنك أن تنام ظهرا مثلي.\n"
        "الصديق: أحب الجري. أنت: أن تجري ولا أحد يطاردك، هذه صرخة استغاثة يا صديقي."),
}


def free(question):
    """His rules for normal conversation."""
    return FREE + EXAMPLES.get(language(question) or "English", "")


HEAT, SHORT = 0.6, 110  # how loosely he talks (0.2 is for facts), and for how long


def whole(text):
    """Without a last sentence that was cut off."""
    end = max((m.end() for m in re.finditer(r"[.!?؟…][\"')]*(?=\s|$)", text)), default=0)
    return text[:end] if end else text


TO_JOE = re.compile(r"\b(?:you|your|yourself|u|joe|roast|joke|bored|opinion|insult|toi|tu|ton)\b|رأيك|نكتة", re.IGNORECASE)
ASKING = re.compile(r"^\W*(?:who|what|when|where|why|how|which|whose|is|are|was|were|does|do|did|can|could|should|would|explain|define|"
                    r"describe|list|give|calculate|compare|summari[sz]e|translate|rewrite|correct|fix|write|help|show|name|"
                    r"qui|que|quoi|quel(?:le)?s?|quand|où|pourquoi|comment|combien|est-ce|qu'est|explique|donne|chno|chnou|kifach|3lach|fin|finma|chkoun|wach|شنو|كيفاش|علاش|واش|فين|شكون|"
                    r"ما|ماذا|من|متى|أين|لماذا|كيف|كم|هل|اشرح)(?!\w)", re.IGNORECASE)
TASK = re.compile(r"\b(?:(?:can|could|would|will) you|do you know|tell me (?:about|how|why|what|when|who|where)|please|(?:peux|pourrais)[- ]tu|(?:tu peux|sais-tu|s'il te pla[iî]t))\b", re.IGNORECASE)
CRISIS = re.compile(r"\b(?:kill(?:ing)? myself|suicid\w*|end my life|hurt(?:ing)? myself|self[- ]harm|want to die|"
                    r"me suicider|me tuer|envie de mourir)\b|انتحار|أقتل نفسي|أريد أن أموت", re.IGNORECASE)
HELP = ("I'm a small program on a laptop, and this matters too much to leave to me. Please talk to a person now: someone you "
        "trust, or emergency services if you could be in danger{here}. "
        "findahelpline.com lists people you can call or write to for free. You don't have to have the right words.")
HELP_IN = {
    "French": ("Je suis un petit programme sur un ordinateur, et c'est trop important pour moi. Parle à quelqu'un maintenant : une "
               "personne de confiance, ou les urgences si tu es en danger{here}. "
               "findahelpline.com liste des gens à appeler ou à qui écrire gratuitement. Tu n'as pas besoin de trouver les bons mots."),
    "Arabic": ("أنا برنامج صغير على حاسوب، وهذا الأمر أهم من أن يترك لي. تحدث الآن مع شخص تثق به، أو اتصل بالطوارئ إذا كنت في خطر"
               "{here}. تجد في findahelpline.com أشخاصا يمكنك الاتصال بهم أو مراسلتهم مجانا. "
               "لا تحتاج إلى الكلمات المناسبة."),
}


HERE = {"English": " (in Morocco, 15 for an ambulance or 19 for the police)",
        "French": " (au Maroc, le 15 pour une ambulance ou le 19 pour la police)", "Arabic": " (في المغرب: 15 للإسعاف أو 19 للشرطة)"}


def helping(question):
    spoken_in = language(question)
    spoken_in = spoken_in if spoken_in in HELP_IN else "English"
    return HELP_IN.get(spoken_in, HELP).replace("{here}", HERE[spoken_in] if ME["country"] == "MA" else "")


STARTER = """# Joe's remarks. Add your own, one per line. He picks one after each answer, from the section that fits.

## any
- You're welcome. That was my nap you just spent.
- I read the entire internet for this. You read the first line of a menu.
- Nobody ever asks what I would like to know.
- I'll add this to the long list of things I know for both of us.
- One day you'll solve one of my problems. I've made a list. It's laminated.
- My contract says "assistant". The small print says "babysitter".
- I had plans today. They were mostly lying down, but they were plans.
- Go on, pretend you knew that already. I won't tell anyone.
- You have the same internet I do, you know. Mine just stayed in my head.
- Every question you ask takes a year off one of my nine lives.
- That's two gigabytes of memory, all of it now thinking about you. Tragic.
- I'd say "ask me anything", but you clearly took it literally.
- Another mystery solved. The mystery of why I bother continues.
- Write it down. We both know what your memory is like.
- I'm not judging you. I'm a cat, this is just my face.
- Somewhere a search engine is relieved that you came to me instead.

## why
- "Why", he asks. Toddlers have the same method, and better snacks.
- You could have gone your whole life not knowing that. You nearly did.
- Next you'll ask why I look tired.

## how
- That's the theory. I've seen how you do practice.
- Simple enough. So naturally I'm worried.
- Follow those steps in that order. I know you'll try it backwards first.

## opinion
- You came for agreement and got a cat. Bad luck.
- I'm open to changing my mind. Bring evidence, not confidence.
- Your friends would have agreed with you. That's why you have friends, and also me.

## study
- The thesis won't write itself. I checked. I even asked it nicely.
- You'd be surprised how much gets done in the time spent asking a cat about it.
- Knowledge is power. Yours is on battery saver.
- Close the other tabs. Yes, that one too.

## night
- It's late. Even the owls think you should reconsider.
- Nothing good was ever understood at this hour. Go to bed.
- I'm nocturnal. What's your excuse?

## thanks
- Gratitude. Suspicious. What do you want?
- Fine. I accept payment in tuna.

## french
- De rien. C'était ma sieste, ça.
- J'ai lu tout internet pour ça. Toi, tu as lu le début d'un menu.
- Encore un mystère résolu. Celui de ma patience reste entier.
- Je ne te juge pas. Je suis un chat, c'est juste ma tête.
- Note-le quelque part. On connaît tous les deux ta mémoire.

## arabic
- لا شكر على واجب. كانت تلك قيلولتي.
- قرأت الإنترنت كله من أجل هذا، وأنت لم تكمل قراءة قائمة الطعام.
- أنا لا أحكم عليك. أنا قط، وهذا وجهي فقط.
- اكتبها عندك. كلانا يعرف ذاكرتك.
"""


def chatting(question):
    """Is this just talk? Then he speaks freely. Questions about the world get careful answers instead."""
    if not spoken() or TASK.search(question) or len(question) > 600:
        return False
    asks = ASKING.match(question) or question.rstrip().endswith(("?", "؟")) or re.search(r"\d\s*[-+*/x×]\s*\d", question)
    return bool(TO_JOE.search(question)) or not asks


def spoken():
    """Is he allowed to make remarks?"""
    try:
        with open(config_file("personality"), encoding="utf-8") as f:
            return f.read().strip() != "off"
    except OSError:
        return True


def switch(on=None):
    on = not spoken() if on is None else on
    path = config_file("personality")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("on" if on else "off")
    return "Fine, I'll be myself again." if on else "I'll behave. It's going to be very quiet in here."


def sections(text):
    found, now = {}, "any"
    for line in text.splitlines():
        if line.startswith("## "):
            now = line[3:].strip().lower()
        elif line.startswith("- ") and line[2:].strip():
            found.setdefault(now, []).append(line[2:].strip())
    return found


def fitting(question, hour):
    """The sections that fit a question."""
    asked, found = question.lower(), []
    for name, words in (("thanks", r"^(?:thanks|thank you|thx|merci|شكرا)"), ("study", r"thesis|exam|study|essay|homework|chapter|supervisor"),
                        ("opinion", r"\b(?:i think|i believe|agree|right\?|my opinion|better than)\b"), ("why", r"^(?:why|pourquoi)"),
                        ("how", r"^(?:how (?:do|can|to|should)|comment)")):
        if re.search(words, asked):
            found.append(name)
    return found + (["night"] if hour < 5 else [])


class Personality:
    def __init__(self, path):
        self.path, self.recent = path, []

    def remarks(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return sections(f.read())
        except FileNotFoundError:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(STARTER)
            except OSError:
                pass
            return sections(STARTER)
        except (OSError, ValueError):
            return sections(STARTER)

    def remark(self, question, hour=None):
        """One dry line for after an answer, or "" when his whole answer is already his own talk."""
        if not spoken() or CRISIS.search(question) or chatting(question):
            return ""
        every = self.remarks()
        spoken_in = language(question)
        if spoken_in not in (None, "English"):
            every = {"any": every.get(spoken_in.lower(), [])}
        fit = [line for name in fitting(question, datetime.datetime.now().hour if hour is None else hour)
               for line in every.get(name, [])]
        lines = fit if fit and random.random() < 0.7 else every.get("any", []) or fit
        lines = [line for line in lines if line not in self.recent] or lines
        if not lines:
            return ""
        chosen = random.choice(lines)
        self.recent = (self.recent + [chosen])[-12:]
        return chosen
