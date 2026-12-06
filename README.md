# Pathology Viewer

A web viewer for DICOM whole-slide images (WSIs). The slides are stored in S3-compatible storage and streamed tile by tile: the backend fetches only the bytes it needs with S3 range requests, so a slide is never downloaded as a whole.

Features: zoom, pan, a mini-map for navigation, a scale bar and magnification display, and polygon or freehand annotations with a label and area, saved per slide.

All 12 DICOM slides from the [OpenSlide test data](https://openslide.cs.cmu.edu/download/openslide-testdata/DICOM/) are supported.

## Quick start (Docker)

Requirements: Docker with Docker Compose.

```bash
git clone https://github.com/ashfaq-mse/pathology-viewer.git
cd pathology-viewer
docker compose up --build
```

Then open http://localhost:3000.

On the first run, the `seed` container downloads the 12 test slides (about 6.3 GB) into `./data` and uploads them to the S3 storage. This takes a while, depending on your connection. Later runs skip files that are already there.

| Service | Port | What it does |
|---|---|---|
| `s3` | 8333 | S3-compatible storage (`rclone serve s3`), bucket `slides` |
| `seed` | | Downloads the slides and uploads them to S3, then exits |
| `backend` | 8000 | FastAPI: slide info, tiles, thumbnails, annotations |
| `frontend` | 3000 | Next.js + OpenLayers viewer |

Stop with `docker compose down`. Slides and annotations are kept in Docker volumes. `docker compose down -v` deletes them.

**Tested on:** Windows 11 with Docker Desktop (8 GB RAM laptop). All images build and all services start, but it was slow there: the laptop ran out of memory, and on Windows, reading slides from a shared folder is slow. That's why the S3 data now lives in a Docker volume. On a machine with more memory, or on Linux, this should not be an issue. If Docker gives you trouble, the manual setup below is what I use day to day.

## Architecture

```
Browser (Next.js + OpenLayers)
   |  GET /api/slides/{id}/tiles/{level}/{col}/{row}.jpg
   v
Backend (FastAPI + WSIDicom + s3fs)
   |  S3 range request: "bytes X to Y of object Z"
   v
S3 storage (rclone serve s3)  ->  bucket "slides"  ->  one prefix per slide
```

1. OpenLayers works out which tiles are visible and requests them from the backend.
2. The backend opens the slide once with WSIDicom directly from S3 (through s3fs and universal-pathlib) and keeps it open.
3. For each tile, WSIDicom reads only that tile's bytes from S3, decodes the frame, and the backend returns a JPEG.
4. Tiles are cached in memory on the backend and in the browser (`Cache-Control`).

### Backend API

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | Status |
| GET | `/api/slides` | Slide IDs in the bucket |
| GET | `/api/slides/{id}` | Size, µm per pixel, pyramid levels |
| GET | `/api/slides/{id}/thumbnail.jpg?size=` | Thumbnail |
| GET | `/api/slides/{id}/tiles/{level}/{col}/{row}.jpg` | One tile |
| GET | `/api/slides/{id}/annotations` | Annotations of a slide |
| POST | `/api/slides/{id}/annotations` | Create an annotation |
| DELETE | `/api/annotations/{id}` | Delete an annotation |

Errors return clear status codes: 404 for an unknown slide or a tile outside the grid, and 422 with the reason when a slide cannot be opened.

## Project structure

```
backend/     FastAPI app (config, slides, annotations, main) + Dockerfile
frontend/    Next.js app (page, SlideList, SlideViewer, AnnotationPanel, MiniMap, api) + Dockerfile
scripts/     download_slides.py, upload_slides.py, reader and streaming tests
docker-compose.yml
```

## Running without Docker

Requirements: Python 3.11, Node.js, and [rclone](https://rclone.org/downloads/).

```bash
# 1. S3 storage
rclone serve s3 --auth-key admin,secret123 --addr 127.0.0.1:8333 ./s3-storage

# 2. Slides (once)
pip install -r backend/requirements.txt
python scripts/download_slides.py
python scripts/upload_slides.py

# 3. Backend
cd backend
python -m uvicorn app.main:app --port 8000

# 4. Frontend
cd frontend
npm install
npm run dev
```

Settings are read from environment variables (`S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `CORS_ORIGINS`, ...), with defaults for this local setup. The frontend reads the backend address from `NEXT_PUBLIC_API_URL`.

## Supported slides

All 12 slides open with correct colours. Their pyramids differ, so the viewer uses each slide's own levels and tile sizes instead of assuming one layout.

| Slide | Size (px) | Levels | Notes |
|---|---|---|---|
| 3DHISTECH-1 | 57,344 × 60,416 | 10 | |
| 3DHISTECH-2 | 267,776 × 370,688 | 10 | About 99 gigapixels, 512 px tiles, no offset table, files without extensions |
| CMU-1-JP2K-33005 | 46,000 × 32,893 | 3 | JPEG 2000, deprecated test file |
| CMU-1-JP2K-33005-v2 | 46,000 × 32,893 | 3 | JPEG 2000 |
| CMU-1-JP2K-ICT | 46,000 × 32,914 | 3 | JPEG 2000 (irreversible colour transform), deprecated test file |
| CMU-1-JP2K-ICT-v2 | 46,000 × 32,914 | 3 | JPEG 2000 (irreversible colour transform) |
| CMU-1-JP2K-RCT | 46,000 × 32,914 | 3 | JPEG 2000 (reversible colour transform), deprecated test file |
| CMU-1-JP2K-RCT-v2 | 46,000 × 32,914 | 3 | JPEG 2000 (reversible colour transform) |
| Hamamatsu-2 | 30,720 × 39,168 | 8 | |
| JP2K-33003-1 | 15,374 × 17,497 | 3 | Deprecated: wrong colour tag in the file. OpenSlide shows wrong colours, WSIDicom shows them correctly |
| JP2K-33003-1-v2 | 15,374 × 17,497 | 3 | YBR_FULL_422 + JPEG 2000. OpenSlide can't open it, WSIDicom can |
| Leica-4 | 23,374 × 22,079 | 3 | Sparse tiling, 4× steps between levels |

"Deprecated" means OpenSlide keeps these older, faulty files on purpose, as tests for viewers. Empty notes: nothing special, standard slides.

DICOM files are recognised by their signature (`DICM` at byte 128), not by file extension.

## Design decisions

- **WSIDicom instead of OpenSlide.** I tested both on all 12 slides. OpenSlide could not open JP2K-33003-1-v2 (YBR_FULL_422 with JPEG 2000) and showed wrong colours for JP2K-33003-1. WSIDicom handled all 12 correctly.
- **Streaming instead of copying slides to local disk.** Only the bytes of the visible tiles are fetched, so opening a 99-gigapixel slide does not mean downloading it.
- **rclone `serve s3` as the storage.** Any S3-compatible server works; only the endpoint changes. I picked rclone because the MinIO community edition is archived and SeaweedFS did not run reliably on Windows.
- **Opened slides are kept in memory** (up to 4, least recently used closed first), because opening is the slow part: up to about 24 seconds for 3DHISTECH-2, which has no offset table, so all frame positions have to be read first. A lock makes sure that only one request opens a slide.
- **The slide's own pyramid.** OpenLayers uses a tile grid built from the DICOM levels, so no image resizing is needed on the server.
- **Annotations in full-resolution pixel coordinates**, stored as GeoJSON in SQLite, so they do not depend on the zoom level. The area is computed in mm² from the pixel spacing.

## Known limitations and next steps

- The first open of a large slide without an offset table is slow. A persistent index or a preprocessing step at upload time would fix this.
- No authentication, and the S3 credentials are fixed demo values.
- Annotations can be created and deleted, but not edited. A real system would store them in DICOM Structured Reports or a shared database.
- DICOMweb (WADO-RS) support would allow reading directly from a PACS (picture archiving and communication system).
- SQLite is enough for one user. For many users: PostgreSQL (with PostGIS for geometry queries).
- Colour management: the slides' ICC profiles are not applied yet.
- No automated tests yet.

## How this was built

I used an AI assistant while building this. The design decisions, testing and debugging were mine: comparing OpenSlide and WSIDicom on all 12 slides, choosing the storage after MinIO and SeaweedFS didn't work out, and tracking down problems such as the empty OpenLayers overview map (replaced with my own mini-map) and slow file sharing in Docker on Windows.
