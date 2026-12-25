import os
import json
import requests

PORTFOLIO_ID = "5324565621480218113"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
STATE_FILE = "last_state.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Content-Type": "application/json",
}


def send_tg(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=10)


def fetch_latest_positions():
    url = "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/position-history"
    payload = {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 5}
    try:
        r = requests.post(url, json=payload, headers=HEADERS, timeout=15)
        data = r.json()
        if data.get("code") == "000000" and data.get("data"):
            return data["data"].get("list", [])
        else:
            print("API 回傳:", data)
            return []
    except Exception as e:
        print("抓取失敗:", e)
        return []


def load_last_ids():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_last_ids(ids):
    with open(STATE_FILE, "w") as f:
        json.dump(list(ids)[-50:], f)


def main():
    items = fetch_latest_positions()
    if not items:
        return

    seen_ids = load_last_ids()
    new_alerts = []

    for item in reversed(items):
        uid = f"{item.get('symbol')}_{item.get('opened')}_{item.get('closed')}"
        if uid not in seen_ids:
            seen_ids.add(uid)
            symbol = item.get("symbol", "N/A")
            side = item.get("side", "N/A")
            pnl = item.get("closingPnl", "0")
            avg_cost = item.get("avgCost", "0")
            avg_close = item.get("avgClosePrice", "0")
            msg = (
                f"🚨 帶單員新平倉紀錄\n"
                f"ID: {PORTFOLIO_ID}\n"
                f"交易對: {symbol} ({side})\n"
                f"開倉均價: {avg_cost}\n"
                f"平倉均價: {avg_close}\n"
                f"已實現盈虧: {pnl} USDT"
            )
            new_alerts.append(msg)

    if os.path.exists(STATE_FILE):
        for alert in new_alerts:
            send_tg(alert)
    else:
        send_tg(f"✅ 幣安帶單員 {PORTFOLIO_ID} 監控已成功啟動！")

    save_last_ids(seen_ids)


if __name__ == "__main__":
    main()
