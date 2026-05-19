#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import io
import json
import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional
from urllib.request import Request, urlopen

from PIL import Image

         
from .image_grid_captcha import (
    CATEGORIES,
    DISTRACTOR_QUERIES,
    DEFAULT_UNSPLASH_ACCESS_KEY,
    ImageGridCaptcha,
)

DEFAULT_OUTPUT = Path(__file__).parent / "images" / "image_grid"
DEFAULT_COUNT = 40
REQUEST_DELAY = 0.4                       
DOWNLOAD_WORKERS = 8           


# ---------------------------------------------------------------------------
      
# ---------------------------------------------------------------------------

def fetch_urls(query: str, count: int, access_key: str, timeout: int = 12) -> List[str]:
    if count <= 0 or not access_key:
        return []
    try:
        params = urllib.parse.urlencode({
            "query": query,
            "orientation": "squarish",
            "content_filter": "high",
            "count": min(count, 30),
        })
        req = Request(
            f"https://api.unsplash.com/photos/random?{params}",
            headers={"Authorization": f"Client-ID {access_key}"},
        )
        with urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        if isinstance(raw, dict):
            raw = [raw]
        urls = []
        for item in raw:
            url = (
                item.get("urls", {}).get("regular")
                or item.get("urls", {}).get("small")
            )
            if url:
                urls.append(url)
        return urls
    except Exception as e:
        print(f"    [!] API error (query='{query}'): {e}")
        return []


def download_and_save(url: str, save_path: Path, timeout: int = 20) -> bool:
    try:
        req = Request(url, headers={"User-Agent": "HLL/1.0"})
        with urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.save(save_path, format="JPEG", quality=92)
        return True
    except Exception as e:
        print(f"    [!] Download failed: {e}")
        return False


def count_images(dir_path: Path) -> int:
    if not dir_path.is_dir():
        return 0
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    return sum(1 for f in dir_path.iterdir() if f.suffix.lower() in exts)


# ---------------------------------------------------------------------------
        
# ---------------------------------------------------------------------------

def download_category(
    label: str,
    query: str,
    out_dir: Path,
    target_count: int,
    access_key: str,
) -> int:
    dir_name = ImageGridCaptcha._label_to_dir_name(label)
    dir_path = out_dir / dir_name
    dir_path.mkdir(parents=True, exist_ok=True)

    existing = count_images(dir_path)
    need = target_count - existing

    if need <= 0:
        print(f"  [{label:20s}] already has {existing} images; skipping")
        return existing

    print(f"  [{label:20s}] already has {existing} images; downloading {need} more (query: '{query}')")

    all_urls: List[str] = []
    remaining = need
    while remaining > 0:
        batch_size = min(remaining, 30)
        urls = fetch_urls(query, batch_size, access_key)
        if not urls:
            break
        all_urls.extend(urls)
        remaining -= len(urls)
        if remaining > 0:
            time.sleep(REQUEST_DELAY)

    if not all_urls:
        print(f"    [!] No URLs returned; skipping {label}")
        return existing

    start_idx = existing + 1
    saved = 0
    with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as ex:
        futures = {
            ex.submit(download_and_save, url, dir_path / f"{start_idx + i:04d}.jpg"): i
            for i, url in enumerate(all_urls)
        }
        for fut in as_completed(futures):
            if fut.result():
                saved += 1

    total = existing + saved
    print(f"    -> Saved {saved} images; directory now has {total}: {dir_path}")
    return total


# ---------------------------------------------------------------------------
            
# ---------------------------------------------------------------------------

def collect_all_labels() -> Dict[str, str]:
    labels: Dict[str, str] = {}

    for cat in CATEGORIES:
        labels[cat["label"]] = cat["query"]

    for cat in CATEGORIES:
        d_labels = cat.get("distractor_labels", [])
        d_queries = cat.get("distractors", [])
        for dlabel, dquery in zip(d_labels, d_queries):
            if dlabel and dlabel not in labels:
                labels[dlabel] = dquery

    for label, query in DISTRACTOR_QUERIES.items():
        if label not in labels:
            labels[label] = query

    return labels


# ---------------------------------------------------------------------------
     
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Pre-download images for image-grid CAPTCHAs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--count", type=int, default=DEFAULT_COUNT,
        help=f"Target number of images per category (default: {DEFAULT_COUNT})",
    )
    parser.add_argument(
        "--out", default=str(DEFAULT_OUTPUT),
        help=f"Root output directory for images (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--key",
        default=os.getenv("UNSPLASH_ACCESS_KEY", DEFAULT_UNSPLASH_ACCESS_KEY),
        help="Unsplash API access key. Defaults to UNSPLASH_ACCESS_KEY.",
    )
    parser.add_argument(
        "--labels", nargs="+", metavar="LABEL",
        help="Only download the specified labels. Defaults to all labels.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out)
    all_labels = collect_all_labels()

    if not args.key:
        raise SystemExit(
            "Unsplash access key is required for downloading images. "
            "Set UNSPLASH_ACCESS_KEY or pass --key."
        )

    if args.labels:
        unknown = set(args.labels) - set(all_labels)
        if unknown:
            print(f"[Warning] Unknown labels will be skipped: {', '.join(sorted(unknown))}")
        all_labels = {k: v for k, v in all_labels.items() if k in args.labels}

    if not all_labels:
        print("No labels to download.")
        return

    print(f"Download target: {len(all_labels)} labels, {args.count} images each")
    print(f"Saving to: {out_dir.resolve()}\n")

    total_saved = 0
    for i, (label, query) in enumerate(all_labels.items()):
        n = download_category(label, query, out_dir, args.count, args.key)
        total_saved += n
        if i < len(all_labels) - 1:
            time.sleep(REQUEST_DELAY)

    print(f"\nDone. {len(all_labels)} labels, {total_saved} images total.")
    print(f"\nStart the CAPTCHA server in local-image mode:")
    print(f"  python -m web.captcha_page --type image_grid --image-dir \"{out_dir.resolve()}\"")


if __name__ == "__main__":
    main()
