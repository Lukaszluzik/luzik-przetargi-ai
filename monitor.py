
import os
import re
import html
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html.parser import HTMLParser


# ============================================================
# LUZIK PRZETARGI AI 2.5
# Monitoring BZP - woj. pomorskie i kujawsko-pomorskie
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

PAGE_SIZE = 500
DAYS_BACK = 7
MAX_RESULTS = 10

TARGET_PROVINCES = {"PL22", "PL04"}
TIMEZONE = ZoneInfo("Europe/Warsaw")

HEADERS = {
    "User-Agent": "LuzikPrzetargiAI/2.5",
    "Accept": "application/json"
}

TELEGRAM_LIMIT = 3500


# ============================================================
# PRIORYTETOWI ZAMAWIAJACY
# ============================================================

PRIORITY_BUYERS = [
    "PKP",
    "PKP PLK",
    "PKP INTERCITY",
    "ORLEN",
    "ENERGA",
    "PGE",
    "ENEA",
    "PORT",
    "ZARZAD PORTU",
    "WODOCIAGI",
    "GOSPODARKA KOMUNALNA",
    "ZARZAD DROG",
    "LOTNISKO",
    "MIEJSKI ZAKLAD",
    "PRZEDSIEBIORSTWO KOMUNALNE"
]


# ============================================================
# KATEGORIE SPRZETU
# UWAGA: wszystkie wzorce zapisane bez polskich znakow
# ============================================================

CATEGORIES = {
    "Roboty koszace Husqvarna Automower": [
        r"\bautomower\b",
        r"\brobot(?:y|a)? koszac",
        r"\brobot(?:y|a)? do koszenia",
        r"\brobot(?:y|a)? kosia",
        r"\bnera\b.{0,50}\bkosz",
        r"\bkosz.{0,50}\bnera"
    ],

    "Kosiarki": [
        r"\bkosiark",
        r"\bkosiarka spalinowa\b",
        r"\bkosiarka akumulatorowa\b",
        r"\bkosiarka samojezdna\b"
    ],

    "Kosy i podkaszarki": [
        r"\bpodkaszark",
        r"\bkosa spalinow",
        r"\bkosy spalinow",
        r"\bkosa akumulatorow",
        r"\bkosy akumulatorow",
        r"\bwykaszark"
    ],

    "Pilarki": [
        r"\bpilark",
        r"\bpila lancuchow",
        r"\bpily lancuchow",
        r"\bpilarka do drewna"
    ],

    "Dmuchawy i odkurzacze do lisci": [
        r"\bdmuchaw",
        r"\bodkurzacz.{0,40}\blisci",
        r"\bdmuchaw.{0,40}\blisci"
    ],

    "Odsniezarki": [
        r"\bodsniezark",
        r"\bmaszyna do odsniezania"
    ],

    "Ridery ogrodowe": [
        r"\brider(?:y|a|em|ow)?\b",
        r"\btraktorek koszacy",
        r"\btraktorek ogrodowy"
    ],

    "Traktory ogrodowe": [
        r"\btraktor(?:y)? ogrodow",
        r"\btraktor(?:y)? kosz",
        r"\btraktory do koszenia"
    ],

    "Wertykulatory i aeratory": [
        r"\bwertykulator",
        r"\baerator",
        r"\bglebogryzark"
    ],

    "Nozyce i rozdrabniacze": [
        r"\bnozyc.{0,30}\bzywoplot",
        r"\bnozyce do zywoplotu",
        r"\brozdrabniacz.{0,30}\bgal[eę]zi",
        r"\brebak"
    ],

    "Zageszczarki i ubijaki": [
        r"\bzageszczark",
        r"\bubijak.{0,20}stopow",
        r"\bstopa wibracyjna",
        r"\bplyta wibracyjna"
    ],

    "Przecinarki": [
        r"\bprzecinark.{0,40}\bbeton",
        r"\bprzecinark.{0,40}\basfalt",
        r"\bprzecinarka jezdna",
        r"\bprzecinarka reczna"
    ],

    "Wiertnice i narzedzia budowlane": [
        r"\bwiertnic.{0,40}\brdzeniow",
        r"\bwiertnic.{0,40}\bbeton",
        r"\bmlot wyburzeniow",
        r"\bbruzdownic",
        r"\bszlifierka katowa",
        r"\bwiertnic.{0,30}\bdo betonu"
    ],

    "Agregaty i generatory": [
        r"\bagregat.{0,30}\bpradotworcz",
        r"\bgenerator.{0,30}\bpradu",
        r"\bagregat inwertorow",
        r"\bagregat spawalnicz"
    ],

    "Pompy i urzadzenia cisnieniowe": [
        r"\bmotopomp",
        r"\bpompa zatapialna",
        r"\bpompy zatapialne",
        r"\bpompa spalinowa",
        r"\bpompa do wody",
        r"\bpompy do wody",
        r"\bpompa wysokocisnieniowa",
        r"\bsprezark",
        r"\bmyjka cisnieniowa"
    ]
}


# ============================================================
# NORMALIZACJA TEKSTU
# ============================================================

def normalize(value):

    if value is None:
        return ""

    value = str(value).lower()

    replacements = {
        "ą": "a",
        "ć": "c",
        "ę": "e",
        "ł": "l",
        "ń": "n",
        "ó": "o",
        "ś": "s",
        "ź": "z",
        "ż": "z"
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    value = re.sub(r"\s+", " ", value)

    return value.strip()


# ============================================================
# CZYSZCZENIE HTML
# ============================================================

class NoticeHTMLParser(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

        self.skip_tags = {
            "style",
            "script",
            "head",
            "noscript",
            "svg"
        }

    def handle_starttag(self, tag, attrs):

        tag = tag.lower()

        if tag in self.skip_tags:
            self.skip_depth += 1
            return

        if self.skip_depth == 0:
            if tag in {
                "p", "div", "br", "li", "tr",
                "td", "th", "h1", "h2", "h3",
                "h4", "section", "article"
            }:
                self.parts.append(" ")

    def handle_endtag(self, tag):

        tag = tag.lower()

        if tag in self.skip_tags and self.skip_depth > 0:
            self.skip_depth -= 1
            return

        if self.skip_depth == 0:
            if tag in {
                "p", "div", "br", "li", "tr",
                "td", "th", "h1", "h2", "h3",
                "h4", "section", "article"
            }:
                self.parts.append(" ")

    def handle_data(self, data):

        if self.skip_depth == 0:
            self.parts.append(data)


def clean_html(value):

    if not value:
        return ""

    try:
        parser = NoticeHTMLParser()
        parser.feed(str(value))
        parser.close()

        text = " ".join(parser.parts)

    except Exception:

        text = re.sub(
            r"<(style|script|head)[^>]*>.*?</\1>",
            " ",
            str(value),
            flags=re.IGNORECASE | re.DOTALL
        )

        text = re.sub(r"<[^>]+>", " ", text)

    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ============================================================
# ODCZYT OGLOSZENIA
# ============================================================

def get_notice_text(notice):

    title = notice.get("orderObject") or ""
    cpv = notice.get("cpvCode") or ""
    raw_body = notice.get("htmlBody") or ""

    body = clean_html(raw_body)

    return str(title), str(cpv), body


# ============================================================
# REGION
# ============================================================

def is_target_region(notice):

    province = normalize(
        notice.get("organizationProvince", "")
    )

    if province in {"pl22", "pl04"}:
        return True

    if "pomorsk" in province:
        return True

    if "kujawsko" in province:
        return True

    return False


# ============================================================
# WYKLUCZANIE WYNAJMU
# ============================================================

RENTAL_PATTERNS = [
    r"\bwynajem\b",
    r"\bwypozycz",
    r"\bdzierzaw",
    r"\bnajem\b"
]


def is_rental_notice(title):

    text = normalize(title)

    return any(
        re.search(pattern, text)
        for pattern in RENTAL_PATTERNS
    )


# ============================================================
# WYKLUCZANIE OBCEGO PRZEDMIOTU ZAMOWIENIA
# ============================================================

# Te słowa blokują dopasowanie pochodzące wyłącznie
# z przypadkowej wzmianki w treści ogłoszenia.
# Nie blokują ogłoszenia, jeśli sprzęt występuje w tytule.

IRRELEVANT_TITLE_PATTERNS = [
    r"\bpaliwa\b",
    r"\bpaliw\b",
    r"\bbenzyn",
    r"\bolej napedow",
    r"\bposilk",
    r"\bzywnosc",
    r"\bartykuly spozywcz",
    r"\buslugi sprzatan",
    r"\bubezpieczen",
    r"\benergia elektrycz",
    r"\bgaz ziemny"
]


def has_irrelevant_title(title):

    text = normalize(title)

    return any(
        re.search(pattern, text)
        for pattern in IRRELEVANT_TITLE_PATTERNS
    )


# ============================================================
# WYKRYWANIE KATEGORII I KONKRETNYCH FRAZ
# ============================================================

def find_category_matches(text):

    found = {}

    for category, patterns in CATEGORIES.items():

        matched_terms = []

        for pattern in patterns:

            for match in re.finditer(
                pattern,
                text,
                re.IGNORECASE
            ):

                term = match.group(0).strip()

                if term and term not in matched_terms:
                    matched_terms.append(term)

        if matched_terms:
            found[category] = matched_terms

    return found


# ============================================================
# KONTEKST ZAKUPU / DOSTAWY / SERWISU
# ============================================================

PROCUREMENT_CONTEXT_PATTERNS = [
    r"\bdostaw",
    r"\bzakup",
    r"\bsprzedaz",
    r"\bzamowien",
    r"\bnapraw",
    r"\bserwis",
    r"\bprzeglad",
    r"\bkonserw",
    r"\bczesci zamien",
    r"\bwymian",
    r"\bremont",
    r"\bregenerac",
    r"\bwyposazen",
    r"\bdoposazen",
    r"\bmodernizac"
]


SERVICE_PATTERNS = [
    r"\bserwis",
    r"\bnapraw",
    r"\bprzeglad",
    r"\bkonserw",
    r"\bczesci zamien",
    r"\bobsluga technicz",
    r"\bwymian",
    r"\bregenerac"
]


def has_context_near_match(text, start, end, patterns):

    # Sprawdzamy tylko fragment w poblizu nazwy sprzetu.
    # Odlegle wzmianki w dokumentacji nie wystarcza.

    left = max(0, start - 220)
    right = min(len(text), end + 220)

    context = text[left:right]

    return any(
        re.search(pattern, context)
        for pattern in patterns
    )


def find_contextual_body_matches(body):

    accepted = {}

    for category, patterns in CATEGORIES.items():

        matched_terms = []

        for pattern in patterns:

            for match in re.finditer(
                pattern,
                body,
                re.IGNORECASE
            ):

                if has_context_near_match(
                    body,
                    match.start(),
                    match.end(),
                    PROCUREMENT_CONTEXT_PATTERNS
                ):

                    term = match.group(0).strip()

                    if term not in matched_terms:
                        matched_terms.append(term)

        if matched_terms:
            accepted[category] = matched_terms

    return accepted


def has_service_near_equipment(body, category_matches):

    for category, terms in category_matches.items():

        for term in terms:

            pattern = re.escape(term)

            for match in re.finditer(
                pattern,
                body,
                re.IGNORECASE
            ):

                if has_context_near_match(
                    body,
                    match.start(),
                    match.end(),
                    SERVICE_PATTERNS
                ):
                    return True

    return False


# ============================================================
# PRIORYTETOWI ZAMAWIAJACY
# ============================================================

def is_priority_buyer(name):

    name = normalize(name)

    return any(
        normalize(buyer) in name
        for buyer in PRIORITY_BUYERS
    )


# ============================================================
# PUNKTACJA OGLOSZENIA
# ============================================================

def score_notice(notice):

    title, cpv, body = get_notice_text(notice)

    title_n = normalize(title)
    body_n = normalize(body)

    # Najpierw szukamy sprzętu w tytule.
    title_matches = find_category_matches(title_n)

    # W treści akceptujemy wyłącznie sprzęt,
    # którego wystąpienie ma kontekst zakupu lub serwisu.
    body_matches = find_contextual_body_matches(body_n)

    # Tytuł ma pierwszeństwo.
    if title_matches:

        categories = dict(title_matches)

        for category, terms in body_matches.items():

            if category not in categories:
                categories[category] = terms
            else:
                categories[category].extend(
                    term for term in terms
                    if term not in categories[category]
                )

        match_source = "title"

    else:

        # Obcy przedmiot zamówienia blokuje
        # przypadkowe wzmianki w treści.
        if has_irrelevant_title(title_n):
            return None

        if not body_matches:
            return None

        categories = body_matches
        match_source = "body"

    score = 0
    reasons = []

    matched_terms = []

    for category, terms in categories.items():

        for term in terms:
            matched_terms.append(term)

    if title_matches:
        score += 7
        reasons.append("sprzet w tytule")

    elif body_matches:
        score += 2
        reasons.append("sprzet w kontekscie zakupu lub serwisu")

    # CPV nie daje punktow samodzielnie.
    # Nie używamy tekstowego przypadkowego dopasowania CPV.

    buyer = notice.get("organizationName") or ""

    if is_priority_buyer(buyer):
        score += 3
        reasons.append("zamawiajacy priorytetowy")

    # Husqvarna jest dodatkiem, a nie samodzielnym
    # powodem dopasowania.
    combined = title_n + " " + body_n

    if "husqvarna" in combined:
        score += 1
        reasons.append("Husqvarna")

    # Serwis punktujemy tylko wtedy, gdy występuje
    # w poblizu rozpoznanego sprzętu w treści.
    if has_service_near_equipment(body_n, categories):
        score += 2
        reasons.append("serwis konkretnego sprzetu")

    return {
        "score": score,
        "title": title,
        "buyer": buyer,
        "city": notice.get("organizationCity", ""),
        "province": notice.get("organizationProvince", ""),
        "number": notice.get("noticeNumber", ""),
        "bzp": notice.get("bzpNumber", ""),
        "cpv": cpv,
        "categories": list(categories.keys()),
        "matched_terms": sorted(set(matched_terms)),
        "reasons": reasons,
        "match_source": match_source,
        "body_length": len(body),
        "body_preview": body[:1200],
        "publication_date": notice.get("publicationDate", ""),
        "deadline": notice.get("submittingOffersDate", "")
    }


# ============================================================
# POBIERANIE OGLOSZEN
# ============================================================

def fetch_notices():

    now = datetime.now(TIMEZONE)

    date_to = now.date()
    date_from = date_to - timedelta(days=DAYS_BACK)

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.isoformat(),
        "PublicationDateTo": date_to.isoformat(),
        "PageSize": PAGE_SIZE
    }

    print("===== LUZIK PRZETARGI AI 2.5 =====")
    print("Okres:", date_from, "-", date_to)
    print("Parametry API:", params)

    response = requests.get(
        API_URL,
        params=params,
        headers=HEADERS,
        timeout=60
    )

    print("Status HTTP:", response.status_code)

    response.raise_for_status()

    data = response.json()

    if isinstance(data, list):
        notices = data

    elif isinstance(data, dict):
        notices = (
            data.get("content")
            or data.get("notices")
            or data.get("data")
            or []
        )

    else:
        notices = []

    if not isinstance(notices, list):
        notices = []

    print("Pobrano ogloszen:", len(notices))

    if len(notices) >= PAGE_SIZE:
        print(
            "UWAGA: API zwrocilo maksymalna liczbe rekordow. "
            "Nie mozna potwierdzic kompletności wynikow."
        )

    if notices:

        sample = notices[0]

        print("Klucze przykladowego ogloszenia:")
        print(list(sample.keys()))

        possible_links = [
            key for key in sample.keys()
            if any(
                word in key.lower()
                for word in ["url", "link", "href"]
            )
        ]

        print("Pola potencjalnych linkow:", possible_links)

    return notices


# ============================================================
# TELEGRAM
# ============================================================

def split_message(message, limit=TELEGRAM_LIMIT):

    chunks = []
    current = ""

    for line in message.split("\n"):

        if len(current) + len(line) + 1 > limit:

            if current:
                chunks.append(current)

            current = line

        else:

            current += ("\n" if current else "") + line

    if current:
        chunks.append(current)

    return chunks


def send_telegram(message):

    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Brak TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID."
        )

    url = (
        "https://api.telegram.org/bot"
        + BOT_TOKEN
        + "/sendMessage"
    )

    chunks = split_message(message)

    sent = 0

    for chunk in chunks:

        payload = {
            "chat_id": CHAT_ID,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }

        response = requests.post(
            url,
            json=payload,
            timeout=30
        )

        if response.status_code != 200:
            print("Blad Telegram:", response.text)
            response.raise_for_status()

        sent += 1

    return sent


# ============================================================
# FORMATOWANIE WIADOMOSCI
# ============================================================

def safe(value):

    return html.escape(str(value or ""))


def format_notice(item, index):

    categories = ", ".join(item["categories"])
    reasons = ", ".join(item["reasons"])
    terms = ", ".join(item["matched_terms"])

    return (
        f"\n<b>{index}. {safe(item['title'])}</b>\n"
        f"⭐ Punktacja: {item['score']}\n"
        f"🏢 Zamawiajacy: {safe(item['buyer'])}\n"
        f"📍 Miasto: {safe(item['city'])}\n"
        f"📌 Wojewodztwo: {safe(item['province'])}\n"
        f"📦 Kategorie: {safe(categories)}\n"
        f"🔎 Rozpoznane frazy: {safe(terms)}\n"
        f"🧠 Powody dopasowania: {safe(reasons)}\n"
        f"📄 Numer: {safe(item['number'])}\n"
        f"📄 BZP: {safe(item['bzp'])}\n"
        f"📅 Publikacja: {safe(item['publication_date'])}\n"
        f"⏰ Termin skladania ofert: {safe(item['deadline'])}\n"
        f"📋 CPV: {safe(item['cpv'])}\n"
    )


# ============================================================
# TEST REGUL FILTROWANIA
# ============================================================

def run_filter_tests():

    tests = [
        {
            "title": "Dostawa paliw plynnych dla potrzeb gminy",
            "body": (
                "Przedmiotem zamowienia jest dostawa benzyny "
                "i oleju napedowego. W dokumentacji wspomniano "
                "kosiarki i pilarki jako sprzet uzytkowany przez gmine."
            ),
            "expected": False
        },
        {
            "title": "Dostawa kosiarek spalinowych",
            "body": "Dostawa fabrycznie nowych kosiarek.",
            "expected": True
        },
        {
            "title": "Zakup pilarek lancuchowych",
            "body": "Zakup pilarek do prac lesnych.",
            "expected": True
        },
        {
            "title": "Usluga naprawy kosiarek i podkaszarek",
            "body": "Serwis, naprawa oraz przeglad kosiarek.",
            "expected": True
        },
        {
            "title": "Uslugi koszenia trawy",
            "body": "Wykonanie uslugi koszenia terenow zielonych.",
            "expected": False
        },
        {
            "title": "Wynajem kosiarek",
            "body": "Wynajem sprzetu ogrodowego.",
            "expected": False
        }
    ]

    print("\n===== TESTY FILTRA 2.5 =====")

    for test in tests:

        notice = {
            "orderObject": test["title"],
            "cpvCode": "",
            "htmlBody": test["body"],
            "organizationName": "Przykladowy zamawiajacy",
            "organizationCity": "Test",
            "organizationProvince": "PL04",
            "noticeNumber": "TEST",
            "bzpNumber": "TEST",
            "publicationDate": "",
            "submittingOffersDate": ""
        }

        result = score_notice(notice)
        passed = (result is not None) == test["expected"]

        print(
            ("OK" if passed else "BLAD"),
            "|",
            test["title"],
            "|",
            "Dopasowanie:",
            result is not None
        )


# ============================================================
# GLOWNA LOGIKA
# ============================================================

def main():

    run_filter_tests()

    notices = fetch_notices()

    regional = [
        notice for notice in notices
        if is_target_region(notice)
    ]

    print("Ogloszenia z wlasciwego regionu:", len(regional))

    matches = []
    unmatched = []
    rental_excluded = 0

    for notice in regional:

        title, cpv, body = get_notice_text(notice)

        if is_rental_notice(title):
            rental_excluded += 1
            continue

        result = score_notice(notice)

        if result:

            matches.append(result)

            print("\n===== ROZPOZNANE DOPASOWANIE =====")
            print("Tytul:", result["title"])
            print("Kategorie:", result["categories"])
            print("Rozpoznane frazy:", result["matched_terms"])
            print("Powody:", result["reasons"])
            print("Punktacja:", result["score"])

        else:

            unmatched.append({
                "title": title,
                "buyer": notice.get("organizationName", ""),
                "city": notice.get("organizationCity", ""),
                "province": notice.get("organizationProvince", ""),
                "cpv": cpv,
                "body": body
            })

    print("\nOgloszenia dopasowane:", len(matches))
    print("Regionalne ogloszenia bez dopasowania:", len(unmatched))
    print("Wykluczone wynajmy:", rental_excluded)

    # Diagnostyka pierwszych 20 ogloszen bez dopasowania.

    print("\n===== DIAGNOSTYKA OGLOSZEN BEZ DOPASOWANIA =====")

    for index, item in enumerate(unmatched[:20], start=1):

        print(f"\n--- Ogloszenie {index} ---")
        print("Tytul:", item["title"])
        print("Zamawiajacy:", item["buyer"])
        print("Miasto:", item["city"])
        print("Wojewodztwo:", item["province"])
        print("CPV:", item["cpv"])
        print("Dlugosc oczyszczonej tresci:", len(item["body"]))
        print("Tresc:", item["body"][:1200])

    # Ranking

    matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    selected = matches[:MAX_RESULTS]

    print("\nWybrane do Telegrama:", len(selected))

    if not selected:

        message = (
            "🤖 <b>LUZIK PRZETARGI AI 2.5</b>\n\n"
            "Nie znaleziono pasujacych ogloszen.\n"
            "Sprawdzono wojewodztwo pomorskie "
            "i kujawsko-pomorskie.\n"
            f"Liczba pobranych ogloszen: {len(notices)}\n"
            f"Liczba regionalnych ogloszen: {len(regional)}"
        )

        send_telegram(message)

        print("Wyslano informacje o braku dopasowan.")
        return

    now = datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M")

    message = (
        "🤖 <b>LUZIK PRZETARGI AI 2.5</b>\n"
        f"🕒 Raport: {safe(now)}\n\n"
        f"📊 Pobrane ogloszenia: {len(notices)}\n"
        f"📍 Regionalne ogloszenia: {len(regional)}\n"
        f"🎯 Dopasowane: {len(matches)}\n"
        f"📨 Wyswietlane: {len(selected)}\n"
        f"🚫 Wykluczone wynajmy: {rental_excluded}\n"
        "\n<b>NAJLEPSZE DOPASOWANIA:</b>\n"
    )

    for index, item in enumerate(selected, start=1):
        message += format_notice(item, index)

    message += (
        "\n<i>Wyniki sa automatycznie dopasowywane "
        "na podstawie przedmiotu zamowienia i kontekstu "
        "w dokumentacji. Przed zlozeniem oferty nalezy "
        "sprawdzic dokumentacje u zamawiajacego.</i>"
    )

    sent = send_telegram(message)

    print("Wiadomosci wyslane na Telegram:", sent)
    print("===== KONIEC LUZIK PRZETARGI AI 2.5 =====")


if __name__ == "__main__":
    main()
