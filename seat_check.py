"""
Одна проверка мест TestAS (центр 1349, 25.02.2027) для GitHub Actions.
Запускается по расписанию, шлёт уведомление в Telegram, когда мест <= NOTIFY_WHEN.
Состояние (о чём уже сообщали) хранится в файле state.txt, чтобы не спамить.

Переменные окружения: BOT_TOKEN, CHAT_ID; TEST=1 - прислать отчёт о том,
что скрипт видит на странице (для первой проверки).
"""

import os
import re
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
TEST = os.environ.get("TEST") == "1"

PAGE_URL = (
    "https://www.gast.de/portal/center-search/center-search/testas/"
    "details/1349?dateFrom=2027-02-01&dateTo=2027-08-01"
)
NOTIFY_WHEN = 2
STATE_FILE = Path("state.txt")

DATE_PATTERNS = [
    r"25\.\s?02\.\s?2027",
    r"2027-02-25",
    r"25\.\s?Februar\s+2027",
    r"February\s+25,?\s+2027",
    r"25\s+February\s+2027",
    r"25/02/2027",
    r"02/25/2027",
]
SEAT_PATTERNS = [
    r"(\d+)\s*(?:freie[nr]?\s+)?Pl[aä]tz",
    r"Pl[aä]tze?[^\d]{0,20}(\d+)",
    r"(\d+)\s*(?:free\s+)?(?:seats?|places?|spots?)",
    r"(?:seats?|places?|spots?)[^\d]{0,20}(\d+)",
    r"(\d+)\s*мест",
]


def send_telegram(text: str) -> None:
    """Отправить сообщение всем из CHAT_ID (можно несколько через запятую)."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for chat_id in [c.strip() for c in CHAT_ID.split(",") if c.strip()]:
        try:
            r = requests.post(
                url, data={"chat_id": chat_id, "text": text[:4000]}, timeout=15
            )
            r.raise_for_status()
        except Exception as e:  # один недоступный получатель не мешает остальным
            print(f"Не удалось отправить в чат {chat_id}: {e}")


def load_page_text() -> str:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(PAGE_URL, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(3000)
        text = page.inner_text("body")
        browser.close()
    return text


def find_seats(text: str):
    """Вернуть (число мест или None, фрагмент текста рядом с датой или None)."""
    # На странице: дата, на следующей строке число свободных мест
    for dp in DATE_PATTERNS:
        m = re.search(dp, text, re.IGNORECASE)
        if not m:
            continue
        snippet = text[m.start(): m.start() + 250]
        sm = re.match(r"\s*(\d+)\b", text[m.end():])
        if sm:
            return int(sm.group(1)), snippet
        return None, snippet
    return None, None


def main() -> None:
    text = load_page_text()
    seats, snippet = find_seats(text)
    print("seats:", seats)

    if TEST:
        if snippet is None:
            send_telegram(
                "Тест: дата 25.02.2027 на странице не найдена.\n\n"
                "Начало текста страницы:\n" + text[:1500]
            )
        else:
            send_telegram(
                f"Тест: нашёл мест = {seats}.\n\nТекст рядом с датой:\n{snippet}"
            )
        return

    if seats is None:
        return  # не смогли определить число мест: состояние не трогаем

    last_raw = STATE_FILE.read_text().strip() if STATE_FILE.exists() else ""
    last = int(last_raw) if last_raw.isdigit() else None

    # Первое число запоминаем без уведомления; потом пишем при каждом уменьшении
    if last is not None and seats < last:
        if seats == 0:
            msg = f"❌ TestAS, центр 1349, 25.02.2027: мест больше нет (было {last})."
        else:
            msg = (
                f"⚠️ TestAS, центр 1349, 25.02.2027: мест стало меньше: "
                f"было {last}, осталось {seats}.\n{PAGE_URL}"
            )
        send_telegram(msg)

    STATE_FILE.write_text(str(seats))


if __name__ == "__main__":
    main()
