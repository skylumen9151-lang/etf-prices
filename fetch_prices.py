#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ETF 종가 · 원/달러 환율 수집 스크립트 (표준 라이브러리만 사용)

Yahoo Finance Chart API(v8)에서 아래 14개 종목의 마지막 확정 종가를 받아
같은 폴더의 prices.json 에 저장합니다.

  - 국내 ETF 8종 (.KS)  : 278530, 294400, 310960, 360750, 379810, 411060, 438080, 458730
  - 미국 ETF 5종        : VOO, QQQM, SCHD, SPY, QQQ
  - 환율 1종            : KRW=X (USD/KRW)

동작 규칙
  - 요청 사이에 짧은 간격(delay)을 두고, 브라우저용 User-Agent 를 지정합니다.
  - 한 종목이 실패하면(네트워크 오류·응답 형식 오류 등) 기존 prices.json 의
    직전 값을 그대로 보존하고 errors 배열에 기록합니다.
  - 정규장이 아직 진행 중이면 미확정 당일 봉은 건너뛰고 마지막 '확정 종가'를 씁니다.
  - 공개 시세만 담습니다. (개인정보 없음)

사용법
  python fetch_prices.py                # 같은 폴더의 prices.json 갱신
  python fetch_prices.py --out x.json   # 출력 경로 지정
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
UTC = timezone.utc

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HOSTS = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
RANGE = "1mo"
INTERVAL = "1d"
TIMEOUT = 20
DELAY = 0.8  # 요청 사이 간격(초)

# (Yahoo 심볼, 표시 이름, 소수 자릿수)
SYMBOLS = [
    ("278530.KS", "KODEX 200TR", 0),
    ("294400.KS", "KIWOOM 200TR", 0),
    ("310960.KS", "TIGER 200TR", 0),
    ("360750.KS", "TIGER 미국S&P500", 0),
    ("379810.KS", "KODEX 미국나스닥100", 0),
    ("411060.KS", "ACE KRX금현물", 0),
    ("438080.KS", "ACE 미국S&P500미국채혼합50액티브", 0),
    ("458730.KS", "TIGER 미국배당다우존스", 0),
    ("VOO", "Vanguard S&P 500 ETF", 2),
    ("QQQM", "Invesco Nasdaq 100 ETF", 2),
    ("SCHD", "Schwab US Dividend Equity ETF", 2),
    ("SPY", "SPDR S&P 500 ETF Trust", 2),
    ("QQQ", "Invesco QQQ Trust", 2),
    ("KRW=X", "USD/KRW 환율", 2),
]


class FetchError(Exception):
    pass


def _get_json(url, timeout=TIMEOUT):
    req = Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.8",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8"))


def _parse_chart(symbol, result):
    """chart.result[0] 에서 마지막 확정 종가·전일 종가·통화·거래일을 뽑는다."""
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    quote_list = (result.get("indicators") or {}).get("quote") or [{}]
    closes = quote_list[0].get("close") or []
    bars = []
    for t, c in zip(timestamps, closes):
        if t is None or c is None:
            continue
        try:
            c = float(c)
        except (TypeError, ValueError):
            continue
        if c > 0:
            bars.append((int(t), c))
    if not bars:
        raise FetchError("no close data")

    now = time.time()
    if symbol != "KRW=X":
        # 정규장이 진행 중이면 당일 봉은 아직 확정 전 → 제외
        regular = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
        start, end = regular.get("start"), regular.get("end")
        if start and end and start <= now < end:
            offset = timedelta(seconds=int(meta.get("gmtoffset") or 0))
            tz = timezone(offset)
            # 일봉 타임스탬프의 UTC 날짜 == 거래일 (국내 09:00 KST = 00:00 UTC, 미국 09:30 ET = 14:30 UTC)
            last_day = datetime.fromtimestamp(bars[-1][0], UTC).date()
            today_local = datetime.fromtimestamp(now, tz).date()
            if last_day == today_local and len(bars) > 1:
                bars = bars[:-1]

    ts_last, price = bars[-1]
    date_str = datetime.fromtimestamp(ts_last, UTC).strftime("%Y-%m-%d")
    prev = bars[-2][1] if len(bars) >= 2 else meta.get("chartPreviousClose")
    return {
        "price": price,
        "prevClose": prev,
        "currency": meta.get("currency"),
        "date": date_str,
    }


def fetch_symbol(symbol):
    """query1 → 실패하면 query2 순서로 시도한다."""
    last_err = None
    for host in HOSTS:
        url = "%s/v8/finance/chart/%s?range=%s&interval=%s" % (
            host,
            quote(symbol, safe=""),
            RANGE,
            INTERVAL,
        )
        try:
            data = _get_json(url)
            chart = data.get("chart") or {}
            result = chart.get("result") or []
            if not result:
                err = chart.get("error") or {}
                raise FetchError(err.get("description") or "empty result")
            return _parse_chart(symbol, result[0])
        except Exception as exc:  # HTTPError, URLError, timeout, JSON/구조 오류 모두 다음 호스트로
            last_err = exc
    raise FetchError(str(last_err))


def _round(value, decimals):
    if value is None:
        return None
    if decimals == 0:
        return int(round(float(value)))
    return round(float(value), decimals)


def load_previous(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def build_prices(prev, delay=DELAY, log=print):
    prev_prices = prev.get("prices") or {}
    prices = {}
    errors = []
    dates = []

    for idx, (symbol, name, decimals) in enumerate(SYMBOLS):
        if idx > 0 and delay > 0:
            time.sleep(delay)
        try:
            q = fetch_symbol(symbol)
            price = _round(q["price"], decimals)
            prev_close = _round(q.get("prevClose"), decimals)
            if prev_close is None:
                prev_close = price
            currency = q.get("currency") or (
                "KRW" if (symbol.endswith(".KS") or symbol == "KRW=X") else "USD"
            )
            prices[symbol] = {
                "name": name,
                "price": price,
                "prevClose": prev_close,
                "currency": currency,
                "date": q["date"],
            }
            if symbol != "KRW=X":
                dates.append(q["date"])
            log("OK   %-10s %-12s %s" % (symbol, "{:,}".format(price) if decimals == 0 else price, q["date"]))
        except Exception as exc:
            old = prev_prices.get(symbol)
            msg = "%s: %s" % (symbol, exc)
            errors.append({"symbol": symbol, "message": str(exc)})
            if isinstance(old, dict) and old.get("price") is not None:
                prices[symbol] = old
                if symbol != "KRW=X" and old.get("date"):
                    dates.append(old["date"])
                log("FAIL %-10s %s -> 직전 값 유지" % (symbol, exc))
            else:
                log("FAIL %-10s %s -> 직전 값 없음(생략)" % (symbol, exc))

    now_kst = datetime.now(KST).replace(microsecond=0)
    usd_krw = None
    fx = prices.get("KRW=X")
    if isinstance(fx, dict) and fx.get("price") is not None:
        usd_krw = round(float(fx["price"]), 2)
    elif prev.get("usdKrw") is not None:
        usd_krw = prev.get("usdKrw")

    price_date = max(dates) if dates else (prev.get("priceDate") or now_kst.strftime("%Y-%m-%d"))

    return {
        "updatedAt": now_kst.isoformat(),
        "priceDate": price_date,
        "usdKrw": usd_krw,
        "prices": prices,
        "errors": errors,
    }


def save_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None):
    default_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.json")
    ap = argparse.ArgumentParser(description="ETF 종가·환율을 prices.json 으로 저장")
    ap.add_argument("--out", default=default_out, help="출력 파일 경로 (기본: 같은 폴더 prices.json)")
    ap.add_argument("--delay", type=float, default=DELAY, help="요청 사이 간격(초)")
    args = ap.parse_args(argv)

    prev = load_previous(args.out)
    data = build_prices(prev, delay=args.delay)
    save_atomic(args.out, data)

    n_ok = len(SYMBOLS) - len(data["errors"])
    print(
        "prices.json saved: %d/%d ok, priceDate=%s, usdKrw=%s, errors=%d"
        % (n_ok, len(SYMBOLS), data["priceDate"], data["usdKrw"], len(data["errors"]))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
