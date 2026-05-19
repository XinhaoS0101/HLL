# -*- coding: utf-8 -*-

import json
from typing import Any, Dict, Optional
from urllib.request import urlopen, Request
from urllib.parse import urlencode

from ..base import BaseCaptcha, CaptchaType, CaptchaResult


class HCaptcha(BaseCaptcha):
    
                           
    TEST_SITE_KEY = ""
    TEST_SECRET_KEY = ""
    
    VERIFY_URL = "https://hcaptcha.com/siteverify"
    
                 
                                           
    CHALLENGE_SITE_KEYS = {
        "always_challenge": "",          
        "always_pass": "",                
        "always_block": "",             
    }
    
    def __init__(
        self,
        site_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        theme: str = "light",
        size: str = "normal",
        challenge_mode: str = "auto",
        **kwargs
    ):
        super().__init__(CaptchaType.CLICK, **kwargs)
        
                      
        self.site_key = site_key or self.TEST_SITE_KEY
        self.secret_key = secret_key or self.TEST_SECRET_KEY
        self.theme = theme
        self.size = size
        self.challenge_mode = challenge_mode
        
        self._is_test_mode = (self.site_key == self.TEST_SITE_KEY)
        
        if self._is_test_mode:
            print("[HCaptcha] Using TEST mode - verification will always succeed")
        
        if challenge_mode == "force":
            print("[HCaptcha] Force challenge mode - will always show image challenge")
    
    def generate(self) -> Dict[str, Any]:
        self._generated = True
        self._answer = "[Verified by hCaptcha]"
        return {
            "site_key": self.site_key,
            "is_test_mode": self._is_test_mode
        }
    
    def render_html(self) -> str:
        if not self._generated:
            self.generate()
        
        test_notice = ""
        if self._is_test_mode:
            test_notice = '''
            <div style="background: #fef3c7; border: 1px solid #f59e0b; border-radius: 8px; padding: 12px; margin-bottom: 16px; font-size: 13px; color: #92400e;">
                <strong>🧪 Test Mode</strong> - Using hCaptcha test keys. Verification will always succeed.<br>
                <span style="font-size: 12px;">For production, register at <a href="https://www.hcaptcha.com/" target="_blank">hcaptcha.com</a></span>
            </div>
            '''
        
                     
                                            
        challenge_config = ""
        if self.challenge_mode == "force":
                                
            challenge_config = 'data-custom=\'{"sentry":true}\''
        
        return f'''
        <div class="hcaptcha-wrapper">
            {test_notice}
            <div style="display: flex; justify-content: center; margin-bottom: 16px;">
                <div class="h-captcha" 
                     data-sitekey="{self.site_key}"
                     data-theme="{self.theme}"
                     data-size="{self.size}"
                     data-callback="onHCaptchaSuccess"
                     data-expired-callback="onHCaptchaExpired"
                     data-error-callback="onHCaptchaError"
                     {challenge_config}>
                </div>
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="" />
            <div id="hcaptcha-status" style="text-align: center; font-size: 13px; color: #6b7280; margin-top: 8px;">
                Please complete the hCaptcha verification above
            </div>
        </div>
        
        <script src="https://js.hcaptcha.com/1/api.js" async defer></script>
        <script>
            function onHCaptchaSuccess(token) {{
                document.getElementById('captcha-input').value = token;
                document.getElementById('hcaptcha-status').innerHTML = 
                    '<span style="color: #059669;">✓ hCaptcha completed! Click Verify to continue.</span>';
            }}
            
            function onHCaptchaExpired() {{
                document.getElementById('captcha-input').value = '';
                document.getElementById('hcaptcha-status').innerHTML = 
                    '<span style="color: #dc2626;">⚠ hCaptcha expired. Please complete it again.</span>';
            }}
            
            function onHCaptchaError(err) {{
                console.error('hCaptcha error:', err);
                document.getElementById('hcaptcha-status').innerHTML = 
                    '<span style="color: #dc2626;">⚠ hCaptcha error. Please try again.</span>';
            }}
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        if not user_input or user_input == "":
            return CaptchaResult(
                success=False,
                message="Please complete the hCaptcha verification first",
                expected="hCaptcha token",
                received=""
            )
        
        try:
                    
            data = urlencode({
                'secret': self.secret_key,
                'response': user_input,
            }).encode('utf-8')
            
            req = Request(self.VERIFY_URL, data=data, method='POST')
            req.add_header('Content-Type', 'application/x-www-form-urlencoded')
            
                    
            with urlopen(req, timeout=10) as response:
                result = json.loads(response.read().decode('utf-8'))
            
            if result.get('success'):
                return CaptchaResult(
                    success=True,
                    message="hCaptcha verification successful!",
                    expected="valid token",
                    received="[token validated]",
                    extra={
                        "hostname": result.get("hostname"),
                        "credit": result.get("credit"),
                        "is_test_mode": self._is_test_mode
                    }
                )
            else:
                error_codes = result.get('error-codes', [])
                return CaptchaResult(
                    success=False,
                    message=f"hCaptcha verification failed: {', '.join(error_codes)}",
                    expected="valid token",
                    received=f"invalid token (errors: {error_codes})"
                )
                
        except Exception as e:
            return CaptchaResult(
                success=False,
                message=f"hCaptcha verification error: {str(e)}",
                expected="valid token",
                received=str(user_input)[:50]
            )
    
    def get_page_title(self) -> str:
        mode = " (Test Mode)" if self._is_test_mode else ""
        return self.config.get("title", f"hCaptcha Verification{mode}")
    
    def get_page_description(self) -> str:
        return self.config.get("description", "Please complete the hCaptcha challenge below.")
