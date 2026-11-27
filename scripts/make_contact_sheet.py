#!/usr/bin/env python3
"""make_contact_sheet.py — 每秒截 1 帧全片巡检 Contact Sheet 生成器 (bukuishini-Music-MV)

直接驱动 studio.html 的 window.__renderAt(t)，在全量 60fps 渲染前仅需几秒即可拼出带秒数标签的全片网格检查图，
无需安装 PIL/Pillow（直接用浏览器 Canvas 合成 PNG）。
"""

from __future__ import annotations

import argparse
import base64
import math
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

DEFAULT_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]


def find_browser(explicit: str | None) -> str | None:
    if explicit and Path(explicit).exists():
        return explicit
    for p in DEFAULT_BROWSERS:
        if Path(p).exists():
            return p
    for name in ("chrome", "google-chrome", "chromium", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    return None


JS_STITCH = r"""
async ({ frames, cols, thumbW, thumbH, title }) => {
  const pad = 16;
  const headerH = 64;
  const rows = Math.ceil(frames.length / cols);
  const W = cols * (thumbW + pad) + pad;
  const H = headerH + rows * (thumbH + pad) + pad;

  const canvas = document.createElement('canvas');
  canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#0d101b';
  ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = '#f8fafc';
  ctx.font = 'bold 26px "Microsoft YaHei", "PingFang SC", sans-serif';
  ctx.fillText(title, pad, 42);

  for (let i = 0; i < frames.length; i++) {
    const f = frames[i];
    const col = i % cols;
    const row = Math.floor(i / cols);
    const x = pad + col * (thumbW + pad);
    const y = headerH + pad + row * (thumbH + pad);

    const img = new Image();
    await new Promise((res, rej) => {
      img.onload = res; img.onerror = rej;
      img.src = 'data:image/png;base64,' + f.b64;
    });
    ctx.drawImage(img, x, y, thumbW, thumbH);
    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(x, y, thumbW, thumbH);

    // Timestamp badge
    const label = f.t.toFixed(1) + 's';
    ctx.fillStyle = 'rgba(0,0,0,0.75)';
    ctx.fillRect(x + 6, y + 6, 74, 26);
    ctx.fillStyle = '#facc15';
    ctx.font = 'bold 16px Consolas, monospace';
    ctx.fillText(label, x + 12, y + 24);
  }
  return canvas.toDataURL('image/png').split(',')[1];
}
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="每秒截 1 帧全片巡检 Contact Sheet 生成器")
    parser.add_argument("--html", required=True, help="studio.html 路径")
    parser.add_argument("--out", required=True, help="输出 Contact Sheet PNG 路径")
    parser.add_argument("--interval", type=float, default=1.0, help="抽帧间隔秒数，默认 1.0s")
    parser.add_argument("--start", type=float, default=0.0, help="起始秒数")
    parser.add_argument("--end", type=float, default=-1.0, help="结束秒数 (-1 表示读 __MV_META.duration)")
    parser.add_argument("--cols", type=int, default=6, help="每行列数，默认 6")
    parser.add_argument("--thumb-width", type=int, default=320, help="单格缩略图宽度，默认 320")
    parser.add_argument("--chrome", default=None, help="可选：Chrome/Edge 路径")
    args = parser.parse_args()

    html_path = Path(args.html).resolve()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    browser_exe = find_browser(args.chrome)
    if not browser_exe:
        raise SystemExit("未找到本机 Chrome 或 Edge，请通过 --chrome 指定路径。")

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_exe, headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(html_path.as_uri() + "?headless=1", wait_until="networkidle")

        meta = page.evaluate("() => window.__MV_META || { width: 1920, height: 1080, duration: 30 }")
        w, h = int(meta["width"]), int(meta["height"])
        duration = float(meta["duration"]) if args.end < 0 else args.end
        page.set_viewport_size({"width": w, "height": h})

        stage = page.locator("#mv-stage, canvas").first
        frames = []
        t = args.start
        while t <= duration + 1e-6:
            page.evaluate("async (ts) => { if (window.__renderAt) await window.__renderAt(ts); }", t)
            png_bytes = stage.screenshot(type="png")
            frames.append({"t": round(t, 2), "b64": base64.b64encode(png_bytes).decode("ascii")})
            t += args.interval

        thumb_w = args.thumb_width
        thumb_h = max(60, int(round(thumb_w * h / w)))
        stitch_page = browser.new_page()
        stitch_page.set_content("<!doctype html><html><body></body></html>")
        out_b64 = stitch_page.evaluate(
            JS_STITCH,
            {
                "frames": frames,
                "cols": args.cols,
                "thumbW": thumb_w,
                "thumbH": thumb_h,
                "title": f"Contact Sheet ({html_path.name} | {len(frames)} 帧 | 每 {args.interval}s)",
            },
        )
        browser.close()

    out_path.write_bytes(base64.b64decode(out_b64))
    print(f"OK! 已生成 {len(frames)} 帧巡检拼图: {out_path}")


if __name__ == "__main__":
    main()
