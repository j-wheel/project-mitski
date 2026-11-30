import datetime as dt
import re

from mitski.core.texts import say, wording

FEMALE = {"girl", "woman", "female", "f", "she", "her"}
MALE = {"guy", "boy", "man", "male", "m", "he", "him", "dude"}
COUNTRIES = {
    "portugal": ("portugal", "portuguese", "tuga"),
    "spain": ("spain", "spanish"),
    "brazil": ("brazil", "brasil", "brazilian"),
    "france": ("france", "french"),
    "germany": ("germany", "german"),
    "italy": ("italy", "italian"),
    "uk": ("uk", "england", "english", "britain", "british", "scotland", "scottish", "wales", "welsh"),
    "ireland": ("ireland", "irish"),
    "usa": ("usa", "america", "american", "the us", "the states"),
    "canada": ("canada", "canadian"),
    "mexico": ("mexico", "mexican"),
    "netherlands": ("netherlands", "holland", "dutch"),
    "belgium": ("belgium", "belgian"),
    "poland": ("poland", "polish"),
    "sweden": ("sweden", "swedish"),
    "norway": ("norway", "norwegian"),
    "denmark": ("denmark", "danish"),
    "finland": ("finland", "finnish"),
    "russia": ("russia", "russian"),
    "ukraine": ("ukraine", "ukrainian"),
    "turkey": ("turkey", "turkish"),
    "greece": ("greece", "greek"),
    "romania": ("romania", "romanian"),
    "austria": ("austria", "austrian"),
    "switzerland": ("switzerland", "swiss"),
    "czechia": ("czechia", "czech"),
    "hungary": ("hungary", "hungarian"),
    "india": ("india", "indian"),
    "china": ("china", "chinese"),
    "japan": ("japan", "japanese"),
    "korea": ("korea", "korean"),
    "philippines": ("philippines", "filipino", "filipina"),
    "australia": ("australia", "australian", "aussie"),
    "argentina": ("argentina", "argentinian", "argentine"),
    "chile": ("chile", "chilean"),
    "colombia": ("colombia", "colombian"),
    "morocco": ("morocco", "moroccan"),
    "egypt": ("egypt", "egyptian"),
    "indonesia": ("indonesia", "indonesian"),
    "vietnam": ("vietnam", "vietnamese"),
    "thailand": ("thailand", "thai"),
    "nigeria": ("nigeria", "nigerian"),
}
WORD_TO_COUNTRY = {w: c for c, words in COUNTRIES.items() for w in words}
NATION = "|".join(sorted((re.escape(w) for w in WORD_TO_COUNTRY), key=len, reverse=True))
ME = r"(?:i'?m|im|i am)"
NOT_ABOUT_ME = (
    r"(?!\s+(?:fries|toast|food|kiss\w*|class|exam|test|homework|lesson|music|style|braid|press|cuisine|team))"
)
FROM = re.compile(rf"\b(?:{ME}\s+(?:originally\s+)?from|i come from|i (?:live|grew up) in)\s+({NATION})\b", re.I)
FACT_START = (
    (re.compile(r"^(?:is|was)\b", re.I), "i'm"),
    (re.compile(r"^lives\b", re.I), "i live"),
    (re.compile(r"^comes\b", re.I), "i come"),
    (re.compile(r"^grew\b", re.I), "i grew"),
    (re.compile(r"^turned\b", re.I), "i turned"),
)
NATIONALITY = re.compile(rf"\b{ME}\s+(?:half\s+)?({NATION})\b{NOT_ABOUT_ME}", re.I)
AGE = re.compile(
    rf"\b(?:{ME}|i turned|i just turned|turning|i'?ll be|ill be)\s+(?:only\s+|just\s+|literally\s+|actually\s+)?"
    r"(\d{1,2})(?:\s*(?:yo|y/o|yrs?(?:\s+old)?|years?(?:\s+old)?))?"
    r"(?=\s*(?:$|[!?.,)~]|\b(?:btw|lol|lmao|rn|now|too|tho|haha|and|but|so|actually|already|yo|y/o|years?|yrs?)\b))",
    re.I,
)
AGE_WORDS = re.compile(r"\b(\d{1,2})\s*(?:yo|y/o|years?\s+old)\b", re.I)
MALE_SELF = re.compile(
    rf"\b(?:{ME}\s+(?:a\s+)?(?:guy|dude|boy|man|male|dad|father|husband|boyfriend|bf)\b|as a (?:guy|man|dude|boy)\b)",
    re.I,
)
FEMALE_SELF = re.compile(
    rf"\b(?:{ME}\s+(?:a\s+)?(?:girl|woman|female|mom|mother|wife|girlfriend|gf)\b|as a (?:girl|woman)\b)", re.I
)
NOT_FEMALE = re.compile(rf"\b{ME}\s+not\s+(?:even\s+|really\s+)?(?:a\s+)?(?:girl|woman|female)\b", re.I)
NOT_MALE = re.compile(rf"\b{ME}\s+not\s+(?:even\s+|really\s+)?(?:a\s+)?(?:guy|boy|man|male|dude)\b", re.I)
PRONOUNS = re.compile(r"\bmy pronouns (?:are|r|is)\s+(he|she|they)\b", re.I)
# a 20 year old isn't a teen or a minor, and doesn't remember being 25
YOUNGER = re.compile(
    rf"\b{ME}\s+(?:only\s+|just\s+|still\s+)?(?:a\s+)?(minor|underage|teen|teenager|kid|child)\b", re.I
)
DECADE = re.compile(
    rf"\b{ME}\s+in\s+my\s+(?:early\s+|late\s+|mid\s+)?(teens|twenties|20s|thirties|30s|forties|40s|fifties|50s)\b", re.I
)
DECADES = {"teens": 10, "twenties": 20, "20s": 20, "thirties": 30, "30s": 30, "forties": 40, "40s": 40}
DECADES |= {"fifties": 50, "50s": 50}
BORN = re.compile(r"\b(?:i was|i'?m|im|i got)\s+born\s+in\s+((?:19|20)\d\d)\b", re.I)
BACK_THEN = re.compile(
    r"\b(?:when i was|back when i was|since i was|i was)\s+(\d{1,2})(?:\s*(?:yo|years?\s+old))?\b", re.I
)
FUTURE = re.compile(r"^(?:turning|i'?ll be|ill be)\b", re.I)
# an age that's hers: "i", "im" or "me" just before it, not someone else's ("tiago is 16 years old")
SELF_BEFORE = re.compile(r"\b(?:i|im|i'm|i am|me|myself)\b[^.!?]*$", re.I)
SOMEONE_ELSE = re.compile(r"\b(?:he|she|they|his|her|their|is|are|my\s+\w+)\b", re.I)
ONES = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
NUMBER_WORDS = {w: 10 + i for i, w in enumerate(TEENS)}
for _tens, _n in TENS.items():
    NUMBER_WORDS[_tens] = _n
    for _i, _one in enumerate(ONES, 1):
        NUMBER_WORDS[f"{_tens} {_one}"] = NUMBER_WORDS[f"{_tens}-{_one}"] = NUMBER_WORDS[f"{_tens}{_one}"] = _n + _i
_SPELLED = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
AGE_SPELLED = re.compile(
    rf"\b(?:{ME}|i turned|i just turned|turning|i'?ll be|ill be)\s+(?:only\s+|just\s+|literally\s+|actually\s+)?"
    rf"({_SPELLED})(?:\s*(?:yo|y/o|years?(?:\s+old)?))?"
    r"(?=\s*(?:$|[!?.,)~]|\b(?:btw|lol|lmao|rn|now|too|tho|haha|and|but|so|actually|already|yo|y/o|years?)\b))",
    re.I,
)
CITIES = {
    "lisbon": "lisbon",
    "lisboa": "lisbon",
    "porto": "porto",
    "oporto": "porto",
    "braga": "braga",
    "coimbra": "coimbra",
    "faro": "faro",
    "aveiro": "aveiro",
    "madrid": "madrid",
    "barcelona": "barcelona",
    "paris": "paris",
    "london": "london",
    "berlin": "berlin",
    "rome": "rome",
    "amsterdam": "amsterdam",
    "new york": "new york",
    "nyc": "new york",
    "los angeles": "los angeles",
    "toronto": "toronto",
    "tokyo": "tokyo",
    "sao paulo": "sao paulo",
    "são paulo": "sao paulo",
    "rio": "rio",
}
CITY = "|".join(sorted((re.escape(c) for c in CITIES), key=len, reverse=True))
LIVES_IN = re.compile(rf"\b(?:i live in|i'?m from|im from|i grew up in|i was born in)\s+({CITY})\b", re.I)
NOT_FROM = re.compile(rf"\b{ME}\s+not\s+(?:even\s+)?(?:from\s+)?({NATION})\b", re.I)


class Identity:
    def __init__(self, cfg):
        self.age = int(cfg.HER_AGE or 0)
        gender = str(cfg.HER_GENDER or "").strip().lower()
        self.gender = gender
        self.female = gender in FEMALE
        self.male = gender in MALE
        self.home = str(cfg.HER_FROM or "").strip()
        self.city = str(cfg.HER_CITY or "").strip()
        self.country = WORD_TO_COUNTRY.get(self.home.lower(), self.home.lower())

    @property
    def set(self):
        return bool(self.age or self.gender or self.home or self.city)

    def _bits(self):
        bits = []
        if self.age:
            bits.append(f"you're {self.age}")
        if self.gender:
            bits.append(f"a {self.gender}")
        if self.home:
            bits.append(f"from {self.home}")
        if self.city:
            bits.append(say("persona.living_in", city=self.city))
        return bits

    def line(self):
        if not self.set:
            return ""
        return (wording("persona.facts") + " ") + ", ".join(self._bits()) + wording("persona.facts_end")

    def brief(self):
        return ", ".join(self._bits())

    def fix(self):
        return say("persona.fix_identity", line=self.line())

    def wrong_fact(self, text):
        text = str(text or "").strip()
        for pattern, start in FACT_START:
            text = pattern.sub(start, text, count=1)
        return self.wrong(text)

    def wrong(self, text):
        text = text or ""
        return self._wrong_age(text) or self._wrong_gender(text) or self._wrong_place(text)

    def _wrong_age(self, text):
        if not self.age:
            return None
        for pattern in (AGE, AGE_SPELLED):
            for m in pattern.finditer(text):
                said = m.group(1).lower()
                n = int(said) if said.isdigit() else NUMBER_WORDS.get(said, 0)
                okay = {self.age, self.age + 1} if FUTURE.match(m.group(0)) else {self.age}
                if 10 <= n <= 60 and n not in okay:
                    return f"says she's {n}"
        for m in AGE_WORDS.finditer(text):
            n, before = int(m.group(1)), text[max(0, m.start() - 25) : m.start()]
            mine = not before.strip(" -~*_(") or (SELF_BEFORE.search(before) and not SOMEONE_ELSE.search(before))
            if 10 <= n <= 60 and n != self.age and mine and not BACK_THEN.search(before + m.group(0)):
                return f"says she's {n}"
        for m in BACK_THEN.finditer(text):
            if 10 <= int(m.group(1)) <= 60 and int(m.group(1)) > self.age:
                return f"says she was {m.group(1)}"
        if self.age >= 18:
            m = YOUNGER.search(text)
            if m:
                return f"says she's a {m.group(1).lower()}"
        m = DECADE.search(text)
        if m and DECADES[m.group(1).lower()] != self.age // 10 * 10:
            return f"says she's in her {m.group(1).lower()}"
        m = BORN.search(text)
        if m and int(m.group(1)) not in self.birth_years():
            return f"says she was born in {m.group(1)}"
        return None

    def birth_years(self):
        year = dt.date.today().year
        return {year - self.age, year - self.age - 1}

    def _wrong_gender(self, text):
        if self.female and (MALE_SELF.search(text) or NOT_FEMALE.search(text)):
            return "says she's not a girl"
        if self.male and (FEMALE_SELF.search(text) or NOT_MALE.search(text)):
            return "says she's not a guy"
        m = PRONOUNS.search(text)
        if m:
            said = m.group(1).lower()
            if (self.female and said != "she") or (self.male and said != "he"):
                return f"says her pronouns are {said}"
        return None

    def _wrong_place(self, text):
        if self.country:
            for pattern in (FROM, NATIONALITY):
                m = pattern.search(text)
                if m and WORD_TO_COUNTRY.get(m.group(1).lower(), self.country) != self.country:
                    return f"says she's from {m.group(1)}"
            m = NOT_FROM.search(text)
            if m and WORD_TO_COUNTRY.get(m.group(1).lower()) == self.country:
                return f"says she's not {m.group(1)}"
        home = CITIES.get(self.city.lower(), self.city.lower())
        if home:
            m = LIVES_IN.search(text)
            if m and CITIES.get(m.group(1).lower()) != home:
                return f"says she lives in {m.group(1)}"
        return None
