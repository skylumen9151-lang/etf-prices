# etf-prices

국내·미국 ETF 종가와 원/달러 환율을 하루 한 번 모아 `prices.json` 으로 공개하는 저장소입니다.

## 구성

| 파일 | 설명 |
|---|---|
| `fetch_prices.py` | Yahoo Finance Chart API(v8)에서 14개 심볼의 마지막 확정 종가를 받아 `prices.json` 으로 저장 (표준 라이브러리만 사용) |
| `.github/workflows/update-prices.yml` | 매일 03:30 KST(`cron: '30 18 * * *'`) 자동 실행 + 수동 실행(`workflow_dispatch`). `prices.json` 이 바뀌면 자동 커밋·푸시 |
| `prices.json` | 최신 종가·환율 데이터 |

## 수집 대상 (14개)

- 국내 ETF 8종: `278530.KS` KODEX 200TR · `294400.KS` KIWOOM 200TR · `310960.KS` TIGER 200TR · `360750.KS` TIGER 미국S&P500 · `379810.KS` KODEX 미국나스닥100 · `411060.KS` ACE KRX금현물 · `438080.KS` ACE 미국S&P500미국채혼합50액티브 · `458730.KS` TIGER 미국배당다우존스
- 미국 ETF 5종: `VOO` · `QQQM` · `SCHD` · `SPY` · `QQQ`
- 환율 1종: `KRW=X` (USD/KRW)

## `prices.json` 형식

```json
{
  "updatedAt": "2026-12-31T14:30:00+09:00",
  "priceDate": "2026-12-30",
  "usdKrw": 1329.03,
  "prices": {
    "360750.KS": {
      "name": "TIGER 미국S&P500",
      "price": 24510,
      "prevClose": 24525,
      "currency": "KRW",
      "date": "2026-12-30"
    }
  },
  "errors": []
}
```

| 필드 | 설명 |
|---|---|
| `updatedAt` | 생성 시각 (ISO 8601, KST) |
| `priceDate` | 종목 종가 기준일 (가장 최근 거래일, `YYYY-MM-DD`) |
| `usdKrw` | USD/KRW 환율 (`KRW=X`) |
| `prices` | 심볼별 `name` · `price`(종가) · `prevClose`(전일 종가) · `currency` · `date` |
| `errors` | 이번 실행에서 실패한 심볼 목록 (`[{"symbol": "...", "message": "..."}]`). 실패한 심볼은 직전 값을 그대로 보존 |

## 원본 주소

```
https://raw.githubusercontent.com/skylumen9151-lang/etf-prices/main/prices.json
```

## 직접 실행

```bash
python fetch_prices.py            # 같은 폴더의 prices.json 갱신
```

- 정규장이 진행 중이면 아직 확정되지 않은 당일 봉은 건너뛰고 마지막 확정 종가를 사용합니다.
- 시세는 Yahoo Finance 공개 API 에서 받으며, 투자 판단의 근거로 삼기 전에 실제 거래 화면의 값과 확인하세요.
