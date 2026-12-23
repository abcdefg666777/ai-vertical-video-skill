# 实战 Top 8 致命避坑清单

1. **Remotion `<OffthreadVideo>` 中后段冻帧陷阱**：
   - 裸写 `<OffthreadVideo />` 时，Remotion 会拿全局 `frame` 去抽帧；中后段（如 `frame=900+`）一旦超过短视频总帧数就会卡死在最后一帧变静态图。
   - **解法**：所有视频统一封装在 `<Sequence from={shotStart} layout="none">` 内（即 `ClipVideo` 组件）。
2. **开头 0～3s 为凑切镜数乱塞无关预热素材**：
   - 开头口播在讲传统痛点，画面却硬塞后半段无关素材会导致观感割裂。
   - **解法**：0～3s 必须 100% 紧扣当下字面词意，可在同一主舞台内做 3 连动效依次出场。
3. **按整句平均比例盲切导致音画错位**：
   - 用平均百分比切分长句会导致画面抢跑或滞后 1～2 秒。
   - **解法**：先用 `faster-whisper` 导出全片逐词时间戳，把每个镜头切点锁死在对应关键词开口帧（允许 `-2f` 预切）。
4. **跨主题硬凑复用无关视频**：
   - 严禁拿无关画面充当抽象概念；缺什么主题就按主题现抓无水印 720p 视频，下载后必先抽帧拼图验真。
5. **Remotion 拷贝历史大 `public/` 拖死打包**：
   - `studio/public/` 堆积历期大录屏后，Remotion 每次渲染会全量复制数 GB 临时文件。
   - **解法**：`still_qa` 与 `remotion render` 必须传 `--public-dir` 指向仅含当期素材的轻量临时目录，渲染完立即清理。
6. **底部字幕遮挡真实软件输入框**：
   - 字幕浮在画面底部会直接盖住演示的输入框或按钮。
   - **解法**：`VerticalBrowserShell` 强制开启 `dockSubtitle={true}` 独立 `86px` 字幕槽，并在 `still_qa` 逐帧核验。
7. **Windows PowerShell 5.1 语法与 Playwright 浏览器路径**：
   - PowerShell 5.1 不支持 `&&` / `||`（用 `;` + 检查 `$LASTEXITCODE`）；多行内联 Python 用单引号 here-string `@' ... '@ | python -`。
   - Playwright 直接用 `p.chromium.launch(channel="chrome", headless=True)` 复用本机 Chrome，下载海外媒体优先走 `ctx.request.get()` 自动继承代理。
8. **新闻/官页截图漏出二维码**：
   - 哪怕是权威新闻或官网页脚里的二维码，也容易触发平台站外导流限流，必须目检并用不透明纯色块彻底盖死。
