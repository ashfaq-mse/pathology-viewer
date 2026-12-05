"""Settings, read from environment variables with local-development defaults."""
import os
from pathlib import Path

S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://127.0.0.1:8333")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "secret123")
S3_BUCKET = os.getenv("S3_BUCKET", "slides")

# Options passed to s3fs: the same login and address everywhere S3 is used.
S3_STORAGE_OPTIONS = {
    "key": S3_ACCESS_KEY,
    "secret": S3_SECRET_KEY,
    "client_kwargs": {"endpoint_url": S3_ENDPOINT},
}

# How many slides stay open at once, and how many encoded tiles stay in memory.
MAX_OPEN_SLIDES = int(os.getenv("MAX_OPEN_SLIDES", "4"))
TILE_CACHE_SIZE = int(os.getenv("TILE_CACHE_SIZE", "2048"))
JPEG_QUALITY = int(os.getenv("JPEG_QUALITY", "85"))

DB_PATH = Path(os.getenv("DB_PATH", "annotations.db"))

# Frontend addresses allowed to call the API (comma-separated).
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
