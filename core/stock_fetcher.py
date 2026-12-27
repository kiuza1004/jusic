"""Multi-route Korean stock data collector using zero-cost public endpoints."""

import ast
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import unescape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import pandas as pd
import requests

from config import (
    CACHE_TTL_MARKET,
    CACHE_TTL_SEARCH,
    CACHE_TTL_STOCK,
    USER_AGENT,
)

_POSITIVE_KEYWORDS = (
    "상승", "급등", "신고가", "흑자전환", "사상최대", "수주", "계약", "공급",
    "호실적", "어닝서프라이즈", "목표가 상향", "투자의견 매수", "매집", "순매수",
    "자사주", "자기주식", "소각", "배당확대", "특별배당", "승인", "허가", "신약",
    "특허", "ai", "hbm", "수출", "증설", "성장", "돌파", "수혜", "강세", "기대",
)

_NEGATIVE_KEYWORDS = (
    "하락", "급락", "신저가", "적자", "영업손실", "순손실", "어닝쇼크", "유상증자",
    "감자", "전환사채", "cb", "bw", "횡령", "배임", "상장폐지", "관리종목", "매매정지",
    "리콜", "소송", "과징금", "제재", "목표가 하향", "투자의견 하향", "공매도",
    "순매도", "이탈", "둔화", "부진", "약세", "우려", "악재", "불확실",
)

_DISCLOSURE_POSITIVE = ("자기주식", "소각", "단일판매", "공급계약", "배당", "잠정실적", "신규시설투자")
_DISCLOSURE_CAUTION = ("유상증자", "전환사채", "신주인수권부사채", "감자", "횡령", "배임", "불성실공시", "조회공시")


class TTLCache:
    """Simple thread-safe in-memory cache with per-entry expiration."""

    def __init__(self) -> None:
        self._store: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if time.time() > expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl: int) -> None:
        with self._lock:
            self._store[key] = (time.time() + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_CACHE = TTLCache()


def parse_number(val: Any) -> Optional[float]:
    """Parse formatted Korean/financial strings like '1,83,900원', '45.55%', '+3,004'."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return None if pd.isna(val) else float(val)
    text = str(val).strip()
    if not text or text in {"-", "N/A", "nan", "None", "null"}:
        return None
    # Handle Korean units like '1,075조 1,306억' or '3조 6,440억' if passed as raw string
    if "조" in text or "억" in text:
        total = 0.0
        jo_match = re.search(r"([+-]?[\d,\.]+)\s*조", text)
        eok_match = re.search(r"([+-]?[\d,\.]+)\s*억", text)
        if jo_match:
            total += float(jo_match.group(1).replace(",", "")) * 10000.0
        if eok_match:
            total += float(eok_match.group(1).replace(",", ""))
        if jo_match or eok_match:
            return total  # in 억원 unit
    cleaned = re.sub(r"[^0-9\.\-\+]", "", text.replace(",", ""))
    if not cleaned or cleaned in {"+", "-", "."}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", "", text or "")
    return unescape(clean).strip()


def _http_get(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 7,
) -> requests.Response:
    merged = {"User-Agent": USER_AGENT}
    if headers:
        merged.update(headers)
    resp = requests.get(url, headers=merged, timeout=timeout)
    resp.raise_for_status()
    return resp


def _classify_text_sentiment(text: str) -> Tuple[str, int]:
    """Return ('긍정'|'중립'|'주의', score) for Korean financial headlines/disclosures."""
    low = (text or "").lower()
    pos_hits = sum(1 for kw in _POSITIVE_KEYWORDS if kw in low)
    neg_hits = sum(1 for kw in _NEGATIVE_KEYWORDS if kw in low)
    score = pos_hits - neg_hits
    if score > 0:
        return "긍정", score
    if score < 0:
        return "주의", score
    return "중립", 0


def search_domestic_stocks(query: str, limit: int = 12) -> List[Dict[str, Any]]:
    """Search Korean domestic stocks by company name or 6-digit ticker."""
    q = (query or "").strip()
    if not q:
        return []

    cache_key = f"search:{q.lower()}:{limit}"
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    results: List[Dict[str, Any]] = []
    seen_codes = set()
    try:
        url = f"https://ac.stock.naver.com/ac?q={quote(q)}&target=stock"
        data = _http_get(url, timeout=5).json()
        for item in data.get("items", []):
            code = str(item.get("code", "")).strip()
            nation = item.get("nationCode", "")
            category = item.get("category", "")
            type_code = item.get("typeCode", "")
            if not code or code in seen_codes:
                continue
            if nation and nation != "KOR":
                continue
            if type_code not in {"KOSPI", "KOSDAQ", "KONEX", ""} and category != "stock":
                continue
            seen_codes.add(code)
            results.append(
                {
                    "code": code,
                    "name": item.get("name", code),
                    "market": item.get("typeName") or type_code or "국내",
                    "typeCode": type_code,
                    "category": category,
                }
            )
            if len(results) >= limit:
                break
    except Exception:
        pass

    # Fallback: direct 6-digit stock code lookup
    if not results and re.fullmatch(r"[0-9A-Za-z]{6}", q):
        try:
            basic = _http_get(f"https://m.stock.naver.com/api/stock/{q}/basic", timeout=5).json()
            if basic.get("stockName"):
                exch = basic.get("stockExchangeType") or {}
                results.append(
                    {
                        "code": q,
                        "name": basic["stockName"],
                        "market": exch.get("nameKor") or "국내",
                        "typeCode": exch.get("name") or "",
                        "category": basic.get("stockEndType") or "stock",
                    }
                )
        except Exception:
            pass

    _CACHE.set(cache_key, results, CACHE_TTL_SEARCH)
    return results


def _parse_naver_index_card(data: Dict[str, Any], fallback_name: str) -> Dict[str, Any]:
    direction = (data.get("compareToPreviousPrice") or {}).get("name", "UNCHANGED")
    return {
        "name": data.get("stockName") or data.get("indexName") or data.get("name") or fallback_name,
        "code": data.get("itemCode") or data.get("reutersCode") or fallback_name,
        "price": data.get("closePrice") or "-",
        "change": data.get("compareToPreviousClosePrice") or data.get("fluctuations") or "0",
        "changeRate": data.get("fluctuationsRatio") or "0.00",
        "direction": direction,
        "marketStatus": data.get("marketStatus") or "",
    }


def _fetch_mover_list(sort_type: str, market: str, page_size: int = 8) -> List[Dict[str, Any]]:
    url = f"https://m.stock.naver.com/api/stocks/{sort_type}/{market}?page=1&pageSize={page_size}"
    data = _http_get(url, timeout=6).json()
    items = []
    for row in data.get("stocks", []):
        if row.get("stockEndType") not in {"stock", "etf", None}:
            continue
        items.append(
            {
                "code": row.get("itemCode", ""),
                "name": row.get("stockName", ""),
                "market": "코스피" if row.get("sosok") == "0" else "코스닥",
                "type": row.get("stockEndType", "stock"),
                "price": row.get("closePrice", "-"),
                "change": row.get("compareToPreviousClosePrice", "0"),
                "changeRate": row.get("fluctuationsRatio", "0"),
                "direction": (row.get("compareToPreviousPrice") or {}).get("name", "UNCHANGED"),
                "volume": row.get("accumulatedTradingVolume", "-"),
                "tradingValue": row.get("accumulatedTradingValue", "-"),
                "marketValue": row.get("marketValue", "-"),
            }
        )
    return items


def fetch_market_overview(force_refresh: bool = False) -> Dict[str, Any]:
    """Fetch KOSPI, KOSDAQ, USD/KRW, NASDAQ, S&P500 and domestic market leaders."""
    if not force_refresh:
        cached = _CACHE.get("market_overview")
        if cached is not None:
            return cached

    def _safe(fn, *args):
        try:
            return fn(*args)
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=10) as pool:
        f_kospi = pool.submit(_safe, lambda: _http_get("https://m.stock.naver.com/api/index/KOSPI/basic", timeout=5).json())
        f_kosdaq = pool.submit(_safe, lambda: _http_get("https://m.stock.naver.com/api/index/KOSDAQ/basic", timeout=5).json())
        f_fx = pool.submit(_safe, lambda: _http_get("https://m.stock.naver.com/front-api/marketIndex/productDetail?category=exchange&reutersCode=FX_USDKRW", timeout=5).json())
        f_nas = pool.submit(_safe, lambda: _http_get("https://api.stock.naver.com/index/.IXIC/basic", timeout=5).json())
        f_spx = pool.submit(_safe, lambda: _http_get("https://api.stock.naver.com/index/.INX/basic", timeout=5).json())

        f_up_kp = pool.submit(_safe, _fetch_mover_list, "up", "KOSPI", 8)
        f_up_kq = pool.submit(_safe, _fetch_mover_list, "up", "KOSDAQ", 8)
        f_vol_kp = pool.submit(_safe, _fetch_mover_list, "quantTop", "KOSPI", 8)
        f_cap_kp = pool.submit(_safe, _fetch_mover_list, "marketValue", "KOSPI", 8)
        f_cap_kq = pool.submit(_safe, _fetch_mover_list, "marketValue", "KOSDAQ", 8)

    indices = []
    if f_kospi.result():
        indices.append(_parse_naver_index_card(f_kospi.result(), "코스피"))
    if f_kosdaq.result():
        indices.append(_parse_naver_index_card(f_kosdaq.result(), "코스닥"))
    fx_raw = (f_fx.result() or {}).get("result")
    if fx_raw:
        fx_type = (fx_raw.get("fluctuationsType") or {}).get("name", "UNCHANGED")
        indices.append(
            {
                "name": "원/달러 환율",
                "code": "USD/KRW",
                "price": fx_raw.get("closePrice") or "-",
                "change": fx_raw.get("fluctuations") or "0",
                "changeRate": fx_raw.get("fluctuationsRatio") or "0.00",
                "direction": fx_type,
                "marketStatus": fx_raw.get("marketStatus") or "",
            }
        )
    if f_nas.result():
        indices.append(_parse_naver_index_card(f_nas.result(), "나스닥"))
    if f_spx.result():
        indices.append(_parse_naver_index_card(f_spx.result(), "S&P 500"))

    payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "indices": indices,
        "rankings": {
            "kospi_up": f_up_kp.result() or [],
            "kosdaq_up": f_up_kq.result() or [],
            "kospi_quant": f_vol_kp.result() or [],
            "kospi_cap": f_cap_kp.result() or [],
            "kosdaq_cap": f_cap_kq.result() or [],
        },
    }
    _CACHE.set("market_overview", payload, CACHE_TTL_MARKET)
    return payload


def _fetch_ohlcv_naver(code: str, days: int = 580) -> pd.DataFrame:
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=days)
    url = (
        f"https://api.finance.naver.com/siseJson.naver?symbol={code}"
        f"&requestType=1&startTime={start_dt.strftime('%Y%m%d')}"
        f"&endTime={end_dt.strftime('%Y%m%d')}&timeframe=day"
    )
    raw = _http_get(url, timeout=8).text.strip()
    rows = ast.literal_eval(raw)
    if not rows or len(rows) < 2:
        raise ValueError("Empty OHLCV rows from Naver siseJson")

    records = []
    for row in rows[1:]:
        if len(row) < 6:
            continue
        date_str = str(row[0]).strip()
        if len(date_str) == 8 and date_str.isdigit():
            date_fmt = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"
        else:
            date_fmt = date_str
        o, h, l, c, v = row[1], row[2], row[3], row[4], row[5]
        if c is None or c <= 0:
            continue
        records.append(
            {
                "date": date_fmt,
                "open": float(o if o else c),
                "high": float(h if h else c),
                "low": float(l if l else c),
                "close": float(c),
                "volume": float(v or 0),
                "foreign_ratio": float(row[6]) if len(row) > 6 and row[6] is not None else None,
            }
        )
    df = pd.DataFrame(records)
    if df.empty:
        raise ValueError("No valid OHLCV bars")
    df = df.drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
    return df


def _fetch_ohlcv_yahoo(code: str, market_hint: str = "") -> pd.DataFrame:
    suffixes = [".KQ", ".KS"] if "코스닥" in market_hint or "KOSDAQ" in market_hint else [".KS", ".KQ"]
    for suffix in suffixes:
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{code}{suffix}?range=2y&interval=1d"
            data = _http_get(url, timeout=7).json()
            res = (data.get("chart") or {}).get("result") or []
            if not res:
                continue
            item = res[0]
            ts = item.get("timestamp") or []
            quote_obj = ((item.get("indicators") or {}).get("quote") or [{}])[0]
            opens = quote_obj.get("open") or []
            highs = quote_obj.get("high") or []
            lows = quote_obj.get("low") or []
            closes = quote_obj.get("close") or []
            vols = quote_obj.get("volume") or []
            records = []
            for idx, epoch in enumerate(ts):
                c = closes[idx] if idx < len(closes) else None
                if c is None or c <= 0:
                    continue
                records.append(
                    {
                        "date": datetime.fromtimestamp(epoch).strftime("%Y-%m-%d"),
                        "open": float(opens[idx] or c),
                        "high": float(highs[idx] or c),
                        "low": float(lows[idx] or c),
                        "close": float(c),
                        "volume": float(vols[idx] or 0),
                        "foreign_ratio": None,
                    }
                )
            if records:
                return pd.DataFrame(records).drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
        except Exception:
            continue
    return pd.DataFrame()


def _parse_finance_table(raw: Dict[str, Any]) -> Dict[str, Any]:
    info = raw.get("financeInfo") or {}
    cols_meta = info.get("trTitleList") or []
    # Sort chronologically by key
    cols_meta = sorted(cols_meta, key=lambda x: str(x.get("key", "")))
    rows_parsed = []
    for row in info.get("rowList") or []:
        title = row.get("title", "")
        col_map = row.get("columns") or {}
        values = []
        for col in cols_meta:
            k = col.get("key")
            cell = col_map.get(k) or {}
            raw_val = cell.get("value")
            values.append(
                {
                    "key": k,
                    "label": col.get("title", k),
                    "is_consensus": col.get("isConsensus") == "Y",
                    "raw": raw_val if raw_val not in {None, ""} else "-",
                    "num": parse_number(raw_val),
                }
            )
        rows_parsed.append({"title": title, "values": values})

    return {
        "periods": [
            {"key": c.get("key"), "label": c.get("title"), "is_consensus": c.get("isConsensus") == "Y"}
            for c in cols_meta
        ],
        "rows": rows_parsed,
        "summary": raw.get("corporationSummary") or {},
    }


def _fetch_google_news(stock_name: str, limit: int = 8) -> List[Dict[str, Any]]:
    if not stock_name:
        return []
    q = quote(f"{stock_name} 주식")
    url = f"https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"
    xml_text = _http_get(url, timeout=6).text
    root = ET.fromstring(xml_text)
    items = []
    for item in root.findall(".//item")[:limit]:
        title = _strip_html(item.findtext("title", ""))
        link = (item.findtext("link") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        source_el = item.find("source")
        source = source_el.text.strip() if source_el is not None and source_el.text else "Google 뉴스"
        sentiment, score = _classify_text_sentiment(title)
        items.append(
            {
                "title": title,
                "summary": "",
                "source": source,
                "route": "Google 뉴스",
                "datetime": pub_date[:25],
                "link": link,
                "sentiment": sentiment,
                "score": score,
            }
        )
    return items


def _fetch_naver_news(code: str, limit: int = 12) -> List[Dict[str, Any]]:
    url = f"https://m.stock.naver.com/api/news/stock/{code}?pageSize={limit}&page=1"
    raw = _http_get(url, timeout=6).json()
    articles: List[Dict[str, Any]] = []
    blocks = raw if isinstance(raw, list) else [raw]
    for blk in blocks:
        for item in blk.get("items", []):
            title = _strip_html(item.get("title", ""))
            body = _strip_html(item.get("body", ""))
            office_id = item.get("officeId", "")
            article_id = item.get("articleId", "")
            dt = str(item.get("datetime", ""))
            if len(dt) == 12 and dt.isdigit():
                dt = f"{dt[:4]}-{dt[4:6]}-{dt[6:8]} {dt[8:10]}:{dt[10:12]}"
            link = (
                f"https://n.news.naver.com/mnews/article/{office_id}/{article_id}"
                if office_id and article_id
                else ""
            )
            sentiment, score = _classify_text_sentiment(f"{title} {body}")
            articles.append(
                {
                    "title": title,
                    "summary": body[:180],
                    "source": item.get("officeName") or "네이버 증권",
                    "route": "네이버 금융",
                    "datetime": dt,
                    "link": link,
                    "sentiment": sentiment,
                    "score": score,
                }
            )
    return articles[:limit]


def _merge_news(naver_news: List[Dict[str, Any]], google_news: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged = []
    seen_prefixes = set()
    for item in naver_news + google_news:
        norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", item.get("title", ""))[:18].lower()
        if not norm or norm in seen_prefixes:
            continue
        seen_prefixes.add(norm)
        merged.append(item)
    return merged[:16]


def fetch_stock_bundle(code: str, force_refresh: bool = False) -> Dict[str, Any]:
    """Gather comprehensive multi-route Korean stock data in parallel."""
    clean_code = code.strip().upper()
    cache_key = f"stock_bundle:{clean_code}"
    if not force_refresh:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            return cached

    route_status: List[Dict[str, Any]] = []
    route_lock = threading.Lock()

    def timed_call(route_id: str, label: str, fn, *args):
        t0 = time.perf_counter()
        try:
            res = fn(*args)
            elapsed = int((time.perf_counter() - t0) * 1000)
            ok = res is not None and (not isinstance(res, pd.DataFrame) or not res.empty)
            with route_lock:
                route_status.append(
                    {
                        "id": route_id,
                        "label": label,
                        "status": "ok" if ok else "empty",
                        "ms": elapsed,
                    }
                )
            return res
        except Exception as exc:
            elapsed = int((time.perf_counter() - t0) * 1000)
            with route_lock:
                route_status.append(
                    {
                        "id": route_id,
                        "label": label,
                        "status": "error",
                        "ms": elapsed,
                        "error": str(exc)[:100],
                    }
                )
            return None

    daum_headers = {"Referer": "https://finance.daum.net/"}

    with ThreadPoolExecutor(max_workers=10) as pool:
        f_basic = pool.submit(timed_call, "naver_basic", "네이버 실시간/기본 시세", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/basic").json())
        f_integ = pool.submit(timed_call, "naver_integ", "네이버 종합·컨센서스·리서치", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/integration").json())
        f_fin_a = pool.submit(timed_call, "naver_fin_a", "네이버 연간 재무제표", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/finance/annual").json())
        f_fin_q = pool.submit(timed_call, "naver_fin_q", "네이버 분기 재무제표", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/finance/quarter").json())
        f_trend = pool.submit(timed_call, "naver_trend", "네이버 투자자 수급", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/trend").json())
        f_disc = pool.submit(timed_call, "naver_disc", "KRX/공시 정보", lambda: _http_get(f"https://m.stock.naver.com/api/stock/{clean_code}/disclosure?page=1&pageSize=15").json())
        f_nnews = pool.submit(timed_call, "naver_news", "네이버 금융 뉴스", _fetch_naver_news, clean_code, 12)
        f_daum_q = pool.submit(timed_call, "daum_quote", "다음 금융 업종·수익률 교차검증", lambda: _http_get(f"https://finance.daum.net/api/quotes/A{clean_code}", headers=daum_headers).json())
        f_daum_inv = pool.submit(timed_call, "daum_inv", "다음 금융 60일 수급 누적", lambda: _http_get(f"https://finance.daum.net/api/investor/days?symbolCode=A{clean_code}&perPage=60", headers=daum_headers).json())
        f_ohlcv = pool.submit(timed_call, "naver_ohlcv", "네이버 일봉 OHLCV 시세", _fetch_ohlcv_naver, clean_code, 580)

    basic = f_basic.result() or {}
    integ = f_integ.result() or {}
    stock_name = basic.get("stockName") or integ.get("stockName") or ""

    if not stock_name:
        raise ValueError(f"종목 코드 '{clean_code}'에 대한 국내 주식 정보를 찾을 수 없습니다.")

    # Google News depends on stock_name
    google_news = timed_call("google_news", "Google 뉴스 RSS", lambda: _fetch_google_news(stock_name, 8)) or []
    naver_news = f_nnews.result() or []
    merged_news = _merge_news(naver_news, google_news)

    # OHLCV fallback to Yahoo Finance if Naver siseJson failed
    ohlcv_df = f_ohlcv.result()
    exch_info = basic.get("stockExchangeType") or {}
    market_kor = exch_info.get("nameKor") or ("코스피" if basic.get("sosok") == "0" else "코스닥")
    if ohlcv_df is None or ohlcv_df.empty:
        ohlcv_df = timed_call("yahoo_ohlcv", "Yahoo Finance 백업 시세", lambda: _fetch_ohlcv_yahoo(clean_code, market_kor))
    if ohlcv_df is None:
        ohlcv_df = pd.DataFrame()

    # Parse totalInfos map
    total_infos_list = integ.get("totalInfos") or []
    total_map = {item.get("code"): item for item in total_infos_list if item.get("code")}

    # Parse annual & quarterly financials
    fin_annual = _parse_finance_table(f_fin_a.result() or {})
    fin_quarter = _parse_finance_table(f_fin_q.result() or {})

    # Parse disclosures with tagging
    disclosures = []
    for d in f_disc.result() or []:
        title = d.get("title") or ""
        tag = "일반"
        if any(k in title for k in _DISCLOSURE_POSITIVE):
            tag = "긍정"
        elif any(k in title for k in _DISCLOSURE_CAUTION):
            tag = "주의"
        dt = str(d.get("datetime", "")).replace("T", " ")[:16]
        disclosures.append(
            {
                "id": d.get("disclosureId"),
                "title": title,
                "datetime": dt,
                "author": d.get("author") or "KRX/DART",
                "tag": tag,
                "url": f"https://m.stock.naver.com/domestic/stock/{clean_code}/notice",
            }
        )

    # Parse research reports
    researches = []
    for r in integ.get("researches") or []:
        nid = r.get("id")
        wdt = str(r.get("wdt", ""))
        if len(wdt) == 8:
            wdt = f"{wdt[:4]}-{wdt[4:6]}-{wdt[6:]}"
        researches.append(
            {
                "id": nid,
                "broker": r.get("bnm") or "",
                "title": r.get("tit") or "",
                "date": wdt,
                "views": r.get("rcnt") or "0",
                "url": f"https://finance.naver.com/research/company_read.naver?nid={nid}" if nid else "",
            }
        )

    # Parse peer comparison
    peers = []
    for p in integ.get("industryCompareInfo") or []:
        peers.append(
            {
                "code": p.get("itemCode", ""),
                "name": p.get("stockName", ""),
                "market": (p.get("stockExchangeType") or {}).get("nameKor") or "",
                "price": p.get("closePrice", "-"),
                "changeRate": p.get("fluctuationsRatio", "0"),
                "direction": (p.get("compareToPreviousPrice") or {}).get("name", "UNCHANGED"),
                "marketValueEok": round((parse_number(p.get("marketValue")) or 0) / 100.0, 1),
            }
        )

    # Parse supply & demand (merge Naver trend + Daum 60d investor days)
    daum_inv_raw = (f_daum_inv.result() or {}).get("data") or []
    naver_trend_raw = f_trend.result() or integ.get("dealTrendInfos") or []
    investor_days = _build_investor_days(naver_trend_raw, daum_inv_raw)

    daum_q = f_daum_q.result() or {}

    bundle = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "code": clean_code,
        "name": stock_name,
        "market": market_kor,
        "stock_type": basic.get("stockEndType") or "stock",
        "market_status": basic.get("marketStatus") or daum_q.get("marketStatus") or "",
        "quote": {
            "close": parse_number(basic.get("closePrice")) or parse_number(daum_q.get("tradePrice")) or 0.0,
            "close_str": basic.get("closePrice") or "-",
            "change": parse_number(basic.get("compareToPreviousClosePrice")) or 0.0,
            "change_str": basic.get("compareToPreviousClosePrice") or "0",
            "change_rate": parse_number(basic.get("fluctuationsRatio")) or 0.0,
            "direction": (basic.get("compareToPreviousPrice") or {}).get("name", "UNCHANGED"),
            "open": parse_number((total_map.get("openPrice") or {}).get("value")) or daum_q.get("openingPrice"),
            "high": parse_number((total_map.get("highPrice") or {}).get("value")) or daum_q.get("highPrice"),
            "low": parse_number((total_map.get("lowPrice") or {}).get("value")) or daum_q.get("lowPrice"),
            "prev_close": parse_number((total_map.get("lastClosePrice") or {}).get("value")) or daum_q.get("prevClosingPrice"),
            "volume": parse_number((total_map.get("accumulatedTradingVolume") or {}).get("value")) or daum_q.get("accTradeVolume"),
            "volume_str": (total_map.get("accumulatedTradingVolume") or {}).get("value") or "-",
            "trading_value_str": (total_map.get("accumulatedTradingValue") or {}).get("value") or "-",
            "market_cap_str": (total_map.get("marketValue") or {}).get("value") or "-",
            "market_cap_eok": parse_number((total_map.get("marketValue") or {}).get("value")) or (round(daum_q["marketCap"] / 1e8, 1) if daum_q.get("marketCap") else None),
            "market_cap_rank": daum_q.get("marketCapRank"),
            "high_52w": parse_number((total_map.get("highPriceOf52Weeks") or {}).get("value")) or daum_q.get("high52wPrice"),
            "low_52w": parse_number((total_map.get("lowPriceOf52Weeks") or {}).get("value")) or daum_q.get("low52wPrice"),
            "upper_limit": daum_q.get("upperLimitPrice"),
            "lower_limit": daum_q.get("lowerLimitPrice"),
            "foreign_rate": parse_number((total_map.get("foreignRate") or {}).get("value")) or (round(daum_q["foreignRatio"] * 100, 2) if daum_q.get("foreignRatio") else None),
        },
        "valuation": {
            "per": parse_number((total_map.get("per") or {}).get("value")) or daum_q.get("per"),
            "cns_per": parse_number((total_map.get("cnsPer") or {}).get("value")),
            "pbr": parse_number((total_map.get("pbr") or {}).get("value")) or daum_q.get("pbr"),
            "eps": parse_number((total_map.get("eps") or {}).get("value")) or daum_q.get("eps"),
            "cns_eps": parse_number((total_map.get("cnsEps") or {}).get("value")),
            "bps": parse_number((total_map.get("bps") or {}).get("value")) or daum_q.get("bps"),
            "dividend_yield": parse_number((total_map.get("dividendYieldRatio") or {}).get("value")),
            "dps": parse_number((total_map.get("dividend") or {}).get("value")) or daum_q.get("dps"),
            "sector_name": daum_q.get("wicsSectorName") or daum_q.get("sectorName") or "",
            "sector_per": daum_q.get("sectorPer"),
            "sector_change_rate": daum_q.get("wicsSectorChangeRate") or daum_q.get("sectorChangeRate"),
            "debt_ratio_daum": daum_q.get("debtRatio"),
            "listing_date": daum_q.get("listingDate"),
        },
        "period_returns": {
            "5d": _pct_from_daum(daum_q.get("signedChangeRate5daysAgo")),
            "20d": _pct_from_daum(daum_q.get("signedChangeRate20daysAgo")),
            "60d": _pct_from_daum(daum_q.get("signedChangeRate60daysAgo")),
            "120d": _pct_from_daum(daum_q.get("signedChangeRate120daysAgo")),
            "250d": _pct_from_daum(daum_q.get("signedChangeRate250daysAgo")),
        },
        "consensus": {
            "rating": parse_number((integ.get("consensusInfo") or {}).get("recommMean")),
            "target_price": parse_number((integ.get("consensusInfo") or {}).get("priceTargetMean")),
            "date": (integ.get("consensusInfo") or {}).get("createDate") or "",
        },
        "overview": {
            "description": integ.get("description") or daum_q.get("companySummary") or "",
            "summary_points": [
                v for k, v in sorted((fin_annual.get("summary") or {}).items()) if v
            ],
        },
        "financials": {
            "annual": fin_annual,
            "quarter": fin_quarter,
        },
        "investor_days": investor_days,
        "researches": researches,
        "peers": peers,
        "disclosures": disclosures,
        "news": merged_news,
        "ohlcv": ohlcv_df,
        "routes": route_status,
    }

    _CACHE.set(cache_key, bundle, CACHE_TTL_STOCK)
    return bundle


def _pct_from_daum(val: Any) -> Optional[float]:
    num = parse_number(val)
    if num is None:
        return None
    return round(num * 100.0, 2)


def _build_investor_days(naver_rows: List[Dict[str, Any]], daum_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Combine Daum 60d investor history and Naver trend into normalized chronological daily records."""
    by_date: Dict[str, Dict[str, Any]] = {}

    for row in daum_rows:
        dt = str(row.get("date", ""))[:10]
        if not dt:
            continue
        frgn = parse_number(row.get("foreignStraightPurchaseVolume")) or 0.0
        inst = parse_number(row.get("institutionStraightPurchaseVolume")) or 0.0
        indiv = -(frgn + inst)
        rate = row.get("foreignOwnSharesRate")
        by_date[dt] = {
            "date": dt,
            "foreign": int(round(frgn)),
            "institution": int(round(inst)),
            "individual": int(round(indiv)),
            "foreign_ratio": round(float(rate) * 100.0, 2) if rate is not None else None,
            "close": parse_number(row.get("tradePrice")),
            "source": "다음금융",
        }

    for row in naver_rows:
        raw_dt = str(row.get("bizdate", "")).strip()
        if len(raw_dt) == 8 and raw_dt.isdigit():
            dt = f"{raw_dt[:4]}-{raw_dt[4:6]}-{raw_dt[6:]}"
        else:
            dt = raw_dt[:10]
        if not dt:
            continue
        frgn = parse_number(row.get("foreignerPureBuyQuant"))
        inst = parse_number(row.get("organPureBuyQuant"))
        indiv = parse_number(row.get("individualPureBuyQuant"))
        ratio = parse_number(row.get("foreignerHoldRatio"))
        close_p = parse_number(row.get("closePrice"))
        if frgn is None and inst is None:
            continue
        existing = by_date.get(dt, {"date": dt})
        existing.update(
            {
                "date": dt,
                "foreign": int(round(frgn or existing.get("foreign", 0))),
                "institution": int(round(inst or existing.get("institution", 0))),
                "individual": int(round(indiv if indiv is not None else existing.get("individual", 0))),
                "foreign_ratio": ratio if ratio is not None else existing.get("foreign_ratio"),
                "close": close_p if close_p is not None else existing.get("close"),
                "source": "네이버+다음" if dt in by_date else "네이버금융",
            }
        )
        by_date[dt] = existing

    return [by_date[d] for d in sorted(by_date.keys())]
