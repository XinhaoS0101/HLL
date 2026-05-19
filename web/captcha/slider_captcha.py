# -*- coding: utf-8 -*-

import random
import base64
import io
from typing import Any, Dict
from PIL import Image, ImageDraw

from .base import BaseCaptcha, CaptchaType, CaptchaResult


class SliderCaptcha(BaseCaptcha):
    
    def __init__(
        self,
        width: int = 300,
        height: int = 150,
        slider_size: int = 40,
        tolerance: int = 10,
        **kwargs
    ):
        super().__init__(CaptchaType.SLIDER, **kwargs)
        self.width = width
        self.height = height
        self.slider_size = slider_size
        self.tolerance = tolerance
        self._target_x: int = 0
        self._bg_image: str = ""
        self._slider_image: str = ""
    
    def generate(self) -> Dict[str, Any]:
        bg_img = Image.new('RGB', (self.width, self.height))
        draw = ImageDraw.Draw(bg_img)
        
        for y in range(self.height):
            r = int(100 + (y / self.height) * 80)
            g = int(150 + (y / self.height) * 60)
            b = int(200 - (y / self.height) * 50)
            draw.line([(0, y), (self.width, y)], fill=(r, g, b))
        
        for _ in range(8):
            x1 = random.randint(0, self.width)
            y1 = random.randint(0, self.height)
            x2 = x1 + random.randint(20, 80)
            y2 = y1 + random.randint(20, 60)
            color = (
                random.randint(80, 180),
                random.randint(120, 200),
                random.randint(150, 220)
            )
            draw.ellipse([x1, y1, x2, y2], fill=color)
        
        min_x = self.slider_size + 20
        max_x = self.width - self.slider_size - 20
        self._target_x = random.randint(min_x, max_x)
        target_y = (self.height - self.slider_size) // 2
        
        gap_color = (60, 60, 60, 180)
        bg_rgba = bg_img.convert('RGBA')
        overlay = Image.new('RGBA', (self.width, self.height), (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay)
        overlay_draw.rectangle(
            [self._target_x, target_y, self._target_x + self.slider_size, target_y + self.slider_size],
            fill=gap_color
        )
        bg_rgba = Image.alpha_composite(bg_rgba, overlay)
        bg_img = bg_rgba.convert('RGB')
        
        slider_img = Image.new('RGBA', (self.slider_size, self.slider_size), (0, 0, 0, 0))
        slider_draw = ImageDraw.Draw(slider_img)
        slider_draw.rectangle(
            [0, 0, self.slider_size - 1, self.slider_size - 1],
            fill=(79, 70, 229, 255),
            outline=(255, 255, 255, 255),
            width=2
        )
        arrow_color = (255, 255, 255, 255)
        center = self.slider_size // 2
        slider_draw.polygon([
            (center - 8, center),
            (center + 4, center - 8),
            (center + 4, center + 8)
        ], fill=arrow_color)
        
        bg_buffer = io.BytesIO()
        bg_img.save(bg_buffer, format='PNG')
        self._bg_image = base64.b64encode(bg_buffer.getvalue()).decode()
        
        slider_buffer = io.BytesIO()
        slider_img.save(slider_buffer, format='PNG')
        self._slider_image = base64.b64encode(slider_buffer.getvalue()).decode()
        
        self._answer = str(self._target_x)
        self._generated = True
        
        return {
            "bg_image": self._bg_image,
            "slider_image": self._slider_image,
            "target_x": self._target_x,
            "width": self.width,
            "height": self.height,
            "slider_size": self.slider_size
        }
    
    def render_html(self) -> str:
        if not self._generated:
            self.generate()
        
        return f'''
        <div class="slider-captcha" style="user-select: none;">
            <div class="slider-image-container" style="position: relative; width: min(100%, {self.width}px); aspect-ratio: {self.width}/{self.height}; margin: 0 auto; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                <img src="data:image/png;base64,{self._bg_image}" style="width: 100%; height: 100%; display: block;" draggable="false" />
                <div id="slider-piece" style="position: absolute; left: 0; top: {(self.height - self.slider_size) / self.height * 100 / 2}%; width: {self.slider_size / self.width * 100}%; aspect-ratio: 1/1; cursor: grab;">
                    <img src="data:image/png;base64,{self._slider_image}" style="width: 100%; height: 100%;" draggable="false" />
                </div>
            </div>
            <div id="slider-track" class="slider-track" style="position: relative; width: min(100%, {self.width}px); height: 44px; margin: 16px auto 0; background: #f3f4f6; border-radius: 22px; box-shadow: inset 0 2px 4px rgba(0,0,0,0.1);">
                <div id="slider-progress" style="position: absolute; left: 0; top: 0; height: 100%; background: linear-gradient(90deg, #4f46e5, #7c3aed); border-radius: 22px; width: 44px; transition: none;"></div>
                <div id="slider-handle" style="position: absolute; left: 0; top: 0; width: 44px; height: 44px; background: #fff; border-radius: 50%; box-shadow: 0 2px 8px rgba(0,0,0,0.2); cursor: grab; display: flex; align-items: center; justify-content: center; font-size: 18px; color: #4f46e5; transition: none;">
                    ⇄
                </div>
                <span style="position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); color: #9ca3af; font-size: 13px; pointer-events: none;">Drag to verify</span>
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="0" />
        </div>
        <script>
        (function() {{
            const handle = document.getElementById('slider-handle');
            const progress = document.getElementById('slider-progress');
            const piece = document.getElementById('slider-piece');
            const input = document.getElementById('captcha-input');
            const track = document.getElementById('slider-track');
            const nominalWidth = {self.width};
            const maxPieceX = {self.width - self.slider_size};
            let isDragging = false;
            let startX = 0;
            let currentX = 0;

            function getTrackWidth() {{
                return track.clientWidth - 44;
            }}

            function updatePosition(x) {{
                const tw = getTrackWidth();
                x = Math.max(0, Math.min(x, tw));
                handle.style.left = x + 'px';
                progress.style.width = (x + 44) + 'px';
                const ratio = tw > 0 ? x / tw : 0;
                const pieceX = Math.round(ratio * maxPieceX);
                piece.style.left = (ratio * 100) + '%';
                input.value = pieceX;
                currentX = x;
            }}

            handle.addEventListener('mousedown', function(e) {{
                isDragging = true;
                startX = e.clientX - currentX;
                handle.style.cursor = 'grabbing';
                e.preventDefault();
            }});

            document.addEventListener('mousemove', function(e) {{
                if (!isDragging) return;
                updatePosition(e.clientX - startX);
            }});

            document.addEventListener('mouseup', function() {{
                if (isDragging) {{
                    isDragging = false;
                    handle.style.cursor = 'grab';
                }}
            }});

            handle.addEventListener('touchstart', function(e) {{
                isDragging = true;
                startX = e.touches[0].clientX - currentX;
                e.preventDefault();
            }}, {{ passive: false }});

            document.addEventListener('touchmove', function(e) {{
                if (!isDragging) return;
                e.preventDefault();
                updatePosition(e.touches[0].clientX - startX);
            }}, {{ passive: false }});

            document.addEventListener('touchend', function() {{
                isDragging = false;
            }});
        }})();
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        try:
            user_x = int(user_input)
        except (ValueError, TypeError):
            return CaptchaResult(
                success=False,
                message="Invalid input format",
                expected=str(self._target_x),
                received=str(user_input)
            )
        
        diff = abs(user_x - self._target_x)
        
        if diff <= self.tolerance:
            return CaptchaResult(
                success=True,
                message="Verification successful!",
                expected=str(self._target_x),
                received=str(user_x),
                extra={"diff": diff, "tolerance": self.tolerance}
            )
        else:
            return CaptchaResult(
                success=False,
                message=f"Slider position incorrect. Please try again.",
                expected=str(self._target_x),
                received=str(user_x),
                extra={"diff": diff, "tolerance": self.tolerance}
            )
