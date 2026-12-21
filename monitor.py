
import os
import re
import html
import time
import requests
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.3
# Monitor ogloszen BZP - sprzet, narzedzia, maszyny i serwis
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Aktualny limit API: 500 rekordow.
# Wedlug komunikatu e-Zamowien od 11.01.2027 limit ma wynosic 100.
PAGE_SIZE = 500
DAYS_BACK = 7
MAX_RESULTS = 10
TELEGRAM_MAX_LENGTH = 3500

TARGET_PROVINCES = {"PL22", "PL04"}  # pomorskie, kujawsko-pomorskie

PRIORITY_BUYERS = [
    "pkp", "polskie koleje panstwowe", "pkp polskie linie kolejowe",
    "pkp intercity", "orlen", "energa", "pge", "enea",
    "port gdansk", "port gdynia", "zarzad morski portu",
    "wodociagi", "przedsiebiorstwo wodociagow",
    "zaklad gospodarki komunalnej", "miejskie przedsiebiorstwo",
    "zarzad drog", "generalna dyrekcja drog",
    "port lotniczy", "lotnisko"
]

# Katalog kategorii. Dopasowanie uwzglednia odmiany wyrazow.
CATEGORIES = {
    "Roboty koszace Husqvarna Automower": [
        "automower", "robot koszacy", "roboty koszace",
        "robot koszacy husqvarna", "roboty koszace husqvarna",
        "kosiarka automatyczna", "kosiarki automatyczne"
    ],
    "Kosiarki": [
        "kosiark"
    ],
    "Kosy i podkaszarki": [
        "kosa spalinowa", "kosy spalinowe", "kosa akumulatorowa",
        "podkaszark", "wykaszark"
    ],
    "Pilarki": [
        "pilark", "pila lancuchow", "pily lancuchow"
    ],
    "Dmuchawy i odkurzacze do lisci": [
        "dmuchaw", "odkurzacz do lisci",
        "odkurzacze do lisci", "dmuchawo odkurzacz"
    ],
    "Odsniezarki": [
        "odsniezark", "odsniezanie mechaniczne"
    ],
    "Ridery ogrodowe": [
        "rider ogrodowy", "rider koszacy", "rider do koszenia",
        "traktorek rider"
    ],
    "Traktory ogrodowe": [
        "traktor ogrodowy", "traktory ogrodowe",
        "traktorek ogrodowy", "traktorki ogrodowe",
        "kosiarka traktorek"
    ],
    "Wertykulatory, aeratory i glebogryzarki": [
        "wertykulator", "aerator", "glebogryzark"
    ],
    "Nozyce i rozdrabniacze": [
        "nozyc do zywoplot", "rozdrabniacz galezi",
        "rebak do galezi", "rebaki do galezi"
    ],
    "Zageszczarki i ubijaki": [
        "zageszczark", "ubijak stopow"
    ],
    "Przecinarki do betonu i asfaltu": [
        "przecinarka do betonu", "przecinarki do betonu",
        "przecinarka do asfaltu", "przecinarki do asfaltu",
        "przecinarka jezdna", "przecinarka reczna"
    ],
    "Wiertnice i narzedzia budowlane": [
        "wiertnic", "mlot wyburzeniow", "bruzdownic",
        "szlifierk katow"
    ],
    "Agregaty i generatory": [
        "agregat pradotworczy", "agregaty pradotworcze",
        "generator pradotworczy", "generatory pradotworcze",
        "agregat inwertorowy", "agregaty inwertorowe",
        "agregat spawalniczy", "agregaty spawalnicze"
    ],
    "Pompy, sprezarki i myjki": [
        "motopompa", "motopompy", "pompa zatapialna",
        "pompy zatapialne", "pompa spalinowa", "pompy spalinowe",
        "pompa do wody", "pompy do wody", "sprezark",
        "kompresor", "myjk cisnieniow"
    ],
}

SERVICE_TERMS = [
    "serwis", "naprawa", "naprawy", "napraw", "przeglad",
    "przeglady", "konserwacja", "konserwacje",
    "czesci zamienne", "czesci eksploatacyjne",
    "obsluga techniczna", "diagnostyka", "remont"
]

PROCUREMENT_TERMS = [
    "dostawa", "zakup", "sprzedaz", "dostarczenie",
    "wyposazenie", "narzedzia", "maszyny", "urzadzenia",
    "sprzet", "materialy", "przedmiot zamowienia",
    "serwis", "naprawa", "przeglad", "konserwacja"
]

RENTAL_TERMS = [
    "wynajem", "wynajecie", "wypozyczenie", "dzierzawa",
    "dzierzawienie"
]


def normalize(value):
    """Usuwa polskie znaki, HTML i ujednolica tekst."""
    if value is None:
        return ""
    value = str(value)
    value = html.unescape(value)
    value = re.sub(r"<[^>]+>", " ", value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        ch for ch in value if not unicodedata.combining(ch)
    )
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def get_text(record, *keys):
    for key in keys:
        value = record.get(key)
        if value:
            if isinstance(value, (dict, list)):
                return str(value)
            return str(value)
    return ""


def get_notice_text(record):
    title = get_text(
        record, "orderObject", "noticeTitle", "title", "name"
    )
    body = get_text(
        record, "htmlBody", "body", "description", "noticeContent"
    )
    cpv = get_text(record, "cpvCode", "cpvCodes", "cpvDescription")
    return title, cpv, body


def is_target_region(record):
    province = normalize(
        get_text(record, "organizationProvince", "province")
    )

    if "pl22" in province or "pl04" in province:
        return True

    return (
        "pomorskie" in province
        or "kujawsko pomorskie" in province
        or "kujawsko pomorskiego" in province
    )


def is_rental(title):
    """Odrzuca wynajem, gdy wynajem jest glownym przedmiotem ogloszenia."""
    normalized_title = normalize(title)
    return any(term in normalized_title for term in RENTAL_TERMS)


def find_categories(text):
    found = []

    for category, phrases in CATEGORIES.items():
        if any(normalize(phrase) in text for phrase in phrases):
            found.append(category)

    return found


def score_notice(record):
    title, cpv, body = get_notice_text(record)

    title_n = normalize(title)
    cpv_n = normalize(cpv)
    body_n = normalize(body)

    all_text = " ".join(
        part for part in (title_n, cpv_n, body_n) if part
    )

    if is_rental(title):
        return None

    title_hits = find_categories(title_n)
    cpv_hits = find_categories(cpv_n)
    body_hits = find_categories(body_n)

    service_in_title = any(
        term in title_n for term in SERVICE_TERMS
    )
    service_in_body = any(
        term in body_n for term in SERVICE_TERMS
    )

    all_hits = list(
        dict.fromkeys(title_hits + cpv_hits + body_hits)
    )

    if not all_hits:
        return None

    # Najwyzsza waga za konkretne urzadzenie w tytule.
    score = 0
    score += len(title_hits) * 7
    score += len(cpv_hits) * 4
    score += len(body_hits) * 2

    # Trafienie tylko w tresci wymaga kontekstu zamowienia.
    if not title_hits and not cpv_hits:
        has_context = any(
            term in all_text for term in PROCUREMENT_TERMS
        )
        if not has_context:
            return None
        score += 1

    # Dodatkowe punkty za serwis konkretnego urzadzenia.
    if (service_in_title or service_in_body) and all_hits:
        score += 2

    buyer = normalize(
        get_text(record, "organizationName", "buyerName")
    )
    priority = any(
        normalize(name) in buyer for name in PRIORITY_BUYERS
    )

    if priority:
        score += 3

    # Husqvarna wzmacnia dopasowanie, ale sama nie wystarcza.
    if "husqvarna" in all_text and all_hits:
        score += 1

    return {
        "score": score,
        "categories": all_hits,
        "title": title or "Bez tytulu",
        "buyer": get_text(
            record, "organizationName", "buyerName"
        ) or "Nie podano",
        "city": get_text(
            record, "organizationCity", "city"
        ) or "Nie podano",
        "province": get_text(
            record, "organizationProvince", "province"
        ) or "Nie podano",
        "number": get_text(
            record, "noticeNumber", "bzpNumber"
        ) or "Brak numeru",
        "publication": get_text(
            record, "publicationDate"
        ) or "Nie podano",
        "deadline": get_text(
            record, "submittingOffersDate"
        ) or "Nie podano",
        "body": body,
        "priority": priority,
        "raw": record,
    }


def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Brak sekretow TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID."
        )

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    chunks = []

    while len(message) > TELEGRAM_MAX_LENGTH:
        split_at = message.rfind("\n", 0, TELEGRAM_MAX_LENGTH)

        if split_at < 500:
            split_at = TELEGRAM_MAX_LENGTH

        chunks.append(message[:split_at])
        message = message[split_at:].lstrip()

    if message:
        chunks.append(message)

    for chunk in chunks:
        response = requests.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=30,
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Telegram HTTP {response.status_code}: "
                f"{response.text[:500]}"
            )

        time.sleep(0.3)


def safe(value):
    return html.escape(str(value), quote=False)


def format_result(item, index):
    categories = ", ".join(item["categories"])

    priority_label = (
        " ⭐ PRIORYTETOWY ZAMAWIAJACY"
        if item["priority"] else ""
    )

    return (
        f"\n<b>{index}. {safe(item['title'])}</b>\n"
        f"📌 Dopasowanie: {safe(categories)}\n"
        f"🏢 Zamawiajacy: {safe(item['buyer'])}"
        f"{priority_label}\n"
        f"📍 Miasto: {safe(item['city'])} | "
        f"Region: {safe(item['province'])}\n"
        f"🔢 Numer: {safe(item['number'])}\n"
        f"📅 Publikacja: {safe(item['publication'])}\n"
        f"⏳ Termin skladania ofert: {safe(item['deadline'])}\n"
        f"🎯 Punkty dopasowania: {item['score']}\n"
    )


def main():
    print("===== LUZIK PRZETARGI AI 2.3 =====")

    warsaw = ZoneInfo("Europe/Warsaw")
    today = datetime.now(warsaw).date()

    date_from = today - timedelta(days=DAYS_BACK)
    date_to = today

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.strftime("%Y-%m-%d"),
        "PublicationDateTo": date_to.strftime("%Y-%m-%d"),
        "PageSize": PAGE_SIZE,
    }

    print(
        f"Okres: {params['PublicationDateFrom']} - "
        f"{params['PublicationDateTo']}"
    )
    print(f"Parametry API: {params}")

    headers = {"User-Agent": "LuzikPrzetargiAI/2.3"}

    try:
        response = requests.get(
            API_URL,
            params=params,
            headers=headers,
            timeout=60
        )

        print(f"Status HTTP: {response.status_code}")
        response.raise_for_status()
        data = response.json()

    except Exception as exc:
        print(f"BLAD POBIERANIA BZP: {exc}")

        try:
            send_telegram(
                "🤖 <b>LUZIK PRZETARGI AI 2.3</b>\n"
                "❌ Nie udalo sie pobrac ogloszen z BZP.\n"
                f"Blad: {safe(exc)}"
            )
        except Exception as telegram_exc:
            print(
                "Nie udalo sie wyslac bledu na Telegram: "
                f"{telegram_exc}"
            )

        raise

    if isinstance(data, dict):
        notices = (
            data.get("content")
            or data.get("notices")
            or data.get("data")
            or []
        )
    elif isinstance(data, list):
        notices = data
    else:
        notices = []

    print(f"Pobrano ogloszen: {len(notices)}")

    regional = [
        notice for notice in notices
        if is_target_region(notice)
    ]

    print(f"Ogloszenia z wlasciwego regionu: {len(regional)}")

    matched = []
    excluded_rentals = 0
    unmatched = []

    for notice in regional:
        title, _, _ = get_notice_text(notice)

        if is_rental(title):
            excluded_rentals += 1
            continue

        result = score_notice(notice)

        if result:
            matched.append(result)
        else:
            unmatched.append(notice)

    # Usuwamy ewentualne powtorzenia po numerze ogloszenia.
    unique = {}

    for item in matched:
        key = item["number"]

        if (
            key not in unique
            or item["score"] > unique[key]["score"]
        ):
            unique[key] = item

    matched = list(unique.values())

    matched.sort(
        key=lambda item: (item["score"], item["priority"]),
        reverse=True
    )

    print(f"Ogloszenia dopasowane: {len(matched)}")
    print(
        f"Regionalne ogloszenia bez dopasowania: "
        f"{len(unmatched)}"
    )
    print(f"Wykluczone wynajmy: {excluded_rentals}")

    # Diagnostyka pierwszych 20 ogloszen bez dopasowania.
    for index, notice in enumerate(unmatched[:20], start=1):
        title, cpv, body = get_notice_text(notice)
        buyer = get_text(
            notice, "organizationName", "buyerName"
        )
        city = get_text(
            notice, "organizationCity", "city"
        )
        province = get_text(
            notice, "organizationProvince", "province"
        )

        print(
            "\n--- REGIONALNE BEZ DOPASOWANIA",
            index,
            "---"
        )
        print("Tytul:", title[:300])
        print("Zamawiajacy:", buyer[:200])
        print("Miasto:", city, "| Wojewodztwo:", province)
        print("CPV:", cpv[:300])

        clean_body = re.sub(
            r"<[^>]+>", " ", html.unescape(body)
        )
        print("Tresc:", clean_body[:900])

    print("\nPola rekordu przykladowego:")

    if notices:
        sample = notices[0]
        print(sorted(sample.keys()))

        link_keys = [
            key for key in sample.keys()
            if "url" in key.lower() or "link" in key.lower()
        ]

        print("Pola potencjalnych linkow:", link_keys)

    selected = matched[:MAX_RESULTS]

    print(f"Wybrane do Telegrama: {len(selected)}")

    if not selected:
        message = (
            "🤖 <b>LUZIK PRZETARGI AI 2.3</b>\n\n"
            f"Sprawdzony okres: "
            f"{date_from.strftime('%d.%m.%Y')} - "
            f"{date_to.strftime('%d.%m.%Y')}\n"
            f"Pobrano ogloszen: {len(notices)}\n"
            f"Z wlasciwych wojewodztw: {len(regional)}\n\n"
            "Nie znaleziono ogloszen pasujacych do katalogu "
            "Luzik Serwis.\n"
            "To nie oznacza, ze w calym BZP nie ma takich "
            "zamowien - monitor analizuje pobrana partie ogloszen."
        )

    else:
        message = (
            "🤖 <b>LUZIK PRZETARGI AI 2.3</b>\n"
            f"Najlepsze dopasowania: {len(selected)} "
            f"(maks. {MAX_RESULTS})\n"
            f"Okres: {date_from.strftime('%d.%m.%Y')} - "
            f"{date_to.strftime('%d.%m.%Y')}\n"
            f"Pobrano: {len(notices)} | Region: {len(regional)}\n"
        )

        for index, item in enumerate(selected, start=1):
            message += format_result(item, index)

    send_telegram(message)

    print(
        f"Ogloszenia wyslane na Telegram: {len(selected)}"
    )
    print("===== KONIEC LUZIK PRZETARGI AI 2.3 =====")


if __name__ == "__main__":
    main()
