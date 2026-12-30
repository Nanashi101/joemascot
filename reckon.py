"""Sums, dates and units. Small language models are bad at these and code never gets them wrong.

answer() is for questions that code understands by itself: "12% of 340", "5 miles in km", "days until 14 March".
For a sum told in words the model only writes the calculation, and code works it out: see Reckoner.
"""
import ast
import datetime
import operator
import re

DAYS_OF_WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DO = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def calculate(text):
    """The result of a calculation with + - * / ^ and brackets. ValueError if it is anything else."""
    text = text.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**").strip()
    if len(text) > 120 or not re.fullmatch(r"[\d\s.()+*/-]+", text):
        raise ValueError("not a calculation")

    def work(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -work(node.operand) if isinstance(node.op, ast.USub) else work(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in DO:
            a, b = work(node.left), work(node.right)
            if isinstance(node.op, ast.Pow) and (abs(b) > 64 or abs(a) > 1e6):
                raise ValueError("too big")
            return DO[type(node.op)](a, b)
        raise ValueError("not a calculation")
    try:
        found = work(ast.parse(text, mode="eval").body)
    except (SyntaxError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        raise ValueError("can't be worked out") from None
    if isinstance(found, complex) or abs(found) > 1e30:
        raise ValueError("too big")
    return found


def written(number):
    """1234.5 as "1,234.5"."""
    number = round(number, 4)
    return f"{int(number):,}" if number == int(number) else f"{number:,.4f}".rstrip("0")


# --- questions that need no model ---------------------------------------------
ASK = r"^\s*(?:joe,?\s+)?(?:please\s+)?(?:what(?:'s| is| are)|how much (?:is|are)|calculate|compute|combien font|calcule|كم يساوي|احسب)?\s*"
SUM = re.compile(ASK + r"([\d\s.,()+*/×÷−^x%-]+?)\s*(?:=\s*)?[?؟]*\s*$", re.IGNORECASE)
PART = re.compile(ASK + r"(\d+(?:[.,]\d+)?)\s*(?:%|percent)\s*(?:of|de|من)\s*(\d[\d,]*(?:\.\d+)?)\s*(\w{0,12})\s*[?؟]*\s*$", re.IGNORECASE)
MONTH = "|".join(m.lower() for m in MONTHS)
DAY = rf"(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({MONTH})|({MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?),?(?: (\d{{4}}))?"
UNTIL = re.compile(rf"^\W*(?:joe,? )?how many (days|weeks) (?:are (?:there )?|is it )?(?:left )?(?:until|till|to|before) (?:the )?{DAY}\W*$", re.IGNORECASE)
BETWEEN = re.compile(rf"^\W*(?:joe,? )?how many (days|weeks) (?:are (?:there )?)?(?:between|from) (?:the )?{DAY} (?:and|to|until) (?:the )?{DAY}\W*$", re.IGNORECASE)
IN_DAYS = re.compile(r"^\W*(?:joe,? )?(?:what|which) (?:day|date)(?: of the week)? (?:is it|will it be|is|was it) (?:in )?(\d{1,5}) (day|week)s?( from now| from today| ago)?\W*$", re.IGNORECASE)
WHICH_DAY = re.compile(rf"^\W*(?:joe,? )?(?:what|which) day(?: of the week)? (?:is|was|will be|does) (?:the )?{DAY}(?: fall on| be)?\W*$", re.IGNORECASE)
CLOCK = re.compile(r"^\W*(?:how long is it|how long|how many hours|how much time)\b[^\d]{0,30}(\d{1,2})[:h](\d{2}) ?(?:to|until|till|and|-) ?(\d{1,2})[:h](\d{2})\W*$", re.IGNORECASE)
LETTER = re.compile(r"^\W*how many (?:times does the letter |times is the letter )?[\"']?(\w)[\"']?(?:'?s)?(?: are)?(?: there)?(?: appear)? in (?:the word )?[\"']?(\w+)[\"']?\W*$", re.IGNORECASE)
UNITS = {}
for kind, names in (("length", "mm:0.001 millimeter millimetre;cm:0.01 centimeter centimetre;m:1 meter metre;km:1000 kilometer kilometre;"
                               "inches:0.0254 inch;feet:0.3048 foot ft;yards:0.9144 yard;miles:1609.344 mile mi"),
                    ("weight", "g:1 gram gramme;kg:1000 kilo kilogram;pounds:453.59237 pound lb lbs;ounces:28.349523125 ounce oz"),
                    ("volume", "ml:0.001 milliliter millilitre;cl:0.01;liters:1 l liter litre;US gallons:3.785411784 gallon;US cups:0.2365882365 cup"),
                    ("time", "seconds:1 second sec;minutes:60 minute min;hours:3600 hour;days:86400 day;weeks:604800 week"),
                    ("speed", "km/h:1 kmh kph;mph:1.609344;m/s:3.6")):
    for unit in names.split(";"):
        name, rest = unit.split(":")
        size, *others = rest.split()
        for other in {name.lower(), name.lower().replace("us ", ""), *others, *(o + "s" for o in others if len(o) > 2)}:
            UNITS[other] = kind, name, float(size)
UNIT = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
CONVERT = (re.compile(rf"^\W*(?:joe,? )?(?:what(?:'s| is) |convert |how much is |how many )?(?P<n>\d[\d,]*(?:\.\d+)?) ?(?P<a>{UNIT}) (?:in|to|into|as) (?P<b>{UNIT})\W*$", re.IGNORECASE),
           re.compile(rf"^\W*(?:joe,? )?how many (?P<b>{UNIT}) (?:is|are|are in|are there in|in) (?P<n>\d[\d,]*(?:\.\d+)?) ?(?P<a>{UNIT})\W*$", re.IGNORECASE))
HEAT = re.compile(r"^\W*(?:joe,? )?(?:what(?:'s| is) |convert |how much is )?(-?\d+(?:\.\d+)?) ?(?:°|degrees? )? ?(c|f|celsius|fahrenheit) (?:in|to|into) (?:°|degrees? )?(c|f|celsius|fahrenheit)\W*$", re.IGNORECASE)


def spoken(day):
    return f"{DAYS_OF_WEEK[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


def named(found, today, coming=False):
    """The date in five groups of DAY. Without a year: this year, or the next time it comes."""
    number, month = found[0] or found[3], (found[1] or found[2]).lower()
    day = datetime.date(int(found[4] or today.year), MONTH.split("|").index(month) + 1, int(number))
    return day.replace(year=day.year + 1) if coming and not found[4] and day < today else day


def answer(line, today):
    """What code can work out by itself, or None."""
    line = " ".join(line.split())
    if len(line) > 150:
        return None
    try:
        return exactly(line, today)
    except (ValueError, OverflowError):
        return None  # 31 February, or something that only looked like a sum


def exactly(line, today):
    part = PART.match(line)
    if part:
        total = float(part[2].replace(",", ""))
        return f"{written(float(part[1].replace(',', '.')) * total / 100)} {part[3]}".strip()
    asked = SUM.match(line)
    if asked and re.search(r"\d\s*[-+*/×÷−^x]\s*[(\d]", asked[1], re.IGNORECASE):
        words = asked[1].strip()
        date = re.fullmatch(r"\d{1,4}[-/]\d{1,4}([-/]\d{1,4})?", words)  # 24/7, 2024-2025 and 3/5/2026 aren't sums
        if not (date and "=" not in line and not re.search("much|calcul|comput|font|احسب", line, re.IGNORECASE)):
            text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", words).replace(",", ".")
            text = re.sub(r"(?<=[\d)\s])x(?=[\d(\s])", "*", text, flags=re.IGNORECASE)
            text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", text)
            return f"{words} = {written(calculate(text))}"
    heat = HEAT.match(line)
    if heat and heat[2][0].lower() != heat[3][0].lower():
        n = float(heat[1])
        return f"{written(round(n * 9 / 5 + 32, 1))} °F" if heat[2][0].lower() == "c" else f"{written(round((n - 32) * 5 / 9, 1))} °C"
    for shape in CONVERT:
        found = shape.match(line)
        if found:
            (kind, a, size), (other, b, unit) = UNITS[found["a"].lower()], UNITS[found["b"].lower()]
            if kind == other and a != b:
                n = float(found["n"].replace(",", ""))
                return f"{written(n)} {a} = {written(n * size / unit)} {b}"
    until, between = UNTIL.match(line), BETWEEN.match(line)
    if until or between:
        found = (until or between).groups()
        start = named(found[1:6], today) if between else today
        end = named(found[6:11], start, coming=True) if between else named(found[1:6], today, coming=True)
        days = abs((end - start).days)
        count = f"{days // 7} weeks and {days % 7} days" if found[0].lower() == "weeks" else f"{days} day{'s' * (days != 1)}"
        return f"{count}, {'from ' + spoken(start) + ' to ' if between else 'until '}{spoken(end)}."
    ahead = IN_DAYS.match(line)
    if ahead:
        days = int(ahead[1]) * (7 if ahead[2].lower() == "week" else 1)
        return spoken(today + datetime.timedelta(days=-days if (ahead[3] or "").strip().lower() == "ago" else days)) + "."
    which = WHICH_DAY.match(line)
    if which:
        return spoken(named(which.groups(), today)) + "."
    clock = CLOCK.match(line)
    if clock:
        a, b, c, d = map(int, clock.groups())
        if max(a, c) < 24 and max(b, d) < 60:
            minutes = (c * 60 + d - a * 60 - b) % 1440
            return f"{minutes // 60} hours and {minutes % 60} minutes."
    letter = LETTER.match(line)
    if letter and len(letter[2]) > 2:
        count = letter[2].lower().count(letter[1].lower())
        return f"{count}. {' '.join(letter[2])}"
    return None


# --- sums told in words -------------------------------------------------------
STEPS = ("Solve the problem in at most three short lines of calculation, in plain text without markdown and in the language of the question. "
         "Then write the last line as: = and the result")
SPELLED = set("two twice double half three four five six seven eight nine ten twelve deux trois quatre cinq".split())
WANTS = re.compile(r"\bhow (?:much|many|far|long|fast|old)\b|\bwhat (?:do|did|does|will|would|was)\b|\b(?:average|percent|percentage|total|price|cost|discount|left|each)\b|"
                   r"\bcombien|\bmoyenne|\bprix\b|\bdistance\b|\breste|كم|متوسط|المجموع|ثمن", re.IGNORECASE)
ELSE = re.compile(r"^\W*write\b|\b(?:why|explain|should|score|healthy|normal|python|code|rewrite|translate|in which|who|pourquoi)\b|لماذا|اكتب", re.IGNORECASE)


def numbers(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text)]


def in_words(question):
    """Is this a sum told in words? Years alone don't make one."""
    found = numbers(re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)? (?:{MONTH})\b|\b(?:{MONTH}) \d{{1,2}}\b|\b\d{{1,2}}[:h]\d{{2}}\b", "", question, flags=re.IGNORECASE))
    spelled = SPELLED & set(re.findall(r"\w+", question.lower()))
    spans = set(re.findall(r"\b(hour|day|week|month|year)s?\b", question.lower()))
    real = [n for n in found if not (1000 <= n <= 2100 and n == int(n))]
    return bool(len(question) < 400 and len(real) + (len(found) > len(real)) + len(spelled) + (len(spans) > 1) > 1 and real and "?" in question.replace("؟", "?")
                and WANTS.search(question) and not ELSE.search(question))


def slips(text):
    """Sums in an answer that code works out differently, such as "12 * 3 = 38"."""
    found = []
    for line in text.replace("≈", "=").split("\n"):
        parts = [re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", re.sub(r"(?<=\d),(?=\d{3}\b)", "", p)).replace("x", "*").strip() for p in line.split("=")]
        for left, right in zip(parts, parts[1:]):
            sum_ = re.search(r"(?:^|[\s:])([\d(][\d\s.()+*/×÷−-]*)$", left)
            said = re.match(r"(-?\d+(?:\.\d+)?)\s*(?:$|[^\d\s.+*/×÷(−-]|\.(?!\d))", right)
            if sum_ and said and re.search(r"\d\s*\)*\s*[-+*/×÷−]", sum_[1]):
                try:
                    true = calculate(sum_[1])
                except ValueError:
                    continue
                if abs(true - float(said[1])) > max(0.06, abs(true) * 0.01):
                    found.append(f"{' '.join(sum_[1].split())} is {written(true)}")
    return found


def warning(text):
    wrong = slips(text)
    return f"I slipped, so the result is wrong: {'; '.join(wrong)}." if wrong else ""


def messages(question):
    return [{"role": "system", "content": STEPS}, {"role": "user", "content": " ".join(question.split())}]
