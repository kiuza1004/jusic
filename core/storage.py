"""Local JSON persistence for watchlist, recent searches, and investment memos."""

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from config import get_data_dir

_LOCK = threading.Lock()
_DEFAULT_WATCHLIST = [
    {"code": "005930", "name": "삼성전자", "market": "코스피", "memo": "대표 반도체 대형주"},
    {"code": "000660", "name": "SK하이닉스", "market": "코스피", "memo": "AI/HBM 수혜 핵심주"},
    {"code": "035420", "name": "NAVER", "market": "코스피", "memo": "국내 대표 플랫폼"},
    {"code": "196170", "name": "알테오젠", "market": "코스닥", "memo": "코스닥 바이오 시총 상위"},
]


class LocalStorage:
    """Thread-safe local JSON state store for user watchlists and notes."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or get_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.data_dir / "user_state.json"

    def _load(self) -> Dict[str, Any]:
        if not self.state_file.exists():
            state = {
                "watchlist": list(_DEFAULT_WATCHLIST),
                "recent": [],
                "memos": {},
            }
            self._save(state)
            return state
        try:
            raw = self.state_file.read_text(encoding="utf-8")
            data = json.loads(raw)
            data.setdefault("watchlist", list(_DEFAULT_WATCHLIST))
            data.setdefault("recent", [])
            data.setdefault("memos", {})
            return data
        except (OSError, json.JSONDecodeError):
            return {"watchlist": list(_DEFAULT_WATCHLIST), "recent": [], "memos": {}}

    def _save(self, state: Dict[str, Any]) -> None:
        tmp_file = self.state_file.with_suffix(".tmp")
        tmp_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_file.replace(self.state_file)

    def get_state(self) -> Dict[str, Any]:
        """Return full watchlist, recent searches, and stock memos."""
        with _LOCK:
            return self._load()

    def toggle_watchlist(self, code: str, name: str, market: str = "") -> Dict[str, Any]:
        """Add or remove a stock from the watchlist."""
        with _LOCK:
            state = self._load()
            wl: List[Dict[str, Any]] = state["watchlist"]
            existing = [item for item in wl if item.get("code") == code]
            if existing:
                state["watchlist"] = [item for item in wl if item.get("code") != code]
                added = False
            else:
                wl.insert(
                    0,
                    {
                        "code": code,
                        "name": name,
                        "market": market,
                        "memo": "",
                        "added_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    },
                )
                added = True
            self._save(state)
            return {"added": added, "watchlist": state["watchlist"]}

    def record_recent(self, code: str, name: str, market: str = "") -> List[Dict[str, Any]]:
        """Record a recently searched stock (max 12 entries)."""
        with _LOCK:
            state = self._load()
            recent = [item for item in state["recent"] if item.get("code") != code]
            recent.insert(
                0,
                {
                    "code": code,
                    "name": name,
                    "market": market,
                    "viewed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                },
            )
            state["recent"] = recent[:12]
            self._save(state)
            return state["recent"]

    def save_memo(self, code: str, memo: str) -> Dict[str, str]:
        """Save or delete a user investment memo for a stock code."""
        with _LOCK:
            state = self._load()
            cleaned = memo.strip()
            if cleaned:
                state["memos"][code] = cleaned
            else:
                state["memos"].pop(code, None)
            for item in state["watchlist"]:
                if item.get("code") == code:
                    item["memo"] = cleaned
            self._save(state)
            return state["memos"]
