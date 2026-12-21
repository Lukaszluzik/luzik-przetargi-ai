import os
import re
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.6-DIAGNOSTYKA
# Dostawy, zakupy, naprawy i serwis sprzetu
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


def normalize(value):
    """Usuwa HTML, zamienia polskie znaki i upraszcza tekst."""
    value = html.unescape(str(value or ""))
    value = value.replace("ł", "l").replace("Ł", "l").lower()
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


# Jedna nazwa kategorii i jeden wzorzec regex dla kazdej grupy.
# Wzorce dzialaja na tekscie po normalize(), czyli bez polskich znakow.
CATEGORIES = (
    ("Roboty koszace Husqvarna Automower", r"\bautomower\b|\brobot(?:y|a|ow|em|om|ach)? kosz\w*|\brobot(?:y|a|ow|em|om|ach)? do koszenia\b"),
    ("Kosiarki", r"\bkosiark(?:a|i|e|ach|ami|om)\b|\bkosiarek\b"),
    ("Kosy i podkaszarki", r"\bkos(?:a|y|e|om|ami) spalinow\w*\b|\bpodkaszark(?:a|i|e|ach|ami|om)\b|\bpodkaszarek\b|\bwykaszark(?:a|i|e|ach|ami|om)\b"),
    ("Pilarki lancuchowe", r"\bpilark(?:a|i|e|ach|ami|om)\b|\bpilarek\b|\bpil(?:a|y) lancuchow\w*\b|\bpil(?:a|y) do drewna\b"),
    ("Dmuchawy i odkurzacze do lisci", r"\bdmuchaw(?:a|y|e|ach|ami|om)\b|\bodkurzacz\w* do lisci\b|\bodkurzacz\w* ogrodow\w*\b"),
    ("Odsniezarki", r"\bodsniezark(?:a|i|e|ach|ami|om)\b|\bodsniezarek\b"),
    ("Ridery ogrodowe", r"\brider\w* ogrodow\w*\b|\brider\w* koszac\w*\b"),
    ("Traktory ogrodowe", r"\btraktor\w* ogrodow\w*\b|\btraktork\w* ogrodow\w*\b"),
    ("Wertykulatory, aeratory i glebogryzarki", r"\bwertykulator\w*\b|\baerator\w*\b|\bglebogryzark(?:a|i|e|ach|ami|om)\b|\bglebogryzarek\b"),
    ("Nozyce i rozdrabniacze", r"\bnozyc\w* do zywoplot\w*\b|\brozdrabniacz\w* do gal\w*\b|\brozdrabniacz\w* gal\w*\b|\brebak\w*\b"),
    ("Zageszczarki i ubijaki", r"\bzageszczark(?:a|i|e|ach|ami|om)\b|\bzageszczarek\b|\bubijak\w* stopow\w*\b|\bplyt\w* wibracyjn\w*\b"),
    ("Przecinarki do betonu i asfaltu", r"\bprzecinark\w*\b"),
    ("Wiertnice i narzedzia budowlane", r"\bwiertnic\w*\b|\bmlot\w* wyburzeniow\w*\b|\bmlot\w* udarow\w*\b|\bszlifierk\w* katow\w*\b|\bbruzdownic\w*\b"),
    ("Agregaty i generatory", r"\bagregat\w* pradotworcz\w*\b|\bagregat\w* inwertorow\w*\b|\bagregat\w* spawalnicz\w*\b|\bgenerator\w* pradotworcz\w*\b|\bgenerator\* spalinow\w*\b"),
    ("Pompy, sprezarki i myjki", r"\bmotopomp\w*\b|\bpomp\w* zatapialn\w*\b|\bpomp\w* do wody\b|\bpomp\w* spalinow\w*\b|\bpomp\w* glebinow\w*\b|\bsprezark\w*\b|\bkompresor\w*\b|\bmyjk\w* cisnieniow\w*\b"),
)
