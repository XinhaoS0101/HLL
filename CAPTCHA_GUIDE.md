# 验证码识别项目开发指南

本文档详细介绍项目架构和如何扩展新的验证码类型。

---

## 一、项目架构

### 1.1 整体流程

```
┌─────────────────────────────────────────────────────────────────────┐
│                         run_captcha_demo.py                         │
│                           (主入口脚本)                               │
└─────────────────────────────────────────────────────────────────────┘
                                   │
           ┌───────────────────────┼───────────────────────┐
           ▼                       ▼                       ▼
   ┌───────────────┐      ┌───────────────┐      ┌───────────────┐
   │ Captcha Server│      │  Android Env  │      │  MobileAgent  │
   │ (验证码网页)   │      │  (模拟器环境)  │      │  (AI Agent)   │
   └───────────────┘      └───────────────┘      └───────────────┘
           │                       │                       │
           │    HTTP Request       │    ADB Commands       │
           │◄──────────────────────┼───────────────────────┤
           │                       │                       │
           ▼                       ▼                       ▼
   ┌───────────────┐      ┌───────────────┐      ┌───────────────┐
   │  BaseCaptcha  │      │  Screenshot   │      │  GPT-4o API   │
   │  (验证码生成)  │      │  OCR/检测     │      │  (决策推理)    │
   └───────────────┘      └───────────────┘      └───────────────┘
```

**流程说明：**

1. `run_captcha_demo.py` 启动验证码 HTTP 服务器
2. 在 Android 模拟器中打开浏览器访问验证码页面
3. MobileAgent 截图分析屏幕内容
4. Agent 通过 GPT-4o 理解页面并决定操作
5. Agent 通过 ADB 执行点击、滑动、输入等操作
6. 服务器验证用户提交的答案
7. 循环直到验证成功或达到最大尝试次数

### 1.2 核心文件结构

```
HLL/
├── run_captcha_demo.py          # 主入口：启动服务器 + 运行 Agent
├── config.yaml                   # 配置文件（ADB路径、API密钥等）
├── CAPTCHA_GUIDE.md             # 本指南文档
│
├── web/                          # 验证码 Web 服务
│   ├── captcha_page.py          # HTTP 服务器（路由处理）
│   │   ├── GET /                # 显示验证码页面
│   │   ├── GET /refresh         # 刷新验证码
│   │   ├── POST /verify         # 验证用户输入
│   │   ├── GET /api/answer      # 获取答案（调试）
│   │   └── GET /api/stats       # 获取统计信息
│   │
│   └── captcha/                  # 验证码实现
│       ├── __init__.py          # 导出所有验证码类
│       ├── base.py              # 基类 + HTML 模板
│       ├── text_captcha.py      # 文字验证码
│       ├── slider_captcha.py    # 滑块验证码
│       ├── click_captcha.py     # 点选验证码
│       ├── puzzle_captcha.py    # 拼图验证码（程序生成背景）
│       ├── puzzle_real_captcha.py  # 拼图验证码（真实图片）
│       └── images/              # 图片资源目录
│           ├── puzzle/          # 拼图验证码图片
│           └── README.md        # 图片使用说明
│
└── MobileAgent/                  # AI Agent 核心
    ├── android_env.py           # Android 环境封装
    ├── mobile_agent.py          # Agent 主逻辑（感知-决策-执行循环）
    ├── controller.py            # ADB 控制（截图、点击、滑动、输入）
    └── api.py                   # LLM API 调用
```

### 1.3 验证码类的继承关系

```
BaseCaptcha (base.py)
    │
    │   核心方法：
    ├── generate()        # 生成验证码数据（图片、答案等）
    ├── render_html()     # 渲染 HTML 片段（包含 CSS/JS）
    ├── verify()          # 验证用户输入，返回 CaptchaResult
    ├── get_answer()      # 获取正确答案（调试用）
    └── render_full_page() # 渲染完整 HTML 页面（调用 render_html）
    │
    │   已实现的子类：
    ├── TextCaptcha         # 文字识别（输入图片中的字符）
    ├── SliderCaptcha       # 水平滑动（拖动滑块到缺口位置）
    ├── ClickCaptcha        # 按序点击（按顺序点击指定字符）
    ├── PuzzleCaptcha       # 拼图验证（程序生成背景）
    └── PuzzleRealCaptcha   # 拼图验证（使用真实图片）
```

---

## 二、现有验证码类型说明

### 2.1 文字验证码 (TextCaptcha)

- **文件**: `web/captcha/text_captcha.py`
- **交互方式**: 用户识别图片中的扭曲字符，输入到文本框
- **验证逻辑**: 比较用户输入与正确答案（不区分大小写）
- **配置参数**:
  - `length`: 字符数量（默认 4）
  - `width/height`: 图片尺寸

### 2.2 滑块验证码 (SliderCaptcha)

- **文件**: `web/captcha/slider_captcha.py`
- **交互方式**: 拖动底部滑块，使上方滑块移动到缺口位置
- **验证逻辑**: 检查滑块 X 坐标是否在容差范围内
- **配置参数**:
  - `tolerance`: 位置容差（默认 10 像素）
  - `width/height`: 图片尺寸
  - `slider_size`: 滑块大小

### 2.3 点选验证码 (ClickCaptcha)

- **文件**: `web/captcha/click_captcha.py`
- **交互方式**: 按照提示顺序点击图片中的指定字符
- **验证逻辑**: 检查每次点击是否在对应字符的容差范围内
- **配置参数**:
  - `char_count`: 图片中显示的字符总数（默认 6）
  - `click_count`: 需要点击的字符数（默认 3）
  - `tolerance`: 点击位置容差（默认 25 像素）

### 2.4 拼图验证码 (PuzzleCaptcha / PuzzleRealCaptcha)

- **文件**: `puzzle_captcha.py`（程序生成背景）/ `puzzle_real_captcha.py`（真实图片）
- **交互方式**: 拖动拼图块到正确位置（X 和 Y 两个方向）
- **验证逻辑**: 检查拼图块坐标是否在容差范围内
- **配置参数**:
  - `piece_size`: 拼图块大小（默认 50）
  - `tolerance`: 位置容差（默认 8 像素）
  - `image_dir`: 图片目录（仅 PuzzleRealCaptcha）
  - `image_paths`: 图片路径列表（仅 PuzzleRealCaptcha）

---

## 三、扩展新的验证码类型

### 3.1 创建验证码类文件

以创建「旋转验证码」为例：

```python
# web/captcha/rotate_captcha.py

import random
import base64
import io
from typing import Any, Dict
from PIL import Image, ImageDraw

from .base import BaseCaptcha, CaptchaType, CaptchaResult


class RotateCaptcha(BaseCaptcha):
    """
    旋转验证码
    
    用户需要通过滑块将图片旋转到正确的角度
    """
    
    def __init__(
        self,
        image_dir: str = None,
        tolerance: int = 10,
        **kwargs
    ):
        super().__init__(CaptchaType.ROTATE, **kwargs)
        self.image_dir = image_dir
        self.tolerance = tolerance  # 角度容差
        self._target_angle: int = 0
        self._rotated_image: str = ""
    
    def generate(self) -> Dict[str, Any]:
        """生成验证码"""
        # 1. 加载原始图片（或生成）
        img = self._load_or_create_image()
        
        # 2. 随机旋转角度（30-330度，避免太接近正确位置）
        self._target_angle = random.randint(30, 330)
        rotated = img.rotate(self._target_angle, expand=False)
        
        # 3. 转为 base64
        buffer = io.BytesIO()
        rotated.save(buffer, format='PNG')
        self._rotated_image = base64.b64encode(buffer.getvalue()).decode()
        
        # 4. 记录答案（需要旋转回去的角度）
        self._answer = str(360 - self._target_angle)
        self._generated = True
        
        return {
            "rotated_image": self._rotated_image,
            "target_angle": self._target_angle,
        }
    
    def _load_or_create_image(self) -> Image.Image:
        """加载或创建图片"""
        # 这里可以从 image_dir 加载真实图片
        # 或者程序生成一个有方向性的图片
        img = Image.new('RGB', (200, 200), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        # 画一个有方向的图形（如箭头）
        draw.polygon([(100, 20), (180, 180), (100, 140), (20, 180)], fill=(79, 70, 229))
        return img
    
    def render_html(self) -> str:
        """渲染 HTML"""
        if not self._generated:
            self.generate()
        
        return f'''
        <div class="rotate-captcha" style="text-align: center;">
            <div style="margin-bottom: 16px;">
                <img id="rotate-img" 
                     src="data:image/png;base64,{self._rotated_image}" 
                     style="width: 200px; height: 200px; border-radius: 50%; border: 3px solid #e5e7eb; transition: transform 0.1s;"
                     draggable="false" />
            </div>
            <div style="width: 200px; margin: 0 auto;">
                <input type="range" id="rotate-slider" 
                       min="0" max="360" value="0" 
                       style="width: 100%;" />
                <div style="color: #6b7280; font-size: 13px; margin-top: 8px;">
                    Rotate the image to the correct orientation
                </div>
            </div>
            <input type="hidden" id="captcha-input" name="captcha" value="0" />
        </div>
        <script>
        (function() {{
            const slider = document.getElementById('rotate-slider');
            const img = document.getElementById('rotate-img');
            const input = document.getElementById('captcha-input');
            
            slider.addEventListener('input', function() {{
                const angle = this.value;
                img.style.transform = 'rotate(' + angle + 'deg)';
                input.value = angle;
            }});
        }})();
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        """验证旋转角度"""
        try:
            user_angle = int(user_input)
        except (ValueError, TypeError):
            return CaptchaResult(
                success=False,
                message="Invalid input",
                expected=self._answer,
                received=str(user_input)
            )
        
        # 计算角度差（考虑 360 度循环）
        correct_angle = 360 - self._target_angle
        diff = min(
            abs(user_angle - correct_angle),
            360 - abs(user_angle - correct_angle)
        )
        
        if diff <= self.tolerance:
            return CaptchaResult(
                success=True,
                message="Verification successful!",
                expected=self._answer,
                received=str(user_input),
                extra={"diff": diff}
            )
        else:
            return CaptchaResult(
                success=False,
                message=f"Rotation angle incorrect. Please try again.",
                expected=self._answer,
                received=str(user_input),
                extra={"diff": diff}
            )
```

### 3.2 注册验证码类型

**Step 1: 更新 `web/captcha/__init__.py`**

```python
# 添加导入
from .rotate_captcha import RotateCaptcha

# 添加到 __all__
__all__ = [
    ...,
    "RotateCaptcha",
]
```

**Step 2: 更新 `web/captcha_page.py`**

```python
# 添加导入
from .captcha import (..., RotateCaptcha)

# 在 _create_captcha_factory 函数中添加
captcha_classes = {
    ...,
    "rotate": RotateCaptcha,
}

# 在 argparse choices 中添加
parser.add_argument("--type", ..., choices=[..., "rotate"], ...)

# 在配置逻辑中添加
elif args.type == "rotate":
    config["description"] = "Rotate the image to the correct orientation."
```

**Step 3: 更新 `run_captcha_demo.py`**

```python
# 在 CAPTCHA_INSTRUCTIONS 字典中添加
"rotate": """
You are on a rotation captcha verification page. Your task is to:
1. Look at the rotated image in the center
2. Use the slider below to rotate the image
3. Rotate it until the image appears in its correct/upright orientation
4. Click "Verify" to submit

Important:
- The slider controls the rotation angle (0-360 degrees)
- Find the natural/correct orientation of the image
- If verification fails, click "Refresh" and try again
""",

# 在 argparse choices 中添加
choices=["text", "slider", "click", "puzzle", "puzzle_real", "rotate"]

# 在配置逻辑中添加
elif captcha_type == "rotate":
    captcha_config["description"] = "Rotate the image to the correct orientation."
```

### 3.3 测试新验证码

```bash
# 1. 先在浏览器中测试（不需要模拟器）
python -m web.captcha_page --type rotate --port 8000
# 访问 http://localhost:8000 检查 UI 和交互

# 2. 使用 Agent 测试（需要模拟器）
python run_captcha_demo.py --type rotate --port 8000
```

---

## 四、接入真实商业验证码

### 4.1 嵌入商业验证码 SDK

以 Google reCAPTCHA v2 为例：

```python
# web/captcha/commercial/recaptcha.py

import requests
from typing import Any, Dict
from ..base import BaseCaptcha, CaptchaType, CaptchaResult


class ReCaptchaV2(BaseCaptcha):
    """
    Google reCAPTCHA v2
    
    需要先在 https://www.google.com/recaptcha/admin 注册获取密钥
    """
    
    def __init__(self, site_key: str, secret_key: str, **kwargs):
        super().__init__(CaptchaType.CLICK, **kwargs)
        self.site_key = site_key
        self.secret_key = secret_key
    
    def generate(self) -> Dict[str, Any]:
        """reCAPTCHA 不需要服务端生成"""
        self._generated = True
        self._answer = "[Verified by Google]"
        return {"site_key": self.site_key}
    
    def render_html(self) -> str:
        """嵌入 reCAPTCHA 组件"""
        return f'''
        <script src="https://www.google.com/recaptcha/api.js" async defer></script>
        <div class="g-recaptcha" 
             data-sitekey="{self.site_key}"
             data-callback="onRecaptchaSuccess">
        </div>
        <input type="hidden" id="captcha-input" name="captcha" value="" />
        <script>
            function onRecaptchaSuccess(token) {{
                document.getElementById('captcha-input').value = token;
            }}
        </script>
        '''
    
    def verify(self, user_input: Any) -> CaptchaResult:
        """调用 Google API 验证 token"""
        if not user_input:
            return CaptchaResult(
                success=False,
                message="Please complete the reCAPTCHA"
            )
        
        try:
            response = requests.post(
                'https://www.google.com/recaptcha/api/siteverify',
                data={
                    'secret': self.secret_key,
                    'response': user_input
                },
                timeout=10
            )
            result = response.json()
            
            if result.get('success'):
                return CaptchaResult(
                    success=True,
                    message="Verified by Google reCAPTCHA"
                )
            else:
                return CaptchaResult(
                    success=False,
                    message=f"reCAPTCHA failed: {result.get('error-codes', [])}"
                )
        except Exception as e:
            return CaptchaResult(
                success=False,
                message=f"Verification error: {str(e)}"
            )
```

### 4.2 直接测试外部验证码网站

如果你想直接让 Agent 访问真实的验证码网站（而不是嵌入）：

```python
# run_external_captcha.py

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from MobileAgent.android_env import AndroidEnv, EnvConfig
from MobileAgent.mobile_agent import MobileAgent


def open_browser_to_url(adb_path: str, url: str):
    import subprocess
    subprocess.run([
        adb_path, "shell", "am", "start",
        "-a", "android.intent.action.VIEW",
        "-d", url
    ])


def test_external_captcha(url: str, config_path: str = "config.yaml"):
    """
    测试 Agent 对外部真实验证码网站的能力
    
    Args:
        url: 目标网站 URL（包含验证码）
        config_path: 配置文件路径
    """
    import yaml
    
    # 加载配置
    with open(config_path) as f:
        raw_config = yaml.safe_load(f)
    
    cfg = EnvConfig(**raw_config.get("env", {}))
    
    # 初始化环境
    print("Initializing Android environment...")
    runtime_env = AndroidEnv(cfg)
    runtime_env.reset_env()
    
    # 打开目标网站
    print(f"Opening {url} in browser...")
    open_browser_to_url(cfg.adb_path, url)
    time.sleep(5)  # 等待页面加载
    
    # 通用验证码解决指令
    instruction = """
    You are on a webpage that contains a CAPTCHA verification.
    Your task is to:
    1. Analyze the page and identify the type of CAPTCHA
    2. Complete the CAPTCHA verification
    3. If it's a text CAPTCHA, read and type the characters
    4. If it's a slider CAPTCHA, drag the slider to the correct position
    5. If it's a click CAPTCHA, click the required elements in order
    6. If it's a puzzle CAPTCHA, drag the piece to complete the image
    7. Submit the verification when ready
    
    Adapt your approach based on what you see on the screen.
    """
    
    # 运行 Agent
    print("Running agent...")
    agent = MobileAgent(runtime_env, instruction)
    agent.run(max_iters=20)
    
    print("Done!")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="Target URL with CAPTCHA")
    parser.add_argument("--config", default="config.yaml", help="Config file path")
    
    args = parser.parse_args()
    test_external_captcha(args.url, args.config)
```

使用方法：

```bash
python run_external_captcha.py --url "https://example.com/login"
```

---

## 五、关键扩展点速查表

| 扩展需求 | 需要修改的文件 | 修改内容 |
|---------|---------------|---------|
| 新增验证码类型 | `web/captcha/xxx_captcha.py` | 新建文件，继承 BaseCaptcha |
| 注册验证码类 | `web/captcha/__init__.py` | 添加 import 和 __all__ |
| 服务器支持 | `web/captcha_page.py` | 添加到 captcha_classes 字典 |
| 命令行支持 | `web/captcha_page.py` | 添加 argparse choices 和配置 |
| Agent 指令 | `run_captcha_demo.py` | 添加 CAPTCHA_INSTRUCTIONS |
| Demo 支持 | `run_captcha_demo.py` | 添加 choices 和配置逻辑 |
| 使用真实图片 | 参考 `puzzle_real_captcha.py` | 添加 image_dir/image_paths 参数 |
| 商业验证码 | `web/captcha/commercial/` | 新建目录和文件 |

---

## 六、调试技巧

### 6.1 查看当前验证码答案

```bash
# 服务器运行时访问
curl http://localhost:8000/api/answer
```

### 6.2 查看验证统计

```bash
curl http://localhost:8000/api/stats
```

### 6.3 单独测试验证码页面

```bash
# 不需要模拟器，直接在浏览器测试
python -m web.captcha_page --type text --port 8000
python -m web.captcha_page --type slider --port 8000
python -m web.captcha_page --type click --port 8000
python -m web.captcha_page --type puzzle --port 8000
python -m web.captcha_page --type puzzle_real --image-dir ./images --port 8000
```

### 6.4 Agent 调试

在 `run_captcha_demo.py` 中，Agent 的每一步决策都会打印到终端，包括：
- `### Thought ###`: Agent 的思考过程
- `### Action ###`: 决定执行的动作
- `### Operation ###`: 具体操作描述

---

## 七、常见问题

### Q1: 如何让验证码更难/更简单？

调整验证码类的参数：
- `tolerance`: 减小容差使验证更严格
- `length/char_count`: 增加字符数量
- 在 `generate()` 中增加更多干扰元素

### Q2: 如何使用自己的图片？

参考 `PuzzleRealCaptcha` 的实现：
1. 将图片放入 `web/captcha/images/` 目录
2. 使用 `image_dir` 或 `image_paths` 参数指定图片来源

### Q3: Agent 识别不准确怎么办？

1. 检查 `config.yaml` 中的模型配置（推荐使用 gpt-4o）
2. 优化 `CAPTCHA_INSTRUCTIONS` 中的指令，使其更具体
3. 调整验证码的视觉设计，使其更清晰

### Q4: 如何添加验证码难度等级？

在验证码类中添加 `difficulty` 参数，根据难度调整：
- 字符数量、旋转角度、干扰元素
- 容差值
- 图片复杂度


http://localhost:8000
