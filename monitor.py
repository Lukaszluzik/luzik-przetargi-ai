
import os
import re
import html
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html.parser import HTMLParser


# ============================================================
# LUZIK PRZETARGI AI 2.4
# Monitoring ogloszen BZP - woj. pomorskie i kujawsko-pomorskie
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
    "User-Agent": "LuzikPrzetargiAI/2.4",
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
# ============================================================

CATEGORIES = {
    "Roboty koszace Husqvarna Automower": [
        r"\bautomower\b",
        r"\brobot(?:y|a)? koszac",
        r"\brobot(?:y|a)? do koszenia",
        r"\brobot(?:y|a)? kosia",
        r"\bnera\b.{0,50}\bkosz",
        r"\bkosz.{0,50}\bnera\b"
    ],

    "Kosiarki": [
        r"\bkosiark",
        r"\bkosiarka spalinowa\b",
        r"\bkosiarka akumulatorowa\b",
        r"\bkosiarka samojezdna\b"
    ],

    "Kosy i podkaszarki": [
        r"\bpodkaszark",
        r"\bkos(?:a|y) spalinow",
        r"\bkos(?:a|y) akumulatorow",
        r"\bwykaszark"
    ],

    "Pilarki": [
        r"\bpilark(?:a|i|ę|ą|ach|ami)",
        r"\bpil(?:a|y) lancuchow",
        r"\bpilarka do drewna\b"
    ],

    "Dmuchawy i odkurzacze do lisci": [
        r"\bdmuchaw",
        r"\bodkurzacz.{0,40}\bliści",
        r"\bodkurzacz do lisci\b",
        r"\bdmuchaw(?:a|y) do lisci\b"
    ],

    "Odsniezarki": [
        r"\bodśnieżark",
        r"\bodsniezark",
        r"\bmaszyna do odśnieżania\b",
        r"\bmaszyna do odsniezania\b"
    ],

    "Ridery ogrodowe": [
        r"\brider(?:y|a|em|ów)?\b",
        r"\btraktorek koszacy\b",
        r"\btraktorek ogrodowy\b"
    ],

    "Traktory ogrodowe": [
        r"\btraktor(?:y)? ogrodow",
        r"\btraktor(?:y)? kosz",
        r"\btraktory do koszenia\b"
    ],

    "Wertykulatory i aeratory": [
        r"\bwertykulator",
        r"\baerator(?:y|a|em)?\b",
        r"\bglebogryzark"
    ],

    "Nozyce i rozdrabniacze": [
        r"\bnożyc.{0,30}\bżywopłot",
        r"\bnozyc.{0,30}\bzywoplot",
        r"\bnożyce do żywopłotu\b",
        r"\bnozyce do zywoplotu\b",
        r"\brozdrabniacz.{0,30}\bgałęzi",
        r"\brozdrabniacz.{0,30}\bgalęzi",
        r"\brębak",
        r"\brebak"
    ],

    "Zage szczarki i ubijaki": [
        r"\bzagęszczark",
        r"\bzageszczark",
        r"\bubijak(?:i)? stopow",
        r"\bstopa wibracyjna\b",
        r"\bpłyta wibracyjna\b",
        r"\bplyta wibracyjna\b"
    ],

    "Przecinarki": [
        r"\bprzecinark.{0,40}\bbeton",
        r"\bprzecinark.{0,40}\basfalt",
        r"\bprzecinarka jezdna\b",
        r"\bprzecinarka ręczna\b",
        r"\bprzecinarka reczna\b"
    ],

    "Wiertnice i narzedzia budowlane": [
        r"\bwiertnic.{0,40}\brdzeniow",
        r"\bwiertnic.{0,40}\bbeton",
        r"\bwiertnica rdzeniowa\b",
        r"\bmłot wyburzeniow",
        r"\bmlot wyburzeniow",
        r"\bbru downic",
        r"\bbruzdownic",
        r"\bszlifierka kątowa\b",
        r"\bszlifierka katowa\b",
        r"\bwiertnic(?:a|e|y) do betonu\b"
    ],

    "Agregaty i generatory": [
        r"\bagregat(?:y)? prądotwórcz",
        r"\bagregat(?:y)? pradotworcz",
        r"\bgenerator(?:y)? prądu\b",
        r"\bgenerator(?:y)? pradu\b",
        r"\bagregat inwertorow",
        r"\bagregat spawalnicz"
    ],

    "Pompy i urzadzenia cisnieniowe": [
        r"\bmotopomp",
        r"\bpompa zatapialna\b",
        r"\bpompy zatapialne\b",
        r"\bpompa spalinowa\b",
        r"\bpompa do wody\b",
        r"\bpompy do wody\b",
        r"\bpompa wysokociśnieniowa\b",
        r"\bpompa wysokocisnieniowa\b",
        r"\bsprężark",
        r"\bsprezark",
        r"\bmyjka ciśnieniowa\b",
        r"\bmyjka cisnieniowa\b"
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
# CZYSZCZENIE HTML - POMIJA CSS, JAVASCRIPT I HEAD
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
# ODCZYT DANYCH OGLOSZENIA
# ============================================================

def get_notice_text(notice):

    title = notice.get("orderObject") or ""

    cpv = notice.get("cpvCode") or ""

    raw_body = notice.get("htmlBody") or ""

    body = clean_html(raw_body)

    return str(title), str(cpv), body


# ============================================================
# OBSZAR WOJEWODZTWA
# ============================================================

def is_target_region(notice):

    province = normalize(
        notice.get("organizationProvince", "")
    )

    city = normalize(
        notice.get("organizationCity", "")
    )

    if province in {"pl22", "pl04"}:
        return True

    if "pomorsk" in province:
        return True

    if "kujawsko" in province:
        return True

    # Awaryjna kontrola nazw wojewodztw i kodow
    if province.strip().upper() in TARGET_PROVINCES:
        return True

    return False


# ============================================================
# WYKLUCZANIE WYNAJMU
# ============================================================

RENTAL_PATTERNS = [
    r"\bwynajem\b",
    r"\bwypożycz",
    r"\bwypozycz",
    r"\bdzierżaw",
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
# ROZPOZNAWANIE KONKRETNEGO SPRZETU
# ============================================================

def find_categories(text):

    found = []

    for category, patterns in CATEGORIES.items():

        for pattern in patterns:

            if re.search(pattern, text, re.IGNORECASE):

                found.append(category)
                break

    return found


# ============================================================
# KONTEKST SERWISOWY
# ============================================================

SERVICE_PATTERNS = [
    r"\bserwis",
    r"\bnapraw",
    r"\bprzegląd",
    r"\bprzeglad",
    r"\bkonserw",
    r"\bczęści zamien",
    r"\bczesci zamien",
    r"\bobsługa technicz",
    r"\bobsluga technicz"
]


def has_service_context(text):

    return any(
        re.search(pattern, text)
        for pattern in SERVICE_PATTERNS
    )


# ============================================================
# ZAMAWIAJACY PRIORYTETOWI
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
    cpv_n = normalize(cpv)
    body_n = normalize(body)

    combined = title_n + " " + cpv_n + " " + body_n

    categories = find_categories(combined)

    if not categories:
        return None

    score = 0
    reasons = []

    title_categories = find_categories(title_n)
    cpv_categories = find_categories(cpv_n)
    body_categories = find_categories(body_n)

    if title_categories:
        score += 7
        reasons.append("sprzet w tytule")

    if cpv_categories:
        score += 4
        reasons.append("dopasowanie CPV")

    if body_categories:
        score += 2
        reasons.append("sprzet w tresci")

    buyer = notice.get("organizationName") or ""

    if is_priority_buyer(buyer):
        score += 3
        reasons.append("zamawiajacy priorytetowy")

    if "husqvarna" in combined:
        score += 1
        reasons.append("Husqvarna")

    if has_service_context(combined):
        score += 2
        reasons.append("serwis lub naprawa")

    # Dopasowanie w tresci wymaga konkretnej nazwy sprzetu.
    # Samo slowo "narzedzia", "maszyny" lub "urzadzenia"
    # nie powoduje dopasowania.

    return {
        "score": score,
        "title": title,
        "buyer": buyer,
        "city": notice.get("organizationCity", ""),
        "province": notice.get("organizationProvince", ""),
        "number": notice.get("noticeNumber", ""),
        "bzp": notice.get("bzpNumber", ""),
        "cpv": cpv,
        "categories": categories,
        "reasons": reasons,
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

    print("===== LUZIK PRZETARGI AI 2.4 =====")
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
            "Nie mozna potwierdzic, czy wynik obejmuje wszystkie ogloszenia."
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

    return (
        f"\n<b>{index}. {safe(item['title'])}</b>\n"
        f"⭐ Punktacja: {item['score']}\n"
        f"🏢 Zamawiajacy: {safe(item['buyer'])}\n"
        f"📍 Miasto: {safe(item['city'])}\n"
        f"📌 Wojewodztwo: {safe(item['province'])}\n"
        f"📦 Kategorie: {safe(categories)}\n"
        f"🔎 Powody dopasowania: {safe(reasons)}\n"
        f"📄 Numer: {safe(item['number'])}\n"
        f"📄 BZP: {safe(item['bzp'])}\n"
        f"📅 Publikacja: {safe(item['publication_date'])}\n"
        f"⏰ Termin skladania ofert: {safe(item['deadline'])}\n"
        f"📋 CPV: {safe(item['cpv'])}\n"
    )


# ============================================================
# GLOWNA LOGIKA
# ============================================================

def main():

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
        else:
            unmatched.append({
                "title": title,
                "buyer": notice.get("organizationName", ""),
                "city": notice.get("organizationCity", ""),
                "province": notice.get("organizationProvince", ""),
                "cpv": cpv,
                "body": body
            })

    print("Ogloszenia dopasowane:", len(matches))
    print("Regionalne ogloszenia bez dopasowania:", len(unmatched))
    print("Wykluczone wynajmy:", rental_excluded)

    # Diagnostyka pierwszych 20 ogloszen bez dopasowania.
    print("\n===== DIAGNOSTYKA OGLosZEN BEZ DOPASOWANIA =====")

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
            "🤖 <b>LUZIK PRZETARGI AI 2.4</b>\n\n"
            "Nie znaleziono pasujacych ogloszen.\n"
            "Sprawdzono wojewodztwo pomorskie i kujawsko-pomorskie.\n"
            f"Liczba pobranych ogloszen: {len(notices)}\n"
            f"Liczba regionalnych ogloszen: {len(regional)}"
        )

        send_telegram(message)

        print("Wyslano informacje o braku dopasowan.")
        return

    now = datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M")

    message = (
        "🤖 <b>LUZIK PRZETARGI AI 2.4</b>\n"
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
        "na podstawie tresci ogloszen i slow kluczowych. "
        "Przed zlozeniem oferty nalezy sprawdzic dokumentacje "
        "u zamawiajacego.</i>"
    )

    sent = send_telegram(message)

    print("Wiadomosci wyslane na Telegram:", sent)
    print("===== KONIEC LUZIK PRZETARGI AI 2.4 =====")


if __name__ == "__main__":
    main()
