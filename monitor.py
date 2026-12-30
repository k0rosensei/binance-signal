import os
import json
import time
from datetime import datetime, timezone, timedelta
import requests

PORTFOLIO_ID = "5326578112370546433"  # 另一個專案請改為 "5170016259600335617"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")
STATE_FILE = "last_state.json"

CHECK_INTERVAL = 10   # 每 10 秒檢查一次（穩定不易被擋 IP）
RUN_DURATION = 270    # 持續監控 4.5 分鐘（270 秒）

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
    if not BOT_TOKEN or not CHAT_ID:
        print("❌ 錯誤：缺少 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID 環境變數！")
        return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=10)
        if r.status_code == 200:
            print("✅ Telegram 推播成功")
            return True
        else:
            print(f"❌ Telegram 推播失敗：{r.status_code} | {r.text}")
            return False
    except Exception as e:
        print(f"❌ Telegram 連線異常：{e}")
        return False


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


def fetch_post(session, url, payload, label):
    try:
        r = session.post(url, json=payload, timeout=10)
        if r.status_code != 200:
            print(f"❌ [{label}] HTTP {r.status_code} | {r.text[:200]}")
            return None
        data = r.json()
        code = data.get("code")
        if code == "000000" and data.get("data"):
            items = data["data"].get("list", [])
            return items
        else:
            print(f"⚠️ [{label}] API 異常：code={code} | message={data.get('message')}")
            return None
    except Exception as e:
        print(f"❌ [{label}] 抓取失敗：{e}")
        return None


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return set(json.load(f))
        except Exception as e:
            print(f"⚠️ 讀取 {STATE_FILE} 失敗，重新初始化：{e}")
    return set()


def save_state(ids):
    with open(STATE_FILE, "w") as f:
        json.dump(list(ids)[-150:], f)


def check_once(session, seen, is_first_run, verbose=False):
    alerts = []
    changed = False

    trades = fetch_post(
        session,
        "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/trade-history",
        {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 10},
        "成交紀錄",
    )
    if trades is not None:
        if verbose:
            print(f"📊 抓到成交紀錄 {len(trades)} 筆")
        for t in reversed(trades):
            uid = f"trade_{t.get('symbol')}_{t.get('time')}_{t.get('qty')}_{t.get('price')}"
            if uid not in seen:
                seen.add(uid)
                changed = True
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

    positions = fetch_post(
        session,
        "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/position-history",
        {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 5},
        "平倉紀錄",
    )
    if positions is not None:
        if verbose:
            print(f"📊 抓到平倉紀錄 {len(positions)} 筆")
        for p in reversed(positions):
            uid = f"pos_{p.get('symbol')}_{p.get('opened')}_{p.get('closed')}"
            if uid not in seen:
                seen.add(uid)
                changed = True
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
        t_cnt = len(trades) if trades is not None else "失敗"
        p_cnt = len(positions) if positions is not None else "失敗"
        send_tg(
            f"✅ 幣安帶單員 {PORTFOLIO_ID} 監控已啟動！\n"
            f"初始資料：成交 {t_cnt} 筆、平倉 {p_cnt} 筆\n"
            f"檢查間隔：每 {CHECK_INTERVAL} 秒"
        )
        changed = True
    else:
        for msg in alerts:
            send_tg(msg)

    return changed, trades, positions


def main():
    print(f"🚀 啟動監控 | Portfolio ID: {PORTFOLIO_ID} | 觸發方式: {EVENT_NAME or '未知'}")
    print(f"🔑 BOT_TOKEN 已設定: {bool(BOT_TOKEN)} | CHAT_ID 已設定: {bool(CHAT_ID)}")

    session = requests.Session()
    session.headers.update(HEADERS)

    is_first_run = not os.path.exists(STATE_FILE)
    seen = load_state()

    # 第一次檢查開啟 verbose 印出詳細筆數
    changed, trades, positions = check_once(session, seen, is_first_run, verbose=True)

    # 手動按 Run workflow 時，一定發一則測試訊息方便確認連線正常
    if EVENT_NAME == "workflow_dispatch" and not is_first_run:
        t_cnt = len(trades) if trades is not None else "失敗"
        p_cnt = len(positions) if positions is not None else "失敗"
        send_tg(
            f"🧪 手動測試正常！\n"
            f"帶單員：{PORTFOLIO_ID}\n"
            f"目前抓取狀態：成交 {t_cnt} 筆、平倉 {p_cnt} 筆\n"
            f"已記錄歷史編號：{len(seen)} 筆"
        )

    is_first_run = False
    if changed:
        save_state(seen)

    start_time = time.time()
    while time.time() - start_time < RUN_DURATION:
        time.sleep(CHECK_INTERVAL)
        changed, _, _ = check_once(session, seen, is_first_run, verbose=False)
        if changed:
            save_state(seen)

    print("🏁 本輪監控正常結束")


if __name__ == "__main__":
    main()
