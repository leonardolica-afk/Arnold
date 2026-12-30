"""Countries and capitals for the globe and map (pure).

``resolve(name)`` turns what a person or a model writes ("Italy", "Itália", "USA", "ITA", "380",
"the UK", "Côte d'Ivoire") into the ISO 3166 numeric id the page draws, or None. ``mentioned(text)``
finds the countries named in a sentence (longest names first, word boundaries, English and
Portuguese). ``CAPITALS`` holds well-known capital coordinates so "where is Italy?" can also mark
Rome without any model output.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Optional

from .spec import countries

_ABBR = {"rep.": "republic", "dem.": "democratic", "is.": "islands", "s.": "south", "n.": "north",
         "eq.": "equatorial", "herz.": "herzegovina", "barb.": "barbuda", "st.": "saint", "fr.": "french",
         "cent.": "central", "u.s.": "united states", "br.": "british", "isl.": "island", "gren.": "grenadines",
         "vin.": "vincent", "and": "and"}

# alias -> ISO numeric id (English, Portuguese and common codes). Checked against countries.json in tests.
ALIASES = {
    "usa": "840", "us": "840", "u s": "840", "united states": "840", "the us": "840",
    "estados unidos": "840", "eua": "840", "uk": "826", "u k": "826", "britain": "826", "great britain": "826",
    "england": "826", "scotland": "826", "wales": "826", "northern ireland": "826", "united kingdom": "826",
    "reino unido": "826", "inglaterra": "826", "escocia": "826", "gra bretanha": "826",
    "russia": "643", "russian federation": "643", "russia federation": "643", "russia ": "643", "russia,": "643",
    "south korea": "410", "korea": "410", "republic of korea": "410", "coreia do sul": "410", "coreia": "410",
    "north korea": "408", "dprk": "408", "coreia do norte": "408", "czech republic": "203", "czechia": "203",
    "republica tcheca": "203", "chequia": "203", "ivory coast": "384", "cote d ivoire": "384",
    "costa do marfim": "384", "dr congo": "180", "drc": "180", "democratic republic of the congo": "180",
    "congo kinshasa": "180", "republic of the congo": "178", "congo brazzaville": "178", "congo": "178",
    "holland": "528", "the netherlands": "528", "holanda": "528", "paises baixos": "528", "persia": "364",
    "burma": "104", "myanmar": "104", "eswatini": "748", "swaziland": "748", "bosnia": "070",
    "macedonia": "807", "north macedonia": "807", "laos": "418", "vatican": "336", "vatican city": "336",
    "palestine": "275", "east timor": "626", "timor leste": "626", "cape verde": "132", "cabo verde": "132",
    "uae": "784", "emirates": "784", "united arab emirates": "784", "emirados arabes unidos": "784",
    "emirados arabes": "784", "turkiye": "792", "the bahamas": "044", "gambia": "270", "the gambia": "270",
    "italia": "380", "alemanha": "276", "brasil": "076", "espanha": "724", "franca": "250", "japao": "392",
    "india": "356", "russia federacao": "643", "mexico": "484", "canada": "124", "australia": "036",
    "africa do sul": "710", "egito": "818", "suica": "756", "suecia": "752", "noruega": "578",
    "dinamarca": "208", "finlandia": "246", "polonia": "616", "grecia": "300", "turquia": "792",
    "arabia saudita": "682", "ucrania": "804", "belgica": "056", "austria": "040", "irlanda": "372",
    "nova zelandia": "554", "colombia": "170", "nigeria": "566", "quenia": "404", "etiopia": "231",
    "indonesia": "360", "tailandia": "764", "filipinas": "608", "malasia": "458", "paquistao": "586",
    "marrocos": "504", "argelia": "012", "hungria": "348", "romenia": "642", "iraque": "368", "siria": "760",
    "afeganistao": "004", "mongolia": "496", "cazaquistao": "398", "groenlandia": "304", "islandia": "352",
    "croacia": "191", "servia": "688", "bulgaria": "100", "peru": "604", "chile": "152", "uruguai": "858",
    "paraguai": "600", "bolivia": "068", "equador": "218", "venezuela": "862", "cuba": "192", "china": "156",
    "japan": "392", "coreia do sul ": "410", "vietna": "704", "vietnam": "704", "viet nam": "704",
    "camaroes": "120", "angola": "024", "mocambique": "508", "gana": "288", "senegal": "686", "tunisia": "788",
    "libia": "434", "sudao": "729", "iemen": "887", "ira": "364", "israel": "376", "jordania": "400",
    "libano": "422", "catar": "634", "kuwait": "414", "singapura": "702", "nepal": "524", "butao": "064",
    "sri lanka": "144", "taiwan": "158", "taiwao": "158", "letonia": "428", "lituania": "440", "estonia": "233",
    "bielorrussia": "112", "belarus": "112", "moldavia": "498", "eslovaquia": "703", "eslovenia": "705",
    "albania": "008", "montenegro": "499", "luxemburgo": "442", "portugal": "620", "escandinavia": "",
    "guiana": "328", "suriname": "740", "guiana francesa": "", "groelandia": "304", "madagascar": "450",
    "madagascar ": "450", "zimbabue": "716", "zambia": "894", "namibia": "516", "botsuana": "072",
    "tanzania": "834", "uganda": "800", "ruanda": "646", "somalia": "706", "eritreia": "232",
    "mauritania": "478", "mali": "466", "niger": "562", "chade": "148", "burkina faso": "854",
    "papua nova guine": "598", "nova caledonia": "540", "fiji": "242", "jamaica": "388", "haiti": "332",
    "republica dominicana": "214", "porto rico": "630", "guatemala": "320", "honduras": "340",
    "nicaragua": "558", "costa rica": "188", "panama": "591", "el salvador": "222", "belize": "084",
    "chipre": "196", "malta": "470", "georgia": "268", "armenia": "051", "azerbaijao": "031",
    "uzbequistao": "860", "turcomenistao": "795", "quirguistao": "417", "tajiquistao": "762",
    "camboja": "116", "coreia do norte ": "408", "omã": "512", "oma": "512", "bahrein": "048",
}

# every country's three letters, for a map of blocks, where a name does not fit
_ALPHA3 = """AFG004 ALB008 DZA012 AND020 AGO024 ATG028 AZE031 ARG032 AUS036 AUT040 BHS044 BHR048 BGD050 ARM051 BRB052 BEL056 BTN064 BOL068 BIH070 BWA072 BRA076 BLZ084 SLB090 BRN096
BGR100 MMR104 BDI108 BLR112 KHM116 CMR120 CAN124 CPV132 CAF140 LKA144 TCD148 CHL152 CHN156 TWN158 COL170 COM174 COG178 COD180 CRI188 HRV191 CUB192 CYP196 CZE203 BEN204 DNK208 DMA212 DOM214
ECU218 SLV222 GNQ226 ETH231 ERI232 EST233 FJI242 FIN246 FRA250 DJI262 GAB266 GEO268 GMB270 PSE275 DEU276 GHA288 GRC300 GRL304 GRD308 GTM320 GIN324 GUY328 HTI332 HND340 HUN348 ISL352 IND356
IDN360 IRN364 IRQ368 IRL372 ISR376 ITA380 CIV384 JAM388 JPN392 KAZ398 JOR400 KEN404 PRK408 KOR410 KWT414 KGZ417 LAO418 LBN422 LSO426 LVA428 LBR430 LBY434 LIE438 LTU440 LUX442 MDG450 MWI454
MYS458 MDV462 MLI466 MLT470 MRT478 MUS480 MEX484 MCO492 MNG496 MDA498 MNE499 MAR504 MOZ508 OMN512 NAM516 NPL524 NLD528 NCL540 VUT548 NZL554 NIC558 NER562 NGA566 NOR578 PAK586 PAN591 PNG598
PRY600 PER604 PHL608 POL616 PRT620 GNB624 TLS626 PRI630 QAT634 ROU642 RUS643 RWA646 SMR674 SAU682 SEN686 SRB688 SLE694 SGP702 SVK703 VNM704 SVN705 SOM706 ZAF710 ZWE716 ESP724 SSD728 SDN729
SUR740 SWZ748 SWE752 CHE756 SYR760 TJK762 THA764 TGO768 TTO780 ARE784 TUN788 TUR792 TKM795 UGA800 UKR804 MKD807 EGY818 GBR826 TZA834 USA840 BFA854 URY858 UZB860 VEN862 YEM887 ZMB894"""
ALPHA3 = {x[3:]: x[:3] for x in _ALPHA3.split()}

# ISO alpha-3 and alpha-2 codes for the commonly named countries (a model often writes these).
CODES = {
    "ITA": "380", "IT": "380", "DEU": "276", "DE": "276", "FRA": "250", "FR": "250", "ESP": "724", "ES": "724",
    "PRT": "620", "PT": "620", "GBR": "826", "GB": "826", "USA": "840", "US": "840", "CAN": "124", "CA": "124",
    "MEX": "484", "MX": "484", "BRA": "076", "BR": "076", "ARG": "032", "AR": "032", "CHL": "152", "CL": "152",
    "PER": "604", "PE": "604", "COL": "170", "CO": "170", "VEN": "862", "VE": "862", "RUS": "643", "RU": "643",
    "CHN": "156", "CN": "156", "JPN": "392", "JP": "392", "KOR": "410", "KR": "410", "PRK": "408", "KP": "408",
    "IND": "356", "IN": "356", "AUS": "036", "AU": "036", "NZL": "554", "NZ": "554", "ZAF": "710", "ZA": "710",
    "EGY": "818", "EG": "818", "NGA": "566", "NG": "566", "KEN": "404", "KE": "404", "ETH": "231", "ET": "231",
    "SAU": "682", "SA": "682", "TUR": "792", "TR": "792", "IRN": "364", "IR": "364", "IRQ": "368", "IQ": "368",
    "ISR": "376", "IL": "376", "UKR": "804", "UA": "804", "POL": "616", "PL": "616", "NLD": "528", "NL": "528",
    "BEL": "056", "BE": "056", "CHE": "756", "CH": "756", "AUT": "040", "AT": "040", "SWE": "752", "SE": "752",
    "NOR": "578", "NO": "578", "DNK": "208", "DK": "208", "FIN": "246", "FI": "246", "IRL": "372", "IE": "372",
    "GRC": "300", "GR": "300", "IDN": "360", "ID": "360", "THA": "764", "TH": "764", "VNM": "704", "VN": "704",
    "PHL": "608", "PH": "608", "MYS": "458", "MY": "458", "SGP": "702", "SG": "702", "PAK": "586", "PK": "586",
    "BGD": "050", "BD": "050", "ARE": "784", "AE": "784", "CZE": "203", "CZ": "203", "HUN": "348", "HU": "348",
    "ROU": "642", "RO": "642", "CUB": "192", "CU": "192", "MAR": "504", "MA": "504", "DZA": "012", "DZ": "012",
    "TWN": "158", "TW": "158", "ISL": "352", "IS": "352", "GRL": "304", "GL": "304", "KAZ": "398", "KZ": "398",
    "MNG": "496", "MN": "496", "AFG": "004", "AF": "004", "URY": "858", "UY": "858", "PRY": "600", "PY": "600",
    "BOL": "068", "BO": "068", "ECU": "218", "EC": "218",
}

# id -> (capital, lat, lon); well-known coordinates rounded to 0.01 degree.
CAPITALS = {
    "380": ("Rome", 41.90, 12.50), "250": ("Paris", 48.86, 2.35), "276": ("Berlin", 52.52, 13.40),
    "724": ("Madrid", 40.42, -3.70), "620": ("Lisbon", 38.72, -9.14), "826": ("London", 51.51, -0.13),
    "840": ("Washington, D.C.", 38.90, -77.04), "124": ("Ottawa", 45.42, -75.70),
    "484": ("Mexico City", 19.43, -99.13), "076": ("Brasília", -15.79, -47.88),
    "032": ("Buenos Aires", -34.60, -58.38), "152": ("Santiago", -33.45, -70.67), "604": ("Lima", -12.05, -77.04),
    "170": ("Bogotá", 4.71, -74.07), "862": ("Caracas", 10.48, -66.90), "643": ("Moscow", 55.76, 37.62),
    "156": ("Beijing", 39.90, 116.40), "392": ("Tokyo", 35.68, 139.69), "410": ("Seoul", 37.57, 126.98),
    "356": ("New Delhi", 28.61, 77.21), "036": ("Canberra", -35.28, 149.13), "554": ("Wellington", -41.29, 174.78),
    "818": ("Cairo", 30.04, 31.24), "710": ("Pretoria", -25.75, 28.19), "404": ("Nairobi", -1.29, 36.82),
    "566": ("Abuja", 9.08, 7.40), "231": ("Addis Ababa", 9.03, 38.74), "682": ("Riyadh", 24.71, 46.68),
    "792": ("Ankara", 39.93, 32.86), "364": ("Tehran", 35.69, 51.39), "368": ("Baghdad", 33.31, 44.36),
    "804": ("Kyiv", 50.45, 30.52), "616": ("Warsaw", 52.23, 21.01), "040": ("Vienna", 48.21, 16.37),
    "756": ("Bern", 46.95, 7.45), "056": ("Brussels", 50.85, 4.35), "528": ("Amsterdam", 52.37, 4.90),
    "752": ("Stockholm", 59.33, 18.07), "578": ("Oslo", 59.91, 10.75), "208": ("Copenhagen", 55.68, 12.57),
    "246": ("Helsinki", 60.17, 24.94), "372": ("Dublin", 53.35, -6.26), "300": ("Athens", 37.98, 23.73),
    "348": ("Budapest", 47.50, 19.04), "203": ("Prague", 50.08, 14.44), "642": ("Bucharest", 44.43, 26.10),
    "360": ("Jakarta", -6.21, 106.85), "764": ("Bangkok", 13.76, 100.50), "704": ("Hanoi", 21.03, 105.85),
    "608": ("Manila", 14.60, 120.98), "458": ("Kuala Lumpur", 3.14, 101.69), "586": ("Islamabad", 33.68, 73.05),
    "050": ("Dhaka", 23.81, 90.41), "504": ("Rabat", 34.02, -6.84), "012": ("Algiers", 36.75, 3.06),
    "192": ("Havana", 23.11, -82.37), "352": ("Reykjavík", 64.15, -21.94), "004": ("Kabul", 34.56, 69.21),
    "496": ("Ulaanbaatar", 47.89, 106.91), "398": ("Astana", 51.17, 71.45), "858": ("Montevideo", -34.90, -56.16),
    "600": ("Asunción", -25.26, -57.58), "218": ("Quito", -0.18, -78.47), "702": ("Singapore", 1.35, 103.82),
    "634": ("Doha", 25.29, 51.53), "784": ("Abu Dhabi", 24.45, 54.38), "024": ("Luanda", -8.84, 13.23),
    "508": ("Maputo", -25.97, 32.57), "120": ("Yaoundé", 3.85, 11.50), "288": ("Accra", 5.60, -0.19),
    "686": ("Dakar", 14.72, -17.47), "788": ("Tunis", 36.81, 10.18), "400": ("Amman", 31.95, 35.93),
    "422": ("Beirut", 33.89, 35.50), "524": ("Kathmandu", 27.72, 85.32), "144": ("Colombo", 6.93, 79.85),
    "191": ("Zagreb", 45.81, 15.98), "688": ("Belgrade", 44.79, 20.45), "100": ("Sofia", 42.70, 23.32),
    "703": ("Bratislava", 48.15, 17.11), "705": ("Ljubljana", 46.06, 14.51), "233": ("Tallinn", 59.44, 24.75),
    "428": ("Riga", 56.95, 24.11), "440": ("Vilnius", 54.69, 25.28), "112": ("Minsk", 53.90, 27.56),
    "268": ("Tbilisi", 41.72, 44.79), "051": ("Yerevan", 40.18, 44.51), "442": ("Luxembourg", 49.61, 6.13),
    "470": ("Valletta", 35.90, 14.51), "196": ("Nicosia", 35.19, 33.38), "834": ("Dodoma", -6.16, 35.75),
    "800": ("Kampala", 0.35, 32.58), "450": ("Antananarivo", -18.88, 47.51), "388": ("Kingston", 18.02, -76.80),
    "591": ("Panama City", 8.98, -79.52), "188": ("San José", 9.93, -84.08), "320": ("Guatemala City", 14.63, -90.51),
}


def _fold(text: str) -> str:
    """Lowercase, accents removed, punctuation to spaces ("Côte d'Ivoire" -> "cote d ivoire")."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


@lru_cache(maxsize=1)
def _index() -> dict[str, str]:
    index: dict[str, str] = {}
    known = countries()
    for cid, name in known.items():
        words = [_ABBR.get(w.lower(), w) for w in name.split()]
        for variant in (name, " ".join(words)):
            index.setdefault(_fold(variant), cid)
    for alias, cid in ALIASES.items():
        if cid in known:
            index[_fold(alias)] = cid
    index["australia"] = "036"
    return index


def resolve(value) -> Optional[str]:
    """ISO numeric id for a country name, code or id; None when unknown."""
    if value is None:
        return None
    text = str(value).strip()
    known = countries()
    if re.fullmatch(r"\d{1,3}", text):
        cid = text.zfill(3)
        return cid if cid in known else None
    if re.fullmatch(r"[A-Z]{2,3}", text) and text in CODES:
        return CODES[text]
    key = _fold(text)
    key = re.sub(r"^(?:the|o|a|os|as)\s+", "", key)
    index = _index()
    if key in index:
        return index[key]
    if key.upper() in CODES and len(key) == 3:
        return CODES[key.upper()]
    if key.startswith("republic of "):
        return index.get(key[12:])
    return None


DISPLAY = {"180": "DR Congo", "178": "Republic of the Congo", "840": "United States", "070": "Bosnia and Herzegovina",
           "748": "Eswatini", "384": "Côte d'Ivoire"}


def name(cid: str) -> str:
    """The display name for an id (Natural Earth's short forms expanded where they are cryptic)."""
    if cid in DISPLAY:
        return DISPLAY[cid]
    raw = countries().get(cid, cid)
    return " ".join(_ABBR[w.lower()].title() if w.endswith(".") and w.lower() in _ABBR else w for w in raw.split())


@lru_cache(maxsize=1)
def _mention_pattern() -> re.Pattern:
    keys = sorted((k for k in _index() if len(k) >= 4 or k in ("uk", "usa", "eua", "peru", "cuba", "iran", "iraq",
                                                               "oman", "chad", "mali", "togo", "laos", "fiji")),
                  key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(k) for k in keys) + r")\b")


_NOT_COUNTRIES = {"hungry", "chilly", "chili", "turkey", "jordan", "guinea", "where", "there", "their", "these",
                  "region", "europe", "located", "which", "while", "about", "place", "capital", "border", "borders",
                  "country", "countries", "plain", "chain", "nigher", "cuban", "malty", "maltese", "peruse",
                  "iranian", "monacle", "canadian", "mexican", "italian", "german", "french", "british", "chinese",
                  "russian", "brazilian", "indian", "spanish", "portuguese", "polish", "swedish", "danish",
                  "finnish", "greek", "irish", "dutch", "swiss", "austrian", "hungarian", "romanian", "serbian"}


def fuzzy_mentioned(text: str, limit: int = 4) -> list[str]:
    """Countries written with a small spelling slip ("Slovakya", "Hungery", "Switzerlnd"), for a message
    that asks where something is. Only words of 5+ letters that are not ordinary words; close matches only."""
    import difflib

    index = _index()
    keys = [k for k in index if len(k) >= 5 and " " not in k]
    out: list[str] = []
    for word in re.findall(r"[a-z]{5,}", _fold(text or "")):
        if word in _NOT_COUNTRIES or word in index:
            continue
        close = difflib.get_close_matches(word, keys, n=1, cutoff=0.84)
        if close:
            cid = index[close[0]]
            if cid and cid not in out:
                out.append(cid)
        if len(out) >= limit:
            break
    return out


def mentioned(text: str, limit: int = 12) -> list[str]:
    """Country ids named in ``text``, in order of first mention, without repeats."""
    folded = _fold(text or "")
    out: list[str] = []
    for m in _mention_pattern().finditer(folded):
        cid = _index().get(m.group(1))
        if cid and cid not in out:
            out.append(cid)
        if len(out) >= limit:
            break
    return out
