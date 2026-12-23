/**
 * Remotion Pre-Render Keyframe Visual QA Tool (tools/still_qa.mjs)
 *
 * Samples keyframes from any Remotion composition and stitches them into a single
 * labeled contact sheet (`still_qa_sheet.jpg`) so you can visually verify:
 * - Zero subtitle/sticker overlap on key UI inputs
 * - Accurate highlighter / scanner coordinates
 * - True motion frames (no frozen video clips)
 *
 * Usage:
 *   node tools/still_qa.mjs --id MyComp --public-dir ./.tmp/ep01_pub --frames 15,60,180,450 --out ./.tmp/qa_ep01
 *
 * Environment variables (optional):
 *   REMOTION_STUDIO_DIR  Path to Remotion studio directory (default: ./studio)
 *   CHROME_EXE           Path to local Chrome executable (optional)
 */

import path from 'node:path';
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const STUDIO_DIR = path.resolve(process.env.REMOTION_STUDIO_DIR || path.join(process.cwd(), 'studio'));
const CHROME_EXE = process.env.CHROME_EXE || undefined;

function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith('--')) {
      out[k.slice(2)] = argv[i + 1];
      i++;
    }
  }
  return out;
}

const args = parseArgs(process.argv);
if (!args.id || !args.out) {
  console.error('Usage: node tools/still_qa.mjs --id <CompositionId> --frames 0,60,120 --out <outputDir> [--public-dir <dir>]');
  process.exit(1);
}

const absOut = path.resolve(args.out);
fs.mkdirSync(absOut, { recursive: true });

const { bundle } = require(path.join(STUDIO_DIR, 'node_modules/@remotion/bundler'));
const { selectComposition, renderStill } = require(path.join(STUDIO_DIR, 'node_modules/@remotion/renderer'));

const publicDirArg = args['public-dir'] ? path.resolve(args['public-dir']) : path.join(STUDIO_DIR, 'public');
console.log(`[still_qa] Bundling studio for ${args.id} (publicDir=${publicDirArg})...`);
const bundleLocation = await bundle({
  entryPoint: path.join(STUDIO_DIR, 'src/index.ts'),
  publicDir: publicDirArg,
});

const composition = await selectComposition({
  serveUrl: bundleLocation,
  id: args.id,
  ...(CHROME_EXE ? { browserExecutable: CHROME_EXE } : {}),
});

let frames = [];
if (args.frames) {
  frames = args.frames
    .split(',')
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => !Number.isNaN(n) && n >= 0 && n < composition.durationInFrames);
} else {
  const count = 12;
  for (let i = 0; i < count; i++) {
    frames.push(Math.min(composition.durationInFrames - 1, Math.round((i * (composition.durationInFrames - 1)) / (count - 1))));
  }
}

const savedPaths = [];
for (const f of frames) {
  const outPath = path.join(absOut, `frame_${String(f).padStart(5, '0')}.png`);
  await renderStill({
    composition,
    serveUrl: bundleLocation,
    output: outPath,
    frame: f,
    ...(CHROME_EXE ? { browserExecutable: CHROME_EXE } : {}),
  });
  savedPaths.push({ frame: f, path: outPath });
  console.log(`  [STILL OK] f=${f} -> ${outPath}`);
}

const sheetPath = path.join(absOut, 'still_qa_sheet.jpg');
const pyCode = `
import json, math, sys
from PIL import Image, ImageDraw
items = json.loads(sys.argv[1])
out_path = sys.argv[2]
cols = 3 if len(items) <= 9 else 4
im0 = Image.open(items[0]["path"])
is_portrait = im0.height > im0.width
tw, th = (360, 640) if is_portrait else (640, 360)
rows = math.ceil(len(items) / cols)
sheet = Image.new("RGB", (cols * tw, rows * th), (12, 14, 20))
draw = ImageDraw.Draw(sheet)
for idx, it in enumerate(items):
    r, c = divmod(idx, cols)
    x, y = c * tw, r * th
    im = Image.open(it["path"]).resize((tw, th), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x + 6, y + 6, x + 132, y + 32], fill=(0, 0, 0))
    draw.text((x + 12, y + 11), f"f={it['frame']} ({it['frame']/30:.1f}s)", fill=(255, 146, 51))
sheet.save(out_path, quality=90)
print("QA_SHEET_OK:", out_path)
`;

execFileSync(process.env.PYTHON_EXE || 'python', ['-c', pyCode, JSON.stringify(savedPaths), sheetPath], {
  env: process.env,
  stdio: 'inherit',
});
try { fs.rmSync(bundleLocation, { recursive: true, force: true }); } catch {}
