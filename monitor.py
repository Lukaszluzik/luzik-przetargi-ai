
import os
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

API_URL = "https://ezamowienia.gov.pl/mo-board/api/v1/notice"


def send_message(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    response = requests.post(
        url,
        data={"chat_id": CHAT_ID, "text": message},
        timeout=30
    )
    response.raise_for_status()


def main():
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    date_from = today - timedelta(days=7)

    params = {
        "NoticeType": "ContractNotice",
        "PublicationDateFrom": date_from.isoformat(),
        "PublicationDateTo": today.isoformat(),
        "PageSize": 100
    }

    headers = {
        "User-Agent": "LuzikPrzetargiAI/1.0"
    }

    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=60
    )
    response.raise_for_status()

    data = response.json()
print("===== DIAGNOSTYKA BZP =====")
print("Typ odpowiedzi:", type(data).__name__)

if isinstance(data, dict):
    print("Pola główne:", list(data.keys()))

    for key in ("content", "items", "notices", "data", "results"):
        if isinstance(data.get(key), list) and data[key]:
            print("Przykładowe pola ogłoszenia:")
            print(list(data[key][0].keys()))
            print("Przykładowe ogłoszenie:")
            print(data[key][0])
            break

elif isinstance(data, list) and data:
    print("Pola ogłoszenia:", list(data[0].keys()))
    print("Przykładowe ogłoszenie:", data[0])
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        records = []
        for key in ("content", "items", "notices", "data", "results"):
            if isinstance(data.get(key), list):
                records = data[key]
                break
        if not records and "noticeNumber" in data:
            records = [data]
    else:
        records = []

    message = (
        "🤖 LUZIK PRZETARGI AI\n\n"
        "Połączenie z bazą BZP działa!\n"
        f"Okres: {date_from} – {today}\n"
        f"Pobrane ogłoszenia: {len(records)}\n"
    )

    if records:
        message += "\nPrzykładowe dane:\n"
        for item in records[:2]:
            if isinstance(item, dict):
                title = item.get("orderObject") or item.get("title") or "Brak tytułu"
                number = item.get("noticeNumber") or "Brak numeru"
                buyer = item.get("organizationName") or "Brak danych zamawiającego"
                message += (
                    f"\n• {title}\n"
                    f"Numer: {number}\n"
                    f"Zamawiający: {buyer}\n"
                )
    elif isinstance(data, dict):
        message += "\nPola odpowiedzi API: " + ", ".join(data.keys())

    send_message(message)


if __name__ == "__main__":
    main()
