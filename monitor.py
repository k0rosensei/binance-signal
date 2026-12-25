import os
import json
from datetime import datetime, timezone, timedelta
import requests

PORTFOLIO_ID = "5170016259600335617"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
STATE_FILE = "last_state.json"

TW_TZ = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Content-Type": "application/json",
    "Origin": "https://www.binance.com",
    "Referer": f"https://www.binance.com/zh-TW/copy-trading/lead-details/{PORTFOLIO_ID}",
    "clienttype": "web",
    "lang": "zh-TW",
}


def send_tg(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=10)


def fmt_time(ms):
    if not ms:
        return "未知時間"
    try:
        dt = datetime.fromtimestamp(int(ms) / 1000, tz=TW_TZ)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "未知時間"


def fmt_direction(side, pos_side):
    s = str(side).upper()
    ps = str(pos_side).upper()
    if ps == "LONG":
        return "開多 🟢" if s == "BUY" else "平多 ⚪"
    if ps == "SHORT":
        return "開空 🔴" if s == "SELL" else "平空 ⚪"
    return f"{s} {ps}".strip()


def fetch_post(url, payload):
    try:
        r = requests.post(url, json=payload, headers=HEADERS, timeout=15)
        data = r.json()
        if data.get("code") == "000000" and data.get("data"):
            return data["data"].get("list", [])
    except Exception as e:
        print("POST 抓取失敗:", e)
    return []


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_state(ids):
    with open(STATE_FILE, "w") as f:
        json.dump(list(ids)[-100:], f)


def main():
    is_first_run = not os.path.exists(STATE_FILE)
    seen = load_state()
    alerts = []

    # 1. 監控公開成交紀錄（抓開倉、加倉、平倉）
    trades = fetch_post(
        "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/trade-history",
        {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 10},
    )
    for t in reversed(trades):
        uid = f"trade_{t.get('symbol')}_{t.get('time')}_{t.get('qty')}_{t.get('price')}"
        if uid not in seen:
            seen.add(uid)
            symbol = t.get("symbol", "N/A")
            price = float(t.get("price") or 0)
            qty = float(t.get("qty") or 0)
            total_val = price * qty
            direction = fmt_direction(t.get("side", ""), t.get("positionSide", ""))
            time_str = fmt_time(t.get("time"))

            msg = (
                f"⚡ 新成交紀錄\n"
                f"幣種：{symbol}\n"
                f"方向：{direction}\n"
                f"價格：{price:g} USDT\n"
                f"數量：{qty:g}\n"
                f"總價值：{total_val:,.2f} USDT\n"
                f"時間：{time_str} (UTC+8)"
            )
            alerts.append(msg)

    # 2. 監控歷史平倉紀錄（抓完整盈虧）
    positions = fetch_post(
        "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/position-history",
        {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 5},
    )
    for p in reversed(positions):
        uid = f"pos_{p.get('symbol')}_{p.get('opened')}_{p.get('closed')}"
        if uid not in seen:
            seen.add(uid)
            symbol = p.get("symbol", "N/A")
            avg_cost = float(p.get("avgCost") or 0)
            avg_close = float(p.get("avgClosePrice") or 0)
            closed_vol = float(p.get("closedVolume") or 0)
            total_val = avg_close * closed_vol
            pnl = float(p.get("closingPnl") or 0)
            time_str = fmt_time(p.get("closed"))

            msg = (
                f"🏁 新平倉結算\n"
                f"幣種：{symbol} ({p.get('side', 'N/A')})\n"
                f"開倉均價：{avg_cost:g} USDT\n"
                f"平倉均價：{avg_close:g} USDT\n"
                f"平倉總價值：{total_val:,.2f} USDT\n"
                f"已實現盈虧：{pnl:,.4f} USDT\n"
                f"平倉時間：{time_str} (UTC+8)"
            )
            alerts.append(msg)

    if is_first_run:
        send_tg(
            f"✅ 幣安帶單員 {PORTFOLIO_ID} 正式監控已啟動！\n"
            f"已記錄初始資料（成交 {len(trades)} 筆、平倉 {len(positions)} 筆），之後有新動作會立刻通知你。"
        )
    else:
        for msg in alerts:
            send_tg(msg)

    save_state(seen)


if __name__ == "__main__":
    main()
