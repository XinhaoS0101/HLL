# -*- coding: utf-8 -*-

import random
import base64
import io
from typing import Any, Dict, List, Tuple
from PIL import Image, ImageDraw, ImageFont

from .base import BaseCaptcha, CaptchaType, CaptchaResult


class ClickCaptcha(BaseCaptcha):
    
    CHARACTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    
    def __init__(
        self,
        width: int = 300,
        height: int = 200,
        char_count: int = 6,
        click_count: int = 3,
        tolerance: int = 25,
        **kwargs
    ):
        super().__init__(CaptchaType.CLICK, **kwargs)
        self.width = width
        self.height = height
        self.char_count = char_count
        self.click_count = click_count
        self.tolerance = tolerance
        self._image: str = ""
        self._all_chars: List[Dict] = []
        self._target_chars: List[Dict] = []
        self._target_sequence: str = ""
    
    def generate(self) -> Dict[str, Any]:
        img = Image.new('RGB', (self.width, self.height))
        draw = ImageDraw.Draw(img)
        
        for y in range(self.height):
            r = int(240 - (y / self.height) * 30)
            g = int(245 - (y / self.height) * 25)
            b = int(250 - (y / self.height) * 20)
            draw.line([(0, y), (self.width, y)], fill=(r, g, b))
        
        for _ in range(15):
            x1 = random.randint(0, self.width)
            y1 = random.randint(0, self.height)
            x2 = x1 + random.randint(30, 80)
            y2 = y1 + random.randint(30, 60)
            color = (
                random.randint(200, 240),
                random.randint(210, 245),
                random.randint(220, 250)
            )
            draw.ellipse([x1, y1, x2, y2], fill=color)
        
        chars = random.sample(self.CHARACTERS, self.char_count)
        
        self._all_chars = []
        positions_used = []
        
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 36)
        except:
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
            except:
                font = ImageFont.load_default()
        
        for char in chars:
            for _ in range(50):
                x = random.randint(30, self.width - 50)
                y = random.randint(30, self.height - 50)
                
                valid = True
                for px, py in positions_used:
                    if abs(x - px) < 50 and abs(y - py) < 50:
                        valid = False
                        break
                
                if valid:
                    positions_used.append((x, y))
                    break
            
            color = (
                random.randint(50, 150),
                random.randint(50, 150),
                random.randint(50, 150)
            )
            
            angle = random.randint(-25, 25)
            char_img = Image.new('RGBA', (50, 50), (0, 0, 0, 0))
            char_draw = ImageDraw.Draw(char_img)
            char_draw.text((10, 5), char, font=font, fill=color + (255,))
            char_img = char_img.rotate(angle, expand=False, center=(25, 25))
            
            img.paste(char_img, (x - 25, y - 25), char_img)
            
            self._all_chars.append({
                "char": char,
                "x": x,
                "y": y,
                "color": color
            })
        
        self._target_chars = random.sample(self._all_chars, self.click_count)
        self._target_sequence = "".join([c["char"] for c in self._target_chars])
        
        for _ in range(100):
            x1 = random.randint(0, self.width)
            y1 = random.randint(0, self.height)
            x2 = x1 + random.randint(20, 60)
            y2 = y1 + random.randint(0, 3)
            color = (
                random.randint(180, 220),
                random.randint(180, 220),
                random.randint(180, 220)
            )
            draw.line([x1, y1, x2, y2], fill=color, width=1)
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        self._image = base64.b64encode(buffer.getvalue()).decode()
        
        self._answer = self._target_sequence
        self._generated = True
        
        return {
            "image": self._image,
            "target_sequence": self._target_sequence,
            "click_count": self.click_count,
            "width": self.width,
            "height": self.height
        }
    
    def render_html(self) -> str:
        if not self._generated:
            self.generate()
        
        target_display = " → ".join(list(self._target_sequence))
        
        return f'''
        <div class="click-captcha">
            <div class="click-instruction" style="text-align: center; margin-bottom: 12px; padding: 12px; background: linear-gradient(135deg, #f0f9ff, #e0f2fe); border-radius: 8px; border: 1px solid #bae6fd;">
                <span style="color: #0369a1; font-weight: 600;">Click in order:</span>
                <span style="color: #1e40af; font-weight: 700; font-size: 18px; margin-left: 8px; letter-spacing: 2px;">{target_display}</span>
            </div>
            <div class="click-image-container" id="click-image-container" style="position: relative; width: min(100%, {self.width}px); aspect-ratio: {self.width}/{self.height}; margin: 0 auto; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1); cursor: crosshair;">
                <img src="data:image/png;base64,{self._image}" style="width: 100%; height: 100%; display: block;" draggable="false" />
                <div id="click-markers" style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none;"></div>
            </div>
            <div style="text-align: center; margin-top: 12px;">
                <span id="click-status" style="color: #6b7280; font-size: 13px;">Click {self.click_count} characters in the correct order</span>
                <button type="button" id="clear-clicks" style="margin-left: 12px; padding: 6px 12px; background: #f3f4f6; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; color: #4b5563;">Clear</button>
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="" />
        </div>
        <script>
        (function() {{
            const container = document.getElementById('click-image-container');
            const markers = document.getElementById('click-markers');
            const input = document.getElementById('captcha-input');
            const status = document.getElementById('click-status');
            const clearBtn = document.getElementById('clear-clicks');
            const maxClicks = {self.click_count};
            const nominalW = {self.width};
            const nominalH = {self.height};
            let clicks = [];

            function getScale() {{
                return container.clientWidth / nominalW;
            }}

            function updateDisplay() {{
                markers.innerHTML = '';
                const scale = getScale();
                clicks.forEach((click, idx) => {{
                    const marker = document.createElement('div');
                    const dispX = click.x * scale;
                    const dispY = click.y * scale;
                    marker.style.cssText = `
                        position: absolute;
                        left: ${{dispX - 15}}px;
                        top: ${{dispY - 15}}px;
                        width: 30px;
                        height: 30px;
                        background: rgba(79, 70, 229, 0.9);
                        border: 2px solid white;
                        border-radius: 50%;
                        color: white;
                        font-size: 14px;
                        font-weight: bold;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        box-shadow: 0 2px 6px rgba(0,0,0,0.3);
                    `;
                    marker.textContent = idx + 1;
                    markers.appendChild(marker);
                }});
                
                input.value = clicks.map(c => `${{c.x}},${{c.y}}`).join(';');
                
                if (clicks.length < maxClicks) {{
                    status.textContent = `Clicked ${{clicks.length}}/${{maxClicks}}`;
                    status.style.color = '#6b7280';
                }} else {{
                    status.textContent = 'Ready to verify!';
                    status.style.color = '#059669';
                }}
            }}

            container.addEventListener('click', function(e) {{
                if (clicks.length >= maxClicks) return;
                
                const rect = container.getBoundingClientRect();
                const scale = getScale();
                const x = Math.round((e.clientX - rect.left) / scale);
                const y = Math.round((e.clientY - rect.top) / scale);
                
                clicks.push({{ x, y }});
                updateDisplay();
            }});

            clearBtn.addEventListener('click', function() {{
                clicks = [];
                updateDisplay();
            }});
        }})();
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        if not user_input or user_input == "":
            return CaptchaResult(
                success=False,
                message="Please click on the characters",
                expected=self._target_sequence,
                received=""
            )
        
        try:
            click_strs = str(user_input).split(';')
            clicks = []
            for cs in click_strs:
                if ',' in cs:
                    x, y = cs.split(',')
                    clicks.append((int(x), int(y)))
        except (ValueError, TypeError):
            return CaptchaResult(
                success=False,
                message="Invalid click data format",
                expected=self._target_sequence,
                received=str(user_input)
            )
        
        if len(clicks) != self.click_count:
            return CaptchaResult(
                success=False,
                message=f"Expected {self.click_count} clicks, got {len(clicks)}",
                expected=self._target_sequence,
                received=str(user_input)
            )
        
        for i, (click_x, click_y) in enumerate(clicks):
            target = self._target_chars[i]
            target_x, target_y = target["x"], target["y"]
            
            dist = ((click_x - target_x) ** 2 + (click_y - target_y) ** 2) ** 0.5
            
            if dist > self.tolerance:
                return CaptchaResult(
                    success=False,
                    message=f"Click {i+1} was not on the correct character",
                    expected=self._target_sequence,
                    received=str(user_input),
                    extra={"failed_at": i + 1, "distance": dist}
                )
        
        return CaptchaResult(
            success=True,
            message="Verification successful!",
            expected=self._target_sequence,
            received=str(user_input)
        )
