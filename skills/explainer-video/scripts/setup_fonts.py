#!/usr/bin/env python3
"""Download SIL Open Font License (OFL) fonts required by explainer-video.

- NotoSerifSC-Regular.ttf: Covers Simplified/Traditional Chinese (including rare
  Tang Esoteric mantra characters) and Sanskrit IAST diacritics.
- YujiSyuku-Regular.ttf: Traditional calligraphic brush font for titles & chapter cards.
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parent.parent / "resources" / "fonts"

FONT_URLS = {
    "NotoSerifSC-Regular.ttf": (
        "https://github.com/google/fonts/raw/main/ofl/notoserifsc/NotoSerifSC%5Bwght%5D.ttf"
    ),
    "YujiSyuku-Regular.ttf": (
        "https://github.com/google/fonts/raw/main/ofl/yujisyuku/YujiSyuku-Regular.ttf"
    ),
}


def download_font(filename: str, force: bool = False) -> Path:
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    dest = FONTS_DIR / filename
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"[skip] {dest.name} already exists ({dest.stat().st_size:,} bytes)")
        return dest

    url = FONT_URLS[filename]
    print(f"[download] {filename} from {url} ...")
    urllib.request.urlretrieve(url, dest)
    print(f"[saved] {dest} ({dest.stat().st_size:,} bytes)")
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description="Download open-source fonts for explainer-video")
    parser.add_argument("--force", action="store_true", help="Re-download existing fonts")
    args = parser.parse_args()
    for fname in FONT_URLS:
        download_font(fname, force=args.force)


if __name__ == "__main__":
    main()
