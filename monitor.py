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
