# -*- coding: utf-8 -*-

from typing import Any, Dict

from .base import BaseCaptcha, CaptchaResult, CaptchaType


class ClickTraceCaptcha(BaseCaptcha):

    def __init__(self, width: int = 320, height: int = 320, auto_submit_delay_ms: int = 350, **kwargs):
        super().__init__(CaptchaType.CLICK_TRACE, **kwargs)
        self.width = width
        self.height = height
        self.auto_submit_delay_ms = auto_submit_delay_ms

    def generate(self) -> Dict[str, Any]:
        self._answer = "trace_click"
        self._generated = True
        return {
            "type": self.captcha_type.value,
            "width": self.width,
            "height": self.height,
            "auto_submit_delay_ms": self.auto_submit_delay_ms,
        }

    def render_html(self) -> str:
        if not self._generated:
            self.generate()

        return f"""
        <div class="click-trace-captcha">
            <div style="text-align: center; margin-bottom: 12px; padding: 12px; background: linear-gradient(135deg, #fef2f2, #fee2e2); border-radius: 8px; border: 1px solid #fca5a5;">
                <span style="color: #b91c1c; font-weight: 700;">Trace mode:</span>
                <span style="color: #991b1b; font-weight: 600; margin-left: 8px;">any click on the page draws a red dot and then auto-submits</span>
            </div>
            <div
                id="click-trace-area"
                style="position: relative; width: min(100%, {self.width}px); height: {self.height}px; margin: 0 auto; border-radius: 16px; border: 3px dashed #f87171; background: linear-gradient(135deg, #fff1f2, #fef2f2); display: flex; align-items: center; justify-content: center; text-align: center; padding: 24px; color: #dc2626; font-size: 24px; font-weight: 700; user-select: none;"
            >
                Tap anywhere on the page
            </div>
            <div id="click-trace-status" style="text-align: center; margin-top: 12px; color: #6b7280; font-size: 13px;">
                Waiting for a click. After a click, a red marker will appear briefly before submit.
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="" />
        </div>
        <script>
        (function() {{
            const area = document.getElementById("click-trace-area");
            const input = document.getElementById("captcha-input");
            const status = document.getElementById("click-trace-status");
            const form = document.getElementById("captcha-form");
            let submitted = false;
            let marker = null;

            function showMarker(x, y) {{
                if (!marker) {{
                    marker = document.createElement("div");
                    marker.id = "click-trace-marker";
                    marker.style.cssText = [
                        "position: fixed",
                        "width: 18px",
                        "height: 18px",
                        "margin-left: -9px",
                        "margin-top: -9px",
                        "border-radius: 999px",
                        "background: #dc2626",
                        "border: 2px solid #ffffff",
                        "box-shadow: 0 0 0 4px rgba(220, 38, 38, 0.18)",
                        "z-index: 9999",
                        "pointer-events: none"
                    ].join(";");
                    document.body.appendChild(marker);
                }}
                marker.style.left = `${{x}}px`;
                marker.style.top = `${{y}}px`;
                marker.style.display = "block";
            }}

            function submitClick(x, y, source) {{
                if (submitted) return;
                submitted = true;
                input.value = `${{x}},${{y}}`;
                showMarker(x, y);
                area.style.borderColor = "#dc2626";
                area.style.background = "linear-gradient(135deg, #fee2e2, #fecaca)";
                area.style.color = "#991b1b";
                area.textContent = "Click recorded";
                status.textContent = `Detected ${{source}} at viewport (${{x}}, ${{y}}). Submitting...`;
                window.setTimeout(function() {{
                    form.requestSubmit();
                }}, {self.auto_submit_delay_ms});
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
            message="Click recorded with visible trace. Verification successful!",
            expected=self._answer,
            received=received,
        )
