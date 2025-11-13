import os, requests
from dotenv import load_dotenv
load_dotenv()

url = f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage"
data = {"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": "Ping desde RugDefender ✅", "parse_mode": "HTML"}
r = requests.post(url, data=data, timeout=20)
print(r.status_code, r.text)
