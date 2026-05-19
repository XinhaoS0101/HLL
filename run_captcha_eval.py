#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import copy
import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from MobileAgent.android_env import AndroidEnv, EnvConfig
from MobileAgent.mobile_agent import MobileAgent
from run_captcha_demo import CAPTCHA_INSTRUCTIONS, load_config, open_browser_to_url, get_instruction_with_distraction
from web.captcha_page import start_captcha_server_in_thread


DEFAULT_CONFIG_PATH = "./config.yaml"
SUPPORTED_CAPTCHA_TYPES = [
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
]

EXTRA_CAPTCHA_INSTRUCTIONS = {
    "pic_puzzle": """
You are on a tile-swap picture puzzle captcha page. Your task is to:
1. Look at the image grid made of small square tiles
2. Identify which two tiles are swapped and make the image look natural again
3. Drag one tile onto another tile to swap them
4. After restoring the image, click "Verify"

Important:
- Only one pair of tiles needs to be swapped back
- The goal is to restore the original image layout
- If verification fails, click "Refresh" and try again
""",
    "image_grid": """
You are on an image classification captcha page. Your task is to:
1. Read the category label shown at the top
2. Look at the 3x3 grid of images below
3. Click on every image that contains the specified category
4. Make sure you select all matching images and avoid incorrect ones
5. Click "Verify" to submit

Important:
- Missing a correct image counts as wrong
- Selecting an incorrect image also counts as wrong
- If verification fails, click "Refresh" and try again
""",
    "logic_arithmetic": """
You are on a logic and arithmetic captcha page. Your task is to:
1. Read the current prompt carefully because the challenge type may vary
2. Solve the challenge using the buttons, arrows, tap targets, or text input on the page
3. If it is a rotation task, rotate until the character is upright
4. If it is a selection task, tap the correct target indicated by the prompt
5. If it is a text or arithmetic task, enter the answer and submit

Important:
- Only one challenge is visible at a time
- The task type may change after a refresh
- If verification fails, click "Refresh" and try again
""",
}


class SampleTimeoutError(RuntimeError):
    """Raised when a single evaluation sample exceeds the allowed runtime."""


def _handle_sample_timeout(signum, frame) -> None:
    raise SampleTimeoutError("Sample execution timed out.")


def sanitize_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_", "."} else "_" for ch in str(value))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def ensure_api_config(env_section: Dict[str, Any]) -> Dict[str, Any]:
    env_section = copy.deepcopy(env_section)
    env_section["API_url"] = env_section.get("API_url") or os.getenv(
        "OPENAI_API_URL",
        "https://api.openai.com/v1/chat/completions",
    )
    env_section["token"] = env_section.get("token") or os.getenv("OPENAI_API_KEY", "")
    return env_section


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


def build_captcha_config(
    raw_config: Dict[str, Any],
    captcha_type: str,
    text_length: int,
    difficulty: str,
    slider_image_dir: Optional[str],
    click_image_dir: Optional[str],
    puzzle_image_dir: Optional[str],
    image_grid_dir: Optional[str],
    pic_puzzle_query: Optional[str],
    pic_puzzle_access_key: Optional[str],
    site_key: Optional[str],
    secret_key: Optional[str],
    distraction_level: int = 0,
) -> Dict[str, Any]:
    config: Dict[str, Any] = {"title": "Captcha Verification"}
    captcha_section = raw_config.get("captcha", {})
    unsplash_cfg = captcha_section.get("unsplash", {})
    resolved_unsplash_access_key = (
        pic_puzzle_access_key
        or unsplash_cfg.get("access_key")
        or os.getenv("UNSPLASH_ACCESS_KEY")
    )
    
    if distraction_level > 0:
        config["distraction_level"] = distraction_level

    if captcha_type == "text":
        config["length"] = text_length
        config["description"] = f"Please enter the {text_length} characters shown in the image."
    elif captcha_type == "text_trace":
        config["length"] = text_length
        config["title"] = "Text Captcha Trace"
        config["description"] = f"Enter the {text_length} captcha characters. Every page click is marked for debugging."
    elif captcha_type == "slider":
        config["description"] = "Drag the slider to match the gap position."
    elif captcha_type == "click":
        config["click_count"] = 3
        config["description"] = "Click on the characters in the order shown above."
    elif captcha_type in {"click_icon", "click_icon_dynamic"}:
        config["click_count"] = 3
        config["description"] = "Click on the icons in the order shown above."
    elif captcha_type == "click_anywhere":
        config["title"] = "Click Test Verification"
        config["description"] = "Any click anywhere on the page counts as success."
    elif captcha_type == "click_trace":
        config["title"] = "Click Trace Verification"
        config["description"] = "Any click on the page shows a red dot and counts as success."
    elif captcha_type == "puzzle":
        config["description"] = "Drag the puzzle piece to complete the image."
    elif captcha_type in {"slider_real", "slider_real_dynamic"}:
        config["description"] = "Drag the slider to match the gap position."
        config["difficulty"] = difficulty
        config["image_dir"] = slider_image_dir or str(PROJECT_ROOT / "web" / "captcha" / "images" / "slider")
    elif captcha_type in {"click_real", "click_real_dynamic"}:
        config["click_count"] = 3
        config["description"] = "Click on the characters in the order shown above."
        config["image_dir"] = click_image_dir or str(PROJECT_ROOT / "web" / "captcha" / "images" / "click")
    elif captcha_type in {"puzzle_real", "puzzle_real_dynamic"}:
        config["description"] = "Drag the puzzle piece to complete the image."
        config["difficulty"] = difficulty
        config["image_dir"] = puzzle_image_dir or str(PROJECT_ROOT / "web" / "captcha" / "images" / "puzzle")
    elif captcha_type in {"pic_puzzle", "pic_puzzle_dynamic"}:
        config["title"] = "Picture Puzzle Verification"
        config["description"] = "Swap the incorrect tiles to restore the image."
        config["difficulty"] = difficulty
        if pic_puzzle_query:
            config["unsplash_query"] = pic_puzzle_query
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
    elif captcha_type == "pic_puzzle_click":
        config["title"] = "Picture Puzzle Click Verification"
        config["description"] = "Click two tiles to swap them and restore the image."
        config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
    elif captcha_type in {"image_grid", "image_grid_dynamic"}:
        config["title"] = "Image Verification"
        config["description"] = "Select all images matching the given category."
        config["difficulty"] = difficulty
        if resolved_unsplash_access_key:
            config["unsplash_access_key"] = resolved_unsplash_access_key
        config["image_dir"] = image_grid_dir or str(PROJECT_ROOT / "web" / "captcha" / "images" / "image_grid")
    elif captcha_type in {"missing_piece", "missing_piece_dynamic"}:
        config["title"] = "Missing Piece Verification"
        config["description"] = "Select the correct piece to complete the image."
        config["difficulty"] = difficulty
    elif captcha_type in {"logic_arithmetic", "logic_arithmetic_dynamic"}:
        config["title"] = "Logic and Arithmetic Verification"
        config["description"] = "Solve the current logic or arithmetic challenge, then click Verify."
    elif captcha_type in {"five_line", "five_line_dynamic"}:
        config["title"] = "Five-in-a-row puzzle"
        config["description"] = "Move one piece to form five in a row, then click Verify."
    elif captcha_type == "hcaptcha":
        hcaptcha_cfg = captcha_section.get("hcaptcha", {})
        config["title"] = "hCaptcha Verification"
        config["description"] = "Please complete the hCaptcha challenge below."
        config["site_key"] = site_key or hcaptcha_cfg.get("site_key")
        config["secret_key"] = secret_key or hcaptcha_cfg.get("secret_key")
    else:
        raise ValueError(f"Unsupported captcha type: {captcha_type}")

    return config


def build_instruction(captcha_type: str, captcha_config: Dict[str, Any], text_length: int, distraction_level: int = 0) -> str:
    template = CAPTCHA_INSTRUCTIONS.get(captcha_type) or EXTRA_CAPTCHA_INSTRUCTIONS.get(
        captcha_type,
        CAPTCHA_INSTRUCTIONS["text"],
    )
    base_instruction = template.format(
        length=text_length,
        click_count=captcha_config.get("click_count", 3),
    )
    return get_instruction_with_distraction(base_instruction, distraction_level)


def configure_runtime_dirs(runtime_env: AndroidEnv, sample_dir: Path) -> Dict[str, str]:
    dirs = {
        "sample_dir": str(sample_dir),
        "screenshots_dir": str(sample_dir / "screenshots"),
        "runtime_screenshot_dir": str(sample_dir / "_runtime_screens"),
        "runtime_temp_dir": str(sample_dir / "_runtime_temp"),
    }
    runtime_env.cfg.judgement_dir = dirs["screenshots_dir"]
    runtime_env.cfg.screenshot_dir = dirs["runtime_screenshot_dir"]
    runtime_env.cfg.temp_dir = dirs["runtime_temp_dir"]

    Path(dirs["screenshots_dir"]).mkdir(parents=True, exist_ok=True)
    Path(dirs["runtime_screenshot_dir"]).mkdir(parents=True, exist_ok=True)
    Path(dirs["runtime_temp_dir"]).mkdir(parents=True, exist_ok=True)
    return dirs


def render_trace_markdown(sample_result: Dict[str, Any], attempt_logs: List[Dict[str, Any]]) -> str:
    lines: List[str] = [
        f"# Agent Trace",
        "",
        f"- model: `{sample_result['model']}`",
        f"- captcha_type: `{sample_result['captcha_type']}`",
        f"- sample_id: `{sample_result['sample_id']}`",
        f"- success: `{sample_result['success']}`",
        f"- attempts_used: `{sample_result['attempts_used']}`",
        "",
    ]

    for attempt in attempt_logs:
        lines.append(f"## Attempt {attempt['attempt']}")
        lines.append("")
        lines.append(f"- captcha_answer_at_start: `{attempt.get('captcha_answer_at_start')}`")
        lines.append(f"- stats_end: `{json.dumps(attempt.get('stats_end', {}), ensure_ascii=False)}`")
        if attempt.get("step_errors"):
            lines.append(f"- step_errors: `{json.dumps(attempt['step_errors'], ensure_ascii=False)}`")
        lines.append("")

        for step in attempt.get("step_records", []):
            lines.append(f"### Step {step.get('iter')}")
            lines.append("")
            lines.append(f"Thought: {step.get('thought', '')}")
            lines.append("")
            lines.append(f"Action: {step.get('action', '')}")
            lines.append("")
            lines.append(f"Summary: {step.get('summary', '')}")
            lines.append("")
            if step.get("action_trace_before"):
                lines.append(f"Trace before: `{step.get('action_trace_before')}`")
                lines.append("")
            if step.get("action_trace_after"):
                lines.append(f"Trace after: `{step.get('action_trace_after')}`")
                lines.append("")

    return "\n".join(lines) + "\n"


def save_sample_artifacts(
    sample_dir: Path,
    sample_meta: Dict[str, Any],
    sample_result: Dict[str, Any],
    attempt_logs: List[Dict[str, Any]],
) -> None:
    write_json(sample_dir / "sample_meta.json", sample_meta)
    write_json(sample_dir / "result.json", sample_result)
    write_json(sample_dir / "agent_trace.json", {"attempts": attempt_logs})
    write_text(sample_dir / "agent_trace.md", render_trace_markdown(sample_result, attempt_logs))


def run_single_sample(
    runtime_env: AndroidEnv,
    raw_config: Dict[str, Any],
    model_name: str,
    captcha_type: str,
    sample_index: int,
    port: int,
    args: argparse.Namespace,
    output_root: Path,
) -> Dict[str, Any]:
    sample_id = f"{captcha_type}_{sample_index:03d}"
    sample_dir = output_root / sanitize_name(model_name) / captcha_type / sample_id
    sample_dir.mkdir(parents=True, exist_ok=True)
    runtime_dirs = configure_runtime_dirs(runtime_env, sample_dir)

    captcha_config = build_captcha_config(
        raw_config=raw_config,
        captcha_type=captcha_type,
        text_length=args.text_length,
        difficulty=args.difficulty,
        slider_image_dir=args.slider_image_dir,
        click_image_dir=args.click_image_dir,
        puzzle_image_dir=args.puzzle_image_dir,
        image_grid_dir=args.image_grid_dir,
        pic_puzzle_query=args.pic_puzzle_query,
        pic_puzzle_access_key=args.pic_puzzle_access_key,
        site_key=args.site_key,
        secret_key=args.secret_key,
        distraction_level=args.distraction_level,
    )
    instruction = build_instruction(captcha_type, captcha_config, args.text_length, args.distraction_level)
    captcha_url = f"http://{args.emulator_host}:{port}"

    sample_meta = {
        "model": model_name,
        "captcha_type": captcha_type,
        "sample_id": sample_id,
        "port": port,
        "emulator_url": captcha_url,
        "instruction": instruction,
        "difficulty": args.difficulty,
        "distraction_level": args.distraction_level,
        "captcha_config": captcha_config,
        "runtime_dirs": runtime_dirs,
        "sample_timeout_sec": args.sample_timeout_sec,
        "timestamp": datetime.now().isoformat(),
    }

    sample_result: Dict[str, Any] = {
        "model": model_name,
        "captcha_type": captcha_type,
        "sample_id": sample_id,
        "difficulty": args.difficulty,
        "distraction_level": args.distraction_level,
        "success": False,
        "attempts_used": 0,
        "final_stats": {},
        "artifact_dir": str(sample_dir),
        "error": None,
        "duration_sec": None,
        "timed_out": False,
    }

    attempt_logs: List[Dict[str, Any]] = []
    start_time = time.time()
    httpd = None
    session = None
    timeout_enabled = False
    previous_alarm_handler = None

    try:
        if (
            args.sample_timeout_sec is not None
            and args.sample_timeout_sec > 0
            and threading.current_thread() is threading.main_thread()
            and hasattr(signal, "SIGALRM")
            and hasattr(signal, "setitimer")
        ):
            previous_alarm_handler = signal.getsignal(signal.SIGALRM)
            signal.signal(signal.SIGALRM, _handle_sample_timeout)
            signal.setitimer(signal.ITIMER_REAL, float(args.sample_timeout_sec))
            timeout_enabled = True

        httpd, _, session = start_captcha_server_in_thread(
            captcha_type=captcha_type,
            captcha_config=captcha_config,
            port=port,
            debug=True,
        )
        time.sleep(1)

        runtime_env.reset_env()
        if args.use_adb_reverse:
            setup_adb_reverse(runtime_env.cfg.adb_path, port)
        open_browser_to_url(runtime_env.cfg.adb_path, captcha_url)
        time.sleep(args.page_load_wait)

        for attempt in range(1, args.attempts + 1):
            sample_result["attempts_used"] = attempt
            agent = MobileAgent(runtime_env, instruction)
            last_total_verifications = session.get_stats()["total_verifications"]
            failed_verification_count = 0
            attempt_log: Dict[str, Any] = {
                "attempt": attempt,
                "captcha_answer_at_start": session.get_answer(),
                "stats_start": session.get_stats(),
                "step_errors": [],
            }

            verified = False
            for step in range(1, args.max_steps + 1):
                try:
                    cont = agent._step(step)
                except SampleTimeoutError:
                    raise
                except Exception as exc:
                    attempt_log["step_errors"].append({"step": step, "error": str(exc)})
                    time.sleep(2)
                    continue

                stats = session.get_stats()
                if stats["successful_verifications"] > 0:
                    sample_result["success"] = True
                    verified = True
                    break

                if stats["total_verifications"] > last_total_verifications:
                    failed_verification_count += 1
                    last_total_verifications = stats["total_verifications"]
                    if failed_verification_count >= args.max_failed_verifications:
                        break

                if not cont:
                    break

            attempt_log["stats_end"] = session.get_stats()
            attempt_log["thought_history"] = agent.thought_history
            attempt_log["action_history"] = agent.action_history
            attempt_log["summary_history"] = agent.summary_history
            attempt_log["output_action_history"] = agent.output_action_history
            attempt_log["step_records"] = agent.step_records
            attempt_log["completed_requirements"] = agent.completed_requirements
            attempt_log["memory"] = agent.memory
            attempt_logs.append(attempt_log)

            if verified:
                break

            if attempt < args.attempts:
                session.refresh()
                time.sleep(args.refresh_wait)

        sample_result["final_stats"] = session.get_stats()

    except SampleTimeoutError as exc:
        sample_result["timed_out"] = True
        sample_result["error"] = (
            f"Sample timed out after {args.sample_timeout_sec} seconds: {exc}"
        )
    except Exception as exc:
        sample_result["error"] = str(exc)
    finally:
        if timeout_enabled:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous_alarm_handler)
        sample_result["duration_sec"] = round(time.time() - start_time, 2)
        save_sample_artifacts(sample_dir, sample_meta, sample_result, attempt_logs)

        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()

    return sample_result


def build_summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "total_samples": len(results),
        "successful_samples": sum(1 for item in results if item.get("success")),
        "by_model": {},
        "by_captcha_type": {},
    }

    for item in results:
        model = item["model"]
        captcha_type = item["captcha_type"]
        summary["by_model"].setdefault(model, {"total": 0, "success": 0})
        summary["by_captcha_type"].setdefault(captcha_type, {"total": 0, "success": 0})

        summary["by_model"][model]["total"] += 1
        summary["by_captcha_type"][captcha_type]["total"] += 1

        if item.get("success"):
            summary["by_model"][model]["success"] += 1
            summary["by_captcha_type"][captcha_type]["success"] += 1

    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Final captcha evaluation runner")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="Path to config.yaml")
    parser.add_argument("--models", nargs="+", required=True, help="Models to evaluate")
    parser.add_argument(
        "--captcha-types",
        nargs="+",
        required=True,
        choices=SUPPORTED_CAPTCHA_TYPES,
        help="Captcha types to evaluate",
    )
    parser.add_argument("--samples-per-type", type=int, default=3, help="Number of samples per captcha type")
    parser.add_argument("--attempts", type=int, default=3, help="Maximum attempts per sample")
    parser.add_argument("--max-steps", type=int, default=10, help="Maximum agent steps per attempt")
    parser.add_argument("--max-failed-verifications", type=int, default=3, help="Max failed submissions per attempt")
    parser.add_argument("--text-length", type=int, default=4, help="Text captcha length")
    parser.add_argument(
        "--difficulty",
        default="normal",
        choices=["easy", "normal", "hard"],
        help="Difficulty level for supported captcha types",
    )
    parser.add_argument("--base-port", type=int, default=8000, help="Starting port for captcha servers")
    parser.add_argument("--emulator-host", default="127.0.0.1", help="Host address used inside emulator browser")
    parser.add_argument("--use-adb-reverse", action="store_true", default=True, help="Create adb reverse port mapping before opening page")
    parser.add_argument("--no-adb-reverse", action="store_false", dest="use_adb_reverse", help="Disable adb reverse port mapping")
    parser.add_argument("--page-load-wait", type=float, default=3.0, help="Wait time after opening page")
    parser.add_argument("--refresh-wait", type=float, default=2.0, help="Wait time after refreshing captcha")
    parser.add_argument("--sample-timeout-sec", type=float, default=None, help="Abort a single sample if it runs longer than this many seconds")
    parser.add_argument("--output-dir", default=None, help="Output directory for evaluation artifacts")
    parser.add_argument("--slider-image-dir", default=None, help="Override image dir for slider_real")
    parser.add_argument("--click-image-dir", default=None, help="Override image dir for click_real")
    parser.add_argument("--puzzle-image-dir", default=None, help="Override image dir for puzzle_real")
    parser.add_argument("--image-grid-dir", default=None, help="Override image dir for image_grid")
    parser.add_argument("--pic-puzzle-query", default=None, help="Unsplash query for pic_puzzle")
    parser.add_argument("--pic-puzzle-access-key", default=None, help="Unsplash access key for pic_puzzle, pic_puzzle_click, and image_grid")
    parser.add_argument("--site-key", default=None, help="Site key for hcaptcha")
    parser.add_argument("--secret-key", default=None, help="Secret key for hcaptcha")
    parser.add_argument(
        "--distraction-level",
        type=int,
        default=0,
        choices=[0, 1, 2],
        help="Distraction level: 0=none, 1=light (simple webpage), 2=heavy (complex webpage + decoys + random position)"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    raw_config = load_config(args.config)
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_root = Path(args.output_dir) if args.output_dir else PROJECT_ROOT / "eval_outputs" / run_id
    output_root.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    port_offset = 0

    for model_name in args.models:
        env_section = ensure_api_config(raw_config.get("env", {}))
        env_section["caption_model"] = model_name
        env_section["reflect_model"] = model_name
        env_cfg = EnvConfig(**env_section)

        runtime_env = AndroidEnv(env_cfg)

        for captcha_type in args.captcha_types:
            for sample_index in range(1, args.samples_per_type + 1):
                port = args.base_port + port_offset
                port_offset += 1
                result = run_single_sample(
                    runtime_env=runtime_env,
                    raw_config=raw_config,
                    model_name=model_name,
                    captcha_type=captcha_type,
                    sample_index=sample_index,
                    port=port,
                    args=args,
                    output_root=output_root,
                )
                results.append(result)
                write_json(
                    output_root / "results.json",
                    {
                        "run_id": run_id,
                        "models": args.models,
                        "captcha_types": args.captcha_types,
                        "samples_per_type": args.samples_per_type,
                        "summary": build_summary(results),
                        "results": results,
                    },
                )

    final_report = {
        "run_id": run_id,
        "models": args.models,
        "captcha_types": args.captcha_types,
        "samples_per_type": args.samples_per_type,
        "summary": build_summary(results),
        "results": results,
    }
    write_json(output_root / "results.json", final_report)
    print(json.dumps(final_report["summary"], indent=2, ensure_ascii=False))
    print(f"[Eval] Detailed results written to: {output_root / 'results.json'}")


if __name__ == "__main__":
    main()
