"""3:4 (1200x1600) Short-Video Cover Generator Template via Playwright Chrome.

Renders crisp Chinese/English typography with zero garbled glyphs by embedding
local assets as data URIs into an HTML5/CSS template and capturing at 1200x1600.

Usage:
  python cover_template.py \
    --mascot ./assets/mascot.png \
    --panel1 ./media/shot1.png \
    --panel2 ./media/shot2.jpg \
    --panel3 ./media/shot3.jpg \
    --out ./output/cover_3x4.png
"""

import argparse
import base64
import mimetypes
import os
from playwright.sync_api import sync_playwright


def to_uri(path: str) -> str:
    mime, _ = mimetypes.guess_type(path)
    mime = mime or "image/png"
    with open(path, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode("ascii")


def render_cover(args):
    mascot_uri = to_uri(args.mascot)
    p1_uri = to_uri(args.panel1)
    p2_uri = to_uri(args.panel2)
    p3_uri = to_uri(args.panel3)

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1200px; height: 1600px; position: relative; overflow: hidden;
    background: #070B14; font-family: "Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif;
  }}
  .bg-img {{
    position: absolute; left: -60px; top: 180px; width: 1320px; height: 1120px;
    object-fit: cover; opacity: 0.24; filter: blur(10px);
  }}
  .bg-grid {{
    position: absolute; inset: 0;
    background-image: linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px),
                      linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px);
    background-size: 52px 52px;
  }}
  .top-vig {{ position: absolute; left: 0; right: 0; top: 0; height: 460px; background: linear-gradient(180deg, rgba(6,8,16,0.98) 0%, rgba(6,8,16,0.84) 58%, rgba(6,8,16,0) 100%); }}
  .bot-vig {{ position: absolute; left: 0; right: 0; bottom: 0; height: 580px; background: linear-gradient(0deg, rgba(6,8,16,0.98) 0%, rgba(6,8,16,0.78) 54%, rgba(6,8,16,0) 100%); }}
  .orange-glow {{
    position: absolute; right: -40px; bottom: 50px; width: 740px; height: 740px; border-radius: 50%;
    background: radial-gradient(circle, rgba(255,122,26,0.44) 0%, rgba(234,88,12,0.14) 48%, transparent 74%);
  }}
  .title-wrap {{
    position: absolute; left: 24px; right: 24px; top: 54px;
    display: flex; flex-direction: column; align-items: center; text-align: center; gap: 10px; z-index: 16;
  }}
  .line1 {{
    font-size: 94px; font-weight: 900; color: #FFFFFF; line-height: 1.08; letter-spacing: -1px;
    -webkit-text-stroke: 9px #060A14; paint-order: stroke fill;
    text-shadow: 0 12px 30px rgba(0,0,0,0.94); white-space: nowrap;
  }}
  .line2 {{
    font-size: 96px; font-weight: 900; color: #FFE033; line-height: 1.08; letter-spacing: -1px;
    -webkit-text-stroke: 9px #060A14; paint-order: stroke fill;
    text-shadow: 0 14px 34px rgba(0,0,0,0.94), 0 0 46px rgba(255,122,26,0.58); white-space: nowrap;
  }}
  .brand-pill {{
    position: absolute; left: 44px; top: 336px; padding: 10px 26px; border-radius: 999px;
    background: linear-gradient(135deg, #FF7A1A, #EA580C); border: 3px solid #FFFFFF; color: #FFFFFF;
    font-size: 32px; font-weight: 900; box-shadow: 0 10px 24px rgba(0,0,0,0.6); z-index: 18;
  }}
  .warn-stamp {{
    position: absolute; right: 44px; top: 326px; padding: 12px 28px; border-radius: 16px;
    background: #DC2626; border: 5px solid #FFE033; color: #FFFFFF; font-size: 38px; font-weight: 900;
    transform: rotate(3deg); box-shadow: 0 18px 42px rgba(0,0,0,0.82); z-index: 19;
  }}
  .stage-box {{
    position: absolute; left: 44px; top: 416px; width: 1112px; height: 526px;
    border-radius: 28px; overflow: hidden; border: 5px solid #FF7A1A;
    box-shadow: 0 24px 56px rgba(0,0,0,0.82); background: #0B1222; z-index: 14;
    display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px; padding: 6px;
  }}
  .panel {{ position: relative; border-radius: 18px; overflow: hidden; background: #000; }}
  .panel img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .panel .lbl {{
    position: absolute; left: 10px; right: 10px; bottom: 12px;
    padding: 10px 10px; border-radius: 14px; text-align: center;
    background: rgba(9, 14, 26, 0.90); border: 2.5px solid #FF7A1A;
    color: #FFFFFF; font-size: 26px; font-weight: 900;
  }}
  .bot-stack {{
    position: absolute; left: 44px; bottom: 62px; width: 678px;
    display: flex; flex-direction: column; gap: 22px; z-index: 15;
  }}
  .card-bad {{
    border-radius: 24px; padding: 24px 30px;
    background: linear-gradient(135deg, rgba(239,68,68,0.22), rgba(14,20,36,0.96));
    border: 4px solid #EF4444; box-shadow: 0 18px 40px rgba(0,0,0,0.75);
  }}
  .card-good {{
    border-radius: 24px; padding: 24px 30px;
    background: linear-gradient(135deg, rgba(16,185,129,0.22), rgba(14,20,36,0.96));
    border: 4px solid #22C55E; box-shadow: 0 18px 40px rgba(0,0,0,0.75);
  }}
  .c-tag-bad {{ font-size: 28px; font-weight: 900; color: #FCA5A5; margin-bottom: 10px; }}
  .c-tag-good {{ font-size: 28px; font-weight: 900; color: #4ADE80; margin-bottom: 10px; }}
  .c-main {{ font-size: 38px; font-weight: 900; color: #FFFFFF; line-height: 1.2; white-space: nowrap; }}
  .mascot {{
    position: absolute; right: -10px; bottom: 20px; height: 605px; width: auto; z-index: 20;
    filter: drop-shadow(0 24px 44px rgba(0,0,0,0.88));
  }}
</style>
</head>
<body>
  <img class="bg-img" src="{p2_uri}" />
  <div class="bg-grid"></div>
  <div class="orange-glow"></div>
  <div class="top-vig"></div>
  <div class="bot-vig"></div>

  <div class="title-wrap">
    <div class="line1">{args.line1}</div>
    <div class="line2">{args.line2}</div>
  </div>

  <div class="brand-pill">{args.brand} · 前沿实测</div>
  <div class="warn-stamp">{args.stamp}</div>

  <div class="stage-box">
    <div class="panel"><img src="{p1_uri}" /><div class="lbl">{args.label1}</div></div>
    <div class="panel"><img src="{p2_uri}" /><div class="lbl">{args.label2}</div></div>
    <div class="panel"><img src="{p3_uri}" /><div class="lbl">{args.label3}</div></div>
  </div>

  <div class="bot-stack">
    <div class="card-bad">
      <div class="c-tag-bad">⚠️ 核心看点 01</div>
      <div class="c-main">{args.card1}</div>
    </div>
    <div class="card-good">
      <div class="c-tag-good">✅ 核心看点 02</div>
      <div class="c-main">{args.card2}</div>
    </div>
  </div>

  <img class="mascot" src="{mascot_uri}" />
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1200, "height": 1600})
        page.set_content(html, wait_until="load")
        page.wait_for_timeout(300)
        page.screenshot(path=args.out)
        browser.close()
    print("COVER_OK:", args.out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Render 1200x1600 3:4 short-video cover via Chrome")
    ap.add_argument("--mascot", required=True)
    ap.add_argument("--panel1", required=True)
    ap.add_argument("--panel2", required=True)
    ap.add_argument("--panel3", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--brand", default="AI Studio")
    ap.add_argument("--line1", default="3个让人头皮发麻的")
    ap.add_argument("--line2", default="海外AI颠覆级新突破!")
    ap.add_argument("--stamp", default="🤯 像科幻片!")
    ap.add_argument("--label1", default="突破 01")
    ap.add_argument("--label2", default="突破 02")
    ap.add_argument("--label3", default="突破 03")
    ap.add_argument("--card1", default="亮点一：颠覆常识的真实演示")
    ap.add_argument("--card2", default="亮点二：普通人直接能用的干货")
    render_cover(ap.parse_args())
