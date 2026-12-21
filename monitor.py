 
import os
import re
import html
import unicodedata
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


# ============================================================
# LUZIK PRZETARGI AI 2.2
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

PAGE_SIZE = 100
DAYS_BACK = 7

MAX_TELEGRAM_NOTICES = 10
MAX_DIAGNOSTIC_NOTICES = 20

TIMEOUT = 40

TARGET_PROVINCES = {
    "PL22",  # pomorskie
    "PL04",  # kujawsko-pomorskie
}

TARGET_CITIES = {
    # Pomorskie
    "gdansk",
    "gdynia",
    "sopot",
    "pruszcz gdanski",
    "tczew",
    "malbork",
    "starogard gdanski",
    "wejherowo",
    "rumia",
    "reda",
    "puck",
    "kartuzy",
    "koscierzyna",
    "chojnice",
    "czluchow",
    "bytow",
    "lebork",
    "slupsk",
    "ustka",
    "kwidzyn",
    "nowy dwor gdanski",
    "zukowo",
    "pelplin",
    "skarszewy",
    "czersk",
    "gniew",
    "sztum",

    # Kujawsko-pomorskie
    "bydgoszcz",
    "torun",
    "wloclawek",
    "grudziadz",
    "inowroclaw",
    "swiecie",
    "chelm",
    "naklo nad notecia",
    "znin",
    "brodnica",
    "rypin",
    "tuchola",
    "aleksandrow kujawski",
    "radziejow",
    "golub dobrzyn",
    "lipno",
    "mogilno",
    "szubin",
    "koronowo",
    "solec kujawski",
    "chelmza",
    "ciechocinek",
    "barcin",
}


# ============================================================
# KATEGORIE SPRZĘTU
# ============================================================

CATEGORIES = {
    "Roboty koszące Husqvarna Automower": [
        "automower",
        "robot koszac",
        "roboty koszac",
        "robot koszacy",
        "robot koszaca",
        "robot koszace",
        "nera",
    ],

    "Kosiarki": [
        "kosiark",
    ],

    "Kosy i podkaszarki": [
        "podkaszark",
        "kosa spalinowa",
        "kosa akumulatorowa",
        "wykaszark",
        "wykaszacz",
    ],

    "Pilarki": [
        "pilark",
        "pila lancuchowa",
    ],

    "Dmuchawy i odkurzacze do liści": [
        "dmuchaw",
        "odkurzacz do lisci",
        "odkurzacze do lisci",
        "odkurzacz ogrodowy",
    ],

    "Odśnieżarki": [
        "odsniezark",
    ],

    "Ridery ogrodowe": [
        "rider ogrodowy",
        "rider koszacy",
        "rider z agregatem",
    ],

    "Traktory ogrodowe": [
        "traktorek ogrodowy",
        "traktorki ogrodowe",
        "traktor ogrodowy",
        "traktory ogrodowe",
    ],

    "Wertykulatory i aeratory": [
        "wertykulator",
        "aerator",
        "glebogryzark",
    ],

    "Nożyce i rozdrabniacze": [
        "nozyce do zywoplotu",
        "nozyce do zywoplotow",
        "rozdrabniacz galezi",
        "rozdrabniacze galezi",
        "rebak do galezi",
    ],

    "Zagęszczarki i ubijaki": [
        "zageszczark",
        "ubijak stopowy",
        "ubijaki stopowe",
        "plyta wibracyjna",
        "plyty wibracyjne",
    ],

    "Przecinarki do betonu i asfaltu": [
        "przecinark do betonu",
        "przecinark do asfaltu",
        "przecinarka jezdna",
        "przecinarka reczna",
        "przecinarki jezdne",
    ],

    "Wiertnice i narzędzia budowlane": [
        "wiertnic",
        "mlot wyburzeniowy",
        "mloty wyburzeniowe",
        "bruzdownic",
        "szlifierka do betonu",
    ],

    "Agregaty i generatory": [
        "agregat pradotworczy",
        "agregaty pradotworcze",
        "generator pradotworczy",
        "generatory pradotworcze",
        "agregat inwertorowy",
        "agregaty inwertorowe",
        "agregat spawalniczy",
    ],

    "Pompy, sprężarki i myjki": [
        "motopomp",
        "pompa zatapialna",
        "pompy zatapialne",
        "pompa spalinowa",
        "pompy spalinowe",
        "pompa do wody",
        "pompy do wody",
        "sprezark",
        "myjka cisnieniowa",
        "myjki cisnieniowe",
    ],
}


REPAIR_WORDS = [
    "serwis",
    "napraw",
    "przeglad",
    "konserw",
    "czesci zamienne",
    "czesci eksploatacyjne",
    "obsluga techniczna",
]


# ============================================================
# ZAMAWIAJĄCY PRIORYTETOWI
# ============================================================

PRIORITY_BUYERS = [
    "pkp",
    "pkp polskie linie kolejowe",
    "pkp intercity",
    "orlen",
    "energa",
    "pge",
    "enea",
    "port gdansk",
    "port gdynia",
    "zarzad portu",
    "wodociagi",
    "zaklad gospodarki komunalnej",
    "zaklad gospodarki mieszkaniowej",
    "przedsiebiorstwo gospodarki komunalnej",
    "zarzad drog",
    "lotnisko",
    "infrastruktura",
]


# ============================================================
# WYKLUCZENIA WYNAJMU
# ============================================================

RENTAL_WORDS = [
    "wynajem",
    "wynajecie",
    "wypozyczenie",
    "dzierzawa",
    "dzierzawienie",
]


# ============================================================
# FUNKCJE POMOCNICZE
# ============================================================

def normalize(value):
    value = str(value or "").lower()

    value = unicodedata.normalize("NFD", value)

    value = "".join(
        char for char in value
        if unicodedata.category(char) != "Mn"
    )

    value = re.sub(r"\s+", " ", value)

    return value.strip()


def flatten(value):

    if value is None:
        return ""

    if isinstance(value, str):
        return value

    if isinstance(value, (int, float)):
        return str(value)

    if isinstance(value, list):
        return " ".join(
            flatten(item) for item in value
        )

    if isinstance(value, dict):
        return " ".join(
            flatten(item)
            for item in value.values()
        )

    return str(value)


def html_to_text(value):

    value = flatten(value)

    value = html.unescape(value)

    value = re.sub(
        r"<script.*?</script>",
        " ",
        value,
        flags=re.IGNORECASE | re.DOTALL
    )

    value = re.sub(
        r"<style.*?</style>",
        " ",
        value,
        flags=re.IGNORECASE | re.DOTALL
    )

    value = re.sub(r"<[^>]+>", " ", value)

    value = re.sub(r"\s+", " ", value)

    return value.strip()


def get_field(notice, field):
    return flatten(notice.get(field, ""))


def get_title(notice):
    return get_field(notice, "orderObject")


def get_buyer(notice):
    return get_field(notice, "organizationName")


def get_city(notice):
    return get_field(notice, "organizationCity")


def get_province(notice):
    return get_field(notice, "organizationProvince")


def get_cpv(notice):
    return flatten(notice.get("cpvCode", ""))


def get_notice_number(notice):
    return (
        get_field(notice, "noticeNumber")
        or get_field(notice, "bzpNumber")
        or "Brak numeru"
    )


def get_deadline(notice):
    return (
        get_field(notice, "submittingOffersDate")
        or "Brak danych"
    )


def get_publication_date(notice):
    return (
        get_field(notice, "publicationDate")
        or "Brak danych"
    )


# ============================================================
# ROZPOZNAWANIE REGIONU
# ============================================================

def is_target_region(notice):

    province = normalize(
        get_province(notice)
    ).upper()

    city = normalize(
        get_city(notice)
    )

    body = normalize(
        html_to_text(notice.get("htmlBody", ""))
    )

    if province in TARGET_PROVINCES:
        return True

    if "wojewodztwo pomorskie" in body:
        return True

    if "wojewodztwo kujawsko pomorskie" in body:
        return True

    if city in TARGET_CITIES:
        return True

    return False


# ============================================================
# WYKLUCZANIE WYNAJMU
# ============================================================

def is_rental(notice):

    title = normalize(
        get_title(notice)
    )

    return any(
        word in title
        for word in RENTAL_WORDS
    )


# ============================================================
# DOPASOWANIE OGŁOSZENIA
# ============================================================

def match_notice(notice):

    title = normalize(
        get_title(notice)
    )

    cpv = normalize(
        get_cpv(notice)
    )

    body = normalize(
        html_to_text(notice.get("htmlBody", ""))
    )

    matched_categories = []
    matched_terms = []

    score = 0

    for category, keywords in CATEGORIES.items():

        title_hits = [
            word for word in keywords
            if normalize(word) in title
        ]

        cpv_hits = [
            word for word in keywords
            if normalize(word) in cpv
        ]

        body_hits = [
            word for word in keywords
            if normalize(word) in body
        ]

        category_score = 0

        if title_hits:
            category_score += 5

        if cpv_hits:
            category_score += 3

        if body_hits:
            category_score += 1

        # Sprzęt musi wystąpić w tytule
        # lub w opisie CPV, aby dopasowanie
        # było uznane za bezpośrednie.

        if title_hits or cpv_hits:

            matched_categories.append(category)

            matched_terms.extend(
                title_hits + cpv_hits
            )

            score += category_score

        # Serwis: sprzęt w opisie i czynność
        # serwisowa w tytule.

        elif body_hits and any(
            word in title
            for word in REPAIR_WORDS
        ):

            matched_categories.append(category)

            matched_terms.extend(body_hits)

            score += 5

    # Dodatkowe rozpoznanie zamówień serwisowych.

    repair_in_title = any(
        word in title
        for word in REPAIR_WORDS
    )

    equipment_in_body = any(
        normalize(keyword) in body
        for keywords in CATEGORIES.values()
        for keyword in keywords
    )

    if repair_in_title and equipment_in_body:

        if "Serwis / naprawy / przeglądy" not in matched_categories:

            matched_categories.append(
                "Serwis / naprawy / przeglądy"
            )

            score += 5

    if not matched_categories:
        return None

    buyer = normalize(
        get_buyer(notice)
    )

    priority = any(
        name in buyer
        for name in PRIORITY_BUYERS
    )

    if priority:
        score += 3

    return {
        "score": score,
        "categories": list(dict.fromkeys(matched_categories)),
        "terms": list(dict.fromkeys(matched_terms)),
        "priority": priority,
    }


# ============================================================
# POBIERANIE OGŁOSZEŃ BZP
# ============================================================

def fetch_notices():

    now = datetime.now(
        ZoneInfo("Europe/Warsaw")
    )

    date_to = now.date()

    date_from = (
        date_to - timedelta(days=DAYS_BACK)
    )

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.isoformat(),
        "PublicationDateTo": date_to.isoformat(),
        "PageSize": PAGE_SIZE,
    }

    headers = {
        "User-Agent": "LuzikPrzetargiAI/2.2",
        "Accept": "application/json",
    }

    print("===== LUZIK PRZETARGI AI 2.2 =====")
    print("Adres API:", API_URL)
    print("Parametry:", params)
    print("Okres:", date_from, "-", date_to)

    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=TIMEOUT,
    )

    print("Status HTTP:", response.status_code)

    response.raise_for_status()

    data = response.json()

    if isinstance(data, list):

        notices = data

    elif isinstance(data, dict):

        notices = (
            data.get("content")
            or data.get("items")
            or data.get("data")
            or []
        )

        if not isinstance(notices, list):
            raise ValueError(
                "Nieoczekiwany format odpowiedzi API."
            )

    else:

        raise ValueError(
            "API zwróciło nieobsługiwany format danych."
        )

    print("Pobrano ogłoszeń:", len(notices))

    return notices


# ============================================================
# TELEGRAM
# ============================================================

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

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=TIMEOUT,
    )

    if not response.ok:

        print(
            "Błąd Telegram:",
            response.status_code,
            response.text[:1000]
        )

    response.raise_for_status()


def send_telegram_long(message):

    max_length = 3500

    if len(message) <= max_length:
        send_telegram(message)
        return

    lines = message.split("\n")

    current = ""

    for line in lines:

        candidate = current + line + "\n"

        if len(candidate) > max_length and current:

            send_telegram(current)

            current = line + "\n"

        else:

            current = candidate

    if current.strip():
        send_telegram(current)


# ============================================================
# DIAGNOSTYKA
# ============================================================

def print_diagnostics(
    notices,
    region_notices,
    matched_ids
):

    print()
    print("===== DIAGNOSTYKA =====")

    print(
        "Wszystkie pobrane ogłoszenia:",
        len(notices)
    )

    print(
        "Ogłoszenia z właściwego regionu:",
        len(region_notices)
    )

    print(
        "Ogłoszenia dopasowane:",
        len(matched_ids)
    )

    unmatched = [
        notice
        for notice in region_notices
        if id(notice) not in matched_ids
    ]

    print(
        "Regionalne ogłoszenia bez dopasowania:",
        len(unmatched)
    )

    print()
    print("===== PRZYKŁADY BEZ DOPASOWANIA =====")

    for index, notice in enumerate(
        unmatched[:MAX_DIAGNOSTIC_NOTICES],
        start=1
    ):

        print()
        print("--- OGŁOSZENIE", index, "---")

        print("Tytuł:", get_title(notice))
        print("Zamawiający:", get_buyer(notice))
        print("Miasto:", get_city(notice))
        print("Województwo:", get_province(notice))
        print("CPV:", get_cpv(notice))

        body = html_to_text(
            notice.get("htmlBody", "")
        )

        print("Treść:", body[:1000])


# ============================================================
# GŁÓWNA LOGIKA
# ============================================================

def main():

    notices = fetch_notices()

    region_notices = []

    matched_notices = []

    matched_ids = set()

    rental_count = 0

    for notice in notices:

        if not isinstance(notice, dict):
            continue

        if not is_target_region(notice):
            continue

        region_notices.append(notice)

        if is_rental(notice):

            rental_count += 1
            continue

        result = match_notice(notice)

        if result is None:
            continue

        matched_ids.add(id(notice))

        matched_notices.append({
            "notice": notice,
            "match": result,
        })

    matched_notices.sort(
        key=lambda item: (
            item["match"]["priority"],
            item["match"]["score"],
        ),
        reverse=True,
    )

    selected = matched_notices[
        :MAX_TELEGRAM_NOTICES
    ]

    print_diagnostics(
        notices,
        region_notices,
        matched_ids
    )

    print()
    print("===== PODSUMOWANIE =====")

    print("Wykluczone wynajmy:", rental_count)

    print(
        "Ogłoszenia z właściwego regionu:",
        len(region_notices)
    )

    print(
        "Ogłoszenia z dopasowaniem:",
        len(matched_notices)
    )

    print(
        "Ogłoszenia wysłane na Telegram:",
        len(selected)
    )

    # Brak wyników.

    if not selected:

        message = (
            "🤖 <b>LUZIK PRZETARGI AI 2.2</b>\n\n"
            "Nie znaleziono pasujących ogłoszeń "
            "w województwie pomorskim "
            "i kujawsko-pomorskim.\n\n"
            f"Sprawdzony okres: ostatnie {DAYS_BACK} dni.\n"
            f"Pobrano z BZP: {len(notices)}.\n"
            f"Ogłoszenia regionalne: {len(region_notices)}.\n\n"
            "Monitor działa prawidłowo."
        )

        send_telegram(message)

        print(
            "Wysłano informację o braku wyników."
        )

        return

    # Budowanie wiadomości z wynikami.

    message_parts = [
        "🤖 <b>LUZIK PRZETARGI AI 2.2</b>",
        "",
        f"Znaleziono: <b>{len(matched_notices)}</b>",
        f"Wysyłam: <b>{len(selected)}</b>",
        "",
    ]

    for index, item in enumerate(
        selected,
        start=1
    ):

        notice = item["notice"]
        match = item["match"]

        title = html.escape(
            get_title(notice) or "Brak tytułu"
        )

        buyer = html.escape(
            get_buyer(notice) or "Brak danych"
        )

        city = html.escape(
            get_city(notice) or "Brak danych"
        )

        province = html.escape(
            get_province(notice) or "Brak danych"
        )

        cpv = html.escape(
            get_cpv(notice) or "Brak danych"
        )

        number = html.escape(
            get_notice_number(notice)
        )

        deadline = html.escape(
            get_deadline(notice)
        )

        publication = html.escape(
            get_publication_date(notice)
        )

        categories = html.escape(
            ", ".join(match["categories"])
        )

        priority_text = ""

        if match["priority"]:
            priority_text = (
                "⭐ ZAMAWIAJĄCY PRIORYTETOWY\n"
            )

        message_parts.extend([
            f"<b>{index}. {title}</b>",
            priority_text.rstrip(),
            f"Zamawiający: {buyer}",
            f"Lokalizacja: {city} ({province})",
            f"Numer: {number}",
            f"Publikacja: {publication}",
            f"Termin ofert: {deadline}",
            f"CPV: {cpv}",
            f"Kategoria: {categories}",
            f"Priorytet dopasowania: {match['score']} pkt",
            "",
            "-------------------------",
            "",
        ])

    message = "\n".join(
        part
        for part in message_parts
        if part is not None
    )

    send_telegram_long(message)

    print("Wiadomość wysłana na Telegram.")


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print()
        print("===== BŁĄD ROBOTA =====")
        print(type(error).__name__, str(error))

        raise
