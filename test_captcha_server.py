#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from web.captcha_page import start_captcha_server


def main():
    parser = argparse.ArgumentParser(description="Captcha Server Test")
    parser.add_argument(
        "--type",
        default="text",
        choices=["text", "slider", "click", "puzzle", "puzzle_real", "pic_puzzle"],
        help="Captcha type",
    )
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    parser.add_argument("--length", type=int, default=4, help="Captcha length")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")

    args = parser.parse_args()

    print("=" * 50)
    print("Captcha Server Test")
    print("=" * 50)
    print(f"Type: {args.type}")
    print(f"Length: {args.length}")
    print(f"URL: http://localhost:{args.port}")
    print(f"Answer API: http://localhost:{args.port}/api/answer")
    print("=" * 50)
    print()

    config = {
        "length": args.length,
        "title": "Captcha Verification Test",
        "description": f"Enter the {args.length} characters shown in the image.",
    }

    start_captcha_server(
        captcha_type=args.type,
        captcha_config=config,
        host=args.host,
        port=args.port,
        debug=True,
    )


if __name__ == "__main__":
    main()
