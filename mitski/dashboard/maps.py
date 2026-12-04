import math
import re
from collections import Counter, defaultdict

from mitski.dashboard import places
from mitski.dashboard.views import GRAPH_PEOPLE, STOP, _names, _talked_with, words_of

RELATIONS = (
    ("ex", re.compile(r"\b(?:ex|exes|broke up|used to date|ex-?(?:girlfriend|boyfriend|gf|bf|wife|husband))\b", re.I)),
    (
        "partner",
        re.compile(
            r"\b(?:dating|dates|girlfriend|boyfriend|gf|bf|partner|wife|husband|married|engaged|fianc[eé]e?|"
            r"in a relationship)\b",
            re.I,
        ),
    ),
    (
        "family",
        re.compile(
            r"\b(?:sister|brother|sibling|siblings|twin|cousin|mom|mum|mother|dad|father|son|daughter|aunt|uncle|"
            r"niece|nephew|family|grandma|grandpa|grandmother|grandfather|stepsister|stepbrother)\b",
            re.I,
        ),
    ),
    (
        "beef",
        re.compile(
            r"\b(?:hates?|can'?t stand|beef|enem(?:y|ies)|fell out|fights? with|fought|rivals?|annoy(?:s|ed|ing))\b",
            re.I,
        ),
    ),
    ("best friend", re.compile(r"\b(?:best ?friends?|bff|besties?|closest friend|bestfriend)\b", re.I)),
    ("crush", re.compile(r"\b(?:crush|crushing on|has a thing for)\b", re.I)),
    (
        "school/work",
        re.compile(
            r"\b(?:classmates?|coworkers?|co-workers?|colleagues?|works? with|same (?:class|school|uni|team|job)|"
            r"teammates?|goes to school with)\b",
            re.I,
        ),
    ),
    ("friend", re.compile(r"\b(?:friends?|homie|mates?|buddy|pal|bro|duos?|duo partner|irl friend)\b", re.I)),
)
RELATION_WEIGHT = {
    "partner": 5,
    "best friend": 4,
    "family": 4,
    "friend": 3,
    "crush": 2,
    "school/work": 2,
    "ex": 1,
    "beef": 1,
    "knows": 1,
}
APART = {"beef", "ex"}
GROUP_ROUNDS = 20
INTEREST_CATS = ("games", "music", "media", "likes")
GENERIC_WORDS = (
    "game games gaming gamer video videogame videogames music song songs artist artists band bands media show shows "
    "movie movies film films likes like hobby hobbies interest interests favorite favourite fav favs thing things "
    "stuff fun playing plays play listening listens watching watches watch"
)
GENERIC = frozenset(GENERIC_WORDS.split())
LEAD = re.compile(
    r"^(?:(?:she|he|they|her|his|their)\s+)?(?:(?:really|also|still|kinda|sometimes|mostly|usually|always|currently|now|lately|often|totally)\s+)*"
    r"(?:is\s+(?:really\s+|super\s+|kinda\s+)?(?:into|obsessed with|addicted to|a (?:big |huge )?fan of|hooked on)|"
    r"(?:likes?|loves?|enjoys?|adores?|plays?|mains?|listens?\s+to|watches?|reads?|collects?|stans?|grinds?|"
    r"rewatch(?:es)?|binges?|is playing|has been playing|keeps playing)|"
    r"(?:favou?rite|fav|fave)\s+(?:\w+\s+)?(?:is|are))\s+",
    re.I,
)
CUT = re.compile(
    r"\s+(?:with|every|since|on|at|lately|a lot|all the time|because|but|when|while|for hours|nonstop|too|"
    r"these days|right now|rn|daily|religiously|competitively)\b.*$|[,.;:!?(].*$",
    re.I,
)
SIMILAR_TOP = 3
SIMILAR_MIN = 0.12


def _people(app):
    return sorted(app.memory.people.items(), key=lambda kv: -(kv[1].get("talks") or 0))[:GRAPH_PEOPLE]


def _person(app, uid, d):
    feelings = app.feelings
    view = feelings.view(d) if feelings.people_on else {}
    return {
        "id": uid,
        "name": d.get("name") or uid,
        "talks": d.get("talks", 0),
        "like": round(view.get("like", 0)),
        "blocked": int(uid) in app.blocking.blocked,
    }


def _her_friends(app):
    out = set()
    for r in getattr(app.client, "relationships", None) or []:
        if getattr(getattr(r, "type", None), "name", "") == "friend":
            out.add(str(r.user.id))
    return out


def _mentioned(text_words, text, names):
    for n in names:
        if " " in n:
            if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text):
                return True
        elif n in text_words:
            return True
    return False


def relation_in(text):
    for kind, pattern in RELATIONS:
        if pattern.search(text):
            return kind
    return "knows"


def _groups(nodes, edges):
    weights = defaultdict(Counter)
    for e in edges:
        if e["kind"] in APART:
            continue
        weights[e["a"]][e["b"]] += e["w"]
        weights[e["b"]][e["a"]] += e["w"]
    label = {n: n for n in nodes}
    order = sorted(nodes)
    for _ in range(GROUP_ROUNDS):
        changed = False
        for n in order:
            if not weights[n]:
                continue
            score = Counter()
            for other, w in weights[n].items():
                score[label[other]] += w
            best = max(score.values())
            pick = min(lbl for lbl, s in score.items() if s == best)
            if pick != label[n]:
                label[n], changed = pick, True
        if not changed:
            break
    sizes = Counter(label.values())
    ranked = [lbl for lbl, n in sizes.most_common() if n >= 2]
    number = {lbl: i for i, lbl in enumerate(ranked)}
    return {n: number.get(label[n]) for n in nodes}


def social_web(app, min_talks=2):
    people = _people(app)
    friends = _her_friends(app)
    nodes = []
    for uid, d in people:
        node = _person(app, uid, d)
        node["her_friend"] = uid in friends
        nodes.append(node)
    names = {uid: _names(d) for uid, d in people}
    found = defaultdict(Counter)
    proof = {}
    for uid, d in people:
        lines = [f.get("text", "") for f in d.get("facts") or []]
        lines += [e.get("summary", "") for e in d.get("episodes") or []]
        for line in lines:
            low = str(line or "").lower()
            if not low:
                continue
            said = set(words_of(low))
            for other, other_names in names.items():
                if other == uid or not other_names or not _mentioned(said, low, other_names):
                    continue
                kind = relation_in(low)
                key = tuple(sorted((uid, other)))
                found[key][kind] += 1
                if key not in proof or RELATION_WEIGHT[kind] > RELATION_WEIGHT[proof[key][0]]:
                    proof[key] = (kind, str(line)[:140])
    edges = []
    for key, kinds in found.items():
        kind = max(kinds, key=lambda k: (RELATION_WEIGHT[k], kinds[k]))
        edges.append({"a": key[0], "b": key[1], "kind": kind, "w": RELATION_WEIGHT[kind], "why": proof[key][1]})
    ids = {int(uid): uid for uid, _ in people}
    linked = {(e["a"], e["b"]) for e in edges}
    for (a, b), n in _talked_with(app, set(ids)).items():
        if n < min_talks:
            continue
        key = tuple(sorted((ids[a], ids[b])))
        if key in linked:
            for e in edges:
                if (e["a"], e["b"]) == key:
                    e["talks"] = n
            continue
        edges.append({"a": key[0], "b": key[1], "kind": "talks", "w": min(3, 1 + math.log2(n)), "talks": n})
    groups = _groups([n["id"] for n in nodes], edges)
    for node in nodes:
        node["group"] = groups.get(node["id"])
    return {"nodes": nodes, "edges": edges, "groups": len({g for g in groups.values() if g is not None})}


def _slot(d, key):
    slot = (d.get("slots") or {}).get(key)
    return str(slot.get("v") or "") if isinstance(slot, dict) else ""


def countries_map(app):
    people = []
    seen = Counter()
    for uid, d in _people(app):
        place, home = _slot(d, "location"), _slot(d, "hometown")
        lives, born = places.country_of(place), places.country_of(home)
        if lives is None or born is None:
            fact_lives, fact_born = places.from_facts(d.get("facts") or [])
            lives, born = lives or fact_lives, born or fact_born
        lives = lives or born
        node = _person(app, uid, d)
        node.update(country=lives, origin=born if born != lives else None, place=place, home=home)
        people.append(node)
        if lives:
            seen[lives] += 1
        if born and born != lives:
            seen[born] += 0
    her = places.country_of(getattr(app.cfg, "HER_FROM", "") or "")
    if her:
        seen[her] += 0
    countries = [
        {"id": iso, "flag": places.flag(iso), **places.INFO[iso], "people": seen[iso]}
        for iso in sorted(seen, key=lambda c: -seen[c])
    ]
    me = getattr(app.client, "user", None)
    return {
        "countries": countries,
        "people": people,
        "her": {"name": getattr(me, "display_name", None) or "her", "country": her},
        "unknown": sum(1 for p in people if not p["country"]),
    }


def _norm(text):
    text = re.sub(r"[^\w\s+#'&-]", " ", str(text or "").lower())
    text = re.sub(r"^(?:the|a|an)\s+", "", re.sub(r"\s+", " ", text).strip())
    return text


def interests_from(fact):
    out = []
    for tag in fact.get("tags") or []:
        name = _norm(tag)
        if name and name not in GENERIC and name not in STOP and len(name) >= 2:
            out.append(name)
    text = LEAD.sub("", str(fact.get("text") or "").strip())
    text = CUT.sub("", text)
    for part in re.split(r"\s+(?:and|&|or)\s+|/", text):
        name = _norm(part)
        words = name.split()
        if not words or len(words) > 4 or name in GENERIC or all(w in STOP or w in GENERIC for w in words):
            continue
        out.append(name)
    return list(dict.fromkeys(out))


def interests_map(app):
    people, mine = [], {}
    cats = defaultdict(Counter)
    for uid, d in _people(app):
        got = set()
        for f in d.get("facts") or []:
            cat = f.get("cat")
            if cat not in INTEREST_CATS:
                continue
            for name in interests_from(f):
                got.add(name)
                cats[name][cat] += 1
        if got:
            node = _person(app, uid, d)
            node["interests"] = len(got)
            people.append(node)
            mine[uid] = got
    df = Counter(name for got in mine.values() for name in got)
    n_people = max(1, len(mine))
    idf = {name: math.log(1 + n_people / n) for name, n in df.items()}
    interests = [
        {"id": f"i:{name}", "name": name, "cat": cats[name].most_common(1)[0][0], "people": n}
        for name, n in sorted(df.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    links = [{"p": uid, "i": f"i:{name}"} for uid, got in mine.items() for name in sorted(got)]
    weight = {uid: math.sqrt(sum(idf[n] ** 2 for n in got)) or 1 for uid, got in mine.items()}
    pairs = []
    ids = sorted(mine)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            shared = mine[a] & mine[b]
            if not shared:
                continue
            score = sum(idf[n] ** 2 for n in shared) / (weight[a] * weight[b])
            if score >= SIMILAR_MIN:
                pairs.append((a, b, score, shared))
    best = defaultdict(list)
    for a, b, score, _ in pairs:
        best[a].append((score, b))
        best[b].append((score, a))
    keep = {uid: {b for _, b in sorted(v, reverse=True)[:SIMILAR_TOP]} for uid, v in best.items()}
    similar = [
        {"a": a, "b": b, "score": round(score, 3), "shared": sorted(shared, key=lambda n: -idf[n])[:6]}
        for a, b, score, shared in pairs
        if b in keep.get(a, ()) or a in keep.get(b, ())
    ]
    return {"people": people, "interests": interests, "links": links, "similar": similar}
