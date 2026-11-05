"""Download BIRD Mini-Dev (SQLite databases and questions) into data/bird/.

The archive is about 800 MB. Source: https://github.com/bird-bench/mini_dev
Licence: CC BY-SA 4.0.

Usage: python scripts/download_bird.py
"""

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ARCHIVE = DATA / "minidev.zip"
TARGET = DATA / "bird"


def download() -> None:
    if ARCHIVE.exists():
        print(f"Already downloaded: {ARCHIVE}")
        return
    print(f"Downloading {URL} (about 800 MB)...")
    partial = ARCHIVE.with_suffix(".part")
    with urllib.request.urlopen(URL) as response, open(partial, "wb") as out:
        total = int(response.headers.get("Content-Length", 0))
        done = 0
        while chunk := response.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / total:6.1%}", end="", flush=True)
    print()
    partial.rename(ARCHIVE)


def extract() -> None:
    """Keep only what the project uses: the SQLite databases and the SQLite question file."""
    TARGET.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        for member in archive.infolist():
            name = member.filename
            if member.is_dir() or "__MACOSX" in name:
                continue
            parts = Path(name).parts
            if "dev_databases" in parts:
                # .../dev_databases/<db_id>/<db_id>.sqlite and its description CSVs
                relative = Path(*parts[parts.index("dev_databases"):])
            elif Path(name).name == "mini_dev_sqlite.json":
                relative = Path("mini_dev_sqlite.json")
            else:
                continue
            destination = TARGET / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, open(destination, "wb") as dst:
                shutil.copyfileobj(src, dst)

    databases = sorted(p.name for p in (TARGET / "dev_databases").iterdir() if p.is_dir())
    print(f"Extracted {len(databases)} databases to {TARGET / 'dev_databases'}: {', '.join(databases)}")
    if not (TARGET / "mini_dev_sqlite.json").exists():
        sys.exit("mini_dev_sqlite.json was not found in the archive; check its layout.")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    download()
    extract()
