import os
import requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

def send_message(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    response = requests.post(
        url,
        data={"chat_id": CHAT_ID, "text": message},
        timeout=30
    )
    response.raise_for_status()

def main():
    send_message(
        "🤖 LUZIK PRZETARGI AI\n\n"
        "Robot zostal uruchomiony poprawnie!\n"
        "Region: Pomorskie i Kujawsko-Pomorskie.\n\n"
        "Polaczenie z Telegramem dziala."
    )

if __name__ == "__main__":
    main()
