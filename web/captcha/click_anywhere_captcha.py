# -*- coding: utf-8 -*-

from typing import Any, Dict

from .base import BaseCaptcha, CaptchaResult, CaptchaType


class ClickAnywhereCaptcha(BaseCaptcha):

    def __init__(self, width: int = 320, height: int = 320, **kwargs):
        super().__init__(CaptchaType.CLICK_ANYWHERE, **kwargs)
        self.width = width
        self.height = height

    def generate(self) -> Dict[str, Any]:
        self._answer = "any_click"
        self._generated = True
        return {
            "type": self.captcha_type.value,
            "width": self.width,
            "height": self.height,
        }

    def render_html(self) -> str:
        if not self._generated:
            self.generate()

        return f"""
        <div class="click-anywhere-captcha">
            <div style="text-align: center; margin-bottom: 12px; padding: 12px; background: linear-gradient(135deg, #f0f9ff, #e0f2fe); border-radius: 8px; border: 1px solid #bae6fd;">
                <span style="color: #0369a1; font-weight: 600;">Test mode:</span>
                <span style="color: #1e40af; font-weight: 700; margin-left: 8px;">any click anywhere on this page will pass</span>
            </div>
            <div
                id="click-anywhere-area"
                style="position: relative; width: min(100%, {self.width}px); height: {self.height}px; margin: 0 auto; border-radius: 16px; border: 3px dashed #60a5fa; background: linear-gradient(135deg, #eff6ff, #f5f3ff); display: flex; align-items: center; justify-content: center; text-align: center; padding: 24px; color: #2563eb; font-size: 24px; font-weight: 700; user-select: none;"
            >
                Tap anywhere on the page
            </div>
            <div id="click-anywhere-status" style="text-align: center; margin-top: 12px; color: #6b7280; font-size: 13px;">
                A single click or touch anywhere in the browser page will auto-submit immediately.
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="" />
        </div>
        <script>
        (function() {{
            const area = document.getElementById("click-anywhere-area");
            const input = document.getElementById("captcha-input");
            const status = document.getElementById("click-anywhere-status");
            const form = document.getElementById("captcha-form");
            let submitted = false;

            function submitClick(x, y, source) {{
                if (submitted) return;
                submitted = true;
                input.value = `${{x}},${{y}}`;
                area.style.borderColor = "#10b981";
                area.style.background = "linear-gradient(135deg, #d1fae5, #dcfce7)";
                area.style.color = "#047857";
                area.textContent = "Click received, submitting...";
                status.textContent = `Detected ${{source}} at (${{x}}, ${{y}})`;
                form.requestSubmit();
            }}

            document.addEventListener("click", function(e) {{
                if (submitted) return;
                e.preventDefault();
                e.stopPropagation();
                submitClick(Math.round(e.clientX || 0), Math.round(e.clientY || 0), "click");
            }}, true);

            document.addEventListener("touchend", function(e) {{
                if (submitted) return;
                e.preventDefault();
                e.stopPropagation();
                const touch = e.changedTouches && e.changedTouches[0];
                if (!touch) {{
                    submitClick(0, 0, "touch");
                    return;
                }}
                submitClick(
                    Math.round(touch.clientX || 0),
                    Math.round(touch.clientY || 0),
                    "touch"
                );
            }}, {{ capture: true, passive: false }});
        }})();
        </script>
        """

    def verify(self, user_input: Any) -> CaptchaResult:
        received = str(user_input or "").strip()
        if not received:
            return CaptchaResult(
                success=False,
                message="No click detected. Please tap anywhere on the page.",
                expected=self._answer,
                received=received,
            )

        return CaptchaResult(
            success=True,
            message="Click received. Verification successful!",
            expected=self._answer,
            received=received,
        )
