import os
import requests

PORTFOLIO_ID = "dplk8c86ba32a4e54984b9a82209ae068226"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "Content-Type": "application/json",
    "Origin": "https://www.binance.com",
    "Referer": f"https://www.binance.com/zh-TW/copy-trading/lead-details/{PORTFOLIO_ID}",
    "clienttype": "web",
    "lang": "zh-TW",
}


def send_tg(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=10)
        print("Telegram 狀態碼:", r.status_code, r.text)
    except Exception as e:
        print("Telegram 發送失敗:", e)


def test_binance():
    session = requests.Session()
    session.headers.update(HEADERS)
    # 先訪問一次公開頁面取得基本 cookie
    try:
        session.get(f"https://www.binance.com/zh-TW/copy-trading/lead-details/{PORTFOLIO_ID}", timeout=10)
    except Exception as e:
        print("預載頁面失敗:", e)

    endpoints = [
        (
            "組合詳情",
            "GET",
            f"https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/detail?portfolioId={PORTFOLIO_ID}",
            None,
        ),
        (
            "歷史平倉",
            "POST",
            "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/position-history",
            {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 5},
        ),
        (
            "當前持倉",
            "GET",
            f"https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-data/positions?portfolioId={PORTFOLIO_ID}",
            None,
        ),
        (
            "公開成交紀錄",
            "POST",
            "https://www.binance.com/bapi/futures/v1/friendly/future/copy-trade/lead-portfolio/trade-history",
            {"portfolioId": PORTFOLIO_ID, "pageNumber": 1, "pageSize": 5},
        ),
    ]

    results = []
    for name, method, url, payload in endpoints:
        try:
            if method == "GET":
                r = session.get(url, timeout=15)
            else:
                r = session.post(url, json=payload, timeout=15)
            data = r.json()
            line = f"[{name}] HTTP {r.status_code} | code={data.get('code')} | msg={data.get('message')}"
            print(line)
            results.append(line)
        except Exception as e:
            line = f"[{name}] 錯誤={e}"
            print(line)
            results.append(line)

    send_tg(f"🔍 ID {PORTFOLIO_ID} 測試結果：\n" + "\n".join(results))


if __name__ == "__main__":
    test_binance()
