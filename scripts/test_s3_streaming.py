"""
Check that WSIDicom can read every slide directly from S3 storage (streaming),
without copying the slide to the local disk first.

For each slide prefix in the bucket it:
  1. opens the slide from s3://<bucket>/<slide>/
  2. reads a thumbnail
  3. reads a few 256x256 tiles at full resolution
and prints how long each step took.

Needs the S3 server running (rclone) and:  pip install s3fs
Run from the project root:  python scripts/test_s3_streaming.py
"""
import os
import time

import s3fs
from upath import UPath
from wsidicom import WsiDicom

S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://127.0.0.1:8333")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "secret123")
S3_BUCKET = os.getenv("S3_BUCKET", "slides")

STORAGE_OPTIONS = {
    "key": S3_ACCESS_KEY,
    "secret": S3_SECRET_KEY,
    "client_kwargs": {"endpoint_url": S3_ENDPOINT},
}


def main() -> None:
    fs = s3fs.S3FileSystem(**STORAGE_OPTIONS)
    slides = sorted(p.rstrip("/").split("/")[-1] for p in fs.ls(S3_BUCKET))
    print(f"Found {len(slides)} slides in s3://{S3_BUCKET}/\n")

    results = []
    for name in slides:
        path = UPath(f"s3://{S3_BUCKET}/{name}", **STORAGE_OPTIONS)
        print(f"== {name}")
        try:
            t0 = time.time()
            slide = WsiDicom.open(path)
            t_open = time.time() - t0

            t0 = time.time()
            slide.read_thumbnail((512, 512))
            t_thumb = time.time() - t0

            # Read 4 tiles from the middle of the full-resolution level.
            w, h = slide.size.width, slide.size.height
            t0 = time.time()
            for i in range(4):
                slide.read_region((w // 2 + i * 256, h // 2), 0, (256, 256))
            t_tiles = (time.time() - t0) / 4

            slide.close()
            print(f"   OK  open {t_open:.1f}s, thumbnail {t_thumb:.1f}s, tile {t_tiles * 1000:.0f} ms each")
            results.append((name, "OK", f"{t_open:.1f}s", f"{t_tiles * 1000:.0f} ms"))
        except Exception as err:
            print(f"   FAIL {type(err).__name__}: {err}")
            results.append((name, "FAIL", "-", "-"))

    print("\nSummary")
    print(f"{'Slide':24s} {'Result':7s} {'Open':7s} Tile")
    for row in results:
        print(f"{row[0]:24s} {row[1]:7s} {row[2]:7s} {row[3]}")


if __name__ == "__main__":
    main()
