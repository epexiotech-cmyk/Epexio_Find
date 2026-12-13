"""
Configuration & Business Logic for Epexio Find Lead Scraper Engine
Includes Dual-Track Funnels, Background Priority Guardrails, and Local Asset Paths.
"""
import os
from typing import Dict, Any, List

# Directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
ASSETS_DIR = os.path.join(BASE_DIR, "assets", "pitch_samples")
ASSET_SUBDIRS = {
    "WEB_DEV": os.path.join(ASSETS_DIR, "web_samples"),
    "ECOMM_APP": os.path.join(ASSETS_DIR, "app_samples"),
    "DIGITAL_MKTG": os.path.join(ASSETS_DIR, "creative_samples")
}

# Default Postal Dataset Filenames
DEFAULT_CSV_PATHS = [
    os.path.join(BASE_DIR, "5c2f62fe-5afa-4119-a499-fec9d604d5bd.csv"),
    os.path.join(BASE_DIR, "All_India_Pincode.csv")
]

# Service Tracks Definition
TRACKS: Dict[str, Dict[str, Any]] = {
    "WEB_DEV": {
        "track_name": "Custom Business Website",
        "keywords": [
            "clinic",
            "diagnostic center",
            "chartered accountant",
            "interior designer",
            "coaching institute",
            "lawyer advocate",
            "automobile garage",
            "car showroom",
            "dental clinic",
            "pathology lab"
        ],
        "require_no_website": True,
        "sample_dir": ASSET_SUBDIRS["WEB_DEV"]
    },
    "ECOMM_APP": {
        "track_name": "B2B / E-Commerce Mobile App",
        "keywords": [
            "wholesaler",
            "manufacturer",
            "distributor",
            "industrial hardware supplier",
            "textile trader",
            "electrical goods wholesaler",
            "fmcg distributor",
            "plastic manufacturer",
            "chemical distributor",
            "plywood wholesaler"
        ],
        "require_no_website": True,
        "sample_dir": ASSET_SUBDIRS["ECOMM_APP"]
    },
    "DIGITAL_MKTG": {
        "track_name": "Social Media & Poster Retainer",
        "keywords": [
            "gym",
            "salon",
            "cafe",
            "spa",
            "jewellery store",
            "boutique",
            "bakery",
            "fitness studio",
            "beauty parlor",
            "family restaurant"
        ],
        "require_no_website": True,
        "sample_dir": ASSET_SUBDIRS["DIGITAL_MKTG"]
    },
    "CUSTOM": {
        "track_name": "Enter Custom Keywords",
        "keywords": [],
        "require_no_website": True,
        "sample_dir": ASSET_SUBDIRS["WEB_DEV"]
    }
}

# Dual-Track Lead Funnel Rules
LEAD_TRACKS = {
    "FRESH": {
        "name": "Fresh Launch / Day-0 Business",
        "min_reviews": 0,
        "max_reviews": 5,
        "min_rating": 0.0,
        "pitch_hook": "Establish digital presence, get indexed on Google, and start generating customer calls before competitors take the local market."
    },
    "AUTHORITY": {
        "name": "Authority Upgrade",
        "min_reviews": 15,
        "max_reviews": 999999,
        "min_rating": 4.2,
        "pitch_hook": "Monetize your existing reputation, stop losing direct inquiries to competitors, and automate customer booking/inquiries."
    }
}

# Background Guardrails & Hardware Optimization
BACKGROUND_PRIORITY_CLASS = "BELOW_NORMAL"
ENABLE_LOCAL_GGUF = False
LLM_THREADS = 4
MAX_BROWSER_WORKERS = 1

# Database and Storage Settings
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "epexio_leads.db")
DEFAULT_EXPORT_CSV = os.path.join(BASE_DIR, "epexio_leads_export.csv")

# Randomized realistic User-Agents for browser stealth
USER_AGENTS: List[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
]

def init_directories():
    """Ensures model and asset staging directories exist on startup with starter files."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    os.makedirs(ASSETS_DIR, exist_ok=True)
    for track_key, sub_path in ASSET_SUBDIRS.items():
        os.makedirs(sub_path, exist_ok=True)
        readme_file = os.path.join(sub_path, "README.txt")
        if not os.path.exists(readme_file):
            with open(readme_file, "w", encoding="utf-8") as f:
                f.write(f"Place your demo portfolio collateral for {track_key} here.\nDrag and drop these files directly into WhatsApp Web or Desktop.")
