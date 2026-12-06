"""
Upload the DICOM whole-slide images from the local data/ folder to S3 storage.

Each slide is a folder of DICOM files (one per pyramid level, plus label,
overview and thumbnail images). Every folder becomes a prefix in the bucket:

    data/Leica-4/<files>  ->  s3://slides/Leica-4/<files>

DICOM files are recognised by their signature ("DICM" at byte 128), not by
their file name: some scanners write files without a .dcm extension.

Uses s3fs, the same S3 library the backend uses for reading, so the project
talks to S3 through one library. Works with any S3-compatible storage; the
defaults match the local rclone S3 server.

Run from the project root:  python scripts/upload_slides.py
"""
import os
import time
from pathlib import Path

import s3fs

S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://127.0.0.1:8333")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "secret123")
S3_BUCKET = os.getenv("S3_BUCKET", "slides")
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))


def is_dicom(path: Path) -> bool:
    """True if the file has the DICOM signature: a 128-byte preamble, then 'DICM'."""
    if path.name.upper() == "DICOMDIR":  # index file, not part of the image
        return False
    try:
        with open(path, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


def main() -> None:
    fs = s3fs.S3FileSystem(
        key=S3_ACCESS_KEY,
        secret=S3_SECRET_KEY,
        client_kwargs={"endpoint_url": S3_ENDPOINT},
    )

    # Wait until the storage server answers (it may still be starting, e.g. in Docker Compose).
    for attempt in range(30):
        try:
            fs.ls("")
            break
        except Exception:
            print(f"Waiting for S3 at {S3_ENDPOINT} ...")
            time.sleep(2)
    else:
        raise SystemExit(f"S3 storage at {S3_ENDPOINT} is not reachable")

    # Create the bucket once; skip if it already exists.
    if fs.exists(S3_BUCKET):
        print(f"Bucket '{S3_BUCKET}' already exists")
    else:
        fs.mkdir(S3_BUCKET)
        print(f"Created bucket '{S3_BUCKET}'")

    # A slide is any folder that contains DICOM files.
    dicom_files = [f for f in DATA_DIR.rglob("*") if f.is_file() and is_dicom(f)]
    slide_dirs = sorted({f.parent for f in dicom_files})
    if not slide_dirs:
        print(f"No DICOM files found in {DATA_DIR.resolve()}")
        return

    for slide_dir in slide_dirs:
        files = sorted(f for f in dicom_files if f.parent == slide_dir)
        total_mb = sum(f.stat().st_size for f in files) / 1e6
        uploaded = 0
        for f in files:
            key = f"{S3_BUCKET}/{slide_dir.name}/{f.name}"
            # Skip objects that are already stored with the same size, so re-runs are fast.
            if fs.exists(key) and fs.size(key) == f.stat().st_size:
                continue
            fs.put(str(f), key)
            uploaded += 1
        print(f"{slide_dir.name}: {len(files)} files, {total_mb:.1f} MB ({uploaded} uploaded, {len(files) - uploaded} already stored)")

    print("Done. Slides in the bucket:")
    for slide_dir in slide_dirs:
        print(f"  s3://{S3_BUCKET}/{slide_dir.name}/")


if __name__ == "__main__":
    main()
