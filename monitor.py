import os
import re
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.6
# Filtr dostaw, zakupów i serwisu sprzętu ogrodowego/budowlanego
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
PAGE_SIZE = 500
DAYS_BACK = 7
MAX_RESULTS = 10
TELEGRAM_LIMIT = 3500
REGION_CODES = {"PL22", "PL04"}  # pomorskie, kujawsko-pomorskie
TIMEZONE = ZoneInfo("Europe/Warsaw")


def normalize(value):
    """Ujednolica polskie znaki, HTML i wielkość liter."""
    value = html.unescape(str(value or ""))
    value = value.replace("ł", "l").replace("Ł", "l")
    value = value.lower()
    replacements = {
        "ą": "a", "ć": "c", "ę": "e", "ń": "n",
        "ó": "o", "ś": "s", "ź": "z", "ż": "z",
    }
    for old, new in replacements.items():
        value = value.replace(old, new)
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


# Wzorce uwzględniające najczęstsze polskie odmiany. Każdy wzorzec
# opisuje konkretną nazwę sprzętu, a nie ogólne słowo typu "urządzenie".
CATEGORIES = {
    "Roboty koszące Husqvarna Automower": [
        r"\bautomower\b",
        r"\brobot(?:y|a|ow|em|om|ach)? kosz(?:acy|ace|acego|acych|aca|acym)?\b",
        r"\brobot(?:y|a|ow|em|om|ach)? do koszenia\b",
    ],
    "Kosiarki": [
        r"\bkosiark(?:a|i|e|ę|ą|ach|ami|om|arek)\b",
        r"\bkosi(?:arka|arki|arek|arke|arke|arkach|arkami|arkom)\b",
    ],
    "Kosy i podkaszarki": [
        r"\bkos(?:a|y|e|ę|ą|om|ami)? spalinow\w*\b",
        r"\bpodkaszark(?:a|i|e|ę|ą|ach|ami|om|arek)\b",
        r"\bpodkas(?:zarka|zarki|zarek|zarke|zarkach|zarkami)\b",
        r"\bwykaszark(?:a|i|e|ę|ą|ach|ami|om|arek)\b",
    ],
    "Pilarki łańcuchowe": [
        r"\bpilark(?:a|i|e|ę|ą|ach|ami|om|arek)\b",
        r"\bpilar(?:ka|ki|ek|ke|kach|kami|kom)\b",
        r"\bpil(?:a|y)r(?:ka|ki|ek)\b",
        r"\bpil(?:a|y) lancuchow\w*\b",
        r"\bpil(?:a|y) do drewna\b",
    ],
    "Dmuchawy i odkurzacze do liści": [
        r"\bdmuchaw(?:a|y|e|ę|ą|ach|ami|om)\b",
        r"\bodkurzacz(?:e|y|a|em|ami|ach)? do lisci\b",
        r"\bodkurzacz(?:e|y|a|em|ami|ach)? ogrodow\w*\b",
    ],
    "Odśnieżarki": [
        r"\bodsniezark(?:a|i|e|ę|ą|ach|ami|om)\b",
        r"\bodsn(?:iezarka|iezarki|iezarek)\b",
    ],
    "Ridery ogrodowe": [
        r"\brider(?:y|a|em|ze|ow|ami)? ogrodow\w*\b",
        r"\brider(?:y|a|em|ze|ow|ami)? koszac\w*\b",
    ],
    "Traktory ogrodowe": [
        r"\btraktor(?:y|a|em|ze|ow|ami)? ogrodow\w*\b",
        r"\btraktork(?:i|a|ow|iem|iemu|ami)? ogrodow\w*\b",
    ],
    "Wertykulatory, aeratory i glebogryzarki": [
        r"\bwertykulator(?:y|a|em|ze|ow|ami)?\b",
        r"\baerator(?:y|a|em|ze|ow|ami)?\b",
        r"\bglebogryzark(?:a|i|e|ę|ą|ach|ami|om)\b",
    ],
    "Nożyce i rozdrabniacze": [
        r"\bnozyc(?:e|ami|ach)? do zywoplot\w*\b",
        r"\bnozyc(?:e|ami|ach)? do zywoplotu\b",
        r"\brozdrabniacz(?:e|y|a|em|ami|ach)? (?:do )?gal(?:e|ezi|az)i\w*\b",
        r"\brebak(?:i|a|iem|ami|ow)?\b",
    ],
    "Zagęszczarki i ubijaki": [
        r"\b zageszczark(?:a|i|e|ę|ą|ach|ami|om)\b",
        r"\bzageszczark(?:a|i|e|ę|ą|ach|ami|om)\b",
        r"\bubijak(?:i|a|iem|ami|ow)? stopow\w*\b",
        r"\bplyt(?:a|y|e|e|ami) wibracyjn\w*\b",
    ],
    "Przecinarki do betonu i asfaltu": [
        r"\bprzecinark(?:a|i|e|ę|ą|ach|ami|om)\b",
        r"\bprzecinark(?:a|i|e|ę|ą|ach|ami|om) do (?:betonu|asfaltu)\b",
        r"\bprzecinark(?:a|i|e|ę|ą|ach|ami|om) jezdn\w*\b",
    ],
    "Wiertnice i narzędzia budowlane": [
        r"\bwiertnic(?:a|e|y|ę|ą|ach|ami|om)\b",
        r"\bwiertnic(?:a|e|y|ę|ą|ach|ami|om) rdzeniow\w*\b",
        r"\bmlot(?:y|a|em|ach|ami)? wyburzeniow\w*\b",
        r"\bmlot(?:y|a|em|ach|ami)? udarow\w*\b",
        r"\bszlifierk(?:a|i|e|ę|ą|ach|ami|om) katow\w*\b",
        r"\bbruzdownic(?:a|e|y|ę|ą|ach|ami|om)\b",
    ],
    "Agregaty i generatory": [
        r"\bagregat(?:y|u|em|ach|ami|ow)? pradotworcz\w*\b",
        r"\bgenerator(?:y|a|em|ze|ach|ami|ow)?\b",
        r"\bagregat(?:y|u|em|ach|ami|ow)? inwertorow\w*\b",
        r"\bagregat(?:y|u|em|ach|ami|ow)? spawalnicz\w*\b",
    ],
    "Pompy, sprężarki i myjki": [
        r"\bpomp(?:a|y|e|ę|ą|ach|ami|om) (?:do wody|zatapialn\w*|spalinow\w*|glebinow\w*|powierzchniow\w*)\b",
        r"\bmotopomp(?:a|y|e|ę|ą|ach|ami|om)\b",
        r"\bpomp\w* zatapialn\w*\b",
        r"\bsprezark(?:a|i|e|ę|ą|ach|ami|om)\b",
        r"\bkompresor(?:y|a|em|ze|ach|ami|ow)?\b",
        r"\bmyjk(?:a|i|e|ę|ą|ach|ami|om) cisnieniow\w*\b",
    ],
}

COMPILED_CATEGORIES = {
    category: [re.compile(pattern) for pattern in patterns]
    for category, patterns in CATEGORIES.items()
}

PURCHASE_SERVICE_CONTEXT = re.compile(
    r"\b(dostaw\w*|zakup\w*|sprzedaz\w*|nabyci\w*|kupn\w*|"
    r"napraw\w*|serwis\w*|przeglad\w*|konserwac\w*|utrzymani\w*|"
    r"czesci zamienn\w*|material\w* eksploatacyjn\w*)\b"
)

IRRELEVANT_TITLE = re.compile(
    r"\b(paliw\w*|olej opalow\w*|olej opalow\w*|zywnosc\w*|zywieni\w*|"
    r"posilk\w*|catering\w*|sprzatan\w*|utrzymani\w* czystosc\w*|"
    r"fotowoltaik\w*|energia elektr\w*|gaz ziemn\w*|ubezpieczen\w*|"
    r"oprogramowan\w*|licencj\w*|remont\w* budynk\w*|robot\w* budowlan\w*|"
    r"armatur\w*|rur\w*|zawor\w*|kanalizac\w*|wodociag\w*)\b"
)

RENTAL_TITLE = re.compile(
    r"\b(wynajem|wypozyczen\w*|dzierzaw\w*|najem)\b"
)

PRIORITY_BUYERS = re.compile(
    r"\b(pkp|pkp plk|pkp intercity|orlen|energa|pge|enea|port|"
    r"wodociag\w*|gospodark\w* komunaln\w*|zarzad drog\w*|lotnisk\w*)\b"
)


def find_category_matches(text):
    normalized = normalize(text)
    found = []
    for category, patterns in COMPILED_CATEGORIES.items():
        if any(pattern.search(normalized) for pattern in patterns):
            found.append(category)
    return found


def find_contextual_body_matches(body):
    normalized = normalize(body)
    found = []
    for category, patterns in COMPILED_CATEGORIES.items():
        for pattern in patterns:
            for match in pattern.finditer(normalized):
                start = max(0, match.start() - 220)
                end = min(len(normalized), match.end() + 220)
                context = normalized[start:end]
                if PURCHASE_SERVICE_CONTEXT.search(context):
                    found.append(category)
                    break
            if category in found:
                break
    return found


def is_rental_notice(title):
    # Wynajem odrzucamy, gdy jest głównym przedmiotem ogłoszenia (tytuł).
    return bool(RENTAL_TITLE.search(normalize(title)))


def score_notice(notice):
    title = notice.get("orderObject", "")
    body = notice.get("htmlBody", "") or notice.get("description", "")
    title_matches = find_category_matches(title)
    body_matches = find_contextual_body_matches(body)

    if is_rental_notice(title):
        return 0, [], "wykluczono: wynajem w tytule"

    # Dopasowanie w tytule ma pierwszeństwo i nie wymaga dodatkowego kontekstu.
    if title_matches:
        matches = list(dict.fromkeys(title_matches + body_matches))
        score = 7 + min(2, len(title_matches) - 1)
    else:
        # Obcy przedmiot zamówienia blokuje dopasowanie po przypadkowej wzmiance w body.
        if IRRELEVANT_TITLE.search(normalize(title)):
            return 0, [], "wykluczono: obcy przedmiot zamówienia"
        if not body_matches:
            return 0, [], "brak konkretnego sprzętu z kontekstem"
        matches = body_matches
        score = 2

    buyer = normalize(notice.get("organizationName", ""))
    if PRIORITY_BUYERS.search(buyer):
        score += 3

    combined = normalize(title + " " + body)
    if "husqvarna" in combined:
        score += 1
    if re.search(r"\b(serwis|napraw|przeglad|konserwac)\w*\b", combined) and matches:
        score += 2

    return score, matches, "dopasowano"


def get_region_code(notice):
    value = str(notice.get("organizationProvince", "") or "").strip().upper()
    if value in REGION_CODES:
        return value

    # Obsługa odpowiedzi, w których API zwraca nazwę województwa.
    normalized = normalize(value)
    if "pomorsk" in normalized:
        return "PL22"
    if "kujawsko" in normalized or "kujawsko pomorsk" in normalized:
        return "PL04"
    return value


def fetch_notices():
    now = datetime.now(TIMEZONE)
    date_to = now.date()
    date_from = date_to - timedelta(days=DAYS_BACK)

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.isoformat(),
        "PublicationDateTo": date_to.isoformat(),
        "PageSize": PAGE_SIZE,
    }

    headers = {"User-Agent": "LuzikPrzetargiAI/2.6"}
    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=45
    )
    response.raise_for_status()
    data = response.json()

    if isinstance(data, list):
        return data, date_from, date_to

    if isinstance(data, dict):
        for key in ("content", "items", "notices", "data"):
            if isinstance(data.get(key), list):
                return data[key], date_from, date_to

    raise ValueError("Nieoczekiwany format odpowiedzi API BZP.")


def telegram_escape(value):
    value = str(value or "")
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Brak TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID w Secrets."
        )

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        },
        timeout=30,
    )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"Telegram zwrócił błąd: {result}")


def build_message(notice, score, categories):
    title = telegram_escape(notice.get("orderObject", "Brak tytułu"))
    number = telegram_escape(notice.get("noticeNumber", "brak"))
    buyer = telegram_escape(notice.get("organizationName", "Nie podano"))
    city = telegram_escape(notice.get("organizationCity", ""))
    province = telegram_escape(notice.get("organizationProvince", ""))
    pub_date = telegram_escape(notice.get("publicationDate", ""))
    deadline = telegram_escape(notice.get("submittingOffersDate", ""))
    category_text = telegram_escape(", ".join(categories))

    return (
        f"🎯 <b>{title}</b>\n"
        f"📄 Numer: {number}\n"
        f"🏢 Zamawiający: {buyer}\n"
        f"📍 Lokalizacja: {city} {province}\n"
        f"📅 Publikacja: {pub_date}\n"
        f"⏳ Termin składania ofert: {deadline or 'nie podano'}\n"
        f"🧰 Kategoria: {category_text}\n"
        f"⭐ Wynik dopasowania: {score}\n"
    )


def run_filter_tests():
    tests = [
        ("Dostawa kosiarek spalinowych", "", True),
        ("Zakup pilarek łańcuchowych", "", True),
        ("Usługa naprawy kosiarek i podkaszarek", "", True),
        ("Dostawa zagęszczarki płytowej", "", True),
        ("Przegląd agregatów prądotwórczych", "", True),
        ("Dostawa odśnieżarek", "", True),
        ("Dostawa robotów koszących Husqvarna Automower", "", True),
        ("Dostawa pomp zatapialnych do wody", "", True),
        (
            "Dostawa paliw płynnych dla potrzeb gminy",
            "Wykaz sprzętu obejmuje kosiarki",
            False
        ),
        ("Usługi koszenia trawy", "", False),
        ("Wynajem kosiarek spalinowych", "", False),
        (
            "Dostawa armatury hydraulicznej",
            "Pompy i kosiarki wymienione w ogólnym katalogu",
            False
        ),
        (
            "Dostawa żywności",
            "Naprawa kosiarek w innym postępowaniu",
            False
        ),
        ("Zakup narzędzi i urządzeń", "", False),
    ]

    failures = []
    print("\n===== TESTY FILTRA 2.6 =====")

    for title, body, expected in tests:
        notice = {
            "orderObject": title,
            "htmlBody": body,
            "organizationName": ""
        }

        score, categories, _ = score_notice(notice)
        actual = score > 0
        status = "OK" if actual == expected else "BLAD"

        print(
            f"{status} | {title} | "
            f"Dopasowanie: {actual} | "
            f"Kategorie: {', '.join(categories) or '-'}"
        )

        if actual != expected:
            failures.append(title)

    if failures:
        raise AssertionError(
            "Testy filtra nie przeszły: " + "; ".join(failures)
        )

    print(
        f"Wszystkie testy zakończone poprawnie: "
        f"{len(tests)}/{len(tests)}"
    )


def main():
    run_filter_tests()

    print("\n===== LUZIK PRZETARGI AI 2.6 =====")

    notices, date_from, date_to = fetch_notices()

    print(f"Okres: {date_from} - {date_to}")
    print(f"Pobrane ogłoszenia: {len(notices)}")

    regional = [
        n for n in notices
        if get_region_code(n) in REGION_CODES
    ]

    print(f"Regionalne ogłoszenia: {len(regional)}")

    matched = []
    rejected_rentals = 0

    for notice in regional:
        score, categories, reason = score_notice(notice)

        if reason.startswith("wykluczono: wynajem"):
            rejected_rentals += 1

        if score > 0:
            matched.append((score, notice, categories))

    matched.sort(
        key=lambda item: (
            item[0],
            str(item[1].get("publicationDate", ""))
        ),
        reverse=True
    )

    selected = matched[:MAX_RESULTS]

    print(f"Dopasowane: {len(matched)}")
    print(f"Wyświetlane: {len(selected)}")
    print(f"Wykluczone wynajmy: {rejected_rentals}")

    if not selected:
        message = (
            "🤖 <b>LUZIK PRZETARGI AI 2.6</b>\n"
            f"🕒 Raport: "
            f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n\n"
            f"📊 Pobrane ogłoszenia: {len(notices)}\n"
            f"📍 Regionalne ogłoszenia: {len(regional)}\n"
            "🎯 Dopasowane: 0\n"
            "Brak ogłoszeń spełniających aktualne kryteria."
        )

        if BOT_TOKEN and CHAT_ID:
            send_telegram(message)

        print("Brak dopasowań.")
        return

    header = (
        "🤖 <b>LUZIK PRZETARGI AI 2.6</b>\n"
        f"🕒 Raport: "
        f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n\n"
        f"📊 Pobrane ogłoszenia: {len(notices)}\n"
        f"📍 Regionalne ogłoszenia: {len(regional)}\n"
        f"🎯 Dopasowane: {len(matched)}\n"
        f"📨 Wyświetlane: {len(selected)}\n"
        f"🚫 Wykluczone wynajmy: {rejected_rentals}\n\n"
    )

    messages = []
    current = header

    for score, notice, categories in selected:
        block = build_message(notice, score, categories) + "\n"

        if len(current) + len(block) > TELEGRAM_LIMIT:
            messages.append(current)
            current = (
                "🤖 <b>LUZIK PRZETARGI AI 2.6 – ciąg dalszy</b>\n\n"
            )

        current += block

    if current:
        messages.append(current)

    for message in messages:
        if BOT_TOKEN and CHAT_ID:
            send_telegram(message)

    print(
        "Raport przygotowany i wysłany "
        "(jeśli ustawiono sekrety Telegrama)."
    )


if __name__ == "__main__":
    main()
