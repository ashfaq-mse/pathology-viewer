"""
Check which slide reader can open each DICOM slide in data/.

For every slide folder it tries:
  1. OpenSlide  (reads local files)
  2. WSIDicom   (optional; skipped if not installed)

and saves a small thumbnail per reader into test_output/, so the colours can
be compared by eye (the "deprecated" test slides have wrong colour metadata).

Run from the project root:  python scripts/test_slides.py
"""
from pathlib import Path

DATA_DIR = Path("data")
OUT_DIR = Path("test_output")
THUMB_SIZE = (512, 512)


def is_dicom(path: Path) -> bool:
    """True if the file has the DICOM signature: a 128-byte preamble, then 'DICM'."""
    if path.name.upper() == "DICOMDIR":
        return False
    try:
        with open(path, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


def test_openslide(slide_dir: Path, files: list) -> str:
    import openslide

    # OpenSlide opens one file and finds the rest of the slide in the same folder.
    # The largest file is the full-resolution level, a safe choice to open.
    main_file = max(files, key=lambda f: f.stat().st_size)
    slide = openslide.OpenSlide(str(main_file))
    w, h = slide.dimensions
    mpp = slide.properties.get("openslide.mpp-x", "?")
    vendor = slide.properties.get("openslide.vendor", "?")
    slide.get_thumbnail(THUMB_SIZE).convert("RGB").save(OUT_DIR / f"{slide_dir.name}_openslide.jpg")
    info = f"{w} x {h} px, {slide.level_count} levels, mpp {mpp}, vendor {vendor}"
    slide.close()
    return info


def test_wsidicom(slide_dir: Path) -> str:
    from wsidicom import WsiDicom

    with WsiDicom.open(slide_dir) as slide:
        w, h = slide.size.width, slide.size.height
        levels = len(slide.levels)
        slide.read_thumbnail(THUMB_SIZE).convert("RGB").save(OUT_DIR / f"{slide_dir.name}_wsidicom.jpg")
    return f"{w} x {h} px, {levels} levels"


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    try:
        import wsidicom  # noqa: F401
        have_wsidicom = True
    except ImportError:
        have_wsidicom = False
        print("WSIDicom not installed, testing OpenSlide only.\n")

    results = []
    for slide_dir in sorted(d for d in DATA_DIR.iterdir() if d.is_dir()):
        files = [f for f in slide_dir.iterdir() if f.is_file() and is_dicom(f)]
        if not files:
            continue
        print(f"== {slide_dir.name}")

        try:
            info = test_openslide(slide_dir, files)
            print(f"   OpenSlide: OK   {info}")
            os_ok = "OK"
        except Exception as err:
            print(f"   OpenSlide: FAIL {type(err).__name__}: {err}")
            os_ok = "FAIL"

        wd_ok = "-"
        if have_wsidicom:
            try:
                info = test_wsidicom(slide_dir)
                print(f"   WSIDicom:  OK   {info}")
                wd_ok = "OK"
            except Exception as err:
                print(f"   WSIDicom:  FAIL {type(err).__name__}: {err}")
                wd_ok = "FAIL"

        results.append((slide_dir.name, os_ok, wd_ok))

    print("\nSummary")
    print(f"{'Slide':24s} {'OpenSlide':10s} WSIDicom")
    for name, os_ok, wd_ok in results:
        print(f"{name:24s} {os_ok:10s} {wd_ok}")
    print(f"\nThumbnails saved in {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
