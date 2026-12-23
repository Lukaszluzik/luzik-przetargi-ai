import os
import re
import html
import time
import math
import json
import hashlib
import requests

from urllib.parse import quote
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


# ============================================================
# LUZIK PRZETARGI AI 2.15
# Automatyczne monitorowanie, pamiec wyslanych ogloszen
# Promien: 150 km od Pruszcza Gdanskiego
# ============================================================

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"
GEOCODING_URL = "https://nominatim.openstreetmap.org/search"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

DAYS_BACK = 7
MAX_RESULTS = 10
TELEGRAM_LIMIT = 3500

CENTER_LAT = 54.2625
CENTER_LON = 18.6362
RADIUS_KM = 150

TIMEZONE = ZoneInfo("Europe/Warsaw")

USER_AGENT = "LuzikPrzetargiAI/2.15"
GEOCODER_USER_AGENT = (
    "LuzikPrzetargiAI/2.15 "
    "(public procurement monitoring)"
)

REQUEST_GAP_SECONDS = 2.1
REQUEST_TIMEOUT = 45

GEOCODING_GAP_SECONDS = 1.1
GEOCODING_TIMEOUT = 20

LAST_GEOCODE_CALL = 0.0

PAGE_SIZE = (
    500
    if datetime.now(TIMEZONE).date()
    < datetime(2027, 1, 11).date()
    else 100
)

CONTEXT_DISTANCE = 220

# Plik jest zapisywany w repozytorium przez GitHub Actions.
SENT_NOTICES_FILE = "sent_notices.json"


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
        flags=re.I | re.S,
    )

    value = re.sub(
        r"<style\b[^>]*>.*?</style>",
        " ",
        value,
        flags=re.I | re.S,
    )

    value = re.sub(
        r"</?(?:p|div|tr|td|th|li|br|h[1-6]|section|article|table|ul|ol)\b[^>]*>",
        "\n",
        value,
        flags=re.I,
    )

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"[^\w\n]+", " ", value, flags=re.UNICODE)

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in value.splitlines()
    ]

    return "\n".join(line for line in lines if line)


def flatten_text(value):
    return re.sub(
        r"\s+",
        " ",
        normalize(value).replace("\n", " "),
    ).strip()


# ============================================================
# KATEGORIE SPRZETU
# ============================================================

CATEGORIES = (
    (
        "Roboty koszace Husqvarna Automower",
        r"\bautomower\b|"
        r"\brobot(?:y|a|ow|em|om|ach)? kosz\w*|"
        r"\brobot(?:y|a|ow|em|om|ach)? do koszenia\b",
    ),

    (
        "Kosiarki",
        r"\b(?:kosiark\w*|kosiarek)\b",
    ),

    (
        "Kosy i podkaszarki",
        r"\bkos(?:a|y|e|om|ami) spalinow\w*\b|"
        r"\bpodkaszark\w*\b|"
        r"\bwykaszark\w*\b",
    ),

    (
        "Pilarki lancuchowe",
        r"\b(?:pilark\w*|pilarek)\b|"
        r"\bpil(?:a|y) lancuchow\w*\b|"
        r"\bpil(?:a|y) do drewna\b",
    ),

    (
        "Dmuchawy i odkurzacze do lisci",
        r"\bdmuchaw\w*\b|"
        r"\bodkurzacz\w* do lisci\b|"
        r"\bodkurzacz\w* ogrodow\w*\b",
    ),

    (
        "Odsniezarki",
        r"\b(?:odsniezark\w*|odsniezarek)\b",
    ),

    (
        "Ridery ogrodowe",
        r"\brider\w* ogrodow\w*\b|"
        r"\brider\w* koszac\w*\b",
    ),

    (
        "Traktory ogrodowe",
        r"\btraktor\w* ogrodow\w*\b|"
        r"\btraktork\w* ogrodow\w*\b",
    ),

    (
        "Wertykulatory, aeratory i glebogryzarki",
        r"\bwertykulator\w*\b|"
        r"\baerator\w*\b|"
        r"\bglebogryzark\w*\b",
    ),

    (
        "Nozyce i rozdrabniacze",
        r"\bnozyc\w* do zywoplot\w*\b|"
        r"\brozdrabniacz\w* do gal\w*\b|"
        r"\brozdrabniacz\w* gal\w*\b|"
        r"\brebak\w*\b",
    ),

    (
        "Zageszczarki i ubijaki",
        r"\bzageszczark\w*\b|"
        r"\bubijak\w* stopow\w*\b|"
        r"\bplyt\w* wibracyjn\w*\b",
    ),

    (
        "Przecinarki do betonu i asfaltu",
        r"\bprzecinark\w* "
        r"(?:do beton\w*|do asfalt\w*|jezdn\w*|spalinow\w*)\b",
    ),

    (
        "Wiertnice i narzedzia budowlane",
        r"\bwiertnic\w*\b|"
        r"\bmlot\w* wyburzeniow\w*\b|"
        r"\bmlot\w* udarow\w*\b|"
        r"\bszlifierk\w* katow\w*\b|"
        r"\bbruzdownic\w*\b",
    ),

    (
        "Agregaty i generatory",
        r"\bagregat\w* pradotworcz\w*\b|"
        r"\bagregat\w* inwertorow\w*\b|"
        r"\bagregat\w* spawalnicz\w*\b|"
        r"\bgenerator\w* pradotworcz\w*\b|"
        r"\bgenerator\w* spalinow\w*\b",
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
        r"\bmyj\w* cisnieniow\w*\b",
    ),
)

COMPILED_CATEGORIES = tuple(
    (name, re.compile(pattern))
    for name, pattern in CATEGORIES
)


# ============================================================
# KONTEKST ZAKUPU I SERWISU
# ============================================================

PURCHASE_CONTEXT = re.compile(
    r"\b(?:"
    r"dostaw\w*|"
    r"zakup\w*|"
    r"sprzedaz\w*|"
    r"nabyci\w*|"
    r"kupn\w*|"
    r"wyposazeni\w*|"
    r"napraw\w*|"
    r"serwis\w*|"
    r"przeglad\w*|"
    r"konserwac\w*|"
    r"wymian\w*|"
    r"czesci zamienn\w*|"
    r"czesci eksploatacyjn\w*|"
    r"material\w* eksploatacyjn\w*|"
    r"przedmiotem zamowienia|"
    r"obejmuje dostaw\w*|"
    r"obejmuje zakup\w*"
    r")\b"
)

RENTAL_CONTEXT = re.compile(
    r"\b(?:wynajem|wynajm\w*|wypozycz\w*|dzierzaw\w*|najem\w*)\b"
)

UNRELATED_REFERENCE = re.compile(
    r"\b(?:w innym postepowaniu|w odrebnym postepowaniu|"
    r"nie dotyczy przedmiotu|przykladowo|dla przykladu|"
    r"wykaz sprzetu|posiadanie przez wykonawce)\b"
)

# Odrzucamy ogloszenia, ktorych przedmiotem jest zakup/dostawa paliw.
# Nie odrzucamy maszyn z silnikiem spalinowym/benzynowym.
FUEL_PRODUCT = re.compile(
    r"\b(?:"
    r"paliw\w*|"
    r"benzyn(?:a|y|e|ie|ą|ami|ę)|"
    r"olej napedow\w*|"
    r"olej opalow\w*|"
    r"lpg|gaz plynny|"
    r"tankowan\w*|"
    r"kart\w* paliwow\w*"
    r")\b"
)

FUEL_TITLE = FUEL_PRODUCT

FUEL_PURCHASE_CONTEXT = re.compile(
    r"\b(?:dostaw\w*|zakup\w*|nabyci\w*|sprzedaz\w*|"
    r"przedmiotem zamowienia|obejmuje|realizacja dostaw)\b"
)


def is_fuel_notice(title, body=""):
    normalized_title = flatten_text(title)
    normalized_body = flatten_text(body)

    # Wzmianka o paliwie w tytule oznacza, ze jest ono przedmiotem postepowania.
    if FUEL_TITLE.search(normalized_title):
        return True

    # W tresci wymagamy bliskiego sasiedztwa slowa zakup/dostawa i paliwa.
    for fuel_match in FUEL_PRODUCT.finditer(normalized_body):
        start = max(0, fuel_match.start() - CONTEXT_DISTANCE)
        end = min(len(normalized_body), fuel_match.end() + CONTEXT_DISTANCE)
        window = normalized_body[start:end]
        if FUEL_PURCHASE_CONTEXT.search(window):
            return True

    return False


IRRELEVANT_TITLE = re.compile(
    r"\b(?:"
    r"paliw\w*|olej opalow\w*|zywnosc\w*|zywieni\w*|"
    r"posilk\w*|catering\w*|sprzatan\w*|fotowoltaik\w*|"
    r"energia elektr\w*|gaz ziemn\w*|ubezpieczen\w*|"
    r"oprogramowan\w*|licencj\w*|armatur\w*|rur\w*|"
    r"zawor\w*|kanalizac\w*|wodociag\w*|wirowk\w*|"
    r"dekantacyj\w*|przeciwpozarow\w*|system\w* pozarow\w*"
    r")\b"
)

PRIORITY_BUYERS = re.compile(
    r"\b(?:pkp|orlen|energa|pge|enea|port|lotnisk\w*)\b"
)

PUBLIC_BUYERS = re.compile(
    r"\b(?:"
    r"gmin\w*|miast\w*|urzad\w*|starost\w*|powiat\w*|"
    r"szkol\w*|przedszkol\w*|bibliotek\w*|szpital\w*|"
    r"osrodek\w*|centrum\w*|dom kultury|zarzad\w* drog\w*|"
    r"zaklad\w* komunaln\w*|wodociag\w*|"
    r"jednostk\w* budzetow\w*|wojewodztw\w*"
    r")\b"
)


# ============================================================
# POLA TEKSTOWE BZP
# ============================================================

TEXT_FIELD_HINTS = (
    "htmlbody",
    "description",
    "additionalinformation",
    "objectdescription",
    "noticecontent",
    "noticebody",
    "details",
    "subject",
    "requirement",
    "scope",
    "itemdescription",
    "proceduredescription",
    "contractdescription",
    "procurementdescription",
    "technicaldescription",
    "attachments",
    "attachment",
    "partdescription",
    "lotdescription",
)


def collect_text_fields(value, parent_key=""):
    collected = []

    if isinstance(value, dict):
        for key, child in value.items():
            key_norm = normalize(key).replace(" ", "")

            hinted = any(
                hint in key_norm
                for hint in TEXT_FIELD_HINTS
            )

            next_parent = key_norm if hinted else parent_key

            if isinstance(child, (dict, list)):
                collected.extend(
                    collect_text_fields(child, next_parent)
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

    direct_fields = (
        "htmlBody",
        "description",
        "additionalInformation",
        "orderDescription",
        "noticeDescription",
        "objectDescription",
        "noticeBody",
        "noticeContent",
        "contractDescription",
    )

    for key in direct_fields:
        value = notice.get(key)

        if isinstance(value, str) and value.strip():
            parts.append(value)

    parts.extend(collect_text_fields(notice))

    return "\n".join(
        dict.fromkeys(
            part for part in parts if part
        )
    )


def get_text_field_diagnostics(notice):
    result = []

    for key, value in notice.items():
        if isinstance(value, str) and value.strip():
            key_norm = normalize(key).replace(" ", "")

            if any(
                hint in key_norm
                for hint in TEXT_FIELD_HINTS
            ):
                result.append((key, len(value)))

    return result


# ============================================================
# WYKRYWANIE KATEGORII
# ============================================================

def find_category_matches(text):
    normalized = normalize(text)

    return [
        name
        for name, pattern in COMPILED_CATEGORIES
        if pattern.search(normalized)
    ]


def find_contextual_body_matches(body):
    normalized = flatten_text(body)

    if not normalized:
        return []

    context_positions = [
        match.start()
        for match in PURCHASE_CONTEXT.finditer(normalized)
    ]

    if not context_positions:
        return []

    found = []

    for name, pattern in COMPILED_CATEGORIES:
        for occurrence in pattern.finditer(normalized):
            start = max(
                0,
                occurrence.start() - CONTEXT_DISTANCE,
            )

            end = min(
                len(normalized),
                occurrence.end() + CONTEXT_DISTANCE,
            )

            local_window = normalized[start:end]

            distance = min(
                abs(position - occurrence.start())
                for position in context_positions
            )

            if (
                distance <= CONTEXT_DISTANCE
                and not UNRELATED_REFERENCE.search(local_window)
            ):
                found.append(name)
                break

    return list(dict.fromkeys(found))


# ============================================================
# WYNAJEM I OCENA OGLOSZENIA
# ============================================================

def is_rental_notice(title, body=""):
    normalized_title = normalize(title)
    normalized_body = flatten_text(body)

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

    if is_fuel_notice(title, body):
        return 0, [], "wykluczono: dostawa lub zakup paliw"

    if is_rental_notice(title, body):
        return 0, [], "wykluczono: wynajem"

    irrelevant_title = bool(
        IRRELEVANT_TITLE.search(normalize(title))
    )

    if title_matches:
        matches = list(
            dict.fromkeys(
                title_matches + body_matches
            )
        )

        score = 7 + min(
            2,
            len(title_matches) - 1,
        )

        reason = "dopasowanie w tytule"

    else:
        if irrelevant_title and not body_matches:
            return (
                0,
                [],
                "wykluczono: obcy przedmiot zamowienia",
            )

        if not body_matches:
            return (
                0,
                [],
                "brak sprzetu z lokalnym kontekstem zakupu/serwisu",
            )

        matches = body_matches
        score = 3
        reason = "dopasowanie w tresci"

    buyer = normalize(
        notice.get("organizationName", "")
    )

    combined = normalize(
        title + " " + body
    )

    if PRIORITY_BUYERS.search(buyer):
        score += 3

    if PUBLIC_BUYERS.search(buyer):
        score += 2

    if "husqvarna" in combined:
        score += 1

    if re.search(
        r"\b(?:serwis|napraw|przeglad|konserwac)\w*\b",
        combined,
    ):
        score += 2

    return score, matches, reason


# ============================================================
# LINKI DO OGLOSZEN BZP
# ============================================================

def get_notice_url(notice):
    """
    Tworzy bezposredni link do szczegolow ogloszenia BZP.
    Podstawą linku jest numer ogloszenia, np.
    2026/BZP 00462175/01.
    """

    notice_number = str(
        notice.get("noticeNumber", "") or ""
    ).strip()

    if not notice_number:
        notice_number = str(
            notice.get("bzpNumber", "") or ""
        ).strip()

    if notice_number:
        encoded_number = quote(
            notice_number,
            safe="",
        )

        return (
            "https://ezamowienia.gov.pl/"
            "mo-client-board/bzp/notice-details/"
            + encoded_number
        )

    # Brak numeru ogloszenia - bezpieczny fallback.
    return "https://ezamowienia.gov.pl/"


# ============================================================
# GEOLOKALIZACJA
# ============================================================

def get_province_value(notice):
    return str(
        notice.get("organizationProvince", "") or ""
    ).strip()


def is_candidate_province(value):
    raw = value.strip().upper()

    if raw in {"PL22", "PL28", "PL04"}:
        return True

    normalized = normalize(value)

    return any(
        name in normalized
        for name in (
            "pomorsk",
            "warminsko mazursk",
            "kujawsko pomorsk",
        )
    )


def haversine_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2)
        * math.sin(delta_lambda / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    return 2 * earth_radius * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a),
    )


def geocode_city(session, city, province, cache):
    global LAST_GEOCODE_CALL

    city = str(city or "").strip()
    province = str(province or "").strip()

    if not city:
        return None

    cache_key = normalize(
        city + "|" + province
    )

    if cache_key in cache:
        return cache[cache_key]

    province_names = {
        "PL22": "wojewodztwo pomorskie",
        "PL28": "wojewodztwo warminsko mazurskie",
        "PL04": "wojewodztwo kujawsko pomorskie",
    }

    province_label = province_names.get(
        province.upper(),
        province,
    )

    queries = []

    if province_label:
        queries.append(
            f"{city}, {province_label}, Polska"
        )

    queries.append(f"{city}, Polska")

    for query in queries:
        try:
            elapsed = (
                time.monotonic() - LAST_GEOCODE_CALL
            )

            if elapsed < GEOCODING_GAP_SECONDS:
                time.sleep(
                    GEOCODING_GAP_SECONDS - elapsed
                )

            LAST_GEOCODE_CALL = time.monotonic()

            response = session.get(
                GEOCODING_URL,
                params={
                    "q": query,
                    "format": "jsonv2",
                    "limit": 1,
                    "countrycodes": "pl",
                },
                headers={
                    "User-Agent": GEOCODER_USER_AGENT,
                },
                timeout=GEOCODING_TIMEOUT,
            )

            response.raise_for_status()
            results = response.json()

            if results:
                result = (
                    float(results[0]["lat"]),
                    float(results[0]["lon"]),
                )

                cache[cache_key] = result
                return result

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
        ) as exc:
            print(
                f"   BLAD geokodowania {city}: {exc}"
            )

    cache[cache_key] = None
    return None


def filter_by_radius(notices):
    candidates = []
    skipped_province = 0

    for notice in notices:
        if is_candidate_province(
            get_province_value(notice)
        ):
            candidates.append(notice)
        else:
            skipped_province += 1

    print(
        f"Ogloszenia z wojewodztw kandydackich: "
        f"{len(candidates)} (poza nimi: {skipped_province})"
    )

    session = requests.Session()
    cache = {}

    included = []
    unknown = []
    outside = 0

    for index, notice in enumerate(candidates, 1):
        city = notice.get("organizationCity", "")
        province = get_province_value(notice)

        coords = geocode_city(
            session,
            city,
            province,
            cache,
        )

        if coords is None:
            unknown.append(notice)

            print(
                f"   NIEUSTALONA LOKALIZACJA: "
                f"{city or 'brak miasta'} / {province}"
            )

            continue

        distance = haversine_km(
            CENTER_LAT,
            CENTER_LON,
            coords[0],
            coords[1],
        )

        if distance <= RADIUS_KM:
            notice["_distance_km"] = round(
                distance,
                1,
            )
            included.append(notice)
        else:
            outside += 1

        if index % 20 == 0:
            print(
                f"   Geokodowanie: {index}/{len(candidates)}; "
                f"w promieniu: {len(included)}"
            )

    print(
        f"Zamawiajacy w promieniu {RADIUS_KM} km: "
        f"{len(included)}"
    )

    print(f"Poza promieniem: {outside}")
    print(f"Nieustalona lokalizacja: {len(unknown)}")

    return included, unknown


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
                    "mozliwe ograniczenie zapytan",
                    response=response,
                )

            response.raise_for_status()

            return extract_notice_list(
                response.json()
            )

        except (
            requests.RequestException,
            ValueError,
        ) as exc:
            last_error = exc

            if attempt < 2:
                time.sleep(8 * (attempt + 1))

    raise RuntimeError(
        f"Nie udalo sie pobrac ogloszen za "
        f"{day}: {last_error}"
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
            day_notices = fetch_one_day(
                session,
                day,
            )

            all_notices.extend(day_notices)

            print(
                f"  {day}: {len(day_notices)} ogloszen"
            )

            if len(day_notices) >= PAGE_SIZE:
                saturated_days.append(
                    day.isoformat()
                )

        except Exception as exc:
            errors.append(
                f"{day}: {exc}"
            )

            print(
                f"  BLAD {day}: {exc}"
            )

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


# ============================================================
# WIADOMOSC Z LINKIEM DO OGLOSZENIA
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

    distance = notice.get("_distance_km")

    distance_line = (
        f"\n📏 Odleglosc od Pruszcza Gdanskiego: "
        f"{distance} km"
        if distance is not None
        else ""
    )

    tender_id = notice.get("tenderId")

    link_line = (
        f"\n🔎 ID postepowania: "
        f"{telegram_escape(tender_id)}"
        if tender_id
        else ""
    )

    notice_url = get_notice_url(notice)

    if notice_url != "https://ezamowienia.gov.pl/":
        direct_link = (
            f'\n\n🔗 <a href="{notice_url}">'
            f'OTWORZ OGLOSZENIE BZP</a>'
        )
    else:
        direct_link = (
            "\n\n🔗 Nie znaleziono numeru ogloszenia "
            "- wyszukaj numer w BZP."
        )

    return (
        f"🎯 <b>{title}</b>\n"
        f"📄 Numer: {number}\n"
        f"🏢 Zamawiajacy: {buyer}\n"
        f"📍 Lokalizacja: {city} {province}"
        f"{distance_line}\n"
        f"📅 Publikacja: {published}\n"
        f"⏳ Termin skladania ofert: {deadline}\n"
        f"🧰 Kategoria: {category_text}\n"
        f"⭐ Wynik dopasowania: {score}"
        f"{link_line}"
        f"{direct_link}\n"
    )


def get_notice_id(notice):
    """Zwraca stabilny identyfikator ogloszenia do blokowania powtorek."""
    for field in ("noticeNumber", "bzpNumber", "tenderId"):
        value = str(notice.get(field) or "").strip()
        if value:
            return value

    # Awaryjny identyfikator, gdy API nie poda numeru.
    fallback = "|".join((
        str(notice.get("orderObject") or ""),
        str(notice.get("organizationName") or ""),
        str(notice.get("publicationDate") or ""),
        str(notice.get("organizationCity") or ""),
    ))
    return "sha256:" + hashlib.sha256(fallback.encode("utf-8")).hexdigest()


def load_sent_notices():
    """Wczytuje historie wyslanych ogloszen z pliku JSON."""
    if not os.path.exists(SENT_NOTICES_FILE):
        return {}

    try:
        with open(SENT_NOTICES_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {str(item): "historyczny wpis" for item in data}

        print("UWAGA: nieznany format historii wyslanych ogloszen.")
        return {}

    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Nie mozna odczytac {SENT_NOTICES_FILE}: {exc}"
        )


def save_sent_notice(notice_id, history):
    """Zapisuje pojedynczy numer dopiero po udanym wyslaniu go na Telegram."""
    history[notice_id] = datetime.now(TIMEZONE).isoformat(timespec="seconds")
    temporary_file = SENT_NOTICES_FILE + ".tmp"

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(history, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")

    os.replace(temporary_file, SENT_NOTICES_FILE)


def send_report_messages(header, selected, sent_history):
    """Wysyla raport i kazde ogloszenie osobno, zapisujac je po sukcesie."""
    if not selected:
        send_telegram(header)
        return 0

    sent_count = 0

    for index, (score, notice, categories) in enumerate(selected):
        block = build_message(notice, score, categories)

        if index == 0:
            message = header + block
        else:
            message = (
                "🤖 <b>LUZIK PRZETARGI AI 2.15 – kolejne nowe ogloszenie</b>\n\n"
                + block
            )

        if len(message) > TELEGRAM_LIMIT:
            message = message[:TELEGRAM_LIMIT - 40] + "\n[Opis skrocony]\n"

        # Najpierw Telegram. Dopiero po sukcesie zapisujemy ID do historii.
        send_telegram(message)
        notice_id = get_notice_id(notice)
        save_sent_notice(notice_id, sent_history)
        sent_count += 1
        print(f"Zapisano wyslane ogloszenie: {notice_id}")

    return sent_count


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

        (
            "Dostawa armatury hydraulicznej, baterii, zaworow i czesci do instalacji",
            "Czesci zamienne i przeglady instalacji.",
            False,
        ),

        (
            "Dostawa wirowki dekantacyjnej",
            "Dostawa urzadzenia technologicznego.",
            False,
        ),

        (
            "Utrzymanie urzadzen i systemow przeciwpozarowych",
            "Przeglad i konserwacja systemow alarmowych.",
            False,
        ),

        (
            "Dostawa czesci zamiennych do sprzetu",
            "Czesci eksploatacyjne do roznych urzadzen.",
            False,
        ),

        ("Zakup czesci do pilarek lancuchowych", "", True),
        ("Dostawa paliwa i kosiarek spalinowych", "", False),

        (
            "Dostawa paliwa",
            "Przedmiot zamowienia obejmuje dostawe kosiarek spalinowych.",
            False,
        ),

        (
            "Dostawa paliwa",
            "Wymagania dla wykonawcy: posiadanie pilarek lancuchowych.",
            False,
        ),
    )

    cross_line_tests = (
        (
            "Zakup sprzetu",
            "Przedmiot zamowienia:\nDostawa\nkosiarek spalinowych dla jednostki.",
            True,
        ),

        (
            "Zakup urzadzen",
            "Przedmiot zamowienia:\nDostawa\nagregatow pradotworczych.",
            True,
        ),

        (
            "Remont drogi",
            "Wymagania dla wykonawcy:\nposiadanie przecinarek do betonu.",
            False,
        ),
    )

    failures = []

    print("\n===== TESTY FILTRA 2.15 =====")

    for title, body, expected in tests:
        notice = {
            "orderObject": title,
            "htmlBody": body,
            "organizationName": "",
        }

        score, categories, reason = score_notice(notice)
        actual = score > 0

        status = "OK" if actual == expected else "BLAD"

        print(
            f"{status} | {title} | "
            f"Dopasowanie: {actual} | {reason}"
        )

        if actual != expected:
            failures.append(title)

    print("\n===== TESTY SASIEDNICH LINII =====")

    for title, body, expected in cross_line_tests:
        notice = {
            "orderObject": title,
            "htmlBody": body,
            "organizationName": "",
        }

        score, categories, reason = score_notice(notice)
        actual = score > 0

        status = "OK" if actual == expected else "BLAD"

        print(
            f"{status} | {title} | "
            f"Dopasowanie: {actual} | {reason}"
        )

        if actual != expected:
            failures.append(
                "Test sasiednich linii: " + title
            )

    distance_tests = (
        ((54.2625, 18.6362), True),
        ((54.3520, 18.6466), True),
        ((52.4064, 16.9252), False),
    )

    print("\n===== TESTY GEOGRAFICZNE =====")

    for coords, expected_inside in distance_tests:
        distance = haversine_km(
            CENTER_LAT,
            CENTER_LON,
            coords[0],
            coords[1],
        )

        actual_inside = distance <= RADIUS_KM

        status = (
            "OK"
            if actual_inside == expected_inside
            else "BLAD"
        )

        print(
            f"{status} | {coords} | "
            f"{distance:.1f} km | "
            f"W promieniu: {actual_inside}"
        )

        if actual_inside != expected_inside:
            failures.append(
                f"Test odleglosci: {coords}"
            )

    # Test bezposredniego linku BZP
    print("\n===== TESTY LINKOW BZP =====")

    link_tests = (
        (
            "2026/BZP 00462175/01",
            "https://ezamowienia.gov.pl/"
            "mo-client-board/bzp/notice-details/"
            "2026%2FBZP%2000462175%2F01",
        ),
        (
            "2026/BZP 00604303/01",
            "https://ezamowienia.gov.pl/"
            "mo-client-board/bzp/notice-details/"
            "2026%2FBZP%2000604303%2F01",
        ),
    )

    for number, expected_url in link_tests:
        actual_url = get_notice_url({
            "noticeNumber": number
        })

        status = (
            "OK"
            if actual_url == expected_url
            else "BLAD"
        )

        print(
            f"{status} | {number} | {actual_url}"
        )

        if actual_url != expected_url:
            failures.append(
                "Test linku BZP: " + number
            )

    total_tests = (
        len(tests)
        + len(cross_line_tests)
        + len(distance_tests)
        + len(link_tests)
    )

    if failures:
        raise AssertionError(
            "Testy nie przeszly: "
            + "; ".join(failures)
        )

    print(
        f"\nWszystkie testy zakonczone poprawnie: "
        f"{total_tests}/{total_tests}"
    )


# ============================================================
# DIAGNOSTYKA OGLOSZEN
# ============================================================

def print_diagnostics(regional):
    print(
        "\n===== DIAGNOSTYKA OGLOSZEN "
        "Z PROMIENIA 150 KM ====="
    )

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
            f"   Miasto: "
            f"{notice.get('organizationCity', '')} / "
            f"{notice.get('organizationProvince', '')}"
        )

        print(
            f"   Odleglosc: "
            f"{notice.get('_distance_km', '?')} km"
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
            "   Dopasowanie kontekstowe: "
            + (
                ", ".join(
                    find_contextual_body_matches(body)
                )
                or "brak"
            )
        )

        fields = get_text_field_diagnostics(notice)

        if fields:
            print("   Pola tekstowe BZP:")

            for field_name, length in fields:
                print(
                    f"      {field_name}: "
                    f"{length} znakow"
                )
        else:
            print(
                "   Pola tekstowe BZP: "
                "brak dodatkowych rozpoznanych pol"
            )

        print(
            f"   Dlugosc analizowanej tresci: "
            f"{len(body)} znakow"
        )

        print(
            f"   Link BZP: {get_notice_url(notice)}"
        )

        print(
            f"   Decyzja filtra: {reason}; "
            f"kategorie: {', '.join(categories) or '-'}; "
            f"wynik: {score}"
        )


# ============================================================
# GLOWNY PROGRAM
# ============================================================

def main():
    run_filter_tests()

    print("\n===== LUZIK PRZETARGI AI 2.15 =====")

    print(
        f"Centrum: Pruszcz Gdanski | "
        f"Promien: {RADIUS_KM} km | "
        f"wspolrzedne: {CENTER_LAT}, {CENTER_LON}"
    )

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

    regional, unknown_locations = filter_by_radius(notices)

    print(
        f"\nZamawiajacy w promieniu {RADIUS_KM} km: "
        f"{len(regional)}"
    )

    print(
        f"Nieustalone lokalizacje: "
        f"{len(unknown_locations)}"
    )

    print_diagnostics(regional)

    matched = []
    rejected_rentals = 0
    rejected_fuels = 0

    for notice in regional:
        score, categories, reason = score_notice(notice)

        if reason.startswith("wykluczono: wynajem"):
            rejected_rentals += 1
        elif reason.startswith("wykluczono: dostawa lub zakup paliw"):
            rejected_fuels += 1

        if score > 0:
            matched.append((score, notice, categories))

    matched.sort(
        key=lambda item: (
            item[0],
            str(item[1].get("publicationDate", "")),
        ),
        reverse=True,
    )

    sent_history = load_sent_notices()
    new_matches = [
        item for item in matched
        if get_notice_id(item[1]) not in sent_history
    ]
    repeated_count = len(matched) - len(new_matches)
    selected = new_matches[:MAX_RESULTS]

    print(f"\nDopasowane lacznie: {len(matched)}")
    print(f"Nowe ogloszenia: {len(new_matches)}")
    print(f"Powtorki pominiete: {repeated_count}")
    print(f"Wyswietlane: {len(selected)}")
    print(f"Wykluczone wynajmy: {rejected_rentals}")
    print(f"Wykluczone ogloszenia paliwowe: {rejected_fuels}")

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

    if unknown_locations:
        warnings.append(
            f"⚠️ Nie ustalono lokalizacji "
            f"{len(unknown_locations)} ogloszen."
        )

    header = (
        "🤖 <b>LUZIK PRZETARGI AI 2.15</b>\n"
        f"🕒 Raport: "
        f"{datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M')}\n"
        f"📍 Obszar: promien {RADIUS_KM} km "
        f"od Pruszcza Gdanskiego\n\n"
        f"📊 Pobrane ogloszenia: {len(notices)}\n"
        f"📍 Zamawiajacy w obszarze: {len(regional)}\n"
        f"🎯 Dopasowane lacznie: {len(matched)}\n"
        f"🆕 Nowe ogloszenia: {len(new_matches)}\n"
        f"🔁 Powtorki pominiete: {repeated_count}\n"
        f"📨 Wyswietlane: {len(selected)}\n"
        f"🚫 Wykluczone wynajmy: {rejected_rentals}\n"
        f"⛽ Wykluczone ogloszenia paliwowe: {rejected_fuels}\n"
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

    if not selected:
        if matched and repeated_count:
            header += "Brak nowych ogloszen. Wszystkie pasujace byly juz wyslane.\n"
        else:
            header += "Brak ogloszen spelniajacych kryteria.\n"

    if BOT_TOKEN and CHAT_ID:
        send_report_messages(header, selected, sent_history)
        print("Raport wyslany do Telegrama.")

    else:
        print(
            "Brak sekretow Telegrama - "
            "raport nie zostal wyslany."
        )


if __name__ == "__main__":
    main()
