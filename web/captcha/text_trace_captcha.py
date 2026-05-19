# -*- coding: utf-8 -*-

from typing import Any

from .text_captcha import TextCaptcha
from .base import CaptchaResult, CaptchaType


class TextTraceCaptcha(TextCaptcha):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.captcha_type = CaptchaType.TEXT_TRACE

    def render_html(self) -> str:
        base_html = super().render_html()
        return (
            base_html
            + """
        <div style="margin-top: 16px; padding: 14px; background: linear-gradient(135deg, #fff7ed, #fffbeb); border: 1px solid #fdba74; border-radius: 10px;">
          <div style="font-weight: 700; color: #9a3412; margin-bottom: 6px;">Debug trace</div>
          <div style="font-size: 13px; color: #7c2d12; line-height: 1.5;">
            Every click on the page will leave a red marker and be recorded below.
          </div>
          <div id="click-trace-status" style="margin-top: 10px; font-size: 13px; color: #6b7280;">
            No clicks recorded yet.
          </div>
          <textarea
            id="click-trace-log"
            readonly
            style="width: 100%; min-height: 92px; margin-top: 10px; border-radius: 8px; border: 1px solid #fed7aa; padding: 10px; font-size: 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; background: #fff;"
          ></textarea>
          <input type="hidden" id="click-trace-input" name="click_trace" value="" />
        </div>
        <script>
        (function() {
          const status = document.getElementById('click-trace-status');
          const log = document.getElementById('click-trace-log');
          const hidden = document.getElementById('click-trace-input');
          const entries = [];
          const markers = [];
          let seq = 0;

          function updateLog() {
            hidden.value = entries.join(';');
            log.value = entries.join('\\n');
            status.textContent = entries.length
              ? `Recorded ${entries.length} click(s). Latest: ${entries[entries.length - 1]}`
              : 'No clicks recorded yet.';
          }

          function addMarker(x, y) {
            const marker = document.createElement('div');
            marker.style.cssText = [
              'position: fixed',
              'left: ' + x + 'px',
              'top: ' + y + 'px',
              'width: 18px',
              'height: 18px',
              'margin-left: -9px',
              'margin-top: -9px',
              'border-radius: 999px',
              'background: rgba(220, 38, 38, 0.95)',
              'border: 2px solid #fff',
              'box-shadow: 0 0 0 4px rgba(220, 38, 38, 0.18)',
              'z-index: 9999',
              'pointer-events: none'
            ].join(';');

            const label = document.createElement('div');
            label.style.cssText = [
              'position: absolute',
              'left: 50%',
              'top: 50%',
              'transform: translate(-50%, -50%)',
              'font-size: 10px',
              'font-weight: 700',
              'color: #fff'
            ].join(';');
            label.textContent = String(seq);
            marker.appendChild(label);
            document.body.appendChild(marker);
            markers.push(marker);
          }

          function record(source, x, y, target) {
            seq += 1;
            const targetId = target && target.id ? `#${target.id}` : (target && target.tagName ? target.tagName.toLowerCase() : 'unknown');
            entries.push(`${seq}. ${source} @ (${x}, ${y}) -> ${targetId}`);
            addMarker(x, y);
            updateLog();
          }

          if (window.PointerEvent) {
            document.addEventListener('pointerup', function(e) {
              if (!e.isPrimary) return;
              record('pointer', Math.round(e.clientX || 0), Math.round(e.clientY || 0), e.target);
            }, true);
          } else {
            document.addEventListener('click', function(e) {
              record('click', Math.round(e.clientX || 0), Math.round(e.clientY || 0), e.target);
            }, true);

            document.addEventListener('touchend', function(e) {
              const touch = e.changedTouches && e.changedTouches[0];
              if (!touch) return;
              record('touch', Math.round(touch.clientX || 0), Math.round(touch.clientY || 0), e.target);
            }, { capture: true, passive: true });
          }

          updateLog();
        })();
        </script>
        """
        )

    def verify(self, user_input: Any) -> CaptchaResult:
        return super().verify(user_input)
