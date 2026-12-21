import os
import re
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============================================================
# LUZIK PRZETARGI AI 2.6-DIAGNOSTYKA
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
        r"\bautomower\b", r"\brobot(?:y|a|ow|em|om|ach)? kosz(?:acy|ace|acego|acych|aca|acym)?\b",
        r"\brobot(?:y|a|ow|em|om|ach)? do koszenia\b",
    ],
    "Kosiarki": [
        r"\bkosiark(?:a|i|e|ę|ą|ach|ami|om|arek)\b",
