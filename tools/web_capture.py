r"""AI Vertical Video Skill — Real Web Capture & In-Place Localization Tool (tools/web_capture.py)

一趟打开真实官网 / GitHub 仓库，自动完成 6 件事（Reuses local Chrome + Playwright with isolated workspace temp dir）：
1. 自动清理常见弹窗、Cookie 横幅与悬浮干扰，默认仅截纯内容区（天然无浏览器地址栏）；
2. 真实 DOM 数字与文本提取（支持 --extract key=selector，且内置 GitHub 仓库 Star/Fork/Release/License 自动采集）；
3. 支持英文官页「原位无损中文化」（--localize map.json）：截图前原位替换标题/正文/表头为地道中文，保留官方排版/专有名词/真实数字，零插件浮球且自动保护图标字体；
4. 自动隐私脱敏（支持 --blur selector 模糊个人账号/头像/邮箱，并自动对页面疑似邮箱打码）+ 高清截图；
5. 精准测量目标按钮/区块的百分比坐标（--box name=selector -> SpotlightStage 可直接使用的 leftPct/topPct/widthPct/heightPct）+ 输出校验预览图；
6. 自动扫描并下载归档官网或 README 里的官方高清演示图、GIF 及官方宣传动画（video/mp4/webm）至 official_media/。

用法示例：
  python tools/web_capture.py --url "https://github.com/microsoft/PowerToys" --out "./.tmp/capture_test" --max-media 6
"""

import argparse
import hashlib
import json
import mimetypes
import os
import re
import sys
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

# Workspace-isolated temp directory (configurable via VIDEO_WORKSPACE_DIR)
BASE_DIR = os.path.abspath(os.environ.get("VIDEO_WORKSPACE_DIR", os.getcwd()))
TMP_DIR = os.path.join(BASE_DIR, ".tmp")
CHROME_EXE = os.environ.get("CHROME_EXE") or None
USER_DATA_DIR = os.path.join(TMP_DIR, "chrome_capture")
os.makedirs(TMP_DIR, exist_ok=True)
os.makedirs(USER_DATA_DIR, exist_ok=True)
os.environ["TEMP"] = TMP_DIR
os.environ["TMP"] = TMP_DIR

# 常见 Cookie/订阅/弹窗清理规则
POPUP_HIDE_CSS = """
[id*="cookie" i], [class*="cookie" i],
[id*="consent" i], [class*="consent" i],
[aria-label*="cookie" i], [role="dialog"][aria-label*="cookie" i],
.js-notice, .flash-banner, .SignupBanner, .cookie-banner {
  display: none !important;
  visibility: hidden !important;
  opacity: 0 !important;
}
"""

# 常见需要过滤掉的徽章/小图标域名或关键词
SKIP_MEDIA_PATTERNS = (
    "shields.io",
    "badgen.net",
    "codecov.io",
    "coveralls.io",
    "travis-ci",
    "circleci.com",
    "github.com/workflows",
    "actions/workflows",
    "star-history",
    "avatars.githubusercontent.com",
    "favicon",
    "logo-small",
    "badge",
    "emoji",
    "camo.githubusercontent.com/icon",
)


# 英文官网原位无损中文化脚本（严格排除图标字体与代码块，防止 Material Icons 变字）
JS_LOCALIZE_INPLACE = r"""
(pairs) => {
  const st = document.createElement('style');
  st.textContent = `
    h1, h2, h3, h4, p, td, th, li, a, blockquote {
      font-family: "Google Sans", "Inter", "Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif;
    }
  `;
  document.head.appendChild(st);

  const norm = (s) => (s || '').replace(/[\u2018\u2019]/g, "'").replace(/\s+/g, ' ').trim();
  const normPairs = pairs
    .map(([en, zh]) => [norm(en), zh])
    .filter(([en]) => en.length > 0)
    .sort((a, b) => b[0].length - a[0].length);

  const isIconEl = (el) => {
    if (!el || !el.className) return false;
    const cls = String(el.className).toLowerCase();
    return cls.includes('material-symbols') || cls.includes('material-icons') || cls.includes('google-symbols') || cls.includes('icon');
  };

  let replaced = 0;
  const allEls = document.querySelectorAll('h1, h2, h3, h4, p, a, span, td, th, div, li, button, time');
  for (const el of allEls) {
    if (isIconEl(el) || el.closest('pre, code, svg')) continue;
    const txt = norm(el.innerText || el.textContent);
    if (!txt) continue;
    for (const [en, zh] of normPairs) {
      if (txt === en && el.children.length <= 2) {
        let childMatches = false;
        for (const ch of el.children) {
          if (norm(ch.innerText || ch.textContent) === en) {
            childMatches = true;
            break;
          }
        }
        if (!childMatches) {
          el.textContent = zh;
          replaced++;
          break;
        }
      }
    }
  }

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const parent = node.parentElement;
    if (!parent || isIconEl(parent) || parent.closest('pre, code, svg, script, style')) continue;
    const t = norm(node.nodeValue);
    if (!t) continue;
    for (const [en, zh] of normPairs) {
      if (t === en) {
        node.nodeValue = zh;
        replaced++;
        break;
      }
    }
  }
  return replaced;
}
"""


def load_localize_pairs(path: Optional[str]) -> List[List[str]]:
    if not path:
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return [[str(k), str(v)] for k, v in data.items()]
    if isinstance(data, list):
        return [[str(item[0]), str(item[1])] for item in data if isinstance(item, (list, tuple)) and len(item) >= 2]
    return []


def parse_kv_list(items: Optional[List[str]]) -> List[Tuple[str, str]]:
    out = []
    for raw in items or []:
        if "=" not in raw:
            continue
        k, v = raw.split("=", 1)
        out.append((k.strip(), v.strip()))
    return out


def build_opener(proxy: Optional[str]) -> urllib.request.OpenerDirector:
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    opener.addheaders = [
        (
            "User-Agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
    ]
    return opener


def guess_ext(url: str, content_type: str) -> str:
    ct = (content_type or "").split(";")[0].strip().lower()
    mapping = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "video/mp4": ".mp4",
        "video/webm": ".webm",
    }
    if ct in mapping:
        return mapping[ct]
    path = urllib.parse.urlparse(url).path.lower()
    for ext in (".mp4", ".webm", ".gif", ".png", ".jpg", ".jpeg", ".webp"):
        if path.endswith(ext):
            return ext
    guessed = mimetypes.guess_extension(ct) or ".bin"
    return guessed


def download_official_media(
    candidates: List[Dict],
    media_dir: str,
    proxy: Optional[str],
    max_media: int,
) -> List[Dict]:
    os.makedirs(media_dir, exist_ok=True)
    opener = build_opener(proxy)
    seen_urls = set()
    saved = []

    # 优先排序：video > gif > 高清大图
    priority = {"video": 0, "gif": 1, "image": 2}
    candidates.sort(
        key=lambda x: (
            priority.get(x.get("kind", "image"), 9),
            -(x.get("width", 0) * x.get("height", 0)),
        )
    )

    for item in candidates:
        if len(saved) >= max_media:
            break
        url = (item.get("url") or "").strip()
        if not url or url.startswith("data:") or url in seen_urls:
            continue
        low = url.lower()
        if any(pat in low for pat in SKIP_MEDIA_PATTERNS):
            continue
        seen_urls.add(url)

        try:
            with opener.open(url, timeout=25) as resp:
                ct = resp.headers.get("Content-Type", "")
                if not any(k in ct.lower() for k in ("image/", "video/", "octet-stream")):
                    if not any(low.endswith(e) for e in (".mp4", ".webm", ".gif", ".png", ".jpg", ".webp")):
                        continue
                data = resp.read(25 * 1024 * 1024)  # 单文件上限 25MB
                if len(data) < 6000:  # 跳过过小图标
                    continue
                ext = guess_ext(url, ct)
                if ext == ".svg":
                    continue
                h = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
                kind = "video" if ext in (".mp4", ".webm") else ("gif" if ext == ".gif" else "image")
                fname = f"media_{len(saved) + 1:02d}_{kind}_{h}{ext}"
                out_path = os.path.join(media_dir, fname)
                with open(out_path, "wb") as f:
                    f.write(data)

                meta = {
                    "file": out_path,
                    "filename": fname,
                    "kind": kind,
                    "bytes": len(data),
                    "source_url": url,
                    "alt": item.get("alt", ""),
                }
                if kind in ("image", "gif"):
                    try:
                        with Image.open(out_path) as im:
                            w, h_px = im.size
                            meta["width"] = w
                            meta["height"] = h_px
                            if kind == "gif":
                                meta["n_frames"] = getattr(im, "n_frames", 1)
                            # 过滤窄长徽章条或低清小图
                            if w < 360 or h_px < 180 or (w / max(1, h_px) > 5.0):
                                os.remove(out_path)
                                continue
                    except Exception:
                        os.remove(out_path)
                        continue
                saved.append(meta)
                print(f"  [MEDIA OK] {fname} ({len(data)//1024} KB)", flush=True)
        except Exception as e:
            print(f"  [MEDIA SKIP] {url[:75]} -> {e}", flush=True)
            continue
    return saved


def draw_boxes_preview(img_path: str, boxes: Dict[str, Dict], out_path: str):
    if not boxes:
        return
    im = Image.open(img_path).convert("RGBA")
    w, h = im.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for name, b in boxes.items():
        if not b.get("found"):
            continue
        x0 = max(0, min(w - 1, int(round(b["leftPct"] / 100.0 * w))))
        y0 = max(0, min(h - 1, int(round(b["topPct"] / 100.0 * h))))
        x1 = max(0, min(w - 1, int(round((b["leftPct"] + b["widthPct"]) / 100.0 * w))))
        y1 = max(0, min(h - 1, int(round((b["topPct"] + b["heightPct"]) / 100.0 * h))))
        if x1 <= x0 + 2 or y1 <= y0 + 2:
            continue
        draw.rectangle([x0, y0, x1, y1], outline=(249, 115, 22, 240), width=4)
        label = f"{name} ({b['leftPct']}%, {b['topPct']}%, {b['widthPct']}%x{b['heightPct']}%)"
        ty = max(4, y0 - 28)
        draw.rectangle([x0, ty, min(w - 4, x0 + len(label) * 8 + 14), ty + 24], fill=(15, 20, 30, 220))
        draw.text((x0 + 6, ty + 5), label, fill=(255, 255, 255, 255))
    merged = Image.alpha_composite(im, overlay).convert("RGB")
    merged.save(out_path, quality=92)


def run_capture(args):
    from playwright.sync_api import sync_playwright

    os.makedirs(args.out, exist_ok=True)
    extract_specs = parse_kv_list(args.extract)
    box_specs = parse_kv_list(args.box)

    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--lang={args.lang}",
    ]
    proxy_cfg = {"server": args.proxy} if args.proxy else None

    print(f"[web_capture] Opening {args.url} ...", flush=True)
    with sync_playwright() as p:
        launch_kwargs = {"executable_path": CHROME_EXE} if CHROME_EXE else {"channel": "chrome"}
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            **launch_kwargs,
            headless=True,
            viewport={"width": args.width, "height": args.height},
            device_scale_factor=args.dpr,
            locale=args.lang,
            args=launch_args,
            proxy=proxy_cfg,
            ignore_https_errors=True,
        )
        page = context.new_page()
        page.set_default_timeout(args.timeout * 1000)

        page.goto(args.url, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=12000)
        except Exception:
            pass
        page.wait_for_timeout(int(args.wait * 1000))

        # 1. 自动清理弹窗/Cookie 横幅，必要时可轻滚触发懒加载图片
        page.add_style_tag(content=POPUP_HIDE_CSS)
        if args.scroll_load:
            page.evaluate(
                """async () => {
                    for (let y = 0; y <= Math.min(document.body.scrollHeight, 3600); y += 600) {
                        window.scrollTo(0, y);
                        await new Promise(r => setTimeout(r, 180));
                    }
                    window.scrollTo(0, 0);
                }"""
            )
            page.wait_for_timeout(800)

        if args.scroll_to:
            try:
                loc = page.locator(args.scroll_to).first
                loc.scroll_into_view_if_needed(timeout=5000)
                if args.scroll_offset:
                    page.evaluate("(dy) => window.scrollBy(0, dy)", args.scroll_offset)
                page.wait_for_timeout(500)
            except Exception as e:
                print(f"  [WARN] scroll_to {args.scroll_to} failed: {e}", flush=True)

        # 1.5 原位无损中文化（在真实 DOM 数据提取之后、正式截图和测框之前执行）
        localize_pairs = load_localize_pairs(args.localize)

        # 2. 真实 DOM 文本与核心数字提取（含 GitHub 自动识别）
        dom_data = page.evaluate(
            r"""() => {
                const pick = (sel) => {
                    const el = document.querySelector(sel);
                    return el ? (el.innerText || el.textContent || '').trim() : null;
                };
                const metaDesc = document.querySelector('meta[name="description"]')?.getAttribute('content') || '';
                const info = {
                    title: document.title || '',
                    final_url: location.href,
                    meta_description: metaDesc,
                };
                // GitHub 仓库页自动采集真实关键数字（兼容登录与未登录态）
                if (location.hostname === 'github.com') {
                    const textOf = (sel) => {
                        const el = document.querySelector(sel);
                        return el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : null;
                    };
                    const starLink = Array.from(document.querySelectorAll('a[href$="/stargazers"]'))
                        .map(a => (a.innerText || '').replace(/\s+/g, ' ').trim())
                        .find(t => /\d/.test(t));
                    const watchLink = Array.from(document.querySelectorAll('a[href$="/watchers"]'))
                        .map(a => (a.innerText || '').replace(/\s+/g, ' ').trim())
                        .find(t => /\d/.test(t));
                    const forkLink = Array.from(document.querySelectorAll('a[href$="/forks"]'))
                        .map(a => (a.innerText || '').replace(/\s+/g, ' ').trim())
                        .find(t => /\d/.test(t));
                    const bodyText = document.body ? (document.body.innerText || '') : '';
                    const starM = bodyText.match(/([\d.,]+[kKmM]?)\s+stars/i) || bodyText.match(/Star\s+([\d.,]+[kKmM]?)/);
                    const watchM = bodyText.match(/([\d.,]+[kKmM]?)\s+watching/i);
                    const stars = textOf('#repo-stars-counter-star')
                               || textOf('#repo-stars-counter-unstar')
                               || (starLink ? (starLink.match(/[\d.,]+[kKmM]?/) || [starLink])[0] : null)
                               || (starM ? starM[1] : null);
                    const forks = textOf('#repo-network-counter')
                               || (forkLink ? (forkLink.match(/[\d.,]+[kKmM]?/) || [forkLink])[0] : null);
                    const watching = (watchLink ? (watchLink.match(/[\d.,]+[kKmM]?/) || [watchLink])[0] : null)
                                  || (watchM ? watchM[1] : null);
                    const latestRelease = textOf('a[href*="/releases/tag/"] span.css-truncate-target')
                                       || textOf('a[href*="/releases/tag/"]');
                    const licenseEl = Array.from(document.querySelectorAll('a')).find(
                        a => /license/i.test(a.textContent || '') && (a.textContent || '').trim().length < 40
                    );
                    const aboutHeading = Array.from(document.querySelectorAll('h2')).find(h => (h.textContent || '').trim() === 'About');
                    const aboutP = aboutHeading?.parentElement?.querySelector('p')?.innerText?.trim()
                                || textOf('div.BorderGrid-cell p.f4')
                                || textOf('div.Layout-sidebar p.f4');
                    const topics = Array.from(document.querySelectorAll('a.topic-tag')).map(a => a.textContent.trim()).slice(0, 8);
                    info.github = {
                        stars,
                        forks,
                        watching,
                        latest_release: latestRelease,
                        license: licenseEl ? licenseEl.textContent.trim() : null,
                        about: aboutP,
                        topics,
                    };
                }
                return info;
            }"""
        )

        # 自定义 --extract key=selector
        custom_extracted = {}
        for k, sel in extract_specs:
            try:
                txt = page.locator(sel).first.inner_text(timeout=3000).strip()
                custom_extracted[k] = txt
            except Exception:
                custom_extracted[k] = None
        if custom_extracted:
            dom_data["extracted"] = custom_extracted

        # 3. 隐私脱敏打码（指定选择器模糊 + 可选隐藏顶栏导航/用户头像）
        blur_selectors = list(args.blur or [])
        if args.redact_emails:
            page.evaluate(
                """() => {
                    const re = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}/g;
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    let node;
                    while ((node = walker.nextNode())) {
                        if (re.test(node.nodeValue)) {
                            node.nodeValue = node.nodeValue.replace(re, 'user@example.com');
                        }
                    }
                }"""
            )
        for sel in blur_selectors:
            page.evaluate(
                """(s) => {
                    document.querySelectorAll(s).forEach(el => {
                        el.style.filter = 'blur(10px)';
                    });
                }""",
                sel,
            )

        if localize_pairs:
            rep_count = page.evaluate(JS_LOCALIZE_INPLACE, localize_pairs)
            page.wait_for_timeout(350)
            print(f"  [LOCALIZE OK] In-place localized {rep_count} DOM nodes from {args.localize}", flush=True)

        # 4. 截纯净视口高清图（天然无地址栏！），随后在完全相同的静止布局下用 getBoundingClientRect() 取 0px 零误差视口坐标
        page.wait_for_timeout(300)
        shot_path = os.path.join(args.out, "page_clean.png")
        page.screenshot(path=shot_path, full_page=args.full_page)
        im = Image.open(shot_path)
        shot_w, shot_h = im.size
        im.close()
        print(f"  [SHOT OK] {shot_path} ({shot_w}x{shot_h})", flush=True)

        # 5. 精准测量目标按钮/区块百分比坐标（getBoundingClientRect 直接对齐当前视口截屏，0px 误差）
        vp = page.viewport_size
        vw, vh = float(vp["width"]), float(vp["height"])
        boxes = {}
        for name, sel in box_specs:
            try:
                if sel.startswith("text:"):
                    loc = page.get_by_text(sel[5:], exact=False).first
                elif sel.startswith("btn:"):
                    loc = page.get_by_role("button", name=sel[4:]).first
                elif sel.startswith("link:"):
                    loc = page.get_by_role("link", name=sel[5:]).first
                else:
                    loc = page.locator(sel).first
                rect = loc.evaluate("el => { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, width: r.width, height: r.height }; }", timeout=3500)
                if rect and rect["width"] > 0 and rect["height"] > 0:
                    pad = 4.0
                    lx = max(0.0, rect["x"] - pad)
                    ty = max(0.0, rect["y"] - pad)
                    rw = min(vw - lx, rect["width"] + pad * 2)
                    rh = min(vh - ty, rect["height"] + pad * 2)
                    in_vp = (lx < vw and ty < vh and rw > 2 and rh > 2)
                    boxes[name] = {
                        "found": True,
                        "inViewport": in_vp,
                        "selector": sel,
                        "leftPct": round(lx / vw * 100.0, 2),
                        "topPct": round(ty / vh * 100.0, 2),
                        "widthPct": round(max(0.0, rw) / vw * 100.0, 2),
                        "heightPct": round(max(0.0, rh) / vh * 100.0, 2),
                        "centerXPct": round((lx + max(0.0, rw) / 2.0) / vw * 100.0, 2),
                        "centerYPct": round((ty + max(0.0, rh) / 2.0) / vh * 100.0, 2),
                        "rawPx": {k: round(v, 1) for k, v in rect.items()},
                    }
                else:
                    boxes[name] = {"found": False, "selector": sel}
            except Exception as e:
                boxes[name] = {"found": False, "selector": sel, "error": str(e)}

        if boxes and not args.full_page:
            preview_path = os.path.join(args.out, "boxes_preview.png")
            draw_boxes_preview(shot_path, boxes, preview_path)
            print(f"  [BOX PREVIEW] {preview_path}", flush=True)

        # 6. 扫描官网/README 中的官方高清演示图、GIF 与宣传动画视频
        media_candidates = []
        if args.max_media > 0:
            media_candidates = page.evaluate(
                """() => {
                    const out = [];
                    const abs = (u) => {
                        try { return new URL(u, location.href).href; } catch { return ''; }
                    };
                    // 优先收集 video / source 宣传动画
                    document.querySelectorAll('video').forEach(v => {
                        if (v.currentSrc || v.src) {
                            out.push({ kind: 'video', url: abs(v.currentSrc || v.src), width: v.videoWidth || 1280, height: v.videoHeight || 720, alt: 'official_video' });
                        }
                        v.querySelectorAll('source').forEach(s => {
                            if (s.src) out.push({ kind: 'video', url: abs(s.src), width: 1280, height: 720, alt: 'official_video_source' });
                        });
                    });
                    // 收集 README 或正文中的 mp4/webm/gif 链接
                    document.querySelectorAll('a[href]').forEach(a => {
                        const h = abs(a.getAttribute('href') || '');
                        if (/\\.(mp4|webm)(\\?|$)/i.test(h)) {
                            out.push({ kind: 'video', url: h, width: 1280, height: 720, alt: (a.textContent || '').trim().slice(0, 60) });
                        } else if (/\\.gif(\\?|$)/i.test(h)) {
                            out.push({ kind: 'gif', url: h, width: 800, height: 450, alt: (a.textContent || '').trim().slice(0, 60) });
                        }
                    });
                    // 收集页面与 README 里的官方高清图 / GIF
                    const root = document.querySelector('article.markdown-body') || document.querySelector('main') || document.body;
                    root.querySelectorAll('img').forEach(img => {
                        const src = abs(img.currentSrc || img.getAttribute('src') || img.getAttribute('data-canonical-src') || '');
                        if (!src) return;
                        const w = img.naturalWidth || img.width || 0;
                        const h = img.naturalHeight || img.height || 0;
                        const isGif = /\\.gif(\\?|$)/i.test(src) || /\\.gif/i.test(img.getAttribute('data-canonical-src') || '');
                        if (isGif || (w >= 380 && h >= 180)) {
                            out.push({ kind: isGif ? 'gif' : 'image', url: src, width: w, height: h, alt: (img.alt || '').slice(0, 80) });
                        }
                    });
                    return out;
                }"""
            )
        context.close()

    saved_media = []
    if args.max_media > 0 and media_candidates:
        media_dir = os.path.join(args.out, "official_media")
        saved_media = download_official_media(media_candidates, media_dir, args.proxy, args.max_media)

    report = {
        "url": args.url,
        "viewport": {"width": args.width, "height": args.height, "dpr": args.dpr},
        "screenshot": {
            "path": shot_path,
            "naturalWidth": shot_w,
            "naturalHeight": shot_h,
        },
        "dom_data": dom_data,
        "boxes": boxes,
        "official_media": saved_media,
    }
    report_path = os.path.join(args.out, "capture_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[DONE] Report saved -> {report_path}", flush=True)
    return report


def main():
    ap = argparse.ArgumentParser(description="Real Web Capture & In-Place Localization Tool")
    ap.add_argument("--url", required=True, help="目标官网或 GitHub 仓库地址")
    ap.add_argument("--out", required=True, help="Output directory path")
    ap.add_argument("--width", type=int, default=1440, help="视口宽度（默认 1440）")
    ap.add_argument("--height", type=int, default=900, help="视口高度（默认 900）")
    ap.add_argument("--dpr", type=float, default=2.0, help="清晰度缩放倍率（默认 2.0 视网膜高清）")
    ap.add_argument("--lang", default="en-US", help="浏览器语言（默认 en-US，中文页可设 zh-CN）")
    ap.add_argument("--proxy", default=os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or None, help="可选本地代理地址")
    ap.add_argument("--wait", type=float, default=2.0, help="页面加载后等待秒数")
    ap.add_argument("--timeout", type=int, default=35, help="超时秒数")
    ap.add_argument("--scroll-load", action="store_true", help="是否滚动触发懒加载后再回顶截屏")
    ap.add_argument("--scroll-to", default=None, help="截屏前滚动到指定 CSS 选择器")
    ap.add_argument("--scroll-offset", type=int, default=0, help="scroll-to 后额外纵向微调像素（例如 -110 避开吸顶导航）")
    ap.add_argument("--localize", default=None, help="英文官页原位无损中文化映射 JSON 文件路径（{en: zh} 或 [[en, zh], ...]）")
    ap.add_argument("--full-page", action="store_true", help="是否截整页长图（测量坐标时建议关闭）")
    ap.add_argument("--extract", action="append", help="提取真实 DOM 文本：key=selector（可多次传）")
    ap.add_argument("--box", action="append", help="测量按钮百分比坐标：name=selector（可多次传）")
    ap.add_argument("--blur", action="append", help="隐私脱敏模糊选择器（可多次传）")
    ap.add_argument("--redact-emails", action="store_true", default=True, help="自动脱敏页面邮箱文本")
    ap.add_argument("--max-media", type=int, default=6, help="最多下载归档的官方演示图/GIF/视频数量")
    args = ap.parse_args()

    run_capture(args)


if __name__ == "__main__":
    main()
