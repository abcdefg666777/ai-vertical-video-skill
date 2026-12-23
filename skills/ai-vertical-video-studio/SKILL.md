---
name: ai-vertical-video-studio
description: >-
  End-to-end 9:16 vertical short-form tech video production runbook for AI creators.
  Activate whenever handling topic selection, fact-checked script polishing, real HD stock/official video & in-place localized web capture, IndexTTS 2.5.0 voice cloning, Whisper word-locked Remotion rendering, 3:4 cover generation, or short-video workflow handoff.
---

# AI 9:16 竖屏科技短视频全流程制片 Skill（V5.6）

本 Skill 封装一套经过实战验证的竖屏科技短视频全流程产线：**选题核验润色 → 实拍视频/官页原位中文化抓取 → 活人配音听检 → Whisper 逐词锁帧 → Remotion 竖屏渲染 → 3:4 封面渲染 → 单段发布文案交付**。

---

## 一、工作区隔离与环境配置

1. **目录与缓存隔离**：
   - 建议设置 `VIDEO_WORKSPACE_DIR` 指向项目根目录，将临时目录（`TEMP`/`TMP`）、Chrome profile、Whisper 模型缓存、Remotion 轻量 `--public-dir` 全部放进 `${VIDEO_WORKSPACE_DIR}/.tmp/`，避免污染系统盘。
   - 若使用 IndexTTS 2.5.0，设置 `INDEXTTS_ROOT` 与 `VOICE_REF_WAV`（默认使用 **CPU 模式**防止 4GB 低显存 GPU 触发共享内存换页）。
2. **防撞车与经验复盘**：
   - 每期开写前检查近 3 期开场构图，避免连续撞车；
   - 动工前速览 [pitfalls_and_checklist.md](./references/pitfalls_and_checklist.md) 中的 Top 8 致命避坑项。

---

## 二、7 步标准出片流水线（按序执行，不可跳步）

### Step 1：事实核验 + 口语化润色（必须先过目再开工）
- 收到初稿或选题后，**严禁直接配音渲染**。先查一手信源核验数字、发布时间与定价，给出 **2 版可选润色稿**（如「方案 A：官方硬核数据增强版」vs「方案 B：忠实原稿精修版」），并列出需补充的真视频/网页截图清单。
- **合规红线**：按稿自然定长不注水；**严禁结尾硬要评论区互动**（禁用「评论区聊聊/告诉我」）；严禁露二维码/微信号/站外直链；敏感词自然谐音处理。
- 等创作者选定文案版本后，再进入 Step 2。

### Step 2：抓齐「对口 720p/1080p 真视频 + 英文官页原位中文化截图」
- **真视频优先且 100% 主题对口**：
  - 优先抓官方实拍/X 原视频，或用 Playwright (`channel="chrome"`) 获取无水印 720p 实拍视频（如 Mixkit `assets.mixkit.co/videos/<id>/<id>-720.mp4`，跳过带水印预览链接）。
  - 下载后**必须用 PyAV 抽帧拼图目检验真**，严禁跨主题凑数。
- **英文官页默认原位无损中文化**：
  - 使用 `tools/web_capture.py --localize <map.json>` 在截图前原位替换页面 DOM 英文为地道中文（保留排版、品牌名、真实数字与图标字体，零翻译插件浮球）。
- **零二维码铁律**：任何新闻/网页截图带有的二维码或条形码，必须用纯色块彻底盖死。

### Step 3：IndexTTS 2.5.0 活人克隆配音 + 逐条亲耳听检
- 编写当期 `script.json`（中文多音字用 `<字|PINYIN>` 纠音，如 `<得|DEI3>`；英文品牌名留自然空格）。
- 合成命令（自动复用已生成的分段 WAV）：
  ```bash
  python tools/voice_and_check.py synth --script ./epXX/script.json --out ./epXX/audio
  ```
- **强制亲耳听检**：对每条分段 WAV 逐一复听，错读/吞字仅用 `--only L0X` 重配，通过后再跑 `voice_and_check.py check`。

### Step 4：调速 `1.02x` 混音（严格无 BGM）+ Whisper 逐词锁帧时间轴
- 参考 [timeline_builder_template.py](./examples/timeline_builder_template.py) 与 [audio_and_compliance.md](./references/audio_and_compliance.md)：
  - **黄金语速**：PyAV `atempo=1.02` 保调微提速（约 `6.1～6.2 字/秒`，从容清晰不赶口）+ 句间 `110～120ms` 气口。
  - **严格无 BGM**：仅叠轻量化清脆微音效（`pop` / `whoosh` / `slam` / `alert` / `lock_ding`），BGM 留给发布时自配。
  - **100% 逐词时间戳锁帧（V5.6 铁律）**：必须先用 `faster-whisper` 导出全片逐词帧号，每个镜头切点精准锁在对应关键词开口帧（允许 `-2f` 预切），**严禁按平均比例盲切**！
  - **V5.6 自动节奏门禁断言**：
    - `0.0s～3.0s` 必须完成 **`≥ 3` 次视觉/动效变化**（支持同主舞台 3 连动效依次出场），且 **100% 严格贴合当下 0～3 秒口播词意**，严禁硬塞无关预热画面！
    - 全片任意单主画面连续停留 **`≤ 2.5s～2.7s`**，平均 `~2.0s` 一切。

### Step 5：编写 Remotion V5.6 组件 + `<ClipVideo>` 防冻帧封装
- 复用 `remotion/VerticalBrowserShell.tsx`（`1080×1920`，**强制 `dockSubtitle={true}` 独立字幕槽防遮挡**）与 `remotion/SmoothMotionKit.tsx`（`CameraZoomStage`、`SmoothHighlighter`、`FloatingTag`、`OrbitCardShowcase`、`ClipVideo`）。
- **致命避坑铁律**：所有 `<OffthreadVideo>` **必须通过 `<ClipVideo from={shotStart} src="..." startFrom={...} />`（内置 `<Sequence layout="none">`）调用**，否则中后段全局帧号大于素材总帧数时视频会卡死在最后一帧变静态图！
- 运行 `tsc --noEmit` 确保零类型错误。

### Step 6：轻量 `--public-dir` 打包 + `still_qa` 单帧质检 + H.264 渲染
- **轻量资源隔离**：仅把角色图和当期素材拷进 `.tmp/epXX_pub`，**绝不直接拿含历史大录屏的 `public/` 渲染**。
- **渲染前必跑单帧质检**：
  ```bash
  node tools/still_qa.mjs --id EpXXComp --public-dir ./.tmp/epXX_pub --frames 16,46,66,305,820,1450 --out ./.tmp/qa_epXX
  ```
  目检 `still_qa_sheet.jpg`：**① 零遮挡零裁切 ② 荧光笔/扫描框像素对齐 ③ 零二维码 ④ 真视频全部落在动态帧（非冻帧）**。
- **高清渲染与 PyAV 验收**：
  ```bash
  npx remotion render src/index.ts EpXXComp ./epXX/output_nobgm.mp4 --codec h264 --crf 18 --concurrency 4 --public-dir ./.tmp/epXX_pub --overwrite
  ```
  用 PyAV 校验分辨率、帧率、音轨 RMS，并清理临时目录。

### Step 7：生成统一 3:4 封面 + 单段一键复制发布文案
- 参考 [cover_template.py](./examples/cover_template.py)，通过本机 Chrome 渲染 `1200×1600`（3:4）封面（顶部 2 行白/金黄巨字 + 中部实景舞台框 + 底部角色与核心爆点），汉字 100% 零乱码。
- 发布文案输出为**单段合一纯文本**（`正文标题内容。#话题1 #话题2 #话题3 #话题4 #话题5`，`≤ 5` 个标签，不拆两块、不加反引号、不写讨评话术）。

---

## 三、扩展文档与模板索引

- 视觉规范、快切门禁与封面规范：[references/visual_and_pacing_spec.md](./references/visual_and_pacing_spec.md)
- 活人配音、语速混音与合规细则：[references/audio_and_compliance.md](./references/audio_and_compliance.md)
- 实战 Top 8 致命避坑清单：[references/pitfalls_and_checklist.md](./references/pitfalls_and_checklist.md)
- 3:4 封面渲染脚本模板：[examples/cover_template.py](./examples/cover_template.py)
- Whisper 逐词锁帧与 1.02x 混音模板：[examples/timeline_builder_template.py](./examples/timeline_builder_template.py)
