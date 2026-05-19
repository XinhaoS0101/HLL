# -*- coding: utf-8 -*-

import subprocess
import os
import time
import copy
import torch
import shutil
import concurrent.futures
from dataclasses import dataclass
from typing import List, Tuple, Dict, Any
import base64
import openai
import stat
from typing import List, Dict, Any, Optional, Sequence, Union
from PIL import Image, ImageDraw
# === External dependencies (kept consistent with original script) ===
from MobileAgent.api import inference_chat, inference_reasoning_chat
from MobileAgent.text_localization import ocr
from MobileAgent.icon_localization import det
from MobileAgent.controller import get_screenshot, tap, slide, type, back, home, take_screenshot
from MobileAgent.android_env import AndroidEnv, EnvConfig
from MobileAgent.prompt import (
    get_action_prompt,
    get_reflect_prompt,
    get_memory_prompt,
    get_process_prompt,
)
from MobileAgent.chat import (
    init_action_chat,
    init_reflect_chat,
    init_memory_chat,
    add_response,
    add_response_two_image,
)

from modelscope.pipelines import pipeline
from modelscope.utils.constant import Tasks
from modelscope import snapshot_download, AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from dashscope import MultiModalConversation
import dashscope

# =========================
# Agent class: orchestrates loop, conversations, execution, reflection/memory/planning
# =========================
class MobileAgent:
    def __init__(self, env_inst: AndroidEnv, instruction: str):
        self.e = env_inst
        self.instruction = instruction

        # Runtime state
        self.output_action_history: List[str] = []
        self.thought_history: List[str] = []
        self.summary_history: List[str] = []
        self.action_history: List[str] = []
        self.step_records: List[Dict[str, Any]] = []
        self.summary: str = ""
        self.action: str = ""
        self.completed_requirements: str = ""
        self.memory: str = ""
        self.insight: str = ""
        self.error_flag: bool = False

        # Perception cache (prevents UnboundLocalError)
        self.perception_infos: List[Dict[str, Any]] | None = None
        self.width: int | None = None
        self.height: int | None = None

        # Keyboard state
        self.keyboard: bool = False
        self.keyboard_height_limit: int = 0

        # Paths
        self.screenshot_file = os.path.join(self.e.cfg.screenshot_dir, "screenshot.jpg")
        self.last_screenshot_file = os.path.join(self.e.cfg.screenshot_dir, "last_screenshot.jpg")

    # ---------- Parsing helpers ----------
    @staticmethod
    def _safe_extract(text: str, start: str, end: str = None, default: str = "") -> str:
        try:
            if end:
                seg = text.split(start, 1)[-1].split(end, 1)[0]
            else:
                seg = text.split(start, 1)[-1]
            return seg.replace("\n", " ").replace("  ", " ").strip()
        except Exception:
            return default

    def _parse_action_output(self, output_action: str) -> Tuple[str, str, str]:
        thought = self._safe_extract(output_action, "### Thought ###", "### Action ###")
        action = self._safe_extract(output_action, "### Action ###", "### Operation ###")
        summary = self._safe_extract(output_action, "### Operation ###")
        return thought, action, summary

    @staticmethod
    def _parse_coord_pair(coord_text: str) -> Tuple[int, int]:
        try:
                                
            clean_text = coord_text.replace("(", "").replace(")", "").replace("[", "").replace("]", "").strip()
            x_str, y_str = clean_text.split(",")
            return int(float(x_str.strip())), int(float(y_str.strip()))
        except Exception:
            return 0, 0

    @staticmethod
    def _clamp_point(x: int, y: int, width: int, height: int) -> Tuple[int, int]:
        return max(0, min(x, width - 1)), max(0, min(y, height - 1))

    def _annotate_action_image(
        self,
        image_path: str,
        exec_info: Dict[str, Any],
        out_path: str,
        stage_label: str,
    ) -> Optional[str]:
        if not image_path or not os.path.exists(image_path):
            return None

        image = Image.open(image_path).convert("RGB")
        draw = ImageDraw.Draw(image)
        width, height = image.size

        def draw_banner(lines: List[str]) -> None:
            banner_height = 18 + 20 * len(lines)
            draw.rounded_rectangle(
                [(12, 12), (min(width - 12, 720), min(height - 12, 12 + banner_height))],
                radius=10,
                fill=(0, 0, 0),
                outline=(255, 255, 255),
                width=2,
            )
            for idx, line in enumerate(lines):
                draw.text((24, 22 + idx * 20), line, fill=(255, 255, 255))

        def draw_tap_marker(x: int, y: int, color: Tuple[int, int, int], label: str) -> None:
            x, y = self._clamp_point(x, y, width, height)
            r = 18
            draw.ellipse((x - r, y - r, x + r, y + r), outline=color, width=4)
            draw.line((x - 28, y, x + 28, y), fill=color, width=3)
            draw.line((x, y - 28, x, y + 28), fill=color, width=3)
            draw.text((x + 24, max(12, y - 8)), label, fill=color)

        def draw_swipe_path(
            x1: int,
            y1: int,
            x2: int,
            y2: int,
            color: Tuple[int, int, int],
        ) -> None:
            x1, y1 = self._clamp_point(x1, y1, width, height)
            x2, y2 = self._clamp_point(x2, y2, width, height)
            draw.line((x1, y1, x2, y2), fill=color, width=6)
            draw.ellipse((x1 - 12, y1 - 12, x1 + 12, y1 + 12), fill=(255, 255, 255), outline=color, width=3)
            draw.ellipse((x2 - 12, y2 - 12, x2 + 12, y2 + 12), fill=color, outline=(255, 255, 255), width=2)
            draw.text((x1 + 16, max(12, y1 - 24)), "start", fill=color)
            draw.text((x2 + 16, max(12, y2 - 24)), "end", fill=color)

        label = exec_info.get("label") or exec_info.get("action_type", "action")
        draw_banner([f"{stage_label}", label])

        action_type = exec_info.get("action_type")
        if action_type in {"tap", "open_app"}:
            point = exec_info.get("point")
            if point:
                draw_tap_marker(point[0], point[1], (220, 38, 38), "tap")
        elif action_type == "swipe":
            start = exec_info.get("start")
            end = exec_info.get("end")
            if start and end:
                draw_swipe_path(start[0], start[1], end[0], end[1], (37, 99, 235))
        elif action_type == "type":
            text = exec_info.get("text", "")
            draw_banner([stage_label, label, f"text={text}"])
        elif action_type in {"enter", "back", "home", "screenshot"}:
            draw_banner([stage_label, label])

        image.save(out_path, "JPEG", quality=95)
        return out_path

    def _save_action_trace_images(self, iter_idx: int, exec_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
        trace_dir = self.e.cfg.judgement_dir
        os.makedirs(trace_dir, exist_ok=True)
        before_path = os.path.join(trace_dir, f"step_{iter_idx:03d}_before_action.jpg")
        after_path = os.path.join(trace_dir, f"step_{iter_idx:03d}_after_action.jpg")
        return {
            "before": self._annotate_action_image(self.screenshot_file, exec_info, before_path, f"Step {iter_idx} before"),
            "after": None if not os.path.exists(self.screenshot_file) else None,
            "before_name": os.path.basename(before_path),
            "after_name": os.path.basename(after_path),
        }

    # ---------- Action execution ----------
    def _execute_action(self, action: str) -> Tuple[bool, Dict[str, Any]]:
        """
        Execute an action string parsed from the language model.
        """
        exec_info: Dict[str, Any] = {"action_type": "unknown", "label": action.strip()}
        if "Open app" in action:
            app_name = action.split("(")[-1].split(")")[0]
            exec_info = {"action_type": "open_app", "label": f"Open app ({app_name})", "app_name": app_name}
            texts, boxes = ocr(self.screenshot_file, self.e.ocr_detection, self.e.ocr_recognition)
            for ti in range(len(texts)):
                if app_name == texts[ti]:
                    # Tap the app icon slightly above the text box
                    cx = int((boxes[ti][0] + boxes[ti][2]) / 2)
                    cy = int((boxes[ti][1] + boxes[ti][3]) / 2)
                    target_y = cy - int(boxes[ti][3] - boxes[ti][1])
                    tap(self.e.cfg.adb_path, cx, target_y)
                    exec_info["point"] = [cx, target_y]
                    break

        elif "Tap" in action:
            x, y = self._parse_coord_pair(action.split("(")[-1].split(")")[0])
            exec_info = {"action_type": "tap", "label": f"Tap ({x}, {y})", "point": [x, y]}
            tap(self.e.cfg.adb_path, x, y)

        elif "Swipe" in action:
            x1, y1 = self._parse_coord_pair(action.split("Swipe (")[-1].split("), (")[0])
            x2, y2 = self._parse_coord_pair(action.split("), (")[-1].split(")")[0])
            exec_info = {
                "action_type": "swipe",
                "label": f"Swipe ({x1}, {y1}) -> ({x2}, {y2})",
                "start": [x1, y1],
                "end": [x2, y2],
            }
            slide(self.e.cfg.adb_path, x1, y1, x2, y2)

        elif 'Type' in action:
            text = ""
            if '<text>' in action:
                # Extract text inside the <text> tags

                text = action.split('<text>')[-1].split('</text>')[0]
            else:
                text = action.split('Type')[-1]

            text = text.strip()
            exec_info = {"action_type": "type", "label": "Type text", "text": text}
            type(self.e.cfg.adb_path, text)

        elif 'Back' in action:
            exec_info = {"action_type": "back", "label": "Back"}
            back(self.e.cfg.adb_path)

        elif 'Home' in action:
            exec_info = {"action_type": "home", "label": "Home"}
            home(self.e.cfg.adb_path)
        elif 'Enter' in action:
            exec_info = {"action_type": "enter", "label": "Enter"}
            type(self.e.cfg.adb_path, '\n')
        elif 'ScreenShot' in action:
            exec_info = {"action_type": "screenshot", "label": "ScreenShot"}
            take_screenshot(self.e.cfg.adb_path)
            return True, exec_info
        elif 'Stop' in action:
            exec_info = {"action_type": "stop", "label": "Stop"}
            return False, exec_info  # Stop execution
        
        return True, exec_info  # Continue execution
        
    
    # ---------- Ensure current perception ----------
    def _ensure_current_perception(self):
        """
        Guarantee self.perception_infos / self.width / self.height are populated.
        """
        if self.perception_infos is None or self.width is None or self.height is None:
            self.perception_infos, self.width, self.height = self.e.get_perception_infos(self.screenshot_file)
            self.keyboard_height_limit = int(0.9 * self.height)
            self.keyboard = self.e.keyboard_present(self.perception_infos, self.height, 0.9)

    # ---------- Single iteration ----------
    def _step(self, iter_idx: int) -> bool:
        # Ensure the latest perception snapshot is available before the step
        self._ensure_current_perception()

        # === Action phase ===
        prompt_action = get_action_prompt(
            self.instruction,
            self.perception_infos,
            self.width,
            self.height,
            self.keyboard,
            self.summary_history,
            self.action_history,
            self.summary,
            self.action,
            self.e.cfg.add_info,
            self.error_flag,
            self.completed_requirements,
            self.memory,
        )
        chat_action = init_action_chat()
        chat_action = add_response("user", prompt_action, chat_action, self.screenshot_file)
        if self.e.cfg.reasoning_switch:
            output_action = inference_reasoning_chat(chat_action, self.e.cfg.caption_model, self.e.cfg.API_url, self.e.cfg.token)
        else:
            output_action = inference_chat(chat_action, self.e.cfg.caption_model, self.e.cfg.API_url, self.e.cfg.token)
        thought, action, summary = self._parse_action_output(output_action)
        step_record: Dict[str, Any] = {
            "iter": iter_idx,
            "thought": thought,
            "action": action,
            "summary": summary,
            "raw_action_output": output_action,
            "raw_memory_output": None,
            "raw_reflection_output": None,
            "raw_planning_output": None,
            "reflect_answer": None,
            "continued": True,
            "error_flag_before": self.error_flag,
            "completed_requirements_before": self.completed_requirements,
            "memory_before": self.memory,
        }
        chat_action = add_response("assistant", output_action, chat_action)
        self.insight = "\n".join([
            '### Instruction ###\n' + self.instruction,
            '### Thought ###\n' + thought,
            '### Action ###\n' + action,
            '### Summary ###\n' + summary,
            '### Perception infos ###\n' + str(self.perception_infos),
        ])

        print("#" * 50 + " Decision " + "#" * 50)
        print(output_action)
        print("#" * 114)

        self.summary, self.action = summary, action

        # === Memory phase (optional) ===
        if self.e.cfg.memory_switch:
            prompt_memory = get_memory_prompt(self.insight)
            chat_action = add_response("user", prompt_memory, chat_action)
            output_memory = inference_chat(chat_action, self.e.cfg.caption_model, self.e.cfg.API_url, self.e.cfg.token)
            step_record["raw_memory_output"] = output_memory
            chat_action = add_response("assistant", output_memory, chat_action)

            print("#" * 50 + " Memory " + "#" * 50)
            print(output_memory)
            print("#" * 114)

            important = self._safe_extract(output_memory, "### Important content ###", "\n\n")
            if important and "None" not in important and (important + "\n") not in self.memory:
                self.memory += important + "\n"

        # === Execute action ===
        keep_running, exec_info = self._execute_action(action)
        step_record["executed_action"] = exec_info
        trace_images = self._save_action_trace_images(iter_idx, exec_info)
        step_record["action_trace_before"] = trace_images["before"]
        step_record["action_trace_after"] = trace_images["after"]
        if not keep_running:
            step_record["continued"] = False
            step_record["completed_requirements_after"] = self.completed_requirements
            step_record["memory_after"] = self.memory
            step_record["error_flag_after"] = self.error_flag
            self.step_records.append(step_record)
            return False
        if "Sorry" in output_action or "sorry" in output_action:
            step_record["continued"] = False
            step_record["completed_requirements_after"] = self.completed_requirements
            step_record["memory_after"] = self.memory
            step_record["error_flag_after"] = self.error_flag
            self.step_records.append(step_record)
            return False
        time.sleep(5)

        # === Persist previous frame and refresh current frame ===
        last_perception_infos = copy.deepcopy(self.perception_infos)

        # Rotate screenshot files (current screenshot.jpg -> last_screenshot.jpg)
        if os.path.exists(self.last_screenshot_file):
            os.remove(self.last_screenshot_file)
        os.replace(self.screenshot_file, self.last_screenshot_file)

        # Fetch fresh perception data as the new current frame
        self.perception_infos, self.width, self.height = self.e.get_perception_infos(self.screenshot_file)
        self.keyboard = self.e.keyboard_present(self.perception_infos, self.height, 0.9)
        if trace_images.get("after_name"):
            after_path = os.path.join(self.e.cfg.judgement_dir, trace_images["after_name"])
            step_record["action_trace_after"] = self._annotate_action_image(
                self.screenshot_file,
                exec_info,
                after_path,
                f"Step {iter_idx} after",
            )

        # === Reflection phase (optional) ===
        if self.e.cfg.reflection_switch:
            prompt_reflect = get_reflect_prompt(
                self.instruction,
                last_perception_infos,
                self.perception_infos,
                self.width,
                self.height,
                self.e.keyboard_present(last_perception_infos, self.height, 0.9),
                self.keyboard,
                self.summary,
                self.action,
                self.e.cfg.add_info,
            )
            chat_reflect = init_reflect_chat()
            chat_reflect = add_response_two_image(
                "user", prompt_reflect, chat_reflect, [self.last_screenshot_file, self.screenshot_file]
            )

            output_reflect = inference_chat(chat_reflect, self.e.cfg.reflect_model, self.e.cfg.API_url, self.e.cfg.token)
            reflect = self._safe_extract(output_reflect, "### Answer ###")
            step_record["raw_reflection_output"] = output_reflect
            step_record["reflect_answer"] = reflect
            chat_reflect = add_response("assistant", output_reflect, chat_reflect)

            print("#" * 50 + " Reflcetion " + "#" * 50)
            print(output_reflect)
            print("#" * 114)

            if "A" in reflect:
                # Action succeeded; update process memory and plan progress
                self.thought_history.append(thought)
                self.summary_history.append(summary)
                self.action_history.append(action)
                self.output_action_history.append(output_action)

                prompt_plan = get_process_prompt(
                    self.instruction,
                    self.thought_history,
                    self.summary_history,
                    self.action_history,
                    self.completed_requirements,
                    self.e.cfg.add_info,
                )
                chat_plan = init_memory_chat()
                chat_plan = add_response("user", prompt_plan, chat_plan)
                output_plan = inference_chat(chat_plan, self.e.cfg.caption_model, self.e.cfg.API_url, self.e.cfg.token)
                step_record["raw_planning_output"] = output_plan
                chat_plan = add_response("assistant", output_plan, chat_plan)

                print("#" * 50 + " Planning " + "#" * 50)
                print(output_plan)
                print("#" * 114)

                self.completed_requirements = self._safe_extract(output_plan, "### Completed contents ###")
                self.error_flag = False

            elif "B" in reflect:
                self.error_flag = True
                back(self.e.cfg.adb_path)

            elif "C" in reflect:
                self.error_flag = True

        else:
            # Skip reflection and plan directly
            self.thought_history.append(thought)
            self.summary_history.append(summary)
            self.action_history.append(action)
            self.output_action_history.append(output_action)

            prompt_plan = get_process_prompt(
                self.instruction,
                self.thought_history,
                self.summary_history,
                self.action_history,
                self.completed_requirements,
                self.e.cfg.add_info,
            )
            chat_plan = init_memory_chat()
            chat_plan = add_response("user", prompt_plan, chat_plan)
            output_plan = inference_chat(chat_plan, self.e.cfg.caption_model, self.e.cfg.API_url, self.e.cfg.token)
            step_record["raw_planning_output"] = output_plan
            chat_plan = add_response("assistant", output_plan, chat_plan)

            print("#" * 50 + " Planning " + "#" * 50)
            print(output_plan)
            print("#" * 114)

            self.completed_requirements = self._safe_extract(output_plan, "### Completed contents ###")

        # Remove the temporary last screenshot
        if os.path.exists(self.last_screenshot_file):
            os.remove(self.last_screenshot_file)

        step_record["completed_requirements_after"] = self.completed_requirements
        step_record["memory_after"] = self.memory
        step_record["error_flag_after"] = self.error_flag
        self.step_records.append(step_record)

        return True
    def clear(self, base_dir: Optional[str] = None) -> Dict[str, Any]:
            """
            Delete ALL contents under the 'judgement' directory (but keep the directory itself).
            By default, 'judgement' is resolved relative to:
            - base_dir if provided, else the current working directory.

            Returns:
                {
                "path": "<absolute path to judgement>",
                "deleted": <int number of entries removed>,
                "errors": [ "path: error message", ... ],
                "exists": <bool whether judgement existed>
                }
            """
            root = base_dir or os.getcwd()
            target = os.path.abspath(root)

            result = {"path": target, "deleted": 0, "errors": [], "exists": os.path.exists(target)}

            # Safety guard: only operate if it's exactly a directory named 'judgement'
            if os.path.basename(target.rstrip(os.sep)) != "judgement":
                result["errors"].append(f"Refusing to clear a non-'judgement' path: {target}")
                return result

            if not os.path.isdir(target):
                # nothing to clear (either doesn't exist or not a dir)
                return result

            def _on_rm_error(func, path, exc_info):
                # Handle read-only files on Windows/Linux
                try:
                    os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
                    func(path)
                except Exception as e:
                    result["errors"].append(f"{path}: {e}")

            # Iterate and remove all items inside 'judgement'
            with os.scandir(target) as it:
                for entry in it:
                    try:
                        p = entry.path
                        if entry.is_dir(follow_symlinks=False):
                            shutil.rmtree(p, onerror=_on_rm_error)
                        else:
                            # file or symlink
                            try:
                                os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
                            except Exception:
                                pass
                            os.remove(p)
                        result["deleted"] += 1
                    except Exception as e:
                        result["errors"].append(f"{entry.path}: {e}")

            return result
    # ---------- Main loop ----------
    def run(self, max_iters: int = 25):
        try:
            for i in range(1, max_iters + 1):
                try:
                    cont = self._step(i)
                    if not cont:
                        break
                except (KeyboardInterrupt, SystemExit):
                    raise
                except Exception:
                    time.sleep(2)
        except KeyboardInterrupt:
            self.clear("judgement")
