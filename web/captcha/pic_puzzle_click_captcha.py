# -*- coding: utf-8 -*-

import base64
import io
import json
import os
import random
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw

from .base import BaseCaptcha, CaptchaType, CaptchaResult


class PicPuzzleClickCaptcha(BaseCaptcha):

    DEFAULT_UNSPLASH_ACCESS_KEY = ""

    def __init__(
        self,
        rows: int = 3,
        cols: int = 4,
        tile_size: int = 96,
        gap: int = 6,
        unsplash_access_key: Optional[str] = None,
        unsplash_secret_key: Optional[str] = None,
        unsplash_query: str = "nature",
        difficulty: str = "normal",
        **kwargs,
    ):
        super().__init__(CaptchaType.PUZZLE, **kwargs)

        if rows <= 1 or cols <= 1:
            raise ValueError("rows and cols must be greater than 1")
        if tile_size < 48:
            raise ValueError("tile_size should be >= 48")

        if difficulty == "easy":
            self.gap = 0
            self.border_radius = 0
            self.swap_count = 1
        elif difficulty == "hard":
            self.gap = 6
            self.border_radius = 8
            self.swap_count = 2
        else:
            self.gap = 4
            self.border_radius = 4
            self.swap_count = 1

        if gap != 6:
            self.gap = gap

        self.difficulty = difficulty
        self.rows = rows
        self.cols = cols
        self.tile_size = tile_size
        self.unsplash_access_key = (
            unsplash_access_key
            or os.getenv("UNSPLASH_ACCESS_KEY")
            or self.DEFAULT_UNSPLASH_ACCESS_KEY
        )
        self.unsplash_secret_key = unsplash_secret_key
        self.unsplash_query = (unsplash_query or "nature").strip()

        self.width = self.cols * self.tile_size
        self.height = self.rows * self.tile_size

        self._pieces_base64: List[str] = []
        self._shuffled_order: List[int] = []
        self._swap_pairs: List[Tuple[int, int]] = []

    @staticmethod
    def _pair_to_answer(a: int, b: int) -> str:
        left, right = sorted((int(a), int(b)))
        return f"{left}-{right}"

    def _fetch_unsplash_image(self) -> Image.Image:
        if not self.unsplash_access_key:
            return self._build_fallback_image()

        try:
            params = urllib.parse.urlencode(
                {
                    "orientation": "landscape",
                    "query": self.unsplash_query,
                    "content_filter": "high",
                }
            )
            api_url = f"https://api.unsplash.com/photos/random?{params}"
            req = Request(
                api_url,
                headers={"Authorization": f"Client-ID {self.unsplash_access_key}"},
            )
            with urlopen(req, timeout=12) as resp:
                raw = json.loads(resp.read().decode("utf-8"))

            image_url = (
                raw.get("urls", {}).get("regular")
                or raw.get("urls", {}).get("full")
                or raw.get("urls", {}).get("small")
            )
            if not image_url:
                return self._build_fallback_image()

            img_req = Request(image_url, headers={"User-Agent": "HLL/1.0"})
            with urlopen(img_req, timeout=12) as img_resp:
                data = img_resp.read()

            return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:
            print(f"[PicPuzzleClickCaptcha] Unsplash fetch failed, use fallback: {e}")
            return self._build_fallback_image()

    def _build_fallback_image(self) -> Image.Image:
        img = Image.new("RGB", (self.width, self.height))
        draw = ImageDraw.Draw(img)

        for y in range(self.height):
            ratio = y / max(self.height - 1, 1)
            r = int(70 + ratio * 110)
            g = int(120 + ratio * 70)
            b = int(180 - ratio * 80)
            draw.line([(0, y), (self.width, y)], fill=(r, g, b))

        for _ in range(18):
            x1 = random.randint(0, self.width - 10)
            y1 = random.randint(0, self.height - 10)
            x2 = min(self.width, x1 + random.randint(30, 120))
            y2 = min(self.height, y1 + random.randint(20, 90))
            color = (
                random.randint(120, 245),
                random.randint(120, 245),
                random.randint(120, 245),
            )
            draw.ellipse([x1, y1, x2, y2], fill=color)

        return img

    def _crop_to_ratio_and_resize(self, image: Image.Image) -> Image.Image:
        target_ratio = self.cols / self.rows
        src_w, src_h = image.size
        src_ratio = src_w / src_h if src_h else target_ratio

        if src_ratio > target_ratio:
            crop_h = src_h
            crop_w = int(round(crop_h * target_ratio))
        else:
            crop_w = src_w
            crop_h = int(round(crop_w / target_ratio))

        left = max((src_w - crop_w) // 2, 0)
        top = max((src_h - crop_h) // 2, 0)
        cropped = image.crop((left, top, left + crop_w, top + crop_h))
        return cropped.resize((self.width, self.height), Image.Resampling.LANCZOS)

    def _split_to_pieces_base64(self, image: Image.Image) -> List[str]:
        pieces: List[str] = []
        for r in range(self.rows):
            for c in range(self.cols):
                left = c * self.tile_size
                top = r * self.tile_size
                piece = image.crop(
                    (left, top, left + self.tile_size, top + self.tile_size)
                )
                buff = io.BytesIO()
                piece.save(buff, format="PNG")
                pieces.append(base64.b64encode(buff.getvalue()).decode("utf-8"))
        return pieces

    def generate(self) -> Dict[str, Any]:
        image = self._fetch_unsplash_image()
        image = self._crop_to_ratio_and_resize(image)
        self._pieces_base64 = self._split_to_pieces_base64(image)

        piece_count = self.rows * self.cols
        order = list(range(piece_count))
        self._swap_pairs = []

        for _ in range(self.swap_count):
            a, b = random.sample(range(piece_count), 2)
            order[a], order[b] = order[b], order[a]
            self._swap_pairs.append((a, b))

        self._shuffled_order = order
        self._answer = ",".join(
            self._pair_to_answer(a, b) for a, b in self._swap_pairs
        )
        self._generated = True

        return {
            "type": "pic_puzzle_click",
            "rows": self.rows,
            "cols": self.cols,
            "tile_size": self.tile_size,
            "gap": self.gap,
            "pieces": self._pieces_base64,
            "shuffled_order": self._shuffled_order,
        }

    def render_html(self) -> str:
        if not self._generated:
            self.generate()

        pieces_json = json.dumps(self._pieces_base64, ensure_ascii=False)
        order_json = json.dumps(self._shuffled_order, ensure_ascii=False)

        if self.swap_count == 1:
            instruction = "Click a tile to select it, then click another tile to swap them"
        else:
            instruction = f"Swap {self.swap_count} pairs of tiles to restore the image"

        return f"""
        <div class="pic-puzzle-captcha" style="user-select:none;">
            <div style="text-align:center; margin-bottom: 12px; padding: 10px 12px;
                        background: linear-gradient(135deg, #f0f9ff, #e0f2fe);
                        border-radius: 10px; border: 1px solid #bae6fd;">
                <span style="color: #0369a1; font-weight: 600;">
                    {instruction}
                </span>
            </div>

            <div id="pic-puzzle-grid" style="
                margin: 0 auto;
                width: min(100%, {self.cols * self.tile_size + (self.cols - 1) * self.gap + 16}px);
                display: grid;
                grid-template-columns: repeat({self.cols}, minmax(0, 1fr));
                gap: {self.gap}px;
                padding: 8px;
                background: #f8fafc;
                border-radius: 12px;
                border: 1px solid #e2e8f0;
            "></div>

            <div id="pic-puzzle-hint" style="text-align:center; margin-top: 10px;
                                             font-size: 13px; color:#64748b;">
                Click a tile to select · Click another to swap
            </div>

            <input type="hidden" id="captcha-input" name="captcha" value="" />
        </div>

        <script>
        (function() {{
            const rows = {self.rows};
            const cols = {self.cols};
            const tileSize = {self.tile_size};
            const borderRadius = {self.border_radius};
            const requiredSwaps = {self.swap_count};
            const pieces = {pieces_json};
            const initialOrder = {order_json};
            const grid = document.getElementById('pic-puzzle-grid');
            const input = document.getElementById('captcha-input');
            const hint = document.getElementById('pic-puzzle-hint');

            let selectedSlot = null;
            let completedSwaps = [];

            function pairAnswer(a, b) {{
                return `${{Math.min(a, b)}}-${{Math.max(a, b)}}`;
            }}

            function getDisplayOrder() {{
                let order = initialOrder.slice();
                for (const [a, b] of completedSwaps) {{
                    const tmp = order[a];
                    order[a] = order[b];
                    order[b] = tmp;
                }}
                return order;
            }}

            function render() {{
                const order = getDisplayOrder();
                grid.innerHTML = '';

                for (let i = 0; i < rows * cols; i++) {{
                    const tile = document.createElement('div');
                    tile.dataset.slot = String(i);

                    const isSelected = selectedSlot === i;
                    const isSwapped = completedSwaps.some(([a, b]) => i === a || i === b);

                    let border, shadow, cursor, extraStyle = '';
                    if (isSelected) {{
                        border = '2px solid #3b82f6';
                        shadow = '0 0 0 3px rgba(59,130,246,.3), 0 4px 12px rgba(0,0,0,0.15)';
                        cursor = 'pointer';
                        extraStyle = 'transform: scale(1.05);';
                    }} else if (isSwapped) {{
                        border = '2px solid #10b981';
                        shadow = '0 1px 3px rgba(0,0,0,0.08)';
                        cursor = 'pointer';
                    }} else {{
                        border = '1px solid #cbd5e1';
                        shadow = '0 1px 3px rgba(0,0,0,0.08)';
                        cursor = 'pointer';
                    }}

                    tile.style.cssText = `
                        width:100%;
                        aspect-ratio:1/1;
                        border:${{border}};
                        border-radius:${{borderRadius}}px;
                        box-shadow:${{shadow}};
                        background-image:url(data:image/png;base64,${{pieces[order[i]]}});
                        background-size:cover;
                        background-position:center;
                        cursor:${{cursor}};
                        position:relative;
                        overflow:hidden;
                        transition: transform .12s ease, border-color .12s ease, box-shadow .12s ease;
                        ${{extraStyle}}
                    `;

                    const overlay = document.createElement('div');
                    overlay.style.cssText = `
                        position:absolute; inset:0;
                        background: rgba(255,255,255,0.25);
                        opacity:0;
                        pointer-events:none;
                        transition: opacity .15s ease;
                    `;
                    tile.appendChild(overlay);

                    if (isSelected) {{
                        const badge = document.createElement('div');
                        badge.textContent = '✓';
                        badge.style.cssText = `
                            position:absolute; top:4px; right:4px;
                            width:20px; height:20px;
                            background:#3b82f6; color:#fff;
                            border-radius:50%;
                            font-size:12px; font-weight:700;
                            display:flex; align-items:center; justify-content:center;
                            pointer-events:none;
                        `;
                        tile.appendChild(badge);
                    }}

                    tile.addEventListener('mouseenter', () => {{
                        overlay.style.opacity = '1';
                    }});
                    tile.addEventListener('mouseleave', () => {{
                        overlay.style.opacity = '0';
                    }});

                    tile.addEventListener('click', () => handleClick(i));
                    grid.appendChild(tile);
                }}
            }}

            function handleClick(slotIndex) {{
                if (selectedSlot === null) {{
                    selectedSlot = slotIndex;
                    hint.textContent = 'Tile selected · Click another tile to swap';
                    hint.style.color = '#3b82f6';
                }} else if (selectedSlot === slotIndex) {{
                    selectedSlot = null;
                    hint.textContent = 'Click a tile to select · Click another to swap';
                    hint.style.color = '#64748b';
                }} else {{
                    completedSwaps.push([selectedSlot, slotIndex]);
                    selectedSlot = null;

                    input.value = completedSwaps.map(([a, b]) => pairAnswer(a, b)).join(',');

                    if (completedSwaps.length < requiredSwaps) {{
                        hint.textContent = `Swapped ${{completedSwaps.length}}/${{requiredSwaps}} · Continue swapping`;
                        hint.style.color = '#f59e0b';
                    }} else {{
                        hint.textContent = `All ${{requiredSwaps}} swaps completed · Click Verify`;
                        hint.style.color = '#10b981';
                    }}
                }}
                render();
            }}

            render();
        }})();
        </script>
        """

    def verify(self, user_input: Any) -> CaptchaResult:
        if user_input is None or str(user_input).strip() == "":
            swap_msg = "two tiles" if self.swap_count == 1 else f"{self.swap_count} pairs of tiles"
            return CaptchaResult(
                success=False,
                message=f"Please select {swap_msg} to swap before verifying.",
                expected=str(self._answer),
                received="",
            )

        text = str(user_input).strip()

        try:
            pairs = []
            for part in text.split(","):
                part = part.strip()
                if "-" in part:
                    a, b = part.split("-", 1)
                    pairs.append(self._pair_to_answer(int(a), int(b)))
            parsed = ",".join(pairs) if pairs else None
        except (TypeError, ValueError):
            parsed = None

        if parsed is None:
            return CaptchaResult(
                success=False,
                message="Invalid swap format. Expected like '2-7' or '2-7,3-9'.",
                expected=str(self._answer),
                received=text,
            )

        success = parsed == self._answer
        return CaptchaResult(
            success=success,
            message=(
                "Verification successful!"
                if success
                else "Incorrect swap, please try again."
            ),
            expected=str(self._answer),
            received=parsed,
            extra={"swap_pairs": self._swap_pairs},
        )
