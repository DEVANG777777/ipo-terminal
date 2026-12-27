import os
import shutil
import socket
import sys
from pathlib import Path
from dotenv import load_dotenv

# Fix Windows IPv6 stall when connecting to Google Gemini API (83s -> 0.6s!)
_ORIG_GETADDRINFO = socket.getaddrinfo


def _ipv4_prefer_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if host and str(host) not in ("localhost", "127.0.0.1", "::1"):
        try:
            return _ORIG_GETADDRINFO(host, port, socket.AF_INET, type, proto, flags)
        except socket.gaierror:
            pass
    return _ORIG_GETADDRINFO(host, port, family, type, proto, flags)


socket.getaddrinfo = _ipv4_prefer_getaddrinfo

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
REPORTS_DIR = DATA_DIR / "reports"
DB_PATH = DATA_DIR / "ipo_terminal.db"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
ENV_PATH = BASE_DIR / ".env"

load_dotenv(ENV_PATH)

for d in (DATA_DIR, UPLOADS_DIR, REPORTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

AVAILABLE_MODELS = [
    {
        "id": "gemini-3.5-flash-lite",
        "name": "Gemini 3.5 Flash-Lite (Recommended — Ultra Fast ⚡)",
        "description": "2–3 સેકન્ડમાં પ્રતિસાદ! 480+ પાનાંના DRHP/RHP માટે સૌથી ઝડપી અને સ્થિર મોડેલ.",
    },
    {
        "id": "gemini-3.1-flash-lite",
        "name": "Gemini 3.1 Flash-Lite (Fastest Backup ⚡)",
        "description": "1.5 સેકન્ડમાં પ્રતિસાદ! ઓછા ક્વોટામાં અત્યંત ઝડપી વિશ્લેષણ.",
    },
    {
        "id": "gemini-helium",
        "name": "Gemini Helium (Standard — Slow on Free Tier)",
        "description": "વધુ ઊંડા વિશ્લેષણ માટે (ક્યારેક હાઈ-ડિમાન્ડ પર ધીમું થઈ શકે).",
    },
    {
        "id": "gemini-4-neon",
        "name": "Gemini 4 Neon (Deep Analysis — Paid Tier)",
        "description": "જટિલ 500+ પાનાંના RHP અને ઊંડા ફોરેન્સિક વિશ્લેષણ માટે.",
    },
    {
        "id": "gemini-4-carbon",
        "name": "Gemini 4 Carbon (Maximum Reasoning — Paid Tier)",
        "description": "સૌથી ઊંડું મલ્ટી-મોડલ તર્ક અને લાઈવ માર્કેટ સરખામણી માટે.",
    },
]

DEFAULT_MODEL = "gemini-3.5-flash-lite"

CHROME_CANDIDATES = [
    # Windows
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    # macOS
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    # Linux
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/microsoft-edge",
    "/snap/bin/chromium",
]

CHROME_BIN_NAMES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
    "chrome",
    "msedge",
    "brave-browser",
)


def find_browser_executable() -> str | None:
    env_browser = os.getenv("CHROME_PATH")
    if env_browser and Path(env_browser).exists():
        return env_browser
    for name in CHROME_BIN_NAMES:
        found = shutil.which(name)
        if found and Path(found).exists():
            return found
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    if sys.platform == "darwin":
        alt = Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if alt.exists():
            return str(alt)
    return None
