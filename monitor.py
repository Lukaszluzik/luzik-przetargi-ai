
import os
import re
import html
import time
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.9
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

DAYS_BACK = 7
MAX_RESULTS = 10
TELEGRAM_LIMIT = 3500

REGION_CODES = {"PL22", "PL04"}
TIMEZONE = ZoneInfo("Europe/Warsaw")

USER_AGENT = "LuzikPrzetargiAI/2.9"
REQUEST_GAP_SECONDS = 2.1
REQUEST_TIMEOUT = 45

PAGE_SIZE = (
    500
    if datetime.now(TIMEZONE).date() < datetime(2027, 1, 11).date()
    else 100
)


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
        flags=re.I | re.S,
    )

    value = re.sub(
        r"<style\b[^>]*>.*?</style>",
        " ",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(
        r"</?(?:p|div|tr|td|th|li|br|h[1-6]|section|article|table)\b[^>]*>",
        "\n",
        value,
        flags=re.I,
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"[^a-z0-9\n]+", " ", value)

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in value.splitlines()
    ]

    return "\n".join(line for line in lines if line)


# ============================================================
# KATEGORIE SPRZĘTU
# ============================================================

CATEGORIES = (
    (
        "Roboty koszące Husqvarna Automower",
        r"\bautomower\b|\brobot(?:y|a|ow|em|om|ach)? kosz\w*|\brobot(?:y|a|ow|em|om|ach)? do koszenia\b",
    ),
    (
        "Kosiarki",
        r"\bkosiark\w*\b|\bkosiarek\b",
    ),
    (
        "Kosy i podkaszarki",
        r"\bkos(?:a|y|e|om|ami) spalinow\w*\b|\bpodkaszark\w*\b|\bwykaszark\w*\b",
    ),
    (
        "Pilarki łańcuchowe",
        r"\bpilark\w*\b|\bpilarek\b|\bpil(?:a|y) lancuchow\w*\b|\bpil(?:a|y) do drewna\b",
    ),
    (
        "Dmuchawy i odkurzacze do liści",
        r"\bdmuchaw\w*\b|\bodkurzacz\w* do lisci\b|\bodkurzacz\w* ogrodow\w*\b",
    ),
    (
        "Odśnieżarki",
        r"\bodsniezark(?:a|i|e|ach|ami|om)\b|\bodsniezarek\b",
    ),
    (
        "Ridery ogrodowe",
        r"\brider\w* ogrodow\w*\b|\brider\w* koszac\w*\b",
    ),
    (
        "Traktory ogrodowe",
        r"\btraktor\w* ogrodow\w*\b|\btraktork\w* ogrodow\w*\b",
    ),
    (
        "Wertykulatory, aeratory i glebogryzarki",
        r"\bwertykulator\w*\b|\baerator\w*\b|\bglebogryzark\w*\b",
    ),
    (
        "Nożyce i rozdrabniacze",
        r"\bnozyc\w* do zywoplot\w*\b|\brozdrabniacz\w* do gal\w*\b|\brozdrabniacz\w* gal\w*\b|\brebak\w*\b",
    ),
    (
        "Zagęszczarki i ubijaki",
        r"\bzageszczark\w*\b|\bubijak\w* stopow\w*\b|\bplyt\w* wibracyjn\w*\b",
    ),
    (
        "Przecinarki do betonu i asfaltu",
        r"\bprzecinark\w*\b",
    ),
    (
        "Wiertnice i narzędzia budowlane",
        r"\bwiertnic\w*\b|\bmlot\w* wyburzeniow\w*\b|\bmlot\w* udarow\w*\b|\bszlifierk\w* katow\w*\b|\bbruzdownic\w*\b",
    ),
    (
        "Agregaty i generatory",
        r"\bagregat\w* pradotworcz\w*\b|\bagregat\w* inwertorow\w*\b|\bagregat\w* spawalnicz\w*\b|\bgenerator\w* pradotworcz\w*\b|\bgenerator\w* spalinow\w*\b",
    ),
    (
        "Pompy, sprężarki i myjki",
        r"\bmotopomp\w*\b|\bpomp\w* zatapialn\w*\b|\bpomp\w* do wody\b|\bpomp\w* spalinow\w*\b|\bpomp\w* glebinow\w*\b|\bsprezark\w*\b|\bkompresor\w*\b|\bmyj\w* cisnieniow\w*\b",
    ),
    (
        "Części zamienne do sprzętu",
        r"\bczesci zamienn\w*\b|\bczesci eksploatacyjn\w*\b",
    ),
)

COMPILED_CATEGORIES = tuple(
    (name, re.compile(pattern))
    for name, pattern in CATEGORIES
)


# ============================================================
# KONTEKST ZAKUPU I USŁUG
# ============================================================

PURCHASE_CONTEXT = re.compile(
    r"\b(dostaw\w*|zakup\w*|sprzedaz\w*|nabyci\w*|kupn\w*|wyposazeni\w*|"
    r"napraw\w*|serwis\w*|przeglad\w*|konserwac\w*|wymian\w*|"
    r"czesci zamienn\w*|material\w* eksploatacyjn\w*)\b"
)

RENTAL_CONTEXT = re.compile(
    r"\b(wynajem|wynajm\w*|wypozycz\w*|dzierzaw\w*|najem\w*)\b"
)

IRRELEVANT_TITLE = re.compile(
    r"\b(paliw\w*|olej opalow\w*|zywnosc\w*|zywieni\w*|posilk\w*|catering\w*|"
    r"sprzatan\w*|fotowoltaik\w*|energia elektr\w*|gaz ziemn\w*|ubezpieczen\w*|"
    r"oprogramowan\w*|licencj\w*|armatur\w*|rur\w*|zawor\w*|kanalizac\w*|wodociag\w*)\b"
)

PRIORITY_BUYERS = re.compile(
    r"\b(pkp|orlen|energa|pge|enea|port|wodociag\w*|"
    r"gospodark\w* komunaln\w*|zarzad drog\w*|lotnisk\w*)\b"
)

TEXT_FIELD_HINTS = (
    "htmlbody",
    "description",
    "additionalinformation",
    "orderobject",
    "objectdescription",
    "noticecontent",
    "noticebody",
    "details",
    "subject",
    "requirement",
    "scope",
    "itemdescription",
    "proceduredescription",
)


# ============================================================
# ANALIZA TEKSTU
# ============================================================

def find_category_matches(text):
    normalized = normalize(text)

    return [
        name
        for name, pattern in COMPILED_CATEGORIES
        if pattern.search(normalized)
    ]


def collect_text_fields(value, parent_key=""):
    collected = []

    if isinstance(value, dict):
        for key, child in value.items():

            key_norm = normalize(key).replace(" ", "")

            hinted = any(
                hint in key_norm
                for hint in TEXT_FIELD_HINTS
            )

            if isinstance(child, (dict, list)):
                collected.extend(
                    collect_text_fields(
                        child,
                        key_norm if hinted else parent_key,
                    )
                )

            elif isinstance(child, str):
                if (
                    hinted
                    or any(
                        hint in parent_key
                        for hint in TEXT_FIELD_HINTS
                    )
                ):
                    if child.strip():
                        collected.append(child)

    elif isinstance(value, list):
        for child in value:
            collected.extend(
                collect_text_fields(child, parent_key)
            )

    return collected


def get_notice_body(notice):
    parts = []

    for key in (
        "htmlBody",
        "description",
        "additionalInformation",
        "orderDescription",
        "noticeDescription",
    ):
        value = notice.get(key)

        if isinstance(value, str) and value.strip():
            parts.append(value)

    parts.extend(collect_text_fields(notice))

    return "\n".join(
        dict.fromkeys(part for part in parts if part)
    )


def find_contextual_body_matches(body):
    """
    Szuka kategorii w całym opisie.
    Kontekst zakupu lub serwisu może znajdować się
    w innej sekcji dokumentu.
    """

    normalized = normalize(body)

    if not normalized:
        return []

    context_positions = [
        match.start()
        for match in PURCHASE_CONTEXT.finditer(normalized)
    ]

    found = []

    for name, pattern in COMPILED_CATEGORIES:

        occurrences = list(pattern.finditer(normalized))

        if not occurrences:
            continue

        if any(
            any(
                abs(position - match.start()) <= 5000
                for position in context_positions
            )
            for match in occurrences
        ):
            found.append(name)

    return found


# ============================================================
# OCENA OGŁOSZENIA
# ============================================================

def is_rental_notice(title, body=""):

    normalized_title = normalize(title)
    normalized_body = normalize(body)

    if RENTAL_CONTEXT.search(normalized_title):
        return True

    if (
        RENTAL_CONTEXT.search(normalized_body)
        and not PURCHASE_CONTEXT.search(normalized_body)
    ):
        return True

    return False


def score_notice(notice):

    title = notice.get("orderObject", "") or ""
    body = get_notice_body(notice)

    title_matches = find_category_matches(title)
    body_matches = find_contextual_body_matches(body)

    if is_rental_notice(title, body):
        return 0, [], "wykluczono: wynajem"

    if title_matches:

        matches = list(
            dict.fromkeys(title_matches + body_matches)
        )

        score = 7 + min(2, len(title_matches) - 1)

    else:

        if IRRELEVANT_TITLE.search(normalize(title)):
            return (
                0,
                [],
                "wykluczono: obcy przedmiot zamowienia",
            )

        if not body_matches:
            return (
                0,
                [],
                "brak konkretnego sprzetu i kontekstu",
            )

        matches = body_matches
        score = 3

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
        combined,
    ):
        score += 2

    return score, matches, "dopasowano"


# ============================================================
# WOJEWÓDZTWA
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
# API BZP
# ============================================================

def extract_notice_list(data):

    if isinstance(data, list):
        return data

    if isinstance(data, dict):

        for key in (
            "content",
            "items",
            "notices",
            "data",
            "results",
        ):
            if isinstance(data.get(key), list):
                return data[key]

    raise ValueError(
        "Nieoczekiwany format odpowiedzi API BZP."
    )


def fetch_one_day(session, day):

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": day.isoformat(),
        "PublicationDateTo": day.isoformat(),
        "PageSize": PAGE_SIZE,
    }

    last_error = None

    for attempt in range(3):

        try:

            response = session.get(
                API_URL,
                params=params,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
                timeout=REQUEST_TIMEOUT,
            )

            if response.status_code in (403, 429):

                raise requests.HTTPError(
                    f"HTTP {response.status_code} - "
                    "mozliwe ograniczenie liczby zapytan",
                    response=response,
                )

            response.raise_for_status()

            return extract_notice_list(response.json())

        except (requests.RequestException, ValueError) as exc:

            last_error = exc

            if attempt < 2:
                time.sleep(8 * (attempt + 1))

    raise RuntimeError(
        f"Nie udalo sie pobrac ogloszen za {day}: {last_error}"
    )


def fetch_notices():

    today = datetime.now(TIMEZONE).date()

    date_from = today - timedelta(days=DAYS_BACK)

    session = requests.Session()

    all_notices = []
    saturated_days = []
    errors = []

    days = [
        date_from + timedelta(days=i)
        for i in range((today - date_from).days + 1)
    ]

    print(
        f"Pobieranie BZP dzien po dniu. "
        f"Limit na dzien: {PAGE_SIZE}."
    )

    for index, day in enumerate(days):

        try:

            day_notices = fetch_one_day(session, day)

            all_notices.extend(day_notices)

            print(
                f"  {day}: {len(day_notices)} ogloszen"
            )

            if len(day_notices) >= PAGE_SIZE:
                saturated_days.append(day.isoformat())

        except Exception as exc:

            errors.append(f"{day}: {exc}")

            print(f"  BLAD {day}: {exc}")

        if index < len(days) - 1:
            time.sleep(REQUEST_GAP_SECONDS)

    unique = {}

    for index, notice in enumerate(all_notices):

        key = (
            notice.get("noticeNumber")
            or notice.get("bzpNumber")
            or notice.get("tenderId")
            or f"bez-id-{index}"
        )

        unique[str(key)] = notice

    metadata = {
        "saturated_days": saturated_days,
        "errors": errors,
        "days_requested": len(days),
        "page_size": PAGE_SIZE,
    }

    return (
        list(unique.values()),
        date_from,
        today,
        metadata,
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
            "Brak TELEGRAM_BOT_TOKEN lub TELEGRAM_CHAT_ID "
            "w GitHub Secrets."
        )

    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=30,
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram zwrocil blad: {result}"
        )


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

    tender_id = notice.get("tenderId")

    link_line = (
        f"\n🔎 ID postepowania: "
        f"{telegram_escape(tender_id)}"
        if tender_id
        else ""
    )

    return (
        f"🎯 <b>{title}</b>\n"
        f"📄 Numer: {number}\n"
        f"🏢 Zamawiajacy: {buyer}\n"
        f"📍 Lokalizacja: {city} {province}\n"
        f"📅 Publikacja: {published}\n"
        f"⏳ Termin skladania ofert: {deadline}\n"
        f"🧰 Kategoria: {category_text}\n"
        f"⭐ Wynik dopasowania: {score}"
        f"{link_line}\n"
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

        ("Dostawa odsniezarek", "", True),

        ("Dostawa robotow koszacych Husqvarna Automower", "", True),

        ("Dostawa pomp zatapialnych do wody", "", True),

        ("Dostawa odsniezarki", "", True),

        ("Zakup nozyc do zywoplotu", "", True),

        ("Naprawa myjek cisnieniowych", "", True),

        ("Dostawa czesci zamiennych do kosiarek", "", True),

        (
            "Dostawa paliw plynnych dla gminy",
            "W wykazie sprzetu wspomniano kosiarki.",
            False,
        ),

        ("Uslugi koszenia trawy", "", False),

        ("Wynajem kosiarek spalinowych", "", False),

        (
            "Dostawa armatury hydraulicznej",
            "Pompy wspomniane w wykazie katalogowym.",
            False,
        ),

        (
            "Dostawa zywnosci",
            "Naprawa kosiarek w innym postepowaniu.",
            False,
        ),

        ("Zakup narzedzi i urzadzen", "", False),

        (
            "Remont drogi gminnej",
            "Wymagania dla wykonawcy: przecinarki do betonu i asfaltu.",
            False,
        ),

        (
            "Dostawa paliw",
            "Dostawa kosiarek spalinowych dla jednostki.",
            False,
        ),

        (
            "Zakup sprzetu",
            "Przedmiot zamowienia: dostawa kosiarek spalinowych. "
            "Warunki realizacji: termin i miejsce dostawy.",
            True,
        ),
    )

    failures = []

    print("\n===== TESTY FILTRA 2.9 =====")

    for title, body, expected in tests:

        notice = {
            "orderObject": title,
            "htmlBody": body,
            "organizationName": "",
        }

        score, categories, reason = score_notice(notice)

        actual = score > 0

        status = (
            "OK"
            if actual == expected
            else "BLAD"
        )

        print(
            f"{status} | {title} | "
            f"Dopasowanie: {actual} | {reason}"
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
# DIAGNOSTYKA
# ============================================================

def print_diagnostics(regional):

    print("\n===== DIAGNOSTYKA OGLOSZEN REGIONALNYCH =====")

    for index, notice in enumerate(regional, 1):

        title = notice.get("orderObject", "")
        body = get_notice_body(notice)

        score, categories, reason = score_notice(notice)

        print(f"\n{index}. {title}")

        print(
            f"   Numer: "
            f"{notice.get('noticeNumber', 'brak')}"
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
            "   Sprzet w tytule: "
            + (
                ", ".join(find_category_matches(title))
                or "brak"
            )
        )

        print(
            "   Sprzet w tresci: "
            + (
                ", ".join(find_category_matches(body))
                or "brak"
            )
        )

        print(
            f"   Decyzja filtra: {reason}; "
            f"kategorie: {', '.join(categories) or '-'}; "
            f"wynik: {score}"
        )

        print(
            f"   Dlugosc opisu: {len(body)} znakow"
        )


# ============================================================
# GŁÓWNY PROGRAM
# ============================================================

def main():

    run_filter_tests()

    print("\n===== LUZIK PRZETARGI AI 2.9 =====")

    notices, date_from, date_to, metadata = fetch_notices()

    print(f"Okres: {date_from} - {date_to}")

    print(
        f"Pobrane ogloszenia po deduplikacji: "
        f"{len(notices)}"
    )

    print(
        f"Wykonane zapytania dzienne: "
        f"{metadata['days_requested']}"
    )

    if metadata["saturated_days"]:

        print(
            "UWAGA: limit rekordow osiagniety w dniach: "
            + ", ".join(metadata["saturated_days"])
        )

    if metadata["errors"]:

        print("UWAGA: bledy pobierania:")

        for error in metadata["errors"]:
            print(" - " + error)

    regional = [
        notice
        for notice in notices
        if get_region_code(notice) in REGION_CODES
    ]

    print(
        f"Regionalne ogloszenia: {len(regional)}"
    )

    print_diagnostics(regional)

    matched = []
    rejected_rentals = 0

    for notice in regional:

        score, categories, reason = score_notice(notice)

        if reason.startswith("wykluczono: wynajem"):
            rejected_rentals += 1

        if score > 0:
            matched.append(
                (score, notice, categories)
            )

    matched.sort(
        key=lambda item: (
            item[0],
            str(item[1].get("publicationDate", "")),
        ),
        reverse=True,
    )

    selected = matched[:MAX_RESULTS]

    print(f"\nDopasowane: {len(matched)}")

    print(f"Wyswietlane: {len(selected)}")

    print(f"Wykluczone wynajmy: {rejected_rentals}")

    warnings = []

    if metadata["saturated_days"]:

        warnings.append(
            "⚠️ Limit API osiagniety w dniach: "
            + ", ".join(metadata["saturated_days"])
        )

    if metadata["errors"]:

        warnings.append(
            f"⚠️ Nieudane pobrania dni: "
            f"{len(metadata['errors'])}"
        )

    header = (
        "🤖 <b>LUZIK PRZETARGI AI 2.9</b>\n"
        f"🕒 Raport: "
        f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n\n"
        f"📊 Pobrane ogloszenia: {len(notices)}\n"
        f"📍 Regionalne ogloszenia: {len(regional)}\n"
        f"🎯 Dopasowane: {len(matched)}\n"
        f"📨 Wyswietlane: {len(selected)}\n"
        f"🚫 Wykluczone wynajmy: {rejected_rentals}\n"
    )

    if warnings:

        header += (
            "\n"
            + "\n".join(
                telegram_escape(item)
                for item in warnings
            )
            + "\n"
        )

    header += "\n"

    messages = []
    current = header

    if selected:

        for score, notice, categories in selected:

            block = (
                build_message(notice, score, categories)
                + "\n"
            )

            if len(current) + len(block) > TELEGRAM_LIMIT:

                messages.append(current)

                current = (
                    "🤖 <b>LUZIK PRZETARGI AI 2.9 "
                    "– ciag dalszy</b>\n\n"
                )

            current += block

    else:

        current += (
            "Brak ogloszen spelniajacych kryteria.\n"
        )

    if current:
        messages.append(current)

    if BOT_TOKEN and CHAT_ID:

        for message in messages:
            send_telegram(message)

        print("Raport wyslany do Telegrama.")

    else:

        print(
            "Brak sekretow Telegrama - "
            "raport nie zostal wyslany."
        )


if __name__ == "__main__":
    main()
