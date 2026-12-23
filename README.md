# AI Vertical Video Skill (`ai-vertical-video-skill`)

一套经过实战打磨的 **AI 9:16 竖屏科技短视频全流程自动化 Agent Skill 与工具套件**（适配 Antigravity / Claude Code / Cursor 等支持 `SKILL.md` 的 AI Agent）。

覆盖从 **选题核验润色 → 无水印真视频与英文官页原位中文化抓取 → IndexTTS 2.5.0 活人克隆配音与听检 → Whisper 逐词时间戳锁帧 → Remotion 竖屏渲染（含防冻帧 `<ClipVideo>` 与独立不遮挡字幕槽） → Chrome 3:4 封面渲染 → 单段发布文案交付** 的完整流水线。

> An end-to-end Agent Skill & production toolkit for 9:16 vertical short-form tech videos: fact-checked script polishing, in-place English-to-Chinese web localization capture, IndexTTS 2.5.0 voice synthesis + Whisper word-level alignment, Remotion vertical browser shell & smooth motion kit, pre-render keyframe QA, and 3:4 cover rendering.

---

## 核心特性 Highlights

- **标准 Agent Skill 架构（即插即用）**：遵循 `SKILL.md` + `references/` + `examples/` 渐进式披露规范，把整套制片规范与 15 条实战避坑经验沉淀为可交接资产，新对话直接读取 Skill 即可无缝开工。
- **V5.6 高密度视觉节奏门禁**：
  - `0～3.0s` 必给 `≥ 3` 次清晰视觉切换或同舞台连环动效出场，且 **100% 紧扣当下口播字面词意**（严禁为凑切镜塞无关预热画面）；
  - **Whisper 逐词时间戳锁帧**（告别按整句比例盲切导致的音画错位），单主画面连续停留严格控制在 `≤ 2.5s～2.7s`。
- **英文官页「原位无损中文化」抓图（`tools/web_capture.py`）**：基于 Playwright + 本机 Chrome，截图前原位替换页面 DOM 英文为地道中文，100% 保留原官网排版、品牌名、真实数字与图标字体，自动去弹窗/脱敏邮箱并精准测出按钮百分比坐标。
- **活人克隆配音与听检管线（`tools/voice_and_check.py`）**：封装 IndexTTS 2.5.0（默认 CPU 防低显存换页）+ `<字|PINYIN>` 多音字纠音 + `prosody_trim` 自然顿挫保留 + `faster-whisper` 逐字比对告警；配音统一 `1.02x` 保调轻提速 + 清脆微音效，**严格无 BGM**（留给创作者发布时自配热门音乐）。
- **Remotion 竖屏视觉壳与防冻帧组件（`remotion/`）**：
  - `VerticalBrowserShell.tsx`：`1080×1920` 复古浏览器窗口壳 + 斜排慢漂品牌暗纹 + 声浪联动吉祥物槽 + **`86px` 独立字幕槽（`dockSubtitle=true`）**，从结构上杜绝字幕遮挡底部输入框；
  - `SmoothMotionKit.tsx`：提供 `CameraZoomStage`（三次缓动推拉运镜）、`SmoothHighlighter`（坐标锁定荧光笔）、`OrbitCardShowcase`（星环无缝放大）、`FloatingTag` 以及 **`ClipVideo`（`<Sequence layout="none">` 封装，彻底根治 Remotion 中后段视频冻死在最后一帧的坑）**。
- **渲染前单帧视觉质检（`tools/still_qa.mjs`）**：渲染完整 MP4 前先抽 8～12 帧拼成质检总图 `still_qa_sheet.jpg`，一眼排查遮挡、对齐偏移与冻帧问题。

---

## 目录结构 Repository Structure

```text
ai-vertical-video-skill/
├── README.md
├── LICENSE
├── skills/
│   └── ai-vertical-video-studio/
│       ├── SKILL.md                              # 核心 7 步制片与交接 Runbook
│       ├── references/
│       │   ├── visual_and_pacing_spec.md         # 视觉规范、V5.6 快切门禁与封面规范
│       │   ├── audio_and_compliance.md           # IndexTTS 2.5.0、语速与平台合规红线
│       │   └── pitfalls_and_checklist.md         # 实战 Top 8 致命避坑清单
│       └── examples/
│           ├── cover_template.py                 # 3:4 (1200×1600) 封面 Chrome 渲染模板
│           └── timeline_builder_template.py      # Whisper 逐词锁帧 + 1.02x PyAV 混音模板
├── tools/
│   ├── web_capture.py                            # 真实网页抓取 + 英文原位中文化 + 坐标测量
│   ├── voice_and_check.py                        # IndexTTS 2.5.0 合成 + Whisper 读音核验
│   └── still_qa.mjs                              # Remotion 渲染前关键帧拼图质检
└── remotion/
    ├── VerticalBrowserShell.tsx                  # 9:16 竖屏窗口壳 + 独立字幕槽 + 弹字/框选
    └── SmoothMotionKit.tsx                       # 丝滑运镜、荧光笔、星环转场与 ClipVideo
```

---

## 快速开始 Quick Start

### 1. 安装 Skill 到你的工作区
将 `skills/ai-vertical-video-studio/` 复制到你的项目 `.agents/skills/`（或全局 `~/.gemini/config/skills/`）目录下：

```bash
git clone https://github.com/abcdefg666777/ai-vertical-video-skill.git
cp -r ai-vertical-video-skill/skills/ai-vertical-video-studio /path/to/your-workspace/.agents/skills/
```

在新对话中直接提示 Agent：
> 请先读取 `ai-vertical-video-studio` Skill，按标准 7 步流程制作本期 9:16 竖屏科技短视频。

### 2. 环境依赖
- **Python 3.10+**：`playwright`、`pillow`、`numpy`、`scipy`、`soundfile`、`av`（PyAV）、`faster-whisper`
- **Node.js 20+ & Remotion 4.x**：用于运行 `remotion/` 组件与 `tools/still_qa.mjs`
- **本机 Google Chrome**：供 Playwright 抓取、3:4 封面渲染及 Remotion 渲染复用
- **（可选）IndexTTS 2.5.0**：用于本地克隆原声配音（或替换为任意 TTS 引擎）

### 3. 常用环境变量（避免硬编码路径）
| 变量名 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `VIDEO_WORKSPACE_DIR` | 工作区根目录（所有临时文件隔离在内） | 当前工作目录 `.` |
| `CHROME_EXE` | 本机 Chrome 可执行文件路径 | 自动探测系统 Chrome |
| `INDEXTTS_ROOT` | IndexTTS 2.5.0 仓库目录 | `./index-tts-2.5.0` |
| `VOICE_REF_WAV` | 参考音色 WAV 路径（16kHz/22kHz 清晰干声） | `./assets/voice/ref_prosody_16k.wav` |
| `REMOTION_STUDIO_DIR` | Remotion 工程目录 | `./studio` |

### 4. 典型命令示例

```bash
# 1) 抓取英文官网并原位中文化 + 测量按钮百分比坐标
python tools/web_capture.py \
  --url "https://blog.google/technology/ai/dolphingemma/" \
  --out "./.tmp/capture_demo" \
  --localize "./localize_map.json" \
  --max-media 4

# 2) 合成活人配音 & Whisper 听写质检
python tools/voice_and_check.py synth --script "./ep01/script.json" --out "./ep01/audio"
python tools/voice_and_check.py check --manifest "./ep01/audio/vocal_manifest.json"

# 3) Remotion 渲染前单帧质检（轻量 --public-dir 隔离）
node tools/still_qa.mjs --id MyEpisodeComp --public-dir "./.tmp/ep01_pub" --frames 15,60,180,450 --out "./.tmp/qa_ep01"
```

---

## 协议 License

本项目基于 [MIT License](./LICENSE) 开源，欢迎 Star、Fork 与二次定制。
