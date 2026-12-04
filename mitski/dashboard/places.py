import re

COUNTRIES = (
    (
        "us",
        "United States",
        39,
        -98,
        "usa,united states,america,american,the us,the states,u.s.,u.s.a.,alabama,alaska,"
        "arizona,arkansas,california,colorado,connecticut,delaware,florida,georgia,hawaii,idaho,illinois,indiana,iowa,"
        "kansas,kentucky,louisiana,maine,maryland,massachusetts,michigan,minnesota,mississippi,missouri,montana,nebraska,"
        "nevada,new hampshire,new jersey,new mexico,new york,north carolina,north dakota,ohio,oklahoma,oregon,"
        "pennsylvania,rhode island,south carolina,south dakota,tennessee,texas,utah,vermont,virginia,washington,"
        "west virginia,wisconsin,wyoming,nyc,los angeles,chicago,houston,phoenix,philadelphia,san antonio,san diego,"
        "dallas,austin,seattle,boston,miami,atlanta,denver,las vegas,detroit,nashville,orlando,san francisco,brooklyn",
    ),
    (
        "gb",
        "United Kingdom",
        54,
        -2,
        "uk,united kingdom,england,english,britain,great britain,british,scotland,scottish,"
        "wales,welsh,northern ireland,london,manchester,birmingham,liverpool,leeds,glasgow,edinburgh,bristol,sheffield,"
        "cardiff,belfast,newcastle,nottingham",
    ),
    (
        "ca",
        "Canada",
        56,
        -106,
        "canada,canadian,toronto,vancouver,montreal,ottawa,calgary,edmonton,quebec,ontario,"
        "alberta,british columbia,manitoba,nova scotia",
    ),
    ("au", "Australia", -25, 134, "australia,australian,aussie,sydney,melbourne,brisbane,perth,adelaide"),
    ("nz", "New Zealand", -41, 174, "new zealand,auckland,wellington"),
    ("ie", "Ireland", 53, -8, "ireland,irish,dublin,cork"),
    ("de", "Germany", 51, 10, "germany,german,deutschland,berlin,munich,hamburg,frankfurt,cologne"),
    ("fr", "France", 46, 2, "france,french,paris,lyon,marseille"),
    ("es", "Spain", 40, -4, "spain,spanish,espana,madrid,barcelona,valencia,seville"),
    ("pt", "Portugal", 39.5, -8, "portugal,portuguese,tuga,lisbon,lisboa,porto"),
    ("it", "Italy", 42.8, 12.5, "italy,italian,rome,milan,naples,turin"),
    ("nl", "Netherlands", 52.2, 5.3, "netherlands,holland,dutch,amsterdam,rotterdam"),
    ("be", "Belgium", 50.6, 4.6, "belgium,belgian,brussels,antwerp"),
    ("ch", "Switzerland", 46.8, 8.2, "switzerland,swiss,zurich,geneva"),
    ("at", "Austria", 47.5, 14.5, "austria,austrian,vienna"),
    ("pl", "Poland", 52, 19, "poland,polish,warsaw,krakow"),
    ("cz", "Czechia", 49.8, 15.5, "czechia,czech republic,czech,prague"),
    ("sk", "Slovakia", 48.7, 19.7, "slovakia,slovak,bratislava"),
    ("hu", "Hungary", 47.2, 19.5, "hungary,hungarian,budapest"),
    ("ro", "Romania", 45.9, 25, "romania,romanian,bucharest"),
    ("bg", "Bulgaria", 42.7, 25.5, "bulgaria,bulgarian"),
    ("gr", "Greece", 39, 22, "greece,greek,athens"),
    ("tr", "Turkey", 39, 35, "turkey,turkiye,turkish,istanbul,ankara"),
    ("se", "Sweden", 62, 15, "sweden,swedish,stockholm"),
    ("no", "Norway", 61, 9, "norway,norwegian,oslo"),
    ("dk", "Denmark", 56, 10, "denmark,danish,copenhagen"),
    ("fi", "Finland", 64, 26, "finland,finnish,helsinki"),
    ("is", "Iceland", 65, -18, "iceland,icelandic,reykjavik"),
    ("ee", "Estonia", 58.6, 25, "estonia,estonian,tallinn"),
    ("lv", "Latvia", 56.9, 24.6, "latvia,latvian,riga"),
    ("lt", "Lithuania", 55.2, 23.9, "lithuania,lithuanian,vilnius"),
    ("ua", "Ukraine", 49, 32, "ukraine,ukrainian,kyiv,kiev"),
    ("ru", "Russia", 58, 45, "russia,russian,moscow,saint petersburg,st petersburg"),
    ("by", "Belarus", 53.7, 27.9, "belarus,belarusian,minsk"),
    ("rs", "Serbia", 44, 21, "serbia,serbian,belgrade"),
    ("hr", "Croatia", 45.1, 15.2, "croatia,croatian,zagreb"),
    ("si", "Slovenia", 46.1, 14.8, "slovenia,slovenian,ljubljana"),
    ("ba", "Bosnia", 44, 17.8, "bosnia,bosnian,sarajevo"),
    ("al", "Albania", 41.2, 20, "albania,albanian,tirana"),
    ("mk", "North Macedonia", 41.6, 21.7, "north macedonia,macedonia,macedonian,skopje"),
    ("cy", "Cyprus", 35, 33, "cyprus,cypriot"),
    ("mt", "Malta", 35.9, 14.4, "malta,maltese"),
    ("il", "Israel", 31, 35, "israel,israeli,tel aviv,jerusalem"),
    ("ae", "UAE", 24, 54, "uae,united arab emirates,emirati,dubai,abu dhabi"),
    ("sa", "Saudi Arabia", 24, 45, "saudi arabia,saudi,riyadh,jeddah"),
    ("eg", "Egypt", 26.8, 30.8, "egypt,egyptian,cairo"),
    ("ma", "Morocco", 31.8, -7, "morocco,moroccan,casablanca,marrakech"),
    ("dz", "Algeria", 28, 1.7, "algeria,algerian,algiers"),
    ("tn", "Tunisia", 34, 9, "tunisia,tunisian"),
    ("ng", "Nigeria", 9.1, 8.7, "nigeria,nigerian,lagos,abuja"),
    ("za", "South Africa", -30.6, 22.9, "south africa,south african,johannesburg,cape town,durban"),
    ("ke", "Kenya", 0, 38, "kenya,kenyan,nairobi"),
    ("gh", "Ghana", 7.9, -1, "ghana,ghanaian,accra"),
    ("in", "India", 21, 78, "india,indian,mumbai,delhi,new delhi,bangalore,bengaluru,chennai,kolkata,hyderabad"),
    ("pk", "Pakistan", 30, 69, "pakistan,pakistani,karachi,lahore,islamabad"),
    ("bd", "Bangladesh", 23.7, 90.4, "bangladesh,bangladeshi,dhaka"),
    ("lk", "Sri Lanka", 7.9, 80.8, "sri lanka,sri lankan,colombo"),
    ("np", "Nepal", 28.4, 84.1, "nepal,nepali,nepalese,kathmandu"),
    ("cn", "China", 35, 104, "china,chinese,beijing,shanghai,shenzhen,guangzhou"),
    ("hk", "Hong Kong", 22.3, 114.2, "hong kong"),
    ("tw", "Taiwan", 23.7, 121, "taiwan,taiwanese,taipei"),
    ("jp", "Japan", 36, 138, "japan,japanese,tokyo,osaka,kyoto"),
    ("kr", "South Korea", 36, 128, "south korea,korea,korean,seoul,busan"),
    ("ph", "Philippines", 13, 122, "philippines,filipino,filipina,pinoy,pinay,manila,cebu"),
    ("vn", "Vietnam", 16, 108, "vietnam,vietnamese,hanoi,ho chi minh"),
    ("th", "Thailand", 15, 101, "thailand,thai,bangkok"),
    ("my", "Malaysia", 4.2, 102, "malaysia,malaysian,kuala lumpur"),
    ("sg", "Singapore", 1.35, 103.8, "singapore,singaporean"),
    ("id", "Indonesia", -2.5, 118, "indonesia,indonesian,jakarta,bali"),
    ("mx", "Mexico", 23.6, -102.5, "mexico,mexican,mexico city,guadalajara,monterrey"),
    ("br", "Brazil", -14, -51, "brazil,brasil,brazilian,sao paulo,rio de janeiro,rio"),
    ("ar", "Argentina", -38, -63.6, "argentina,argentinian,argentine,buenos aires"),
    ("cl", "Chile", -35.7, -71.5, "chile,chilean,santiago"),
    ("co", "Colombia", 4.6, -74.3, "colombia,colombian,bogota,medellin"),
    ("pe", "Peru", -9.2, -75, "peru,peruvian,lima"),
    ("ve", "Venezuela", 6.4, -66.6, "venezuela,venezuelan,caracas"),
    ("ec", "Ecuador", -1.8, -78.2, "ecuador,ecuadorian,quito"),
    ("uy", "Uruguay", -32.5, -55.8, "uruguay,uruguayan,montevideo"),
    ("py", "Paraguay", -23.4, -58.4, "paraguay,paraguayan"),
    ("bo", "Bolivia", -16.3, -63.6, "bolivia,bolivian"),
    ("cr", "Costa Rica", 9.7, -83.8, "costa rica,costa rican"),
    ("pr", "Puerto Rico", 18.2, -66.6, "puerto rico,puerto rican"),
    ("do", "Dominican Republic", 18.7, -70.2, "dominican republic,dominican"),
    ("cu", "Cuba", 21.5, -77.8, "cuba,cuban,havana"),
    ("jm", "Jamaica", 18.1, -77.3, "jamaica,jamaican,kingston"),
    ("iq", "Iraq", 33.2, 43.7, "iraq,iraqi,baghdad"),
    ("ir", "Iran", 32.4, 53.7, "iran,iranian,tehran"),
    ("lb", "Lebanon", 33.9, 35.9, "lebanon,lebanese,beirut"),
    ("kz", "Kazakhstan", 48, 67, "kazakhstan,kazakh,almaty"),
)
INFO = {iso: {"name": name, "lat": lat, "lon": lon} for iso, name, lat, lon, _ in COUNTRIES}
ALIASES = sorted(
    ((alias.strip(), iso) for iso, _, _, _, words in COUNTRIES for alias in words.split(",") if alias.strip()),
    key=lambda pair: -len(pair[0]),
)
LIVES = re.compile(r"\b(?:lives?|living|moved|based|stays?|resides?)\s+(?:in|to)\s+([a-z][a-z .'-]{1,40})", re.I)
FROM = re.compile(r"\b(?:is|was|comes?|came|originally)\s+(?:originally\s+)?from\s+([a-z][a-z .'-]{1,40})", re.I)
GREW = re.compile(r"\bgrew up in\s+([a-z][a-z .'-]{1,40})", re.I)
NATIONALITY = re.compile(r"\bis\s+(?:half\s+)?([a-z]+)\b", re.I)


def country_of(text):
    t = " " + re.sub(r"[^a-z.\s]", " ", str(text or "").lower()).replace(".", " ") + " "
    t = re.sub(r"\s+", " ", t)
    for alias, iso in ALIASES:
        if f" {alias.replace('.', ' ').strip()} " in t:
            return iso
    return None


def flag(iso):
    return "".join(chr(0x1F1E6 + ord(c) - ord("a")) for c in iso) if iso and len(iso) == 2 else ""


def from_facts(facts):
    lives = born = None
    for f in facts:
        text = str(f.get("text") or "")
        for pattern, slot in ((LIVES, "lives"), (FROM, "from"), (GREW, "from")):
            m = pattern.search(text)
            if m:
                iso = country_of(m.group(1))
                if iso and slot == "lives" and lives is None:
                    lives = iso
                elif iso and slot == "from" and born is None:
                    born = iso
        if born is None:
            m = NATIONALITY.search(text)
            demonym = country_of(m.group(1)) if m else None
            if demonym:
                born = demonym
    return lives, born
