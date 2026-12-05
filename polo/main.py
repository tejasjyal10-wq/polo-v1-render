"""Uvicorn entrypoint: `uvicorn polo.main:app --host 127.0.0.1 --port 8000`."""
from .api import app

__all__ = ["app"]
