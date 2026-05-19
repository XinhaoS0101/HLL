#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread, Lock
from typing import Optional, Dict, Any, Type, Callable

from .captcha import (
    BaseCaptcha, CaptchaResult,
    TextCaptcha, TextTraceCaptcha, SliderCaptcha, SliderRealCaptcha, SliderRealDynamicCaptcha,
    ClickCaptcha, ClickIconCaptcha, ClickIconDynamicCaptcha, ClickAnywhereCaptcha, ClickTraceCaptcha, ClickRealCaptcha, ClickRealDynamicCaptcha,
    PuzzleCaptcha, PuzzleRealCaptcha, PuzzleRealDynamicCaptcha,
    HCaptcha, PicPuzzleCaptcha, PicPuzzleClickCaptcha, PicPuzzleDynamicCaptcha,
    ImageGridCaptcha, ImageGridDynamicCaptcha, MissingPieceCaptcha, MissingPieceDynamicCaptcha,
    LogicArithmeticDynamicCaptcha,
    FiveLineCaptcha, FiveLineDynamicCaptcha,
    create_distraction_captcha,
)


class CaptchaSession:

    def __init__(self, captcha_factory: Callable[[], BaseCaptcha]):
        self._factory = captcha_factory
        self._captcha: Optional[BaseCaptcha] = None
        self._next_captcha: Optional[BaseCaptcha] = None         
        self._lock = Lock()
        self._prefetch_lock = Lock()           
        self._verification_count = 0
        self._success_count = 0

    def _do_prefetch(self) -> None:
        try:
            cap = self._factory()
            cap.generate()
            with self._lock:
                self._next_captcha = cap
        except Exception as e:
            print(f"[CaptchaSession] Prefetch failed: {e}")
        finally:
            try:
                self._prefetch_lock.release()
            except RuntimeError:
                pass

    def prefetch(self) -> None:
        if self._prefetch_lock.acquire(blocking=False):
            Thread(target=self._do_prefetch, daemon=True).start()

    def get_or_create(self) -> BaseCaptcha:
        with self._lock:
            if self._captcha is not None:
                return self._captcha
                             
        cap = self._factory()
        cap.generate()
        with self._lock:
            if self._captcha is None:
                self._captcha = cap
            result = self._captcha
        self.prefetch()
        return result

    def refresh(self) -> BaseCaptcha:
        with self._lock:
            next_cap = self._next_captcha
            if next_cap is not None:
                self._next_captcha = None
                self._captcha = next_cap
        if next_cap is None:
                          
            next_cap = self._factory()
            next_cap.generate()
            with self._lock:
                self._captcha = next_cap
        self.prefetch()
        return next_cap

    def verify(self, user_input: Any, trap_input: Optional[str] = None) -> CaptchaResult:
        with self._lock:
            self._verification_count += 1
            if self._captcha is None:
                return CaptchaResult(
                    success=False,
                    message="No captcha generated. Please refresh.",
                )
            if trap_input and hasattr(self._captcha, 'distraction_level') and self._captcha.distraction_level > 0:
                result = self._captcha.verify(user_input, trap_input=trap_input)
            else:
                result = self._captcha.verify(user_input)
            if result.success:
                self._success_count += 1
            return result

    def get_answer(self) -> Optional[str]:
        with self._lock:
            if self._captcha:
                return self._captcha.get_answer()
            return None

    def get_stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "total_verifications": self._verification_count,
                "successful_verifications": self._success_count,
            }


def create_captcha_handler(session: CaptchaSession, debug: bool = False):

    class CaptchaHandler(BaseHTTPRequestHandler):

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                self._serve_captcha_page()
            elif path == "/refresh":
                self._serve_captcha_page(refresh=True)
            elif path == "/api/answer" and debug:
                self._serve_answer()
            elif path == "/api/stats":
                self._serve_stats()
            else:
                self._send_404()

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/verify":
                self._handle_verify()
            else:
                self._send_404()

        def _serve_captcha_page(self, refresh: bool = False):
            if refresh:
                captcha = session.refresh()
            else:
                captcha = session.get_or_create()

            html = captcha.render_full_page()

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        def _handle_verify(self):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")

                    
            form_data = urllib.parse.parse_qs(body)
            user_input = form_data.get("captcha", [""])[0]
            trap_input = form_data.get("captcha_trap", [""])[0]

                
            result = session.verify(user_input, trap_input=trap_input)

                                     
            response = {
                "success": result.success,
                "message": result.message,
            }
            if debug:
                response["expected"] = result.expected
                response["received"] = result.received

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode("utf-8"))

                                          
            session.prefetch()

        def _serve_answer(self):
            answer = session.get_answer()
            response = {"answer": answer}

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode("utf-8"))

        def _serve_stats(self):
            stats = session.get_stats()

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(stats).encode("utf-8"))

        def _send_404(self):
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"404 Not Found")

        def log_message(self, fmt, *args):
            print(f"[CaptchaServer] {self.address_string()} - {fmt % args}")

    return CaptchaHandler


def start_captcha_server(
    captcha_type: str = "text",
    captcha_config: Optional[Dict[str, Any]] = None,
    host: str = "0.0.0.0",
    port: int = 8000,
    debug: bool = True,
) -> None:
    config = captcha_config or {}

             
    factory = _create_captcha_factory(captcha_type, config)
    session = CaptchaSession(factory)
    handler = create_captcha_handler(session, debug=debug)

    httpd = ThreadingHTTPServer((host, port), handler)
    print(
        f"[CaptchaServer] Starting {captcha_type} captcha server at http://{host}:{port}"
    )
    if debug:
        print(f"[CaptchaServer] Debug mode enabled - answer available at /api/answer")
    print(f"[CaptchaServer] Press Ctrl+C to stop")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        print("\n[CaptchaServer] Stopped.")


def start_captcha_server_in_thread(
    captcha_type: str = "text",
    captcha_config: Optional[Dict[str, Any]] = None,
    host: str = "0.0.0.0",
    port: int = 8000,
    debug: bool = True,
) -> tuple:
    config = captcha_config or {}

    factory = _create_captcha_factory(captcha_type, config)
    session = CaptchaSession(factory)
    handler = create_captcha_handler(session, debug=debug)

    httpd = ThreadingHTTPServer((host, port), handler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    print(
        f"[CaptchaServer] Started {captcha_type} captcha server at http://{host}:{port}"
    )
    if debug:
        print(f"[CaptchaServer] Debug mode - answer at /api/answer")

    return httpd, thread, session


def _create_captcha_factory(
    captcha_type: str, config: Dict[str, Any]
) -> Callable[[], BaseCaptcha]:

    captcha_classes: Dict[str, Type[BaseCaptcha]] = {
        "text": TextCaptcha,
        "text_trace": TextTraceCaptcha,
        "slider": SliderCaptcha,
        "slider_real": SliderRealCaptcha,
        "slider_real_dynamic": SliderRealDynamicCaptcha,
        "click": ClickCaptcha,
        "click_icon": ClickIconCaptcha,
        "click_icon_dynamic": ClickIconDynamicCaptcha,
        "click_anywhere": ClickAnywhereCaptcha,
        "click_trace": ClickTraceCaptcha,
        "click_real": ClickRealCaptcha,
        "click_real_dynamic": ClickRealDynamicCaptcha,
        "puzzle": PuzzleCaptcha,
        "puzzle_real": PuzzleRealCaptcha,
        "puzzle_real_dynamic": PuzzleRealDynamicCaptcha,
        "pic_puzzle": PicPuzzleCaptcha,
        "pic_puzzle_click": PicPuzzleClickCaptcha,
        "pic_puzzle_dynamic": PicPuzzleDynamicCaptcha,
        "image_grid": ImageGridCaptcha,
        "image_grid_dynamic": ImageGridDynamicCaptcha,
        "missing_piece": MissingPieceCaptcha,
        "missing_piece_dynamic": MissingPieceDynamicCaptcha,
        "logic_arithmetic_dynamic": LogicArithmeticDynamicCaptcha,
        "five_line": FiveLineCaptcha,
        "five_line_dynamic": FiveLineDynamicCaptcha,
        "hcaptcha": HCaptcha,
    }

    distraction_level = config.get("distraction_level", 0)
    config = {k: v for k, v in config.items() if k != "distraction_level"}
    
    if captcha_type in {"logic_arithmetic", "logic_arithmetic_dynamic"}:
        from .captcha.run_logic_arithmetic_server import ExtendedLogicArithmeticCaptcha

        logic_class: Type[BaseCaptcha]
        if captcha_type == "logic_arithmetic_dynamic":
            class ExtendedLogicArithmeticDynamicCaptcha(
                LogicArithmeticDynamicCaptcha, ExtendedLogicArithmeticCaptcha
            ):
                pass

            logic_class = ExtendedLogicArithmeticDynamicCaptcha
        else:
            logic_class = ExtendedLogicArithmeticCaptcha

        def logic_factory() -> BaseCaptcha:
            if distraction_level > 0:
                return create_distraction_captcha(
                    logic_class,
                    distraction_level=distraction_level, 
                    **config
                )
            return logic_class(**config)

        return logic_factory

    captcha_class = captcha_classes.get(captcha_type)
    if captcha_class is None:
        raise ValueError(
            f"Unknown captcha type: {captcha_type}. Available: {list(captcha_classes.keys())}"
        )

    def factory() -> BaseCaptcha:
        if distraction_level > 0:
            return create_distraction_captcha(
                captcha_class, 
                distraction_level=distraction_level, 
                **config
            )
        return captcha_class(**config)

    return factory


def load_yaml_config(config_path: str) -> dict:
    try:
        import yaml
        from pathlib import Path

        path = Path(config_path)
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
    except ImportError:
        print("[Warning] PyYAML not installed, cannot read config.yaml")
    except Exception as e:
        print(f"[Warning] Failed to load config: {e}")
    return {}


if __name__ == "__main__":
    import argparse
    import os

    parser = argparse.ArgumentParser(description="Captcha Verification Server")
    parser.add_argument(
        "--type",
        default="text",
        choices=[
            "text",
            "text_trace",
            "slider",
            "slider_real",
            "slider_real_dynamic",
            "click",
            "click_icon",
            "click_icon_dynamic",
            "click_anywhere",
            "click_trace",
            "click_real",
            "click_real_dynamic",
            "puzzle",
            "puzzle_real",
            "puzzle_real_dynamic",
            "pic_puzzle",
            "pic_puzzle_click",
            "pic_puzzle_dynamic",
            "image_grid",
            "image_grid_dynamic",
            "missing_piece",
            "missing_piece_dynamic",
            "logic_arithmetic",
            "logic_arithmetic_dynamic",
            "five_line",
            "five_line_dynamic",
            "hcaptcha",
        ],
        help="Captcha type",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind")
    parser.add_argument(
        "--length", type=int, default=4, help="Captcha length (for text type)"
    )
    parser.add_argument(
        "--image-dir", default=None, help="Image directory (for puzzle_real type)"
    )
    parser.add_argument(
        "--difficulty",
        default="normal",
        choices=["easy", "normal", "hard"],
        help="Difficulty level for supported captchas",
    )
    parser.add_argument("--site-key", default=None, help="Site key (for hcaptcha type)")
    parser.add_argument(
        "--secret-key", default=None, help="Secret key (for hcaptcha type)"
    )
    parser.add_argument(
        "--unsplash-access-key",
        default=None,
        help="Unsplash access key for remote image-backed captcha types",
    )
    parser.add_argument(
        "--config", default=None, help="Path to config.yaml (for reading hcaptcha keys)"
    )
    parser.add_argument(
        "--debug", action="store_true", default=True, help="Enable debug mode"
    )
    parser.add_argument(
        "--no-debug", action="store_false", dest="debug", help="Disable debug mode"
    )
    parser.add_argument(
        "--distraction-level",
        type=int,
        default=0,
        choices=[0, 1, 2],
        help="Distraction level: 0=none, 1=light (simple webpage), 2=heavy (complex webpage + decoys + random position)",
    )

    args = parser.parse_args()

              
    yaml_config = {}
    if args.config:
        yaml_config = load_yaml_config(args.config)
    else:
                
        default_config = os.path.join(os.path.dirname(__file__), "..", "config.yaml")
        if os.path.exists(default_config):
            yaml_config = load_yaml_config(default_config)

    config = {}
    config["title"] = "Captcha Verification"
    captcha_section = yaml_config.get("captcha", {})
    unsplash_cfg = captcha_section.get("unsplash", {})
    resolved_unsplash_access_key = (
        args.unsplash_access_key
        or unsplash_cfg.get("access_key")
        or os.getenv("UNSPLASH_ACCESS_KEY")
    )
    
    if args.distraction_level > 0:
        config["distraction_level"] = args.distraction_level
        level_desc = "Light" if args.distraction_level == 1 else "Heavy"
        print(f"[Info] Distraction level: {args.distraction_level} ({level_desc})")

    if args.type == "text":
        config["length"] = args.length
        config["description"] = "Please enter the characters shown in the image below."
    elif args.type == "text_trace":
        config["length"] = args.length
        config["title"] = "Text Captcha Trace"
        config["description"] = "Enter the captcha text. Every page click will be marked and recorded for debugging."
    elif args.type == "slider":
        config["description"] = "Drag the slider to the correct position."
    elif args.type == "click":
        config["description"] = "Click on the characters in the specified order."
    elif args.type == "click_icon":
        config["description"] = "Click on the icons in the specified order."
    elif args.type == "click_icon_dynamic":
        config["description"] = "Click on the icons in the specified order with natural interaction."
    elif args.type == "click_anywhere":
        config["title"] = "Click Test Verification"
        config["description"] = "Any click anywhere on the page counts as success."
    elif args.type == "click_trace":
        config["title"] = "Click Trace Verification"
        config["description"] = "Any click on the page shows a red dot and counts as success."
    elif args.type == "puzzle":
        config["description"] = "Drag the puzzle piece to complete the image."
    elif args.type in {"slider_real", "slider_real_dynamic"}:
        config["description"] = "Drag the slider to the correct position."
        config["difficulty"] = args.difficulty
        if args.image_dir:
            config["image_dir"] = args.image_dir
        else:
            default_dir = os.path.join(os.path.dirname(__file__), "captcha/images/slider")
            config["image_dir"] = default_dir
            print(f"[Info] Using default image directory: {default_dir}")
    elif args.type in {"click_real", "click_real_dynamic"}:
        config["description"] = "Click on the characters in the specified order."
        if args.image_dir:
            config["image_dir"] = args.image_dir
        else:
            default_dir = os.path.join(os.path.dirname(__file__), "captcha/images/click")
            config["image_dir"] = default_dir
            print(f"[Info] Using default image directory: {default_dir}")
    elif args.type in {"puzzle_real", "puzzle_real_dynamic"}:
        config["description"] = "Drag the puzzle piece to complete the image."
        config["difficulty"] = args.difficulty
        if args.image_dir:
            config["image_dir"] = args.image_dir
        else:
            default_dir = os.path.join(
                os.path.dirname(__file__), "captcha/images/puzzle"
            )
            config["image_dir"] = default_dir
            print(f"[Info] Using default image directory: {default_dir}")
    elif args.type in {"image_grid", "image_grid_dynamic"}:
        config["title"] = "Image Verification"
        config["description"] = "Select all images matching the given category."
        config["difficulty"] = args.difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
        if args.image_dir:
            config["image_dir"] = args.image_dir
        else:
            default_dir = os.path.join(os.path.dirname(__file__), "captcha/images/image_grid")
            if os.path.isdir(default_dir):
                config["image_dir"] = default_dir
                print(f"[Info] Using local image directory: {default_dir}")
    elif args.type == "pic_puzzle":
        config["title"] = "Picture Puzzle Verification"
        config["description"] = "Swap the incorrect tiles to restore the image."
        config["difficulty"] = args.difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
    elif args.type == "pic_puzzle_click":
        config["title"] = "Picture Puzzle Click Verification"
        config["description"] = "Click two tiles to swap them and restore the image."
        config["difficulty"] = args.difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
    elif args.type == "pic_puzzle_dynamic":
        config["title"] = "Picture Puzzle Verification"
        config["description"] = "Swap the two incorrect tiles to restore the image."
        config["difficulty"] = args.difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
    elif args.type == "missing_piece":
        config["title"] = "Missing Piece Verification"
        config["description"] = "Select the correct piece to complete the image."
        config["difficulty"] = args.difficulty
    elif args.type == "missing_piece_dynamic":
        config["title"] = "Missing Piece Dynamic Verification"
        config["description"] = "Select the correct piece with natural interaction."
        config["difficulty"] = args.difficulty
    elif args.type == "logic_arithmetic":
        config["title"] = "Logic and Arithmetic Verification"
        config["description"] = "Solve the current logic or arithmetic challenge, then click Verify."
    elif args.type == "logic_arithmetic_dynamic":
        config["title"] = "Logic and Arithmetic Dynamic Verification"
        config["description"] = "Solve the logic challenge with natural interaction, then click Verify."
    elif args.type == "five_line":
        config["title"] = "Five-in-a-row puzzle"
        config["description"] = "Move one piece to the empty slot to form five in a row, then click Verify."
    elif args.type == "five_line_dynamic":
        config["title"] = "Five-in-a-row Dynamic Verification"
        config["description"] = "Move one piece to form five in a row with natural interaction, then click Verify."
    elif args.type == "hcaptcha":
        config["title"] = "hCaptcha Verification"
        config["description"] = "Please complete the hCaptcha challenge below."
                                      
        hcaptcha_cfg = captcha_section.get("hcaptcha", {})
        config["site_key"] = args.site_key or hcaptcha_cfg.get("site_key")
        config["secret_key"] = args.secret_key or hcaptcha_cfg.get("secret_key")
        if (
            config.get("site_key")
            and config["site_key"] != "10000000-ffff-ffff-ffff-000000000001"
        ):
            print(
                f"[Info] Using hCaptcha keys from {'command line' if args.site_key else 'config.yaml'}"
            )

    start_captcha_server(
        captcha_type=args.type,
        captcha_config=config,
        host=args.host,
        port=args.port,
        debug=args.debug,
    )
