import requests
from datetime import datetime, timedelta, timezone

BASE_URL = "https://panel.butovsky.xyz"
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1dWlkIjoiNzUzODUzMmItMDZiNi00Y2I0LTkzYjctY2FmNzlkNjg1OTI3IiwidXNlcm5hbWUiOm51bGwsInJvbGUiOiJBUEkiLCJpYXQiOjE3OTgwNDc0MTcsImV4cCI6MjY2MTk2MTAxN30.pisxCyZGe9prlVL0B9Z7y5wXxohfKIqrRbyPW9CwXjY"

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

# 1. Сначала получаем список Internal Squads, чтобы узнать их UUID
squads_resp = requests.get(f"{BASE_URL}/api/internal-squads", headers=headers)
print("Сквады:", squads_resp.json())

# 2. Создаем пользователя на 30 дней с лимитом 50 ГБ
expire_date = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()

payload = {
    "username": "test_user", # Без пробелов
    "expireAt": expire_date,
    "trafficLimitBytes": 50 * 1024**3, # 50 ГБ (0 - безлимит)
    "trafficLimitStrategy": "MONTH", # Варианты: NO_RESET, DAY, WEEK, MONTH
    "activeInternalSquads": [] # Укажите UUID сквада из первого шага
}

response = requests.post(f"{BASE_URL}/api/users", json=payload, headers=headers)
print(response.status_code, response.json())
