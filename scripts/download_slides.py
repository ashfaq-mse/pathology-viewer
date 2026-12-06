"""
Download the OpenSlide DICOM test slides and unpack each into its own folder.

    data/<slide name>/<DICOM files>

Some zips contain the .dcm files directly, others contain a sub-folder.
Either way, the files end up directly in data/<slide name>/, because a DICOM
reader finds all pyramid levels of a slide by looking in the same folder.

Slides that are already unpacked are skipped, so the script can be re-run.
Run from the project root:  python scripts/download_slides.py
"""
import os
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

BASE_URL = "https://openslide.cs.cmu.edu/download/openslide-testdata/DICOM/"
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))

# All slides listed on the test data page (as of Nov 2026).
SLIDES = [
    "3DHISTECH-1",
    "3DHISTECH-2",
    "CMU-1-JP2K-33005",
    "CMU-1-JP2K-33005-v2",
    "CMU-1-JP2K-ICT",
    "CMU-1-JP2K-ICT-v2",
    "CMU-1-JP2K-RCT",
    "CMU-1-JP2K-RCT-v2",
    "Hamamatsu-2",
    "JP2K-33003-1",
    "JP2K-33003-1-v2",
    "Leica-4",
]


def is_dicom(path: Path) -> bool:
    """True if the file has the DICOM signature: a 128-byte preamble, then 'DICM'."""
    try:
        with open(path, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


def download(url: str, target: Path, attempts: int = 3) -> None:
    """Download url to target, printing progress. Retries on network errors."""
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                total = int(response.headers.get("Content-Length", 0))
                done = 0
                next_report = 0.0
                start = time.time()
                with open(target, "wb") as out:
                    while chunk := response.read(1024 * 1024):
                        out.write(chunk)
                        done += len(chunk)
                        if total and done / total >= next_report:
                            speed = done / 1e6 / max(time.time() - start, 0.1)
                            print(f"  {done / 1e6:7.1f} / {total / 1e6:.1f} MB  ({speed:.1f} MB/s)", flush=True)
                            next_report += 0.1
            if total and target.stat().st_size != total:
                raise IOError("download incomplete")
            return
        except Exception as err:  # network hiccups are common on long downloads
            print(f"  attempt {attempt} failed: {err}")
            if attempt == attempts:
                raise
            time.sleep(10)


def unpack(zip_path: Path, slide_dir: Path) -> None:
    """Unzip into slide_dir and move all files up if they sit in one sub-folder."""
    slide_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(slide_dir)

    subfolders = [p for p in slide_dir.iterdir() if p.is_dir()]
    loose_files = [p for p in slide_dir.iterdir() if p.is_file()]
    if len(subfolders) == 1 and not loose_files:
        inner = subfolders[0]
        for item in inner.iterdir():
            shutil.move(str(item), slide_dir / item.name)
        inner.rmdir()


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    failed = []

    for i, name in enumerate(SLIDES, start=1):
        slide_dir = DATA_DIR / name
        if slide_dir.is_dir() and any(f.is_file() and is_dicom(f) for f in slide_dir.rglob("*")):
            print(f"[{i}/{len(SLIDES)}] {name}: already there, skipping")
            continue

        print(f"[{i}/{len(SLIDES)}] {name}: downloading")
        zip_path = DATA_DIR / f"{name}.zip"
        try:
            download(BASE_URL + f"{name}.zip", zip_path)
            print(f"  unpacking into {slide_dir}")
            unpack(zip_path, slide_dir)
            zip_path.unlink()
            count = sum(1 for f in slide_dir.rglob("*") if f.is_file() and is_dicom(f))
            print(f"  done: {count} DICOM files")
        except Exception as err:
            print(f"  FAILED: {err}")
            failed.append(name)

    print()
    if failed:
        print("Failed (re-run the script to retry):", ", ".join(failed))
        sys.exit(1)
    print("All slides are in", DATA_DIR.resolve())


if __name__ == "__main__":
    main()
