"""Generate static GitHub Pages bundle with live KRX snapshots for JUSIC PRO."""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import app as jusic_app  # noqa: E402
from config import APP_NAME, APP_SUBTITLE, APP_VERSION  # noqa: E402
from core.stock_fetcher import _http_get, fetch_market_overview  # noqa: E402

CURATED_CODES = [
    "005930", "000660", "373220", "207940", "005380", "000270", "068270",
    "035420", "035720", "012450", "105560", "055550", "005490", "028260",
    "006400", "009150", "034020", "329180", "259960", "051910", "096770",
    "017670", "003550", "042700", "196170", "247540", "086520", "028300",
    "141080", "145020", "214450", "214150",
]


def _fetch_market_directory(pages_per_market: int = 5) -> List[Dict[str, str]]:
    """Collect top KOSPI/KOSDAQ stocks for instant client-side search on GitHub Pages."""
    tasks = []
    for market, market_kor in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
        for page in range(1, pages_per_market + 1):
            tasks.append((market, market_kor, page))

    def _fetch_page(item):
        market, market_kor, page = item
        url = f"https://m.stock.naver.com/api/stocks/marketValue/{market}?page={page}&pageSize=100"
        data = _http_get(url, timeout=6).json()
        out = []
        for row in data.get("stocks", []):
            code = str(row.get("itemCode", "")).strip()
            name = str(row.get("stockName", "")).strip()
            if code and name:
                out.append(
                    {
                        "code": code,
                        "name": name,
                        "market": market_kor,
                        "typeCode": market,
                    }
                )
        return out

    items: List[Dict[str, str]] = []
    seen = set()
    with ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(_fetch_page, tasks):
            for entry in res:
                if entry["code"] not in seen:
                    seen.add(entry["code"])
                    items.append(entry)
    return items


def build_pages(output_dir: Path | None = None, max_stocks: int = 60) -> None:
    """Build static HTML, assets, and pre-computed stock snapshots into dist_pages/."""
    out = output_dir or (ROOT_DIR / "dist_pages")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / ".nojekyll").write_text("", encoding="utf-8")

    # 1. Copy static assets
    shutil.copytree(ROOT_DIR / "static", out / "static")

    # 2. Render index.html in static GitHub Pages mode
    with jusic_app.app.test_request_context("/"):
        html = jusic_app.render_template(
            "index.html",
            app_name=APP_NAME,
            app_subtitle=APP_SUBTITLE,
            app_version=APP_VERSION,
        )
    html = html.replace('href="/static/', 'href="./static/').replace('src="/static/', 'src="./static/')
    inject = '<script>window.JUSIC_STATIC_MODE = true;</script>\n  <script src="./static/js/app.js">'
    html = html.replace('<script src="./static/js/app.js">', inject)
    (out / "index.html").write_text(html, encoding="utf-8")

    # 3. Fetch market overview
    data_dir = out / "static_data"
    stocks_dir = data_dir / "stocks"
    stocks_dir.mkdir(parents=True, exist_ok=True)

    print("Fetching market overview...")
    market = fetch_market_overview(force_refresh=True)
    (data_dir / "market.json").write_text(
        json.dumps({"ok": True, "data": market}, ensure_ascii=False),
        encoding="utf-8",
    )

    # 4. Collect target stock codes (curated + all market ranking movers)
    target_codes: List[str] = []
    seen_codes = set()
    for code in CURATED_CODES:
        if code not in seen_codes:
            seen_codes.add(code)
            target_codes.append(code)
    for rank_list in (market.get("rankings") or {}).values():
        for row in rank_list:
            c = str(row.get("code", "")).strip()
            if c and c not in seen_codes:
                seen_codes.add(c)
                target_codes.append(c)
    target_codes = target_codes[:max_stocks]

    # 5. Build full stock analysis snapshots in parallel
    print(f"Generating snapshots for {len(target_codes)} Korean stocks...")
    snapshot_meta: Dict[str, Dict[str, str]] = {}

    def _build_one(code: str) -> tuple[str, Dict[str, Any]]:
        payload = jusic_app._serialize_stock_analysis(code, force_refresh=True)
        # Keep static JSON clean without local user state
        payload["user"] = {"in_watchlist": False, "memo": "", "recent": []}
        return code, payload

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(_build_one, c): c for c in target_codes}
        for fut in as_completed(futures):
            code = futures[fut]
            try:
                c, payload = fut.result()
                (stocks_dir / f"{c}.json").write_text(
                    json.dumps({"ok": True, "data": payload}, ensure_ascii=False),
                    encoding="utf-8",
                )
                snapshot_meta[c] = {
                    "code": c,
                    "name": payload["name"],
                    "market": payload["market"],
                }
            except Exception as exc:
                print(f"  [WARN] skipped {code}: {exc}")

    # 6. Build search index across top ~1000 KRX stocks + snapshot stocks
    try:
        directory = _fetch_market_directory(pages_per_market=5)
    except Exception as exc:
        print(f"  [WARN] market directory fetch failed: {exc}")
        directory = []

    merged_search: List[Dict[str, Any]] = []
    search_seen = set()
    for code, meta in snapshot_meta.items():
        search_seen.add(code)
        merged_search.append({**meta, "has_snapshot": True})
    for entry in directory:
        if entry["code"] not in search_seen:
            search_seen.add(entry["code"])
            merged_search.append({**entry, "has_snapshot": False})

    search_payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "snapshot_codes": sorted(snapshot_meta.keys()),
        "items": merged_search,
    }
    (data_dir / "search.json").write_text(
        json.dumps(search_payload, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Pages build complete: {len(snapshot_meta)} stock snapshots, {len(merged_search)} search entries.")


if __name__ == "__main__":
    build_pages()
