# 视觉规范、V5.6 快切门禁与 Remotion 组件细则

## 1. 品牌竖屏窗口壳（`VerticalBrowserShell.tsx`）
- 画幅与帧率：`1080×1920`（9:16 竖屏），`30fps`。
- 默认高辨识配色（烈焰暖橙主题，可通过 props 自由定制）：
  - 背景暗底：`#06070A` + 斜排 `-16°` 慢漂品牌暗纹；
  - 主强调色：`#FF7A1A`；字幕亮橙：`#FF9233`（高亮关键词纯白 `#FFFFFF` 反白）；
  - 复古浏览器窗口白框 + 左上角声浪联动吉祥物槽（支持按情绪切换姿势）；
  - 媒体视口：`960×836`；下方 **`86px` 独立深黑字幕槽（强制 `dockSubtitle={true}`）**，从结构上杜绝字幕盖住软件底部输入框或按钮；
  - 底部常驻双栏标题底签：左 2 行痛点钩子（每行 ≤ 9 字，首行刷主强调色底块）+ 右品牌名刷底标。

## 2. 高级动效与真视频防冻帧组件（`SmoothMotionKit.tsx`）
- `CameraZoomStage`：真网页/真报道三次缓动平滑推拉，消灭“上半屏截小图 + 下半屏塞厚重文字总结条”的割裂 PPT 布局。
- `SmoothHighlighter`：坐标锁定荧光笔逐行划词（随摄影机一起缩放零漂移）。
- `FloatingTag`：左上角克制半透明毛玻璃轻角标。
- `OrbitCardShowcase`：多案例星环展开无缝推满屏。
- **`ClipVideo`（真视频防冻帧核心封装）**：
  ```tsx
  export const ClipVideo: React.FC<{
    from: number;
    src: string;
    startFrom?: number;
    style?: React.CSSProperties;
  }> = ({from, src, startFrom = 0, style}) => (
    <Sequence from={from} layout="none">
      <OffthreadVideo src={staticFile(src)} startFrom={startFrom} muted style={style} />
    </Sequence>
  );
  ```
  **原理**：Remotion 中裸用 `<OffthreadVideo>` 默认按全局 `frame` 抽帧；中后段镜头全局帧号超过短视频总帧数时会冻死在最后一帧。包裹 `<Sequence from={shotStart} layout="none">` 后局部帧号恒从 `0` 起算，保证全片 30fps 真动态播放。

## 3. V5.6 高密度快切与逐词锁帧铁律
1. **0～3.0s 黄金留存**：至少完成 `3～4` 次清晰视觉切换或连环动效出场（可在同一主舞台内做 3 连动效依次出场），且 **100% 紧扣当下 0～3 秒口播字面词意**，严禁硬塞中后段无关画面凑切镜数。
2. **Whisper 逐词时间戳锁帧**：先用 `faster-whisper` 导出逐词时间戳，把每个镜头切换点锁在对应名词/动词开口帧（可提前 `2f` 预切），严禁按整句平均比例盲切。
3. **单画面防赖屏红线**：全片任意单主画面连续停留严格 `≤ 2.5s～2.7s`，单一素材复用占比 `≤ 40%`。
4. **真素材来源与验真**：
   - 无水印 720p 实拍视频：通过 Playwright (`channel="chrome"`) 访问无版权素材站（如 Mixkit `assets.mixkit.co/videos/<id>/<id>-720.mp4`，跳过带水印预览），下载后必用 PyAV 抽帧拼图验真。
   - 英文官方网页：用 `tools/web_capture.py --localize <map.json>` 原位无损中文化，保留官方排版、品牌名与真实数据。
   - 结尾清单一律用**苹果风干净浅色毛玻璃卡片**。

## 4. 九宫格统一 3:4 封面规范（`1200×1600`）
- 顶部 2 行居中超大粗体撞色字（第 1 行纯白 `#FFFFFF`，第 2 行金黄 `#FFE033` + 局部亮橙 `#FF7A1A`，粗黑描边 `9px`），顶部留白 `≥ 5%`。
- 中部烈焰橙边框剧照/实景舞台框（单图或 2～3 栏对比框），底部左侧 2 条红/绿高对比核心利益徽章，底部右侧固定放置角色立绘（零裁切零挡字）。
- 必须通过本机 Chrome 无头 HTML 渲染输出 PNG，保证汉字 100% 零乱码。
