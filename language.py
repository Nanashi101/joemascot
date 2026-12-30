"""Which language did you write in? Small models drift to English, so Joe is told which one to use."""
import re

SCRIPTS = (("Arabic", "\u0600-\u06ff"), ("Russian", "\u0400-\u04ff"), ("Greek", "\u0370-\u03ff"), ("Hebrew", "\u0590-\u05ff"),
           ("Hindi", "\u0900-\u097f"), ("Korean", "\uac00-\ud7af"), ("Japanese", "\u3040-\u30ff"), ("Chinese", "\u4e00-\u9fff"))
# Small words that almost every sentence has. A word that two languages share counts for both.
WORDS = {name: set(words.split()) for name, words in {
    "English": "the a an is are was were i you he she it we they my your his her this that of to in on and or but not do does did what "
               "why how who when where can could should would with for from have has am me be hello hey hi thanks about just so",
    "French": "le la les un une des du de et est sont suis es je tu il elle nous vous ils mon ma mes ton ta tes son sa ses ce cette que "
              "qui quoi pourquoi comment quand où pas ne plus dans sur avec pour par mais ou au aux très bien bonjour salut merci "
              "c'est j'ai j'aime d'accord fatigué oui quel quelle quels quelles ça fait me te se veux peux vais fais faire tout rien",
    "Spanish": "el la los las un una unos y es son soy eres yo tú mi mis tu que qué quién por para con pero no muy está estoy cómo "
               "cuándo dónde hola gracias del al en porque cuál me te se lo hay",
    "German": "der die das ein eine und ist sind bin bist ich du er sie wir ihr mein dein nicht was warum wie wer wann wo mit für von "
              "auf aber oder sehr hallo danke zu im den dem kann",
    "Italian": "il lo la gli un una e è sono sei io tu mio tuo che chi perché come quando dove non con per ma molto ciao grazie di del "
               "della nel sul questo questa",
    "Portuguese": "o a os as um uma e é são sou eu você meu minha que quem por para com mas não muito está estou como quando onde olá "
                  "obrigado do da no na isso",
    "Darija": "ana nta nti howa hia hna wach chno chnou kifach 3lach finma chkoun bzaf dyal dyali mzyan labas salam khoya hadi hada "
              "bghit kan3ref 3ndi walakin wakha daba safi machi ma3reftch kidayr ghadi 3la hiya",
}.items()}
TOLD = {"English": "Reply only in English.", "French": "Réponds uniquement en français.", "Arabic": "أجب باللغة العربية فقط",
        "Spanish": "Responde solo en español.", "German": "Antworte nur auf Deutsch.", "Italian": "Rispondi solo in italiano.",
        "Portuguese": "Responde apenas em português."}
# In tests he answered Darija with nonsense in five languages, so he admits it instead.
NO_DARIJA = "Smeh lia, ma kanfhemch darija mzyan. Kteb lia b l3arbiya, français wla English."
# "translate this to French", "say it in Arabic": the question itself names the language of the answer
NAMED = re.compile(r"\b(?:translat\w*|tradui\w*|traduc\w*)\b|ترجم|\b(?:in|to|into|en|my)\s+(?:english|french|arabic|spanish|german|"
                   r"italian|portuguese|darija|anglais|français|arabe|espagnol|allemand|russian|chinese|japanese)\b"
                   r"|(?:بالانجليزية|بالإنجليزية|بالفرنسية|إلى الفرنسية|إلى الإنجليزية)", re.IGNORECASE)


def language(text):
    """ "French", or None when it can't be told, like for "ok" or "2+2"."""
    letters = len(re.findall(r"[^\W\d_]", text)) or 1
    for name, span in SCRIPTS:
        if len(re.findall(f"[{span}]", text)) > 0.4 * letters:
            return name
    found = re.findall(r"[\w'’]+", text.lower().replace("’", "'"))
    found += [part for word in found if "'" in word for part in word.split("'")]
    scores = {name: sum(word in words for word in found) for name, words in WORDS.items()}
    if scores["Darija"] < 2:
        scores["Darija"] = 0  # one word can be a name
    top = max(scores.values())
    leaders = [name for name, score in scores.items() if score == top]
    return leaders[0] if top and len(leaders) == 1 else None


def reply_in(question, earlier=()):
    """What to tell the model. For "ok", the language you used before."""
    if NAMED.search(question):
        return ""
    for text in (question, *reversed(earlier)):
        name = language(text)
        if name:
            return TOLD.get(name, f"Reply only in {name}.")
    return ""
