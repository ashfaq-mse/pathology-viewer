"""
Pathology viewer API.

    GET    /api/health
    GET    /api/slides                              list of slides in the bucket
    GET    /api/slides/{id}                         size, pixel spacing, pyramid levels
    GET    /api/slides/{id}/thumbnail.jpg
    GET    /api/slides/{id}/tiles/{level}/{col}/{row}.jpg
    GET    /api/slides/{id}/annotations
    POST   /api/slides/{id}/annotations
    DELETE /api/annotations/{annotation_id}

Run from the backend folder:  uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from . import annotations, config
from .slides import cached_thumbnail, cached_tile, store

app = FastAPI(title="Pathology Viewer API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

JPEG_HEADERS = {"Cache-Control": "public, max-age=3600"}


@app.on_event("startup")
def startup() -> None:
    annotations.init_db()


def _require_slide(slide_id: str) -> None:
    if not store.exists(slide_id):
        raise HTTPException(status_code=404, detail=f"Slide '{slide_id}' not found")


def _open_or_fail(slide_id: str):
    try:
        return store.get(slide_id)
    except Exception as err:  # a slide that cannot be read should not crash the server
        raise HTTPException(status_code=422, detail=f"Slide '{slide_id}' could not be opened: {err}")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/slides")
def list_slides() -> list:
    return [{"id": name} for name in store.list_slides()]


@app.get("/api/slides/{slide_id}")
def slide_info(slide_id: str) -> dict:
    _require_slide(slide_id)
    return _open_or_fail(slide_id).info()


@app.get("/api/slides/{slide_id}/thumbnail.jpg")
def thumbnail(slide_id: str, size: int = 256) -> Response:
    _require_slide(slide_id)
    _open_or_fail(slide_id)
    return Response(cached_thumbnail(slide_id, min(size, 1024)), media_type="image/jpeg", headers=JPEG_HEADERS)


@app.get("/api/slides/{slide_id}/tiles/{level}/{col}/{row}.jpg")
def tile(slide_id: str, level: int, col: int, row: int) -> Response:
    slide = _open_or_fail(slide_id)
    if not 0 <= level < len(slide.levels):
        raise HTTPException(status_code=404, detail="Level out of range")
    info = slide.levels[level]
    cols = -(-info.width // info.tile_width)    # ceiling division
    rows = -(-info.height // info.tile_height)
    if not (0 <= col < cols and 0 <= row < rows):
        raise HTTPException(status_code=404, detail="Tile out of range")
    return Response(cached_tile(slide_id, level, col, row), media_type="image/jpeg", headers=JPEG_HEADERS)


@app.get("/api/slides/{slide_id}/annotations")
def get_annotations(slide_id: str) -> list:
    return annotations.list_for_slide(slide_id)


@app.post("/api/slides/{slide_id}/annotations", status_code=201)
def add_annotation(slide_id: str, annotation: annotations.AnnotationIn) -> dict:
    _require_slide(slide_id)
    return annotations.create(slide_id, annotation)


@app.delete("/api/annotations/{annotation_id}", status_code=204)
def remove_annotation(annotation_id: int) -> Response:
    if not annotations.delete(annotation_id):
        raise HTTPException(status_code=404, detail="Annotation not found")
    return Response(status_code=204)
