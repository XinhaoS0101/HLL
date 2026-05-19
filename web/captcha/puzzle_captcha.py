# -*- coding: utf-8 -*-

import random
import base64
import io
from typing import Any, Dict
from PIL import Image, ImageDraw

from .base import BaseCaptcha, CaptchaType, CaptchaResult


class PuzzleCaptcha(BaseCaptcha):
    
    def __init__(
        self,
        width: int = 300,
        height: int = 180,
        piece_size: int = 50,
        tolerance: int = 8,
        **kwargs
    ):
        super().__init__(CaptchaType.PUZZLE, **kwargs)
        self.width = width
        self.height = height
        self.piece_size = piece_size
        self.tolerance = tolerance
        self._target_x: int = 0
        self._target_y: int = 0
        self._bg_image: str = ""
        self._piece_image: str = ""
    
    def _create_puzzle_mask(self, size: int) -> Image.Image:
        mask = Image.new('L', (size + 20, size + 20), 0)
        draw = ImageDraw.Draw(mask)
        
        offset = 10
        draw.rectangle([offset, offset, offset + size, offset + size], fill=255)
        
        bump_radius = size // 5
        bump_center_x = offset + size
        bump_center_y = offset + size // 2
        draw.ellipse([
            bump_center_x - bump_radius,
            bump_center_y - bump_radius,
            bump_center_x + bump_radius,
            bump_center_y + bump_radius
        ], fill=255)
        
        notch_center_x = offset + size // 2
        notch_center_y = offset
        draw.ellipse([
            notch_center_x - bump_radius,
            notch_center_y - bump_radius,
            notch_center_x + bump_radius,
            notch_center_y + bump_radius
        ], fill=0)
        
        return mask
    
    def generate(self) -> Dict[str, Any]:
        bg_img = Image.new('RGB', (self.width, self.height))
        draw = ImageDraw.Draw(bg_img)
        
        for y in range(self.height):
            progress = y / self.height
            r = int(70 + progress * 60)
            g = int(130 + progress * 50)
            b = int(180 - progress * 30)
            draw.line([(0, y), (self.width, y)], fill=(r, g, b))
        
        for _ in range(12):
            x1 = random.randint(0, self.width)
            y1 = random.randint(0, self.height)
            x2 = x1 + random.randint(40, 100)
            y2 = y1 + random.randint(30, 70)
            color = (
                random.randint(60, 140),
                random.randint(110, 180),
                random.randint(150, 220)
            )
            draw.ellipse([x1, y1, x2, y2], fill=color)
        
        for _ in range(5):
            points = []
            start_x = random.randint(0, self.width)
            start_y = random.randint(0, self.height)
            for i in range(4):
                points.append((
                    start_x + random.randint(-50, 50),
                    start_y + random.randint(-30, 30)
                ))
            color = (
                random.randint(80, 160),
                random.randint(120, 190),
                random.randint(160, 230)
            )
            if len(points) >= 3:
                draw.polygon(points, fill=color)
        
        margin = 60
        self._target_x = random.randint(margin, self.width - self.piece_size - margin - 20)
        self._target_y = random.randint(margin, self.height - self.piece_size - margin)
        
        mask = self._create_puzzle_mask(self.piece_size)
        mask_offset = 10
        
        piece_img = Image.new('RGBA', (self.piece_size + 20, self.piece_size + 20), (0, 0, 0, 0))
        
        for y in range(self.piece_size + 20):
            for x in range(self.piece_size + 20):
                src_x = self._target_x - mask_offset + x
                src_y = self._target_y - mask_offset + y
                if 0 <= src_x < self.width and 0 <= src_y < self.height:
                    if mask.getpixel((x, y)) > 128:
                        pixel = bg_img.getpixel((src_x, src_y))
                        piece_img.putpixel((x, y), pixel + (255,))
        
        piece_draw = ImageDraw.Draw(piece_img)
        for y in range(self.piece_size + 20):
            for x in range(self.piece_size + 20):
                if mask.getpixel((x, y)) > 128:
                    is_edge = False
                    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < self.piece_size + 20 and 0 <= ny < self.piece_size + 20:
                            if mask.getpixel((nx, ny)) <= 128:
                                is_edge = True
                                break
                        else:
                            is_edge = True
                            break
                    if is_edge:
                        piece_img.putpixel((x, y), (255, 255, 255, 255))
        
        bg_rgba = bg_img.convert('RGBA')
        for y in range(self.piece_size + 20):
            for x in range(self.piece_size + 20):
                src_x = self._target_x - mask_offset + x
                src_y = self._target_y - mask_offset + y
                if 0 <= src_x < self.width and 0 <= src_y < self.height:
                    if mask.getpixel((x, y)) > 128:
                        bg_rgba.putpixel((src_x, src_y), (50, 50, 50, 180))
        
        bg_final = Image.new('RGB', (self.width, self.height), (255, 255, 255))
        bg_final.paste(bg_rgba, (0, 0), bg_rgba)
        
        bg_buffer = io.BytesIO()
        bg_final.save(bg_buffer, format='PNG')
        self._bg_image = base64.b64encode(bg_buffer.getvalue()).decode()
        
        piece_buffer = io.BytesIO()
        piece_img.save(piece_buffer, format='PNG')
        self._piece_image = base64.b64encode(piece_buffer.getvalue()).decode()
        
        self._answer = f"{self._target_x},{self._target_y}"
        self._generated = True
        
        return {
            "bg_image": self._bg_image,
            "piece_image": self._piece_image,
            "target_x": self._target_x,
            "target_y": self._target_y,
            "width": self.width,
            "height": self.height,
            "piece_size": self.piece_size
        }
    
    def render_html(self) -> str:
        if not self._generated:
            self.generate()
        
        piece_width = self.piece_size + 20
        piece_height = self.piece_size + 20
        
        return f'''
        <div class="puzzle-captcha" style="user-select: none;">
            <div id="puzzle-container" class="puzzle-image-container" style="position: relative; width: min(100%, {self.width}px); aspect-ratio: {self.width}/{self.height}; margin: 0 auto; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.15);">
                <img src="data:image/png;base64,{self._bg_image}" style="width: 100%; height: 100%; display: block;" draggable="false" />
                <div id="puzzle-piece" style="position: absolute; left: {10 / self.width * 100}%; top: {(self.height - piece_height) / 2 / self.height * 100}%; width: {piece_width / self.width * 100}%; aspect-ratio: 1/1; cursor: grab; filter: drop-shadow(2px 2px 4px rgba(0,0,0,0.3));">
                    <img src="data:image/png;base64,{self._piece_image}" style="width: 100%; height: 100%;" draggable="false" />
                </div>
            </div>
            <div style="text-align: center; margin-top: 12px; color: #6b7280; font-size: 13px;">
                <span id="puzzle-hint">Drag the puzzle piece to complete the image</span>
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="10,{(self.height - piece_height) // 2}" />
        </div>
        <script>
        (function() {{
            const piece = document.getElementById('puzzle-piece');
            const container = document.getElementById('puzzle-container');
            const input = document.getElementById('captcha-input');
            const hint = document.getElementById('puzzle-hint');
            const nominalW = {self.width};
            const nominalH = {self.height};
            const pieceWidth = {piece_width};
            const pieceHeight = {piece_height};
            
            let isDragging = false;
            let startMouseX = 0, startMouseY = 0;
            let startPieceX = 10, startPieceY = {(self.height - piece_height) // 2};
            let currentX = startPieceX, currentY = startPieceY;

            function getScale() {{
                return container.clientWidth / nominalW;
            }}

            function updatePosition(x, y) {{
                x = Math.max(0, Math.min(x, nominalW - pieceWidth));
                y = Math.max(0, Math.min(y, nominalH - pieceHeight));
                piece.style.left = (x / nominalW * 100) + '%';
                piece.style.top = (y / nominalH * 100) + '%';
                currentX = x;
                currentY = y;
                const actualX = Math.round(x + 10);
                const actualY = Math.round(y + 10);
                input.value = actualX + ',' + actualY;
            }}

            piece.addEventListener('mousedown', function(e) {{
                isDragging = true;
                startMouseX = e.clientX;
                startMouseY = e.clientY;
                startPieceX = currentX;
                startPieceY = currentY;
                piece.style.cursor = 'grabbing';
                e.preventDefault();
            }});

            document.addEventListener('mousemove', function(e) {{
                if (!isDragging) return;
                const scale = getScale();
                const dx = (e.clientX - startMouseX) / scale;
                const dy = (e.clientY - startMouseY) / scale;
                updatePosition(startPieceX + dx, startPieceY + dy);
            }});

            document.addEventListener('mouseup', function() {{
                if (isDragging) {{
                    isDragging = false;
                    piece.style.cursor = 'grab';
                }}
            }});

            piece.addEventListener('touchstart', function(e) {{
                isDragging = true;
                startMouseX = e.touches[0].clientX;
                startMouseY = e.touches[0].clientY;
                startPieceX = currentX;
                startPieceY = currentY;
                e.preventDefault();
            }}, {{ passive: false }});

            document.addEventListener('touchmove', function(e) {{
                if (!isDragging) return;
                e.preventDefault();
                const scale = getScale();
                const dx = (e.touches[0].clientX - startMouseX) / scale;
                const dy = (e.touches[0].clientY - startMouseY) / scale;
                updatePosition(startPieceX + dx, startPieceY + dy);
            }}, {{ passive: false }});

            document.addEventListener('touchend', function() {{
                isDragging = false;
            }});
        }})();
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        try:
            parts = str(user_input).split(',')
            user_x = int(parts[0])
            user_y = int(parts[1])
        except (ValueError, TypeError, IndexError):
            return CaptchaResult(
                success=False,
                message="Invalid input format",
                expected=self._answer,
                received=str(user_input)
            )
        
        diff_x = abs(user_x - self._target_x)
        diff_y = abs(user_y - self._target_y)
        
        if diff_x <= self.tolerance and diff_y <= self.tolerance:
            return CaptchaResult(
                success=True,
                message="Verification successful! Puzzle completed.",
                expected=self._answer,
                received=str(user_input),
                extra={"diff_x": diff_x, "diff_y": diff_y}
            )
        else:
            return CaptchaResult(
                success=False,
                message="Puzzle piece not in the correct position. Please try again.",
                expected=self._answer,
                received=str(user_input),
                extra={"diff_x": diff_x, "diff_y": diff_y}
            )
