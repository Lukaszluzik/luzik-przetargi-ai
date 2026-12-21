
import os
import re
import html
import json
import unicodedata
import requests

from pathlib import Path
from datetime import datetime, timedelta, timezone

# ==========================================
# KONFIGURACJA
# ==========================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

PAGE_SIZE = 100
DAYS_BACK = 7
MAX_TELEGRAM_MESSAGES = 10

STATE_FILE = Path("sent_notices.json")
STATE_DAYS = 30

TARGET_PROVINCES = {
    "PL63",  # pomorskie
    "PL61",  # kujawsko-pomorskie
}

# Miejscowości – używane jako uzupełnienie
# danych o województwie zamawiającego.

TARGET_CITIES = [
    "gdansk", "gdynia", "sopot",
    "pruszcz gdanski", "tczew", "malbork",
    "starogard gdanski", "wejherowo",
    "rumia", "reda", "kartuzy",
    "koscierzyna", "chojnice", "kwidzyn",
    "puck", "lebork", "slupsk", "bytow",
    "bydgoszcz", "torun", "wloclawek",
    "grudziadz", "inowroclaw", "swiecie",
    "chel m", "chel mno", "naklo nad notecia",
    "brodnica", "rypin", "golub-dobrzyn",
]

# ==========================================
# KATALOG SPRZĘTU
# ==========================================

KEYWORDS = [
    # Roboty i kosiarki
    "robot koszac",
    "kosiark",
    "automower",
    "husqvarna",
    "kosiarka samojezdna",

    # Sprzęt ogrodniczy i leśny
    "pilark",
    "pilarka lancuchowa",
    "wykaszark",
    "podkaszark",
    "kos spalinow",
    "kos akumulatorow",
    "dmuchaw",
    "odkurzacz do lisci",
    "odsniezark",
    "rider",
    "traktor ogrodnicz",
    "ciagnik ogrodnicz",
    "wertykulator",
    "aerator",
    "glebogryzark",
    "nozyc do zywoplotu",
    "rozdrabniacz galezi",

    # Sprzęt budowlany
    "zageszczark",
    "ubijak stopow",
    "przecinark",
    "przecinarka do betonu",
    "przecinarka do asfaltu",
    "wiertnic",
    "wiertnica rdzeniowa",
    "mlot wyburzeniow",
    "mlot spalinow",
    "szlifierk",
    "bruzdownic",

    # Agregaty i zasilanie
    "agregat pradotworcz",
    "agregat pradotwor",
    "generator pradotworcz",
    "agregat inwertorow",
    "agregat spawalnicz",

    # Pozostałe urządzenia
    "myjk cisnieniow",
    "sprezark",
    "pompa spalinow",
    "pompa do wody",
    "maszyn ogrodnicz",
    "sprzet ogrodnicz",
    "urzadzeni ogrodnicz",
    "maszyn budowl",
    "sprzet budowl",
    "maszyn komunaln",
    "sprzet komunaln",

    # Serwis i naprawy
    "serwis maszyn",
    "serwis kosiarek",
    "serwis robotow koszacych",
    "naprawa kosiarek",
    "naprawa maszyn",
    "naprawa sprzetu",
    "przeglad techniczny maszyn",
    "konserwacja maszyn",
    "czesci zamienne do maszyn",
    "czesci zamienne do kosiarek",
]

# Wykluczamy przetargi na wynajem.
RENTAL_WORDS = [
    "wynajem",
    "wypozyczenie",
    "dzierzawa",
    "najem sprzetu",
    "najem maszyn",
]

# ==========================================
# ZAMAWIAJĄCY PRIORYTETOWI
# ==========================================

PRIORITY_BUYERS = [
    "pkp",
    "polskie linie kolejowe",
    "pkp intercity",
    "orlen",
    "energa",
    "pge",
    "enea",
    "port gdansk",
    "port gdynia",
    "wodociagi",
    "zaklad gospodarki komunalnej",
    "gospodarka komunalna",
    "zarzad drog",
    "lotnisko",
]

# ==========================================
# POMOCNICZE
# ==========================================

def normalize(value):
    value = str(value or "").lower()
    value = unicodedata.normalize("NFKD", value)

    return "".join(
        char for char in value
        if not unicodedata.combining(char)
    )


def decode_html(value):
    if not value:
        return ""

    value = str(value)

    for _ in range(4):
        decoded = html.unescape(value)

        if decoded == value:
            break

        value = decoded

    value = re.sub(
        r"<script.*?</script>",
        " ",
        value,
        flags=re.I | re.S
    )

    value = re.sub(
        r"<style.*?</style>",
        " ",
        value,
        flags=re.I | re.S
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def get_text(notice):
    parts = [
        notice.get("orderObject", ""),
        notice.get("cpvCode", ""),
        notice.get("organizationName", ""),
        notice.get("organizationCity", ""),
        decode_html(notice.get("htmlBody", "")),
    ]

    return normalize(" ".join(str(x) for x in parts))


def find_keywords(text):
    return [
        keyword for keyword in KEYWORDS
        if normalize(keyword) in text
    ]


def check_region(notice):
    province = normalize(
        notice.get("organizationProvince", "")
    ).upper()

    province_names = normalize(
        notice.get("organizationProvince", "")
    )

    if province in TARGET_PROVINCES:
        return True, "województwo zamawiającego"

    if "pomorskie" in province_names:
        return True, "pomorskie"

    if "kujawsko-pomorskie" in province_names:
        return True, "kujawsko-pomorskie"

    city = normalize(notice.get("organizationCity", ""))

    if city and any(city == target for target in TARGET_CITIES):
        return True, "miejscowość zamawiającego"

    return False, ""


def is_rental(notice):
    title = normalize(notice.get("orderObject", ""))

    return any(
        word in title for word in RENTAL_WORDS
    )


def find_priority_buyer(notice):
    organization = normalize(
        notice.get("organizationName", "")
    )

    for buyer in PRIORITY_BUYERS:
        if buyer in organization:
            return buyer.upper()

    return None


def get_score(notice, keywords, priority):
    score = 50

    if keywords:
        score += min(len(keywords) * 5, 25)

    title = normalize(notice.get("orderObject", ""))

    if any(
        word in title
        for word in ["robot koszac", "automower", "kosiark"]
    ):
        score += 15

    if priority:
        score += 10

    return min(score, 100)


# ==========================================
# LINK DO OGŁOSZENIA
# ==========================================

def find_notice_url(notice):
    possible_fields = [
        "noticeUrl",
        "url",
        "noticeLink",
        "htmlBodyUrl",
        "detailsUrl",
        "tenderUrl",
    ]

    for field in possible_fields:
        value = notice.get(field)

        if isinstance(value, str) and value.startswith("https://"):
            if "ezamowienia.gov.pl" in value:
                return value

    body = str(notice.get("htmlBody", ""))

    links = re.findall(
        r'''href=["'](https?://[^"']+)["']''',
        body,
        flags=re.I
    )

    for link in links:
        if "ezamowienia.gov.pl" in link:
            return html.unescape(link)

    return None


# ==========================================
# POBIERANIE OGŁOSZEŃ
# ==========================================

def download_notices():
    now = datetime.now(timezone.utc)

    date_from = (
        now - timedelta(days=DAYS_BACK)
    ).strftime("%Y-%m-%d")

    date_to = now.strftime("%Y-%m-%d")

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from,
        "PublicationDateTo": date_to,
        "PageSize": PAGE_SIZE,
    }

    print("Pobieranie ogłoszeń z BZP...")

    response = requests.get(
        API_URL,
        params=params,
        headers={
            "User-Agent": "LuzikPrzetargiAI/2.0"
        },
        timeout=60
    )

    response.raise_for_status()

    data = response.json()

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["data", "notices", "content", "items"]:
            if isinstance(data.get(key), list):
                return data[key]

    raise ValueError("Nieznany format odpowiedzi API BZP")


# ==========================================
# HISTORIA WYSŁANYCH OGŁOSZEŃ
# ==========================================

def load_sent():
    if not STATE_FILE.exists():
        return {}

    try:
        with STATE_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)

        cutoff = (
            datetime.now(timezone.utc) -
            timedelta(days=STATE_DAYS)
        ).timestamp()

        return {
            key: value
            for key, value in data.items()
            if isinstance(value, (int, float))
            and value >= cutoff
        }

    except (OSError, ValueError):
        print("Nie udało się odczytać historii wysyłek.")
        return {}


def save_sent(sent):
    with STATE_FILE.open("w", encoding="utf-8") as file:
        json.dump(sent, file, ensure_ascii=False, indent=2)


# ==========================================
# FILTROWANIE
# ==========================================

def filter_notices(notices, sent):
    matches = []
    seen = set()

    for notice in notices:
        if is_rental(notice):
            continue

        region_ok, region_reason = check_region(notice)

        if not region_ok:
            continue

        text = get_text(notice)
        keywords = find_keywords(text)

        if not keywords:
            continue

        notice_id = (
            notice.get("tenderId")
            or notice.get("noticeNumber")
            or notice.get("bzpNumber")
            or notice.get("objectId")
        )

        if not notice_id:
            continue

        notice_id = str(notice_id)

        if notice_id in seen or notice_id in sent:
            continue

        seen.add(notice_id)

        priority = find_priority_buyer(notice)

        notice["_matched_keywords"] = keywords
        notice["_region_reason"] = region_reason
        notice["_priority_buyer"] = priority
        notice["_score"] = get_score(
            notice, keywords, priority
        )

        matches.append(notice)

    matches.sort(
        key=lambda x: (
            x["_score"],
            bool(x["_priority_buyer"])
        ),
        reverse=True
    )

    return matches


# ==========================================
# TELEGRAM
# ==========================================

def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise ValueError(
            "Brakuje sekretów Telegram."
        )

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message[:4000],
            "disable_web_page_preview": True,
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram nie potwierdził wysłania."
        )


def format_notice(notice):
    title = notice.get("orderObject") or "Brak tytułu"

    organization = (
        notice.get("organizationName") or "Brak danych"
    )

    city = (
        notice.get("organizationCity") or "Nie podano"
    )

    date = (
        notice.get("publicationDate") or "Nie podano"
    )

    deadline = (
        notice.get("submittingOffersDate") or "Nie podano"
    )

    number = (
        notice.get("noticeNumber")
        or notice.get("bzpNumber")
        or "Brak numeru"
    )

    keywords = ", ".join(
        notice.get("_matched_keywords", [])
    )

    priority = notice.get("_priority_buyer")

    url = find_notice_url(notice)

    message = (
        "🤖 LUZIK PRZETARGI AI\n\n"
        f"📌 {title}\n\n"
        f"🏢 Zamawiający: {organization}\n"
        f"📍 Miasto: {city}\n"
        f"📅 Publikacja: {str(date)[:10]}\n"
        f"⏰ Termin ofert: {deadline}\n"
        f"🔢 Numer: {number}\n"
        f"🎯 Dopasowanie: {keywords}\n"
        f"⭐ Ocena: {notice['_score']}/100\n"
        f"🗺️ Region: {notice['_region_reason']}\n"
    )

    if priority:
        message += (
            f"🏆 Zamawiający priorytetowy: {priority}\n"
        )

    if url:
        message += f"\n🔗 Ogłoszenie: {url}"
    else:
        message += (
            "\n🔎 Nie znaleziono bezpośredniego linku. "
            "Wyszukaj w BZP po numerze ogłoszenia."
        )

    return message


# ==========================================
# PROGRAM GŁÓWNY
# ==========================================

def main():
    print("===== LUZIK PRZETARGI AI 2.0 =====")

    notices = download_notices()

    print(f"Pobrano ogłoszeń: {len(notices)}")

    sent = load_sent()

    matches = filter_notices(notices, sent)

    print(f"Nowe dopasowania: {len(matches)}")

    if not matches:
        print("Brak nowych dopasowań.")

        send_telegram(
            "🤖 LUZIK PRZETARGI AI\n\n"
            "Sprawdzanie zakończone.\n"
            "Nie znaleziono nowych dopasowanych ogłoszeń."
        )

        return

    sent_count = 0

    for notice in matches[:MAX_TELEGRAM_MESSAGES]:
        message = format_notice(notice)

        try:
            send_telegram(message)

            notice_id = str(
                notice.get("tenderId")
                or notice.get("noticeNumber")
                or notice.get("bzpNumber")
            )

            sent[notice_id] = datetime.now(
                timezone.utc
            ).timestamp()

            save_sent(sent)

            sent_count += 1

            print(
                f"Wysłano: {notice.get('noticeNumber')}"
            )

        except Exception as error:
            print(f"Błąd wysyłki: {error}")

    print(f"Wysłano wiadomości: {sent_count}")


if __name__ == "__main__":
    main()
