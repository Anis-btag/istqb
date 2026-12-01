"""Central configuration. Everything comes from environment variables / .env."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def get_data_dir() -> Path:
    path = Path(os.getenv("DATA_DIR") or BASE_DIR / "data")
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_db_path() -> Path:
    return Path(os.getenv("DB_PATH") or get_data_dir() / "istqb.db")


def screenshots_dir() -> Path:
    path = get_data_dir() / "screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = get_data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_data_path(relative: str) -> Path:
    """Stored file paths are relative to the data directory (portable)."""
    return get_data_dir() / relative


def setup_logging() -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
