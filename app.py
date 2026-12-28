"""JUSIC PRO - Korean Stock Multi-Route Analysis & Return Guide Web Application."""

import argparse
import socket
import sys
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

from flask import Flask, jsonify, render_template, request
from werkzeug.serving import make_server

from config import APP_NAME, APP_SUBTITLE, APP_VERSION, DEFAULT_PORT, get_base_dir
from core.analyzer import analyze_stock
from core.backtester import run_all_backtests
from core.indicators import compute_indicators
from core.stock_fetcher import (
    fetch_market_overview,
    fetch_stock_bundle,
    search_domestic_stocks,
)
from core.storage import LocalStorage

BASE_DIR = get_base_dir()
app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.config["JSON_AS_ASCII"] = False
storage = LocalStorage()


@app.after_request
def _add_cors_headers(response):
    """Allow GitHub Pages or external mobile frontends to query the API cleanly."""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.route("/api/<path:_subpath>", methods=["OPTIONS"])
def api_preflight(_subpath: str):
    """Respond cleanly to browser CORS preflight checks."""
    return ("", 204)


def _serialize_stock_analysis(code: str, force_refresh: bool = False) -> Dict[str, Any]:
    bundle = fetch_stock_bundle(code, force_refresh=force_refresh)
    ohlcv_df = bundle.get("ohlcv")
    tech = compute_indicators(ohlcv_df)
    analysis = analyze_stock(bundle, tech)
    backtest = run_all_backtests(ohlcv_df)

    # Record recent view
    recent = storage.record_recent(bundle["code"], bundle["name"], bundle["market"])
    state = storage.get_state()
    in_watchlist = any(item.get("code") == bundle["code"] for item in state.get("watchlist", []))
    memo = (state.get("memos") or {}).get(bundle["code"], "")

    return {
        "fetched_at": bundle["fetched_at"],
        "code": bundle["code"],
        "name": bundle["name"],
        "market": bundle["market"],
        "stock_type": bundle["stock_type"],
        "market_status": bundle["market_status"],
        "quote": bundle["quote"],
        "valuation": bundle["valuation"],
        "period_returns": bundle["period_returns"],
        "consensus": bundle["consensus"],
        "overview": bundle["overview"],
        "financials": bundle["financials"],
        "investor_days": bundle["investor_days"],
        "researches": bundle["researches"],
        "peers": bundle["peers"],
        "disclosures": bundle["disclosures"],
        "news": bundle["news"],
        "routes": bundle["routes"],
        "technical": tech,
        "analysis": analysis,
        "backtest": backtest,
        "user": {
            "in_watchlist": in_watchlist,
            "memo": memo,
            "recent": recent,
        },
    }


@app.route("/")
def index():
    """Render main JUSIC PRO web dashboard."""
    return render_template(
        "index.html",
        app_name=APP_NAME,
        app_subtitle=APP_SUBTITLE,
        app_version=APP_VERSION,
    )


@app.route("/api/health")
def api_health():
    """Health check endpoint."""
    return jsonify({"status": "ok", "app": APP_NAME, "version": APP_VERSION})


@app.route("/api/market")
def api_market():
    """Return domestic/global indices and KRX market rankings."""
    refresh = request.args.get("refresh") == "1"
    try:
        data = fetch_market_overview(force_refresh=refresh)
        return jsonify({"ok": True, "data": data})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/search")
def api_search():
    """Autocomplete search for domestic stocks (KOSPI/KOSDAQ/KONEX)."""
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"ok": True, "items": []})
    try:
        items = search_domestic_stocks(q, limit=12)
        return jsonify({"ok": True, "items": items})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "items": []}), 500


@app.route("/api/stock/<code>")
def api_stock_detail(code: str):
    """Run full multi-route analysis for a specific domestic stock code."""
    refresh = request.args.get("refresh") == "1"
    try:
        payload = _serialize_stock_analysis(code, force_refresh=refresh)
        return jsonify({"ok": True, "data": payload})
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 404
    except Exception as exc:
        return jsonify({"ok": False, "error": f"종목 분석 중 오류가 발생했습니다: {exc}"}), 500


@app.route("/api/compare")
def api_compare():
    """Compare up to 4 domestic stocks side-by-side."""
    raw_codes = request.args.get("codes", "")
    codes: List[str] = []
    for c in raw_codes.split(","):
        cleaned = c.strip().upper()
        if cleaned and cleaned not in codes:
            codes.append(cleaned)
    codes = codes[:4]
    if not codes:
        return jsonify({"ok": False, "error": "비교할 종목 코드를 입력해주세요."}), 400

    def _summarize(code: str) -> Dict[str, Any]:
        bundle = fetch_stock_bundle(code)
        tech = compute_indicators(bundle.get("ohlcv"))
        analysis = analyze_stock(bundle, tech)
        q = bundle["quote"]
        v = bundle["valuation"]
        s = analysis["supply_summary"]
        return {
            "code": bundle["code"],
            "name": bundle["name"],
            "market": bundle["market"],
            "sector": v.get("sector_name") or "-",
            "price": q.get("close"),
            "price_str": q.get("close_str"),
            "change_rate": q.get("change_rate"),
            "total_score": analysis["total_score"],
            "grade": analysis["grade"],
            "stance": analysis["stance"],
            "per": v.get("per"),
            "pbr": v.get("pbr"),
            "roe": analysis["financial_highlights"].get("roe"),
            "op_yoy": analysis["financial_highlights"].get("op_yoy"),
            "dividend_yield": v.get("dividend_yield"),
            "upside_pct": analysis.get("upside_pct"),
            "rsi14": (tech.get("latest") or {}).get("rsi14"),
            "alignment": (tech.get("latest") or {}).get("alignment"),
            "major_20d": (s.get("frgn_20d") or 0) + (s.get("inst_20d") or 0),
            "ret_20d": bundle["period_returns"].get("20d"),
            "ret_60d": bundle["period_returns"].get("60d"),
            "risk_reward": (analysis.get("price_plan") or {}).get("risk_reward_1"),
        }

    results = []
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {code: pool.submit(_summarize, code) for code in codes}
        for code, fut in futures.items():
            try:
                results.append(fut.result())
            except Exception as exc:
                errors.append(f"{code}: {exc}")

    return jsonify({"ok": True, "items": results, "errors": errors})


@app.route("/api/state")
def api_state():
    """Return persisted watchlist, recent searches, and memos."""
    return jsonify({"ok": True, "data": storage.get_state()})


@app.route("/api/watchlist/toggle", methods=["POST"])
def api_watchlist_toggle():
    """Add or remove a stock from the user's watchlist."""
    body = request.get_json(silent=True) or {}
    code = str(body.get("code", "")).strip()
    name = str(body.get("name", "")).strip()
    market = str(body.get("market", "")).strip()
    if not code:
        return jsonify({"ok": False, "error": "종목 코드가 필요합니다."}), 400
    res = storage.toggle_watchlist(code, name or code, market)
    return jsonify({"ok": True, "data": res})


@app.route("/api/memo", methods=["POST"])
def api_save_memo():
    """Save or clear a user memo for a stock."""
    body = request.get_json(silent=True) or {}
    code = str(body.get("code", "")).strip()
    memo = str(body.get("memo", ""))
    if not code:
        return jsonify({"ok": False, "error": "종목 코드가 필요합니다."}), 400
    memos = storage.save_memo(code, memo)
    return jsonify({"ok": True, "memos": memos})


def find_free_port(preferred: int = DEFAULT_PORT) -> int:
    """Return preferred port if free, otherwise allocate an ephemeral port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class ServerThread(threading.Thread):
    """Managed Werkzeug HTTP server thread for clean shutdown."""

    def __init__(self, flask_app: Flask, host: str, port: int) -> None:
        super().__init__(daemon=True)
        self.server = make_server(host, port, flask_app, threaded=True)
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self) -> None:
        self.server.serve_forever()

    def shutdown(self) -> None:
        self.server.shutdown()


def launch_desktop_gui(url: str, server_thread: ServerThread) -> None:
    """Launch minimal Tkinter desktop control panel for the local web app."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(f"{APP_NAME} v{APP_VERSION}")
    root.geometry("440x245")
    root.resizable(False, False)
    root.configure(bg="#0f172a")

    style = ttk.Style()
    style.theme_use("clam")

    frame = tk.Frame(root, bg="#0f172a", padx=22, pady=18)
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text=f"{APP_NAME}  v{APP_VERSION}",
        font=("Malgun Gothic", 15, "bold"),
        fg="#38bdf8",
        bg="#0f172a",
    ).pack(anchor="w")

    tk.Label(
        frame,
        text=APP_SUBTITLE,
        font=("Malgun Gothic", 9),
        fg="#94a3b8",
        bg="#0f172a",
    ).pack(anchor="w", pady=(2, 12))

    status_box = tk.Frame(frame, bg="#1e293b", padx=12, pady=10, highlightbackground="#334155", highlightthickness=1)
    status_box.pack(fill="x", pady=(0, 14))

    tk.Label(
        status_box,
        text="● 로컬 분석 서버 실행 중 (비용 0원 / 다중 루트 실시간 연동)",
        font=("Malgun Gothic", 9, "bold"),
        fg="#34d399",
        bg="#1e293b",
    ).pack(anchor="w")

    tk.Label(
        status_box,
        text=f"접속 주소: {url}",
        font=("Consolas", 10),
        fg="#e2e8f0",
        bg="#1e293b",
    ).pack(anchor="w", pady=(4, 0))

    btn_row = tk.Frame(frame, bg="#0f172a")
    btn_row.pack(fill="x", pady=(4, 0))

    open_btn = tk.Button(
        btn_row,
        text="웹 브라우저에서 열기",
        command=lambda: webbrowser.open(url),
        font=("Malgun Gothic", 10, "bold"),
        bg="#0284c7",
        fg="#ffffff",
        activebackground="#0369a1",
        activeforeground="#ffffff",
        relief="flat",
        padx=14,
        pady=8,
        cursor="hand2",
    )
    open_btn.pack(side="left", expand=True, fill="x", padx=(0, 8))

    def on_close() -> None:
        server_thread.shutdown()
        root.destroy()

    quit_btn = tk.Button(
        btn_row,
        text="서버 종료",
        command=on_close,
        font=("Malgun Gothic", 10),
        bg="#334155",
        fg="#f8fafc",
        activebackground="#dc2626",
        activeforeground="#ffffff",
        relief="flat",
        padx=14,
        pady=8,
        cursor="hand2",
    )
    quit_btn.pack(side="right")

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.after(450, lambda: webbrowser.open(url))
    root.mainloop()


def main() -> None:
    """Entry point supporting both desktop GUI launcher and headless server mode."""
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Local HTTP server port")
    parser.add_argument("--headless", action="store_true", help="Run without Tkinter desktop window")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    server_thread = ServerThread(app, "127.0.0.1", port)
    server_thread.start()

    if args.headless:
        print(f"[{APP_NAME} v{APP_VERSION}] Server listening on {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server_thread.join()
        except KeyboardInterrupt:
            server_thread.shutdown()
            sys.exit(0)
    else:
        try:
            launch_desktop_gui(url, server_thread)
        except Exception:
            print(f"[{APP_NAME} v{APP_VERSION}] Running on {url}", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            server_thread.join()


if __name__ == "__main__":
    main()
