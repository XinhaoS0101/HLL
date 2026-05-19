#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import hashlib
from pathlib import Path
from typing import Dict, Set

from PIL import Image


def image_hash(img_path: Path) -> str:
    try:
        with open(img_path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return ""


def deduplicate_directory(dir_path: Path, dry_run: bool = False) -> int:
    if not dir_path.is_dir():
        print(f"[Error] Directory does not exist: {dir_path}")
        return 0

    exts = {".jpg", ".jpeg", ".png", ".webp"}
    files = sorted([f for f in dir_path.iterdir() if f.suffix.lower() in exts])

    seen: Dict[str, Path] = {}
    duplicates: Set[Path] = set()

    print(f"Scanning directory: {dir_path}")
    print(f"  Found {len(files)} image files")

    for f in files:
        h = image_hash(f)
        if not h:
            continue
        if h in seen:
            duplicates.add(f)
            print(f"  [Duplicate] {f.name} matches {seen[h].name}")
        else:
            seen[h] = f

    if not duplicates:
        print("  No duplicate images found")
        return 0

    if dry_run:
        print(f"\n[Dry Run] Would delete {len(duplicates)} duplicate files. Add --confirm to apply.")
        return 0

    for f in duplicates:
        f.unlink()

    print(f"\nDeleted {len(duplicates)} duplicate files; kept {len(seen)} unique files")
    return len(duplicates)


def main():
    parser = argparse.ArgumentParser(description="Remove duplicate files from an image directory")
    parser.add_argument("directory", help="Path to the image directory")
    parser.add_argument(
        "--confirm", action="store_true",
        help="Apply deletion. Defaults to dry-run mode."
    )
    args = parser.parse_args()

    dir_path = Path(args.directory)
    deduplicate_directory(dir_path, dry_run=not args.confirm)


if __name__ == "__main__":
    main()
