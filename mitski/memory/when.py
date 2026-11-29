import datetime as dt
import re

# when something someone brings up happened ("last week", "yesterday", "3 days ago", "on monday", "in march",
# "last summer"), as a (start, end) window of unix times, so recall looks there first. None when nothing says when
DAY = 86400
WORD_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "couple": 2, "few": 3}
UNITS = {"day": 1, "week": 7, "month": 30, "year": 365}
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
SHORT_MONTHS = {m[:3]: i for i, m in enumerate(MONTHS, 1)} | {"sept": 9}
SEASONS = {"winter": (12, 2), "spring": (3, 5), "summer": (6, 8), "autumn": (9, 11), "fall": (9, 11)}

AGO = re.compile(r"\b(\d{1,3}|an?|one|two|three|four|five|six|couple|few)\s+(?:of\s+)?(day|week|month|year)s?\s+ago\b")
WEEKDAY = re.compile(r"\b(?:on|last|this past|that)?\s*(" + "|".join(WEEKDAYS) + r")\b")
MONTH = re.compile(r"\b(?:in|back in|last|during|this)\s+(" + "|".join(MONTHS) + r"|" + "|".join(SHORT_MONTHS) + r")\b")
SEASON = re.compile(r"\b(?:in|last|this|over|during)\s+(?:the\s+)?(winter|spring|summer|autumn|fall)\b")
MAY_WORDS = re.compile(r"\bmay\s+(?:i|be|have|we|you|u|not|as)\b")


def _day_start(d):
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def _span(a, b):
    return a.timestamp(), b.timestamp()


def window(text, now):
    low = str(text or "").lower()
    if not low.strip():
        return None
    today = _day_start(now)
    if re.search(r"\byesterday\b|\byday\b|\bystd\b", low):
        return _span(today - dt.timedelta(days=1), today)
    if re.search(r"\blast night\b", low):
        return _span(today - dt.timedelta(hours=6), today + dt.timedelta(hours=6))
    if re.search(r"\b(?:earlier today|this morning|today|earlier|tonight|this afternoon)\b", low):
        return _span(today, now + dt.timedelta(minutes=1))
    m = AGO.search(low)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else WORD_NUMBERS.get(m.group(1), 1)
        days = n * UNITS[m.group(2)]
        spread = max(1.0, days * 0.35)
        center = now - dt.timedelta(days=days)
        return _span(center - dt.timedelta(days=spread), center + dt.timedelta(days=spread))
    if re.search(r"\blast week\b", low):
        return _span(today - dt.timedelta(days=14), today - dt.timedelta(days=5))
    if re.search(r"\bthis week\b|\bthe other day\b", low):
        return _span(today - dt.timedelta(days=7), now)
    if re.search(r"\blast month\b", low):
        return _span(today - dt.timedelta(days=62), today - dt.timedelta(days=25))
    if re.search(r"\bthis month\b", low):
        return _span(today.replace(day=1), now)
    if re.search(r"\blast year\b", low):
        start = today.replace(year=today.year - 1, month=1, day=1)
        return _span(start, start.replace(year=today.year))
    if re.search(r"\b(?:recently|lately|the other night)\b", low):
        return _span(today - dt.timedelta(days=14), now)
    m = WEEKDAY.search(low)
    if m:
        back = (today.weekday() - WEEKDAYS.index(m.group(1))) % 7 or 7
        day = today - dt.timedelta(days=back)
        return _span(day, day + dt.timedelta(days=1))
    m = MONTH.search(low)
    if m and not (m.group(1) == "may" and MAY_WORDS.search(low)):
        word = m.group(1)
        month = MONTHS.index(word) + 1 if word in MONTHS else SHORT_MONTHS[word]
        year = today.year if month < today.month else today.year - 1
        start = today.replace(year=year, month=month, day=1)
        end = start.replace(year=year + (month == 12), month=month % 12 + 1)
        return _span(start, end)
    m = SEASON.search(low)
    if m:
        first, last = SEASONS[m.group(1)]
        year = today.year if today.month > last or (first == 12 and today.month > 2) else today.year - 1
        start_year = year - 1 if first == 12 else year
        start = today.replace(year=start_year, month=first, day=1)
        end = (
            today.replace(year=year, month=last % 12 + 1, day=1)
            if last < 12
            else today.replace(year=year + 1, month=1, day=1)
        )
        return _span(start, end)
    if re.search(r"\b(?:a while ago|a long time ago|ages ago|way back|back then)\b", low):
        return _span(today - dt.timedelta(days=3650), today - dt.timedelta(days=30))
    return None


def inside(t, span, slack=0.0):
    return span is not None and span[0] - slack <= float(t or 0) <= span[1] + slack
