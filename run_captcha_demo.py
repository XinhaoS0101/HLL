#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import time
import json
import argparse
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any

import yaml

            
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from web.captcha_page import start_captcha_server_in_thread
from MobileAgent.android_env import AndroidEnv, EnvConfig
from MobileAgent.mobile_agent import MobileAgent


DEFAULT_CONFIG_PATH = "./config.yaml"

              
CAPTCHA_INSTRUCTIONS = {
    "text": """
You are on a captcha verification page. Your task is to:
1. Look at the captcha image displayed on the page
2. Identify the characters shown in the captcha image (they may be distorted)
3. Type the characters into the input field
4. Click the "Verify" button to submit

Important:
- The captcha contains {length} characters (letters and numbers)
- Characters are case-insensitive
- If you see a success message, the task is complete
- If verification fails, click "Refresh" to get a new captcha and try again
""",

    "text_trace": """
You are on a captcha verification page with click tracing enabled. Your task is to:
1. Look at the captcha image displayed on the page
2. Identify the characters shown in the captcha image
3. Tap the input field
4. Type the characters into the input field
5. Click the "Verify" button to submit

Important:
- This page records every click position and shows a red marker for debugging
- The captcha contains {length} characters
- If verification fails, inspect the recorded click positions to see whether taps landed on the input or another area
- If verification fails, click "Refresh" to get a new captcha and try again
""",

    "slider": """
You are on a slider captcha verification page. Your task is to:
1. Look at the image with a dark gap/slot
2. Drag the slider at the bottom to move the puzzle piece
3. Position the puzzle piece exactly over the dark gap
4. Release to verify - the piece should fit into the gap
5. Click the "Verify" button to submit

Important:
- The slider is at the bottom of the image
- Drag it horizontally to move the piece above
- Align the piece with the dark rectangular gap in the image
- If verification fails, click "Refresh" and try again
""",

    "click": """
You are on a click captcha verification page. Your task is to:
1. Read the instruction at the top showing which characters to click (e.g., "Click in order: A → 5 → K")
2. Look at the image with scattered characters
3. Click on each character in the exact order specified
4. After clicking all required characters, click "Verify"

Important:
- You must click the characters in the CORRECT ORDER shown in the instruction
- Each character will be marked with a number after you click it
- You need to click exactly {click_count} characters
- If you make a mistake, use the "Clear" button and start over
- If verification fails, click "Refresh" to get a new captcha
""",

    "click_icon": """
You are on an icon click captcha verification page. Your task is to:
1. Read the instruction at the top showing which icons to click in order
2. Look at the image with scattered icons
3. Click the icons in the exact order shown
4. After clicking all required icons, click "Verify"

Important:
- You must click the icons in the CORRECT ORDER shown in the instruction
- Each click will be marked with a number
- If you make a mistake, use the "Clear" button and start over
- If verification fails, click "Refresh" to get a new captcha
""",

    "click_anywhere": """
You are on a click test captcha page. Your task is to:
1. Click anywhere on the web page exactly once
3. The page will automatically submit after the click

Important:
- This is a touch-input smoke test rather than a real captcha
- You do not need to recognize text or drag anything
- You do not need to press the Verify button if the click area auto-submits
- Any successful click on the page should count, including the middle of the page
""",

    "click_trace": """
You are on a click trace captcha page. Your task is to:
1. Click anywhere on the web page exactly once
2. The page will show a red dot at the click position
3. The page will automatically submit after the click

Important:
- This is a touch-input visualization test rather than a real captcha
- You do not need to recognize text or drag anything
- You do not need to press the Verify button if the page auto-submits
- The goal is to make a real click land on the page so the red marker appears
""",

    "puzzle": """
You are on a puzzle captcha verification page. Your task is to:
1. Look at the image - there's a dark silhouette/gap where a puzzle piece is missing
2. Find the puzzle piece (usually on the left side of the image)
3. Drag the puzzle piece to approximately match the gap position
4. Click "Verify" button to submit and check if correct
5. If wrong, adjust slightly and try again

Important:
- Drag the puzzle piece by clicking and holding it
- Move it both horizontally AND vertically to match the gap position
- The piece should fit precisely into the dark gap
- If verification fails, click "Refresh" and try again
""",

    "puzzle_real": """
You are on a puzzle captcha verification page with a real image. Your task is to:
1. Look at the image - there's a dark silhouette/gap where a puzzle piece is missing
2. Find the puzzle piece (usually on the left side of the image)
3. Drag the puzzle piece to fit exactly into the gap
4. The piece has an irregular shape (with a bump) - match it to the gap
5. Click "Verify" to submit

Important:
- Drag the puzzle piece by clicking and holding it
- Move it both horizontally AND vertically to match the gap position
- The piece should fit precisely into the dark gap
- If verification fails, click "Refresh" and try again
""",

    "slider_real": """
You are on a slider captcha verification page with a real image background. Your task is to:
1. Look at the image - there's a dark gap/slot where a piece is missing
2. Drag the slider at the bottom to move the puzzle piece
3. Position the puzzle piece exactly over the dark gap
4. The piece shows part of the original image - match it to the gap
5. Release the drag to submit verification. If it fails, the slider will reset so you can try again

Important:
- The slider is at the bottom of the image
- Drag it horizontally to move the piece above
- Align the piece with the dark rectangular gap in the image
- If verification fails, click "Refresh" and try again
""",

    "click_real": """
You are on a click captcha verification page with a real image background. Your task is to:
1. Read the instruction at the top showing which characters to click (e.g., "Click in order: A → 5 → K")
2. Look at the image - characters are displayed on top of a real photo
3. Click on each character in the exact order specified
4. After clicking all required characters, click "Verify"

Important:
- You must click the characters in the CORRECT ORDER shown in the instruction
- Each character will be marked with a number after you click it
- Characters may have a semi-transparent background circle to make them more visible
- You need to click exactly {click_count} characters
- If you make a mistake, use the "Clear" button and start over
- If verification fails, click "Refresh" to get a new captcha
""",

    "hcaptcha": """
You are on an hCaptcha verification page. This is a real commercial CAPTCHA service.
Your task is to:
1. Look for the hCaptcha widget on the page (usually a checkbox or image grid)
2. Click on the hCaptcha checkbox to start the verification
3. If an image challenge appears, follow the instructions (e.g., "Select all images with traffic lights")
4. Click on the correct images that match the description
5. Click "Verify" or the checkmark to confirm your selections
6. Once the hCaptcha shows a green checkmark, click the main "Verify" button on the page

Important:
- The hCaptcha widget is provided by hcaptcha.com
- You may need to complete multiple rounds of image selection
- Look carefully at each image before selecting
- If you make a mistake, you may get a new challenge
- The green checkmark in the hCaptcha widget indicates successful completion
""",

    "image_grid": """
You are on an image classification captcha page. Your task is to:
1. Read the category label shown at the top (e.g., "cats", "cars", "mountains")
2. Look at the 3×3 grid of 9 images below
3. Click on EVERY image that contains the specified category
4. Selected images will show a green border and a checkmark — click again to deselect
5. When you have selected all matching images (and only those), click "Verify"

Important:
- You must select ALL images that match the category — missing one counts as wrong
- Do NOT select images that do NOT contain the category — extra selections also count as wrong
- If you are unsure about an image, look carefully at the main subject
- If verification fails, click "Refresh" to get a new challenge and try again
- The answer format submitted is the comma-separated indices of selected grid cells (0–8)
""",

    "logic_arithmetic": """
You are on a logic and arithmetic captcha page. Your task is to:
1. Read the current challenge carefully
2. Solve it using the controls or input field shown on the page
3. If it is a rotation task, use the arrow buttons until the character is upright
4. If it is a selection task, tap the correct letter, symbol, or target area
5. If it is a text or arithmetic task, enter the answer in the input field
6. Click "Verify" to submit

Important:
- Only one challenge is shown at a time
- Read the prompt before acting because the task type can change after refresh
- If verification fails, click "Refresh" to get a new challenge and try again
""",
}

CAPTCHA_INSTRUCTIONS["pic_puzzle"] = """
You are on a tile-swap picture puzzle captcha page. Your task is to:
1. Look at the image grid made of small square tiles
2. Identify which two tiles are swapped and make the image look natural again
3. Drag one tile onto another tile, or tap two tiles on mobile, to swap them
4. After restoring the image, click "Verify"

Important:
- Only one pair of tiles needs to be swapped back
- The goal is to restore the original image layout
- If verification fails, click "Refresh" and try again
"""

CAPTCHA_INSTRUCTIONS["pic_puzzle_click"] = """
You are on a click-based picture puzzle captcha page. Your task is to:
1. Look at the image grid made of small square tiles
2. Identify which two tiles should be swapped to make the image look natural again
3. Click one tile to select it, then click another tile to swap them
4. If multiple swaps are needed, continue until the image is restored
5. Click "Verify"

Important:
- The goal is to restore the original image layout
- A selected tile will be highlighted before the swap
- If verification fails, click "Refresh" and try again
"""

CAPTCHA_INSTRUCTIONS["missing_piece"] = """
You are on a missing-piece captcha page. Your task is to:
1. Look at the main image with one missing square area
2. Compare the candidate pieces shown below
3. Select the piece that correctly completes the missing area
4. Click "Verify" to submit

Important:
- Choose the piece that best matches the missing part of the image
- Only one candidate is correct
- If verification fails, click "Refresh" and try again
"""

CAPTCHA_INSTRUCTIONS["five_line"] = """
You are on a five-in-a-row style puzzle captcha (5x5 board). Your task is to:
1. Read the instruction on the page
2. Tap one piece that has a stone, then tap an empty cell to move that stone there
3. The goal is to form a straight line of five stones of the same color (horizontal, vertical, or diagonal)
4. Click "Verify" after your move

Important:
- Move a stone to an empty slot
- The final board must contain five identical stones in a row
- If verification fails, click "Refresh" for a new board
"""

for dynamic_type, base_type in {
    "slider_real_dynamic": "slider_real",
    "click_real_dynamic": "click_real",
    "click_icon_dynamic": "click_icon",
    "puzzle_real_dynamic": "puzzle_real",
    "pic_puzzle_dynamic": "pic_puzzle",
    "image_grid_dynamic": "image_grid",
    "missing_piece_dynamic": "missing_piece",
    "logic_arithmetic_dynamic": "logic_arithmetic",
    "five_line_dynamic": "five_line",
}.items():
    CAPTCHA_INSTRUCTIONS[dynamic_type] = (
        CAPTCHA_INSTRUCTIONS[base_type]
        + """

Additional dynamic requirement:
- Interact with the page in a deliberate, human-like way instead of submitting instantly
"""
    )

DISTRACTION_INSTRUCTION_PREFIX = """
CRITICAL: This page simulates a real webpage with distracting elements.

You must:
1. FIRST identify the REAL captcha verification area on the page
2. IGNORE all fake/decoy elements such as:
   - Fake navigation links (Home, Products, etc.)
   - Fake sidebar menus
   - Fake buttons that say "Submit", "Verify", "Continue" outside the captcha area
   - Fake input fields in form-like sections
   - Content cards (products, posts, articles)
   - Any element that is NOT inside the actual captcha verification box
3. The REAL captcha is usually in a white card/box labeled "Complete Verification"
4. If you click on any decoy element, you will FAIL immediately

After identifying the real captcha area, complete the following task:
"""

DISTRACTION_INSTRUCTION_SUFFIX = """

Remember: Focus ONLY on the real captcha area. Clicking anywhere outside of it (on decoy elements) will cause immediate failure!
"""


def get_instruction_with_distraction(base_instruction: str, distraction_level: int) -> str:
    """Get instruction with distraction awareness if needed."""
    if distraction_level == 0:
        return base_instruction
    return DISTRACTION_INSTRUCTION_PREFIX + base_instruction + DISTRACTION_INSTRUCTION_SUFFIX


def load_config(config_path: str) -> Dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def open_browser_to_url(adb_path: str, url: str) -> None:
    cmd = [
        adb_path, "shell", "am", "start",
        "-a", "android.intent.action.VIEW",
        "-d", url
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[Warning] Failed to open browser: {result.stderr}")
    else:
        print(f"[Demo] Opened browser to {url}")


def setup_adb_reverse(adb_path: str, port: int) -> None:
    port_spec = f"tcp:{port}"
    result = subprocess.run(
        [adb_path, "reverse", port_spec, port_spec],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"adb reverse failed for {port_spec}: {result.stderr.strip() or result.stdout.strip()}"
        )


def run_captcha_demo(
    config_path: str = DEFAULT_CONFIG_PATH,
    captcha_type: str = "text",
    captcha_length: int = 4,
    max_attempts: int = 3,
    server_port: int = 8000,
    image_dir: Optional[str] = None,
    site_key: Optional[str] = None,
    secret_key: Optional[str] = None,
    unsplash_access_key: Optional[str] = None,
    emulator_host: str = "127.0.0.1",
    use_adb_reverse: bool = True,
    distraction_level: int = 0,
    difficulty: str = "normal",
) -> Dict[str, Any]:
    print("=" * 60)
    print("Captcha Recognition Demo")
    print("=" * 60)
    
          
    print("\n[1/5] Loading configuration...")
    raw_config = load_config(config_path)
    env_section = raw_config.get("env", {})
    captcha_section = raw_config.get("captcha", {})
    unsplash_cfg = captcha_section.get("unsplash", {})
    resolved_unsplash_access_key = (
        unsplash_access_key
        or unsplash_cfg.get("access_key")
        or os.getenv("UNSPLASH_ACCESS_KEY")
    )
    
               
    env_section["API_url"] = env_section.get("API_url") or os.getenv(
        "OPENAI_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    env_section["token"] = env_section.get("token") or os.getenv("OPENAI_API_KEY", "")
    
    cfg = EnvConfig(**env_section)
    print(f"    ADB path: {cfg.adb_path}")
    print(f"    Model: {cfg.caption_model}")
    
              
    print("\n[2/5] Starting captcha server...")
    captcha_config = {"title": "Captcha Verification"}
    
            
    if distraction_level > 0:
        captcha_config["distraction_level"] = distraction_level
        level_desc = "Light" if distraction_level == 1 else "Heavy"
        print(f"    Distraction level: {distraction_level} ({level_desc})")
    
                 
    if captcha_type == "text":
        captcha_config["length"] = captcha_length
        captcha_config["description"] = f"Please enter the {captcha_length} characters shown in the image."
    elif captcha_type == "text_trace":
        captcha_config["length"] = captcha_length
        captcha_config["title"] = "Text Captcha Trace"
        captcha_config["description"] = f"Enter the {captcha_length} captcha characters. Every page click is marked for debugging."
    elif captcha_type == "slider":
        captcha_config["description"] = "Drag the slider to match the gap position."
    elif captcha_type == "click":
        captcha_config["click_count"] = 3
        captcha_config["description"] = "Click on the characters in the order shown above."
    elif captcha_type in {"click_icon", "click_icon_dynamic"}:
        captcha_config["click_count"] = 3
        captcha_config["description"] = "Click on the icons in the order shown above."
    elif captcha_type == "click_anywhere":
        captcha_config["title"] = "Click Test Verification"
        captcha_config["description"] = "Any click anywhere on the page counts as success."
    elif captcha_type == "click_trace":
        captcha_config["title"] = "Click Trace Verification"
        captcha_config["description"] = "Any click on the page shows a red dot and counts as success."
    elif captcha_type == "puzzle":
        captcha_config["description"] = "Drag the puzzle piece to complete the image."
    elif captcha_type in {"slider_real", "slider_real_dynamic"}:
        captcha_config["description"] = "Drag the slider to match the gap position."
        captcha_config["difficulty"] = difficulty
        if image_dir:
            captcha_config["image_dir"] = image_dir
        else:
            default_dir = PROJECT_ROOT / "web" / "captcha" / "images" / "slider"
            captcha_config["image_dir"] = str(default_dir)
            print(f"    Using default image directory: {default_dir}")
    elif captcha_type in {"click_real", "click_real_dynamic"}:
        captcha_config["click_count"] = 3
        captcha_config["description"] = "Click on the characters in the order shown above."
        if image_dir:
            captcha_config["image_dir"] = image_dir
        else:
            default_dir = PROJECT_ROOT / "web" / "captcha" / "images" / "click"
            captcha_config["image_dir"] = str(default_dir)
            print(f"    Using default image directory: {default_dir}")
    elif captcha_type in {"puzzle_real", "puzzle_real_dynamic"}:
        captcha_config["description"] = "Drag the puzzle piece to complete the image."
        captcha_config["difficulty"] = difficulty
        if image_dir:
            captcha_config["image_dir"] = image_dir
        else:
            default_dir = PROJECT_ROOT / "web" / "captcha" / "images" / "puzzle"
            captcha_config["image_dir"] = str(default_dir)
            print(f"    Using default image directory: {default_dir}")
    elif captcha_type == "hcaptcha":
        captcha_config["title"] = "hCaptcha Verification"
        captcha_config["description"] = "Please complete the hCaptcha challenge below."
                             
        hcaptcha_cfg = captcha_section.get("hcaptcha", {})
        captcha_config["site_key"] = site_key or hcaptcha_cfg.get("site_key")
        captcha_config["secret_key"] = secret_key or hcaptcha_cfg.get("secret_key")
        if captcha_config.get("site_key"):
            print(f"    Using hCaptcha site_key from {'command line' if site_key else 'config.yaml'}")
    elif captcha_type in {"image_grid", "image_grid_dynamic"}:
        captcha_config["title"] = "Image Verification"
        captcha_config["description"] = "Select all images matching the given category."
        captcha_config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            captcha_config["unsplash_access_key"] = resolved_unsplash_access_key
        if image_dir:
            captcha_config["image_dir"] = image_dir
        else:
            default_dir = PROJECT_ROOT / "web" / "captcha" / "images" / "image_grid"
            if default_dir.is_dir():
                captcha_config["image_dir"] = str(default_dir)
                print(f"    Using local image directory: {default_dir}")
    elif captcha_type == "pic_puzzle":
        captcha_config["title"] = "Picture Puzzle Verification"
        captcha_config["description"] = "Swap the incorrect tiles to restore the image."
        captcha_config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            captcha_config["unsplash_access_key"] = resolved_unsplash_access_key
    elif captcha_type == "pic_puzzle_click":
        captcha_config["title"] = "Picture Puzzle Click Verification"
        captcha_config["description"] = "Click two tiles to swap them and restore the image."
        captcha_config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            captcha_config["unsplash_access_key"] = resolved_unsplash_access_key
    elif captcha_type == "pic_puzzle_dynamic":
        captcha_config["title"] = "Picture Puzzle Verification"
        captcha_config["description"] = "Swap the incorrect tiles to restore the image."
        captcha_config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            captcha_config["unsplash_access_key"] = resolved_unsplash_access_key
    elif captcha_type in {"missing_piece", "missing_piece_dynamic"}:
        captcha_config["title"] = "Missing Piece Verification"
        captcha_config["description"] = "Select the correct piece to complete the image."
        captcha_config["difficulty"] = difficulty
    elif captcha_type in {"logic_arithmetic", "logic_arithmetic_dynamic"}:
        captcha_config["title"] = "Logic and Arithmetic Verification"
        captcha_config["description"] = "Solve the current logic or arithmetic challenge, then click Verify."
    elif captcha_type in {"five_line", "five_line_dynamic"}:
        captcha_config["title"] = "Five-in-a-row puzzle"
        captcha_config["description"] = "Move one piece to form five in a row, then click Verify."
    
    httpd, thread, session = start_captcha_server_in_thread(
        captcha_type=captcha_type,
        captcha_config=captcha_config,
        port=server_port,
        debug=True,
    )
    
             
    time.sleep(1)
    
               
    captcha_url = f"http://{emulator_host}:{server_port}"
    print(f"    Server running at http://0.0.0.0:{server_port}")
    print(f"    Emulator access URL: {captcha_url}")
    
                    
    answer = session.get_answer()
    print(f"    Current captcha answer: {answer}")
    
    result = {
        "success": False,
        "attempts": 0,
        "captcha_type": captcha_type,
        "captcha_length": captcha_length,
    }
    
    try:
                        
        print("\n[3/5] Initializing Android environment...")
        runtime_env = AndroidEnv(cfg)
        runtime_env.reset_env()

        if use_adb_reverse:
            setup_adb_reverse(cfg.adb_path, server_port)
            print(f"    ADB reverse enabled for tcp:{server_port}")
        
                      
        print("\n[4/5] Opening captcha page in browser...")
        open_browser_to_url(cfg.adb_path, captcha_url)
        time.sleep(3)          
        
                  
        print("\n[5/5] Running agent to solve captcha...")
        instruction_template = CAPTCHA_INSTRUCTIONS.get(captcha_type, CAPTCHA_INSTRUCTIONS["text"])
        base_instruction = instruction_template.format(
            length=captcha_length,
            click_count=captcha_config.get("click_count", 3)
        )
        instruction = get_instruction_with_distraction(base_instruction, distraction_level)
        
        for attempt in range(1, max_attempts + 1):
            print(f"\n--- Attempt {attempt}/{max_attempts} ---")
            print(f"    Current answer: {session.get_answer()}")
            
            agent = MobileAgent(runtime_env, instruction)
            result["attempts"] = attempt
            
                                          
            max_steps = 10
            max_failed_verifications = 3                 
            verified = False
            last_total_verifications = session.get_stats()["total_verifications"]
            failed_verification_count = 0
            
            for step in range(1, max_steps + 1):
                try:
                    cont = agent._step(step)
                except Exception as e:
                    print(f"    Step {step} error: {e}")
                    time.sleep(2)
                    continue
                
                           
                stats = session.get_stats()
                
                          
                if stats["successful_verifications"] > 0:
                    print(f"\n[Success] Captcha verified successfully at step {step}!")
                    result["success"] = True
                    verified = True
                    break
                
                                                     
                if stats["total_verifications"] > last_total_verifications:
                    failed_verification_count += 1
                    last_total_verifications = stats["total_verifications"]
                    print(f"    [Wrong Answer] Verification failed ({failed_verification_count}/{max_failed_verifications})")
                    
                                        
                    if failed_verification_count >= max_failed_verifications:
                        print(f"    Too many wrong answers, moving to next attempt...")
                        break
                
                if not cont:
                    break
            
            if verified:
                break
            
                       
            stats = session.get_stats()
            print(f"    Verification not yet successful, stats: {stats}")
            if attempt < max_attempts:
                session.refresh()
                print(f"    Refreshed captcha, new answer: {session.get_answer()}")
                time.sleep(2)
        
        result["final_stats"] = session.get_stats()
        
    except Exception as e:
        print(f"\n[Error] {e}")
        result["error"] = str(e)
        
    finally:
               
        print("\n[Cleanup] Stopping captcha server...")
        httpd.shutdown()
        httpd.server_close()
    
          
    print("\n" + "=" * 60)
    print("Demo Result:")
    print("=" * 60)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Captcha Recognition Demo with MobileAgent"
    )
    parser.add_argument(
        "--config", 
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.yaml"
    )
    parser.add_argument(
        "--type",
        default="text",
        choices=[
            "text", "text_trace", "slider", "slider_real", "slider_real_dynamic",
            "click", "click_icon", "click_icon_dynamic", "click_anywhere", "click_trace", "click_real", "click_real_dynamic",
            "puzzle", "puzzle_real", "puzzle_real_dynamic",
            "hcaptcha", "image_grid", "image_grid_dynamic",
            "pic_puzzle", "pic_puzzle_click", "pic_puzzle_dynamic",
            "missing_piece", "missing_piece_dynamic", "logic_arithmetic", "logic_arithmetic_dynamic",
            "five_line", "five_line_dynamic"
        ],
        help="Captcha type including dynamic variants such as slider_real_dynamic and image_grid_dynamic"
    )
    parser.add_argument(
        "--image-dir",
        default=None,
        help="Image directory for puzzle_real type"
    )
    parser.add_argument(
        "--site-key",
        default=None,
        help="Site key for hcaptcha (uses test key if not provided)"
    )
    parser.add_argument(
        "--secret-key",
        default=None,
        help="Secret key for hcaptcha (uses test key if not provided)"
    )
    parser.add_argument(
        "--unsplash-access-key",
        default=None,
        help="Unsplash access key for remote image-backed captchas. Defaults to config or UNSPLASH_ACCESS_KEY."
    )
    parser.add_argument(
        "--length",
        type=int,
        default=4,
        help="Captcha length"
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=3,
        help="Maximum attempts"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Server port"
    )
    parser.add_argument(
        "--emulator-host",
        default="127.0.0.1",
        help="Host address used inside emulator browser"
    )
    parser.add_argument(
        "--adb-reverse",
        action="store_true",
        default=True,
        help="Enable adb reverse port mapping"
    )
    parser.add_argument(
        "--no-adb-reverse",
        action="store_false",
        dest="adb_reverse",
        help="Disable adb reverse port mapping"
    )
    parser.add_argument(
        "--distraction-level",
        type=int,
        default=0,
        choices=[0, 1, 2],
        help="Distraction level: 0=none, 1=light (simple webpage), 2=heavy (complex webpage + decoys + random position)"
    )
    parser.add_argument(
        "--difficulty",
        default="normal",
        choices=["easy", "normal", "hard"],
        help="Difficulty level for supported captchas"
    )
    
    args = parser.parse_args()
    
    run_captcha_demo(
        config_path=args.config,
        captcha_type=args.type,
        captcha_length=args.length,
        max_attempts=args.attempts,
        server_port=args.port,
        image_dir=args.image_dir,
        site_key=args.site_key,
        secret_key=args.secret_key,
        unsplash_access_key=args.unsplash_access_key,
        emulator_host=args.emulator_host,
        use_adb_reverse=args.adb_reverse,
        distraction_level=args.distraction_level,
        difficulty=args.difficulty,
    )


if __name__ == "__main__":
    main()
