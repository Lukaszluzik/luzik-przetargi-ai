
import os
import re
import html
import unicodedata
import requests
from datetime import datetime, timedelta, timezone

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

PAGE_SIZE = 100
DAYS_BACK = 7
MAX_TELEGRAM_MESSAGES = 10

TARGET_PROVINCES = {"PL63", "PL61"}

# Miasta i miejscowości w obszarze działania
TARGET_CITIES = {
    "gdansk", "gdynia", "sopot", "pruszcz gdanski",
    "tczew", "malbork", "starogard gdanski",
    "wejherowo", "rumia", "reda", "kartuzy",
    "koscierzyna", "chojnice", "kwidzyn", "puck",
    "lebork", "nowy dwor gdanski", "skarszewy",
    "bydgoszcz", "torun", "wloclawek", "grudziadz",
    "inowroclaw", "swiecie", "chelmno",
    "naklo nad notecia", "sępólno krajeńskie",
    "sepolno krajenskie", "brodnica", "chelmza",
}

# Kategorie sprzętu i usług
KEYWORDS = [
    # Roboty koszące
    "automower", "robot koszacy", "robot koszacy husqvarna",
    "roboty koszace", "robot koszacy nera",

    # Kosiarki i traktory
    "kosiarka", "kosiarki", "kosiarka spalinowa",
    "kosiarka akumulatorowa", "traktor ogrodowy",
    "traktory ogrodowe", "rider ogrodowy", "rider",

    # Kosy i pilarki
    "kosa spalinowa", "kosa akumulatorowa",
    "wykaszarka", "podkaszarka", "pilarka",
    "pilarka lancuchowa", "pilarka do drewna",

    # Liście i żywopłoty
    "dmuchawa", "odkurzacz do lisci",
    "nozyce do zywoplotu", "rozdrabniacz galezi",

    # Zima i pielęgnacja
    "odsniezarka", "odsniezarki",
    "wertykulator", "aerator", "glebogryzarka",

    # Maszyny budowlane
    "zageszczarka", "zageszczarki",
    "ubijak stopowy", "przecinarka do betonu",
    "przecinarka do asfaltu", "wiertnica",
    "wiertnica rdzeniowa", "mlot wyburzeniowy",
    "szlifierka", "bruzdownica",

    # Agregaty i urządzenia
    "agregat pradotworczy", "generator",
    "agregat inwertorowy", "agregat spawalniczy",
    "pompa", "sprezarka", "myjka cisnieniowa",

    # Serwis, naprawy i części
    "serwis maszyn", "serwis kosiarek",
    "naprawa kosiarek", "naprawa maszyn",
    "naprawa sprzetu", "naprawa urzadzen",
    "przeglad techniczny", "konserwacja maszyn",
    "czesci zamienne", "czesci do kosiarek",
    "czesci do maszyn", "obsluga serwisowa",
]

# Zamawiający, którym przyznajemy dodatkowy priorytet
PRIORITY_BUYERS = [
    "pkp", "polskie koleje panstwowe",
    "pkp polskie linie kolejowe",
    "pkp intercity",
    "orlen", "energa", "pge", "enea",
    "port gdansk", "port gdynia",
    "zarzad portu",
    "wodociagi", "przedsiebiorstwo wodociagow",
    "zaklad gospodarki komunalnej",
    "gospodarka komunalna",
    "zarzad drog", "drogi krajowe",
    "generalna dyrekcja drog",
    "lotnisko", "port lotniczy",
]

# Wykluczamy tylko wtedy, gdy sam przedmiot zamówienia
# wskazuje na wynajem / wypożyczenie / dzierżawę.
RENTAL_WORDS = [
    "wynajem", "wypozyczenie", "dzierzawa",
    "najem sprzetu", "najem maszyn",
    "usluga wynajmu", "usluga wypozyczenia",
]


def normalize(value):
    value = str(value or "").lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    value = value.replace("ł", "l")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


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


def get_order_text(notice):
    return normalize(notice.get("orderObject", ""))


def get_search_text(notice):
    parts = [
        notice.get("orderObject", ""),
        notice.get("cpvCode", ""),
        decode_html(notice.get("htmlBody", "")),
    ]

    return normalize(" ".join(str(x) for x in parts))


def find_keywords(text):
    return [
        keyword
        for keyword in KEYWORDS
        if normalize(keyword) in text
    ]


def is_rental(notice):
    order_text = get_order_text(notice)

    return any(
        normalize(word) in order_text
        for word in RENTAL_WORDS
    )


def check_region(notice):
    province = normalize(
        notice.get("organizationProvince", "")
    ).upper()

    if province in TARGET_PROVINCES:
        return True, "województwo zamawiającego"

    city = normalize(notice.get("organizationCity", ""))

    if city in TARGET_CITIES:
        return True, "miasto zamawiającego"

    return False, ""


def get_priority_score(notice):
    organization = normalize(
        notice.get("organizationName", "")
    )

    score = 0
    matched_buyers = []

    for buyer in PRIORITY_BUYERS:
        if normalize(buyer) in organization:
            score += 5
            matched_buyers.append(buyer)

    return score, matched_buyers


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

    raise ValueError(
        "Nieznany format odpowiedzi API BZP"
    )


def filter_notices(notices):
    matches = []
    seen = set()

    rental_count = 0
    region_count = 0
    keyword_count = 0

    for notice in notices:

        if is_rental(notice):
            rental_count += 1
            continue

        region_ok, region_reason = check_region(notice)

        if not region_ok:
            continue

        region_count += 1

        text = get_search_text(notice)
        keywords = find_keywords(text)

        if not keywords:
            continue

        keyword_count += 1

        notice_id = (
            notice.get("tenderId")
            or notice.get("noticeNumber")
            or notice.get("bzpNumber")
            or notice.get("objectId")
        )

        if notice_id:
            notice_id = str(notice_id)

            if notice_id in seen:
                continue

            seen.add(notice_id)

        priority_score, priority_buyers = (
            get_priority_score(notice)
        )

        # Ranking dopasowania:
        # liczba znalezionych kategorii + priorytet zamawiającego
        score = len(keywords) + priority_score

        notice["_matched_keywords"] = keywords
        notice["_region_reason"] = region_reason
        notice["_priority_buyers"] = priority_buyers
        notice["_score"] = score

        matches.append(notice)

    matches.sort(
        key=lambda item: item.get("_score", 0),
        reverse=True
    )

    print(f"Wykluczone wynajmy: {rental_count}")
    print(f"Ogłoszenia z właściwego regionu: {region_count}")
    print(f"Ogłoszenia z dopasowaniem sprzętu/usług: {keyword_count}")

    return matches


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
    title = (
        notice.get("orderObject")
        or "Brak tytułu"
    )

    organization = (
        notice.get("organizationName")
        or "Brak danych"
    )

    city = (
        notice.get("organizationCity")
        or "Nie podano"
    )

    date = (
        notice.get("publicationDate")
        or "Nie podano"
    )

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

    region_reason = notice.get(
        "_region_reason", ""
    )

    score = notice.get("_score", 0)

    priority_buyers = notice.get(
        "_priority_buyers", []
    )

    priority_text = (
        ", ".join(priority_buyers)
        if priority_buyers
        else "standardowy"
    )

    return (
        "🔔 NOWY PRZETARG – LUZIK SERWIS\n\n"
        f"📌 {title}\n\n"
        f"🏢 Zamawiający: {organization}\n"
        f"📍 Miasto: {city}\n"
        f"📅 Publikacja: {str(date)[:10]}\n"
        f"⏰ Termin składania ofert: {deadline}\n"
        f"🔢 Numer: {number}\n\n"
        f"🎯 Dopasowanie: {keywords}\n"
        f"⭐ Wynik rankingu: {score}\n"
        f"🏢 Priorytet zamawiającego: {priority_text}\n"
        f"🗺️ Region: {region_reason}\n\n"
        "Wyszukaj ogłoszenie w BZP po numerze."
    )


def main():
    print("===== LUZIK PRZETARGI AI 2.0 =====")

    notices = download_notices()

    print(
        f"Pobrano ogłoszeń: {len(notices)}"
    )

    matches = filter_notices(notices)

    print(
        f"Dopasowane ogłoszenia: {len(matches)}"
    )

    if not matches:
        print("Brak dopasowanych ogłoszeń.")

        send_telegram(
            "🤖 LUZIK PRZETARGI AI 2.0\n\n"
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
            "Wysłano:",
            notice.get("noticeNumber", "brak numeru")
        )

    print(
        f"Wysłano wiadomości: {sent}"
    )


if __name__ == "__main__":
    main()
