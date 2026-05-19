# HLL：面向多模态 Agent 的交互式验证码基准

[English README](README.md)

HLL 是一个用于评估多模态 GUI Agent 交互能力的验证码基准。它提供可直接启动的验证码网页服务、可配置的网页干扰层、动态交互行为校验，以及基于 MobileAgent 的闭环评测脚本。

## 仓库内容

- 验证码网页服务：`python -m web.captcha_page`。
- MobileAgent 单次演示：`run_captcha_demo.py`。
- 多模型批量评测：`run_captcha_eval.py` 和 `eval_captcha.sh`。
- 配置模板：`config.yaml.example` 和 `.env.example`。

## 基准任务族

HLL 采用论文中定义的十个 base task families。难度、网页干扰和动态交互校验是叠加在任务族之上的评测维度，不作为新的任务族统计。

| 论文任务族 | CLI 类型 | 交互方式 |
| --- | --- | --- |
| Text transcription（文字转录） | `text` | 读取视觉字符并正确输入 |
| Natural-image sequence selection（自然图像顺序点选） | `click_real` | 在自然图像内容上按指定顺序点击目标 |
| Icon sequence selection（图标顺序点选） | `click_icon` | 按指定顺序点击符号目标 |
| Slider alignment（滑块对齐） | `slider_real` | 连续拖动滑块直到视觉缺口对齐 |
| Jigsaw alignment（拼图对齐） | `puzzle_real` | 将缺失组件拖动到正确几何位置 |
| Missing-patch selection（缺失局部选择） | `missing_piece` | 选择能补全图像的局部候选块 |
| Tile restoration（图块还原） | `pic_puzzle` | 交换错误图块以还原图像 |
| Board reconfiguration（棋盘状态重构） | `five_line` | 移动棋子形成有效五连状态 |
| Category-guided image selection（类别图像选择） | `image_grid` | 选择所有符合语义类别的网格图片 |
| Logic-and-arithmetic interaction（逻辑与算术交互） | `logic_arithmetic` | 完成算术、符号或界面交互式推理挑战 |

动态交互校验使用对应的 `_dynamic` CLI 后缀，例如 `slider_real_dynamic`、`click_real_dynamic`、`image_grid_dynamic` 和 `logic_arithmetic_dynamic`。内部烟测和调试类型不列入基准任务族。

## 安装

只运行验证码网页服务：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-server.txt
```

运行 MobileAgent 演示和批量评测：

```bash
pip install -r requirements.txt
```

MobileAgent 评测需要 Android 模拟器或真机、可用的 ADB，以及 OpenAI 兼容的模型 API。

## 配置

复制配置模板：

```bash
cp config.yaml.example config.yaml
```

常用配置项：

```yaml
env:
  adb_path: "/path/to/android-sdk/platform-tools/adb"
  API_url: "https://api.openai.com/v1"
  token: ""
  caption_model: "gpt-4o"
  reflect_model: "gpt-4o"
  judge_model: "gpt-4o"

captcha:
  unsplash:
    access_key: ""
```

如果 `env.API_url` 或 `env.token` 为空，评测脚本会读取 `OPENAI_API_URL` 和 `OPENAI_API_KEY`。`PEXELS_API_KEY` 可用于 `missing_piece` 的远程图片，`UNSPLASH_ACCESS_KEY` 或 `captcha.unsplash.access_key` 可用于 `pic_puzzle` 和 `image_grid` 的远程图片。

## 快速开始

启动本地验证码页面：

```bash
python -m web.captcha_page --type text --port 8000 --no-debug
```

浏览器访问 `http://localhost:8000`。

更多示例：

```bash
python -m web.captcha_page --type slider_real --difficulty hard --port 8000 --no-debug
python -m web.captcha_page --type text --distraction-level 2 --port 8000 --no-debug
python -m web.captcha_page --type image_grid_dynamic --port 8000 --no-debug
```

本地开发可开启 debug 模式：

```bash
python -m web.captcha_page --type text --port 8000 --debug
```

## Agent 评测

单次 MobileAgent 演示：

```bash
python run_captcha_demo.py \
  --config config.yaml \
  --type slider_real \
  --attempts 3 \
  --distraction-level 1
```

批量评测：

```bash
python run_captcha_eval.py \
  --config config.yaml \
  --models gpt-4o \
  --captcha-types text click_real click_icon slider_real puzzle_real missing_piece pic_puzzle five_line image_grid logic_arithmetic \
  --samples-per-type 5 \
  --attempts 1 \
  --max-steps 15 \
  --sample-timeout-sec 1200 \
  --output-dir eval_outputs/hll_repro_demo
```

也可以使用脚本示例：

```bash
bash eval_captcha.sh gpt-4o
```

## 项目结构

```text
HLL/
├── web/                         # 验证码网页服务和任务实现
│   ├── captcha_page.py          # HTTP 服务入口
│   └── captcha/                 # 各类验证码实现
├── MobileAgent/                 # Android GUI Agent 评测循环
├── run_captcha_demo.py          # 单次闭环演示
├── run_captcha_eval.py          # 批量评测入口
├── eval_captcha.sh              # 批量评测脚本示例
├── config.yaml.example          # 配置模板
├── requirements-server.txt      # 网页服务最小依赖
└── requirements.txt             # 完整评测依赖
```

## 评测输出

`run_captcha_eval.py` 会将结果写入 `--output-dir` 指定目录，包含聚合结果、每个样例的元数据、Agent 轨迹和截图。
