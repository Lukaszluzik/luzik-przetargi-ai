
import os
import re
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.7
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

PAGE_SIZE = 500
DAYS_BACK = 7
MAX_RESULTS = 10
TELEGRAM_LIMIT = 3500

REGION_CODES = {"PL22", "PL04"}
TIMEZONE = ZoneInfo("Europe/Warsaw")


# ============================================================
# NORMALIZACJA TEKSTU
# ============================================================

def normalize(value):
    value = html.unescape(str(value or ""))
    value = value.replace("ł", "l").replace("Ł", "l").lower()

    replacements = {
        "ą": "a",
        "ć": "c",
        "ę": "e",
        "ń": "n",
        "ó": "o",
        "ś": "s",
        "ź": "z",
        "ż": "z",
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    value = re.sub(
        r"<script\b[^>]*>.*?</script>",
        " ",
        value,
        flags=re.I | re.S
    )

    value = re.sub(
        r"<style\b[^>]*>.*?</style>",
        " ",
        value,
        flags=re.I | re.S
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)

    return re.sub(r"\s+", " ", value).strip()


# ============================================================
# KATEGORIE SPRZETU
# ============================================================

CATEGORIES = (
    (
        "Roboty koszace Husqvarna Automower",
        r"\bautomower\b|"
        r"\brobot\w* kosz\w*|"
        r"\brobot\w* do koszenia\b"
    ),

    (
        "Kosiarki",
        r"\bkosiark(?:a|i|e|ach|ami|om)\b|"
        r"\bkosiarek\b"
    ),

    (
        "Kosy i podkaszarki",
        r"\bkos(?:a|y|e|om|ami) spalinow\w*\b|"
        r"\bpodkaszark(?:a|i|e|ach|ami|om)\b|"
        r"\bpodkaszarek\b|"
        r"\bwykaszark\w*\b"
    ),

    (
        "Pilarki lancuchowe",
        r"\bpilark(?:a|i|e|ach|ami|om)\b|"
        r"\bpilarek\b|"
        r"\bpil(?:a|y) lancuchow\w*\b|"
        r"\bpil(?:a|y) do drewna\b"
    ),

    (
        "Dmuchawy i odkurzacze do lisci",
        r"\bdmuchaw\w*\b|"
        r"\bodkurzacz\w* do lisci\b|"
        r"\bodkurzacz\w* ogrodow\w*\b"
    ),

    (
        "Odsniezarki",
        r"\bodsniez(?:ark\w*|arek|arce)\b"
    ),

    (
        "Ridery ogrodowe",
        r"\brider\w* ogrodow\w*\b|"
        r"\brider\w* koszac\w*\b"
    ),

    (
        "Traktory ogrodowe",
        r"\btraktor\w* ogrodow\w*\b|"
        r"\btraktork\w* ogrodow\w*\b"
    ),

    (
        "Wertykulatory, aeratory i glebogryzarki",
        r"\bwertykulator\w*\b|"
        r"\baerator\w*\b|"
        r"\bglebogryzark\w*\b"
    ),

    (
        "Nozyce i rozdrabniacze",
        r"\bnozyc\w* do zywoplot\w*\b|"
        r"\brozdrabniacz\w* do gal\w*\b|"
        r"\brozdrabniacz\w* gal\w*\b|"
        r"\brebak\w*\b"
    ),

    (
        "Zageszczarki i ubijaki",
        r"\bzageszczark\w*\b|"
        r"\bubijak\w* stopow\w*\b|"
        r"\bplyt\w* wibracyjn\w*\b"
    ),

    (
        "Przecinarki do betonu i asfaltu",
        r"\bprzecinark\w*\b"
    ),

    (
        "Wiertnice i narzedzia budowlane",
        r"\bwiertnic\w*\b|"
        r"\bmlot\w* wyburzeniow\w*\b|"
        r"\bmlot\w* udarow\w*\b|"
        r"\bszlifierk\w* katow\w*\b|"
        r"\bbruzdownic\w*\b"
    ),

    (
        "Agregaty i generatory",
        r"\bagregat\w* pradotworcz\w*\b|"
        r"\bagregat\w* inwertorow\w*\b|"
        r"\bagregat\w* spawalnicz\w*\b|"
        r"\bgenerator\w* pradotworcz\w*\b|"
        r"\bgenerator\w* spalinow\w*\b"
    ),

    (
        "Pompy, sprezarki i myjki",
        r"\bmotopomp\w*\b|"
        r"\bpomp\w* zatapialn\w*\b|"
        r"\bpomp\w* do wody\b|"
        r"\bpomp\w* spalinow\w*\b|"
        r"\bpomp\w* glebinow\w*\b|"
        r"\bsprezark\w*\b|"
        r"\bkompresor\w*\b|"
        r"\bmyjk\w* cisnieniow\w*\b"
    ),
)

COMPILED_CATEGORIES = tuple(
    (name, re.compile(pattern))
    for name, pattern in CATEGORIES
)


# ============================================================
# KONTEKST ZAKUPU I SERWISU
# ============================================================

PURCHASE_SERVICE_CONTEXT = re.compile(
    r"\b(dostaw\w*|zakup\w*|sprzedaz\w*|nabyci\w*|kupn\w*|"
    r"napraw\w*|serwis\w*|przeglad\w*|konserwac\w*|"
    r"czesci zamienn\w*|material\w* eksploatacyjn\w*)\b"
)


# ============================================================
# WYKLUCZENIA
# ============================================================

IRRELEVANT_TITLE = re.compile(
    r"\b(paliw\w*|olej opalow\w*|zywnosc\w*|zywieni\w*|"
    r"posilk\w*|catering\w*|sprzatan\w*|fotowoltaik\w*|"
    r"energia elektr\w*|gaz ziemn\w*|ubezpieczen\w*|"
    r"oprogramowan\w*|licencj\w*|armatur\w*|rur\w*|"
    r"zawor\w*|kanalizac\w*|wodociag\w*)\b"
)

RENTAL_TITLE = re.compile(
    r"\b(wynajem|wypozyczen\w*|dzierzaw\w*|najem)\b"
)

PRIORITY_BUYERS = re.compile(
    r"\b(pkp|orlen|energa|pge|enea|port|wodociag\w*|"
    r"gospodark\w* komunaln\w*|zarzad drog\w*|lotnisk\w*)\b"
)


# ============================================================
# WYKRYWANIE SPRZETU
# ============================================================

def find_category_matches(text):
    normalized = normalize(text)

    return [
        name
        for name, pattern in COMPILED_CATEGORIES
        if pattern.search(normalized)
    ]


def find_contextual_body_matches(body):
    normalized = normalize(body)
    found = []

    for name, pattern in COMPILED_CATEGORIES:
        for match in pattern.finditer(normalized):

            left = max(0, match.start() - 220)
            right = min(len(normalized), match.end() + 220)

            context = normalized[left:right]

            if PURCHASE_SERVICE_CONTEXT.search(context):
                found.append(name)
                break

    return found


# ============================================================
# OCENA OGLOSZENIA
# ============================================================

def is_rental_notice(title):
    return bool(RENTAL_TITLE.search(normalize(title)))


def score_notice(notice):

    title = notice.get("orderObject", "")

    body = (
        notice.get("htmlBody", "")
        or notice.get("description", "")
    )

    title_matches = find_category_matches(title)
    body_matches = find_contextual_body_matches(body)

    if is_rental_notice(title):
        return 0, [], "wykluczono: wynajem w tytule"

    if title_matches:

        matches = list(
            dict.fromkeys(title_matches + body_matches)
        )

        score = 7 + min(2, len(title_matches) - 1)

    else:

        if IRRELEVANT_TITLE.search(normalize(title)):
            return 0, [], "wykluczono: obcy przedmiot zamowienia"

        if not body_matches:
            return 0, [], "brak konkretnego sprzetu z kontekstem"

        matches = body_matches
        score = 2

    buyer = normalize(
        notice.get("organizationName", "")
    )

    combined = normalize(title + " " + body)

    if PRIORITY_BUYERS.search(buyer):
        score += 3

    if "husqvarna" in combined:
        score += 1

    if re.search(
        r"\b(serwis|napraw|przeglad|konserwac)\w*\b",
        combined
    ):
        score += 2

    return score, matches, "dopasowano"


# ============================================================
# ROZPOZNAWANIE WOJEWODZTWA
# ============================================================

def get_region_code(notice):

    value = str(
        notice.get("organizationProvince", "") or ""
    ).strip().upper()

    if value in REGION_CODES:
        return value

    normalized = normalize(value)

    if "pomorsk" in normalized:
        return "PL22"

    if "kujawsko" in normalized:
        return "PL04"

    return value


# ============================================================
# POBIERANIE OGLOSZEN Z BZP
# ============================================================

def fetch_notices():

    today = datetime.now(TIMEZONE).date()
    date_from = today - timedelta(days=DAYS_BACK)

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.isoformat(),
        "PublicationDateTo": today.isoformat(),
        "PageSize": PAGE_SIZE,
    }

    headers = {
        "User-Agent": "LuzikPrzetargiAI/2.7"
    }

    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=45
    )

    response.raise_for_status()
    data = response.json()

    if isinstance(data, list):
        return data, date_from, today

    if isinstance(data, dict):
        for key in ("content", "items", "notices", "data"):
            if isinstance(data.get(key), list):
                return data[key], date_from, today

    raise ValueError(
        "Nieoczekiwany format odpowiedzi API BZP."
    )


# ============================================================
# TELEGRAM
# ============================================================

def telegram_escape(value):

    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def send_telegram(message):

    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Brak TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID w GitHub Secrets."
        )

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram zwrocil blad: {result}"
        )


# ============================================================
# BUDOWANIE WIADOMOSCI
# ============================================================

def build_message(notice, score, categories):

    title = telegram_escape(
        notice.get("orderObject", "Brak tytulu")
    )

    number = telegram_escape(
        notice.get("noticeNumber", "brak")
    )

    buyer = telegram_escape(
        notice.get("organizationName", "Nie podano")
    )

    city = telegram_escape(
        notice.get("organizationCity", "")
    )

    province = telegram_escape(
        notice.get("organizationProvince", "")
    )

    published = telegram_escape(
        notice.get("publicationDate", "")
    )

    deadline = telegram_escape(
        notice.get("submittingOffersDate", "nie podano")
    )

    category_text = telegram_escape(
        ", ".join(categories)
    )

    return (
        f"🎯 <b>{title}</b>\n"
        f"📄 Numer: {number}\n"
        f"🏢 Zamawiajacy: {buyer}\n"
        f"📍 Lokalizacja: {city} {province}\n"
        f"📅 Publikacja: {published}\n"
        f"⏳ Termin skladania ofert: {deadline}\n"
        f"🧰 Kategoria: {category_text}\n"
        f"⭐ Wynik dopasowania: {score}\n"
    )


# ============================================================
# TESTY FILTRA
# ============================================================

def run_filter_tests():

    tests = (
        ("Dostawa kosiarek spalinowych", "", True),
        ("Zakup pilarek lancuchowych", "", True),
        ("Usluga naprawy kosiarek i podkaszarek", "", True),
        ("Dostawa zageszczarki plytowej", "", True),
        ("Przeglad agregatow pradotworczych", "", True),

        # Testy roznych odmian slowa odsniezarka
        ("Dostawa odsniezarek", "", True),
        ("Dostawa odsniezarki", "", True),
        ("Zakup odsniezarka", "", True),
        ("Dostawa odsniezarkami", "", True),

        ("Dostawa robotow koszacych Husqvarna Automower", "", True),
        ("Dostawa pomp zatapialnych do wody", "", True),

        (
            "Dostawa paliw plynnych dla gminy",
            "W wykazie sprzetu wspomniano kosiarki.",
            False
        ),

        ("Uslugi koszenia trawy", "", False),
        ("Wynajem kosiarek spalinowych", "", False),

        (
            "Dostawa armatury hydraulicznej",
            "Pompy wspomniane w wykazie katalogowym.",
            False
        ),

        (
            "Dostawa zywnosci",
            "Naprawa kosiarek w innym postepowaniu.",
            False
        ),

        ("Zakup narzedzi i urzadzen", "", False),
    )

    failures = []

    print("\n===== TESTY FILTRA 2.7 =====")

    for title, body, expected in tests:

        notice = {
            "orderObject": title,
            "htmlBody": body,
            "organizationName": ""
        }

        score, categories, reason = score_notice(notice)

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
            "Testy filtra nie przeszly: "
            + "; ".join(failures)
        )

    print(
        f"Wszystkie testy zakonczone poprawnie: "
        f"{len(tests)}/{len(tests)}"
    )


# ============================================================
# DIAGNOSTYKA OGLOSZEN REGIONALNYCH
# ============================================================

def print_diagnostics(regional):

    print(
        "\n===== DIAGNOSTYKA WSZYSTKICH OGLOSZEN REGIONALNYCH ====="
    )

    for index, notice in enumerate(regional, 1):

        title = notice.get("orderObject", "")

        body = (
            notice.get("htmlBody", "")
            or notice.get("description", "")
        )

        title_matches = find_category_matches(title)
        body_matches = find_category_matches(body)
        contextual_matches = find_contextual_body_matches(body)

        print(f"\n{index}. {title}")

        print(
            f"   Numer: {notice.get('noticeNumber', 'brak')}"
        )

        print(
            f"   Zamawiajacy: "
            f"{notice.get('organizationName', 'brak')}"
        )

        print(
            f"   Miasto/wojewodztwo: "
            f"{notice.get('organizationCity', '')} / "
            f"{notice.get('organizationProvince', '')}"
        )

        print(
            f"   Sprzet w tytule: "
            f"{', '.join(title_matches) or 'brak'}"
        )

        print(
            f"   Sprzet w tresci: "
            f"{', '.join(body_matches) or 'brak'}"
        )

        print(
            f"   Sprzet z kontekstem zakupu/serwisu: "
            f"{', '.join(contextual_matches) or 'brak'}"
        )

        print(
            f"   Dlugosc opisu: {len(body)} znakow"
        )


# ============================================================
# GLOWNY PROGRAM
# ============================================================

def main():

    run_filter_tests()

    print(
        "\n===== LUZIK PRZETARGI AI 2.7 ====="
    )

    notices, date_from, date_to = fetch_notices()

    print(f"Okres: {date_from} - {date_to}")
    print(f"Pobrane ogloszenia: {len(notices)}")

    if len(notices) >= PAGE_SIZE:
        print(
            "UWAGA: API zwrocilo limit 500 rekordow. "
            "Wynik moze nie obejmowac wszystkich ogloszen."
        )

    regional = [
        notice
        for notice in notices
        if get_region_code(notice) in REGION_CODES
    ]

    print(f"Regionalne ogloszenia: {len(regional)}")

    print_diagnostics(regional)

    matched = []
    rejected_rentals = 0

    for notice in regional:

        score, categories, reason = score_notice(notice)

        if reason == "wykluczono: wynajem w tytule":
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

    print(f"\nDopasowane: {len(matched)}")
    print(f"Wyswietlane: {len(selected)}")
    print(f"Wykluczone wynajmy: {rejected_rentals}")

    if not selected:

        report = (
            "🤖 <b>LUZIK PRZETARGI AI 2.7</b>\n"
            f"🕒 Raport: "
            f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n\n"
            f"📊 Pobrane ogloszenia: {len(notices)}\n"
            f"📍 Regionalne ogloszenia: {len(regional)}\n"
            "🎯 Dopasowane: 0\n"
            "Brak ogloszen spelniajacych kryteria."
        )

        if BOT_TOKEN and CHAT_ID:
            send_telegram(report)

        print("Brak dopasowan.")
        return

    header = (
        "🤖 <b>LUZIK PRZETARGI AI 2.7</b>\n"
        f"🕒 Raport: "
        f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n\n"
        f"📊 Pobrane ogloszenia: {len(notices)}\n"
        f"📍 Regionalne ogloszenia: {len(regional)}\n"
        f"🎯 Dopasowane: {len(matched)}\n"
        f"📨 Wyswietlane: {len(selected)}\n"
        f"🚫 Wykluczone wynajmy: {rejected_rentals}\n\n"
    )

    messages = []
    current = header

    for score, notice, categories in selected:

        block = (
            build_message(notice, score, categories)
            + "\n"
        )

        if len(current) + len(block) > TELEGRAM_LIMIT:

            messages.append(current)

            current = (
                "🤖 <b>LUZIK PRZETARGI AI 2.7 - ciag dalszy</b>\n\n"
            )

        current += block

    if current:
        messages.append(current)

    if BOT_TOKEN and CHAT_ID:

        for message in messages:
            send_telegram(message)

        print("Raport wyslany do Telegrama.")

    else:

        print(
            "Brak sekretow Telegrama - raport nie zostal wyslany."
        )


# ============================================================
# START PROGRAMU
# ============================================================

if __name__ == "__main__":
    main()
