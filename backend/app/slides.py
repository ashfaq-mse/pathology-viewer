"""
Reading DICOM whole-slide images from S3.

Slides are read with WSIDicom directly from S3 through s3fs (streaming): only
the bytes of the headers and of requested tiles are fetched, the slide is never
copied to local disk.

Opening a slide is the slow step (headers + tile index, up to ~25 s for large
slides without an offset table), so opened slides are kept in memory. Encoded
tiles are cached as well, so revisiting an area is instant.
"""
import io
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache

import s3fs
from upath import UPath
from wsidicom import WsiDicom

from . import config


@dataclass
class LevelInfo:
    index: int        # position for the viewer: 0 = coarsest level
    wsi_level: int    # WSIDicom's level number (log2 of the downsample factor)
    width: int
    height: int
    downsample: float
    tile_width: int
    tile_height: int


class OpenSlide:
    """One opened slide plus the lock that serialises reads from it."""

    def __init__(self, slide_id: str, wsi: WsiDicom):
        self.slide_id = slide_id
        self.wsi = wsi
        self.lock = threading.Lock()
        self.levels = self._build_levels()

    def _build_levels(self) -> list:
        base_width = self.wsi.size.width
        found = []
        for level in self.wsi.levels:
            downsample = base_width / level.size.width
            wsi_level = getattr(level, "level", None)
            if wsi_level is None:
                wsi_level = round(math.log2(downsample))
            found.append((downsample, wsi_level, level))
        found.sort(key=lambda item: item[0], reverse=True)  # coarsest first
        return [
            LevelInfo(
                index=i,
                wsi_level=wsi_level,
                width=level.size.width,
                height=level.size.height,
                downsample=downsample,
                tile_width=level.tile_size.width,
                tile_height=level.tile_size.height,
            )
            for i, (downsample, wsi_level, level) in enumerate(found)
        ]

    def info(self) -> dict:
        mpp = getattr(self.wsi, "mpp", None)
        return {
            "id": self.slide_id,
            "width": self.wsi.size.width,
            "height": self.wsi.size.height,
            "mpp": float(mpp.width) if mpp is not None else None,
            "levels": [vars(level) for level in self.levels],
        }

    def read_tile_jpeg(self, index: int, col: int, row: int) -> bytes:
        level = self.levels[index]
        with self.lock:
            image = self.wsi.read_tile(level.wsi_level, (col, row))
        return encode_jpeg(image)

    def read_thumbnail_jpeg(self, size: int) -> bytes:
        with self.lock:
            image = self.wsi.read_thumbnail((size, size))
        return encode_jpeg(image)


def encode_jpeg(image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=config.JPEG_QUALITY)
    return buffer.getvalue()


class SlideStore:
    """Lists slides in the bucket and keeps the most recently used ones open."""

    def __init__(self):
        self.fs = s3fs.S3FileSystem(**config.S3_STORAGE_OPTIONS)
        self._open: "OrderedDict[str, OpenSlide]" = OrderedDict()
        self._store_lock = threading.Lock()
        self._opening_locks: dict = {}

    def list_slides(self) -> list:
        entries = self.fs.ls(config.S3_BUCKET, detail=True, refresh=True)
        names = [e["name"].rstrip("/").split("/")[-1] for e in entries if e["type"] == "directory"]
        return sorted(names)

    def exists(self, slide_id: str) -> bool:
        return slide_id in self.list_slides()

    def get(self, slide_id: str) -> OpenSlide:
        with self._store_lock:
            if slide_id in self._open:
                self._open.move_to_end(slide_id)
                return self._open[slide_id]
            opening_lock = self._opening_locks.setdefault(slide_id, threading.Lock())

        # Only one request opens a given slide; others wait for it.
        with opening_lock:
            with self._store_lock:
                if slide_id in self._open:
                    return self._open[slide_id]
            path = UPath(f"s3://{config.S3_BUCKET}/{slide_id}", **config.S3_STORAGE_OPTIONS)
            slide = OpenSlide(slide_id, WsiDicom.open(path))
            with self._store_lock:
                self._open[slide_id] = slide
                while len(self._open) > config.MAX_OPEN_SLIDES:
                    _, oldest = self._open.popitem(last=False)
                    oldest.wsi.close()
            return slide


store = SlideStore()


@lru_cache(maxsize=config.TILE_CACHE_SIZE)
def cached_tile(slide_id: str, index: int, col: int, row: int) -> bytes:
    return store.get(slide_id).read_tile_jpeg(index, col, row)


@lru_cache(maxsize=64)
def cached_thumbnail(slide_id: str, size: int) -> bytes:
    return store.get(slide_id).read_thumbnail_jpeg(size)
