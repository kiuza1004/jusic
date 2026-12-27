"""Application configuration and constants for JusicPro."""

import os
import sys
import tempfile
from pathlib import Path


def get_base_dir() -> Path:
    """Return bundled base path in PyInstaller frozen mode or project root in dev."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """Return writable user data directory with safe fallbacks."""
    candidates = []
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home())
        candidates.append(Path(local_app_data) / "JusicPro" / "data")
        candidates.append(Path(sys.executable).resolve().parent / "data")
        candidates.append(Path(tempfile.gettempdir()) / "JusicPro" / "data")
    else:
        candidates.append(Path(__file__).resolve().parent / "data")
        candidates.append(Path(tempfile.gettempdir()) / "JusicPro" / "data")

    for target in candidates:
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".write_check"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return target
        except OSError:
            continue
    return candidates[-1]


def get_version() -> str:
    """Read semantic version string from VERSION file."""
    version_file = get_base_dir() / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "1.0.0"


APP_NAME = "JUSIC PRO"
APP_SUBTITLE = "국내 주식 다중 루트 정밀 분석 & 수익 최적화 길잡이"
APP_VERSION = get_version()
DEFAULT_PORT = 5050

CACHE_TTL_MARKET = 60
CACHE_TTL_STOCK = 120
CACHE_TTL_SEARCH = 300

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)

SCORE_WEIGHTS = {
    "fundamental": 25,
    "supply": 25,
    "technical": 25,
    "consensus": 15,
    "sentiment": 10,
}
