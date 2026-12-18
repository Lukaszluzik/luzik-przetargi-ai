import os
import re
import html
import requests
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

# Województwa
TARGET_PROVINCES = {
    "PL63",  # pomorskie
    "PL61",  # kujawsko-pomorskie
}

# Miejscowości i obszary docelowe
REGION_WORDS = [
    "pomorskie",
    "kujawsko-pomorskie",
    "gdańsk",
    "gdansk",
    "gdynia",
    "sopot",
    "pruszcz gdański",
    "pruszcz gdanski",
    "tczew",
    "malbork",
    "starogard gdański",
    "starogard gdanski",
    "wejherowo",
    "rumia",
    "reda",
    "kartuzy",
    "kościerzyna",
    "kosci erzyna",
    "chojnice",
    "kwidzyn",
    "puck",
    "lębork",
    "lebork",
    "bydgoszcz",
    "toruń",
    "torun",
    "włocławek",
    "wloclawek",
    "grudziądz",
    "grudziadz",
    "inowrocław",
    "inowroclaw",
    "świecie",
    "swiecie",
    "chełmno",
    "chel m",
    "nakło nad notecią",
    "naklo nad notecia",
]

# Tematy związane z działalnością Luzik Serwis
KEYWORDS = [
    "kosiark",
    "robot kosząc",
    "automower",
    "husqvarna",
    "maszyn ogrodnicz",
    "sprzęt ogrodnicz",
    "sprzet ogrodnicz",
    "urządzeni ogrodnicz",
    "urzadzeni ogrodnicz",
    "pielęgnacj zieleni",
    "pielegnacj zieleni",
    "utrzymanie zieleni",
    "koszenie",
    "wykaszanie",
    "pilark",
    "wykaszark",
    "podkaszark",
    "traktor ogrodnicz",
    "rider ogrodow",
    "zagęszczark",
    "zageszczark",
    "przecinark",
    "wiertnic",
    "maszyn budowl",
    "serwis maszyn",
    "naprawa sprzętu",
    "naprawa sprzetu",
    "części zamienne",
    "czesci zamienne",
    "dmuchaw",
    "nożyc do żywopłotu",
    "nozyc do zywoplotu",
    "odśnieżark",
    "odsniezark",
    "glebogryzark",
    "wertykulator",
    "aerator",
    "kosiark robotyczn",
]

# ==========================================
# POMOCNICZE
# ==========================================

def decode_html(value):
    """Odkodowuje wielokrotnie zakodowany HTML."""
    if not value:
        return ""

    value = str(value)

    for _ in range(4):
        decoded = html.unescape(value)
        if decoded == value:
            break
        value = decoded

    value = re.sub(r"<script.*?</script>", " ", value,
                   flags=re.IGNORECASE | re.DOTALL)
    value = re.sub(r"<style.*?</style>", " ", value,
                   flags=re.IGNORECASE | re.DOTALL)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def normalize(value):
    return str(value or "").lower()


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
        if keyword in text
    ]


def check_region(notice, text):
    """
    Sprawdza województwo zamawiającego oraz
    miejscowości i nazwy regionów w treści ogłoszenia.
    """

    province = str(
        notice.get("organizationProvince", "")
    ).upper()

    if province in TARGET_PROVINCES:
        return True, "województwo zamawiającego"

    if any(word in text for word in REGION_WORDS):
        return True, "region znaleziony w treści ogłoszenia"

    return False, ""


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
# FILTROWANIE
# ==========================================

def filter_notices(notices):
    matches = []
    seen = set()

    for notice in notices:
        text = get_text(notice)

        region_ok, region_reason = check_region(
            notice, text
        )

        if not region_ok:
            continue

        keywords = find_keywords(text)

        if not keywords:
            continue

        notice_id = (
            notice.get("tenderId")
            or notice.get("noticeNumber")
            or notice.get("objectId")
        )

        if notice_id in seen:
            continue

        seen.add(notice_id)

        notice["_matched_keywords"] = keywords
        notice["_region_reason"] = region_reason

        matches.append(notice)

    return matches


# ==========================================
# TELEGRAM
# ==========================================

def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise ValueError(
            "Brakuje sekretów TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID"
        )

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message[:4000],
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram nie potwierdził wysłania wiadomości"
        )


def format_notice(notice):
    title = notice.get("orderObject") or "Brak tytułu"

    organization = (
        notice.get("organizationName") or "Brak danych"
    )

    city = notice.get("organizationCity") or "Nie podano"

    date = notice.get("publicationDate") or "Nie podano"

    deadline = (
        notice.get("submittingOffersDate")
        or "Nie podano"
    )

    number = (
        notice.get("noticeNumber")
        or notice.get("bzpNumber")
        or "Brak numeru"
    )

    keywords = ", ".join(
        notice.get("_matched_keywords", [])
    )

    region_reason = notice.get("_region_reason", "")

    return (
        "🔔 NOWY PRZETARG – LUZIK SERWIS\n\n"
        f"📌 {title}\n\n"
        f"🏢 Zamawiający: {organization}\n"
        f"📍 Miasto: {city}\n"
        f"📅 Publikacja: {date[:10]}\n"
        f"⏰ Termin składania ofert: {deadline}\n"
        f"🔢 Numer: {number}\n\n"
        f"🎯 Dopasowanie: {keywords}\n"
        f"🗺️ Region: {region_reason}\n\n"
        "Sprawdź ogłoszenie w BZP po numerze."
    )


# ==========================================
# PROGRAM GŁÓWNY
# ==========================================

def main():
    print("===== LUZIK PRZETARGI AI =====")

    notices = download_notices()

    print(f"Pobrano ogłoszeń: {len(notices)}")

    matches = filter_notices(notices)

    print(f"Dopasowane ogłoszenia: {len(matches)}")

    if not matches:
        print("Brak nowych dopasowań.")
        send_telegram(
            "LUZIK PRZETARGI AI\n\n"
            "Sprawdzanie zakończone.\n"
            "Nie znaleziono dopasowanych ogłoszeń."
        )
        return

    sent = 0

    for notice in matches[:MAX_TELEGRAM_MESSAGES]:
        message = format_notice(notice)

        send_telegram(message)

        sent += 1

        print(
            f"Wysłano: {notice.get('noticeNumber', 'brak numeru')}"
        )

    print(f"Wysłano wiadomości: {sent}")


if __name__ == "__main__":
    main()
