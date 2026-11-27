#!/usr/bin/env python3
"""render_mv.py — 确定性 60fps 离线帧渲染（支持多进程并发/断点续渲/局部重渲）+ 双版 MP4 封包 (bukuishini-Music-MV)

功能：
1. 驱动 studio.html 的 window.__renderAt(t) 逐帧无丢帧抓图至 <out>/frames/frame_%06d.png
2. 支持 --workers N 多进程并行渲染（极大提速）、--resume 断点续渲、--start/--end --force 局部秒数重渲
3. 若本机已有 ffmpeg，自动封包两版 MP4：
   - <name>_MV_带音乐预览版.mp4（含原音频）
   - <name>_MV_无音乐发布版.mp4（无音轨，供剪映换正版曲库避版权）
4. 若未安装 ffmpeg，绝不私自下载；保留全部 PNG 帧并打印安装选项供用户确认。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import shutil
import subprocess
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


def find_ffmpeg(explicit: str | None) -> str | None:
    if explicit and Path(explicit).exists():
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _render_chunk(job: dict) -> tuple[int, int]:
    browser_exe = job["browser_exe"]
    html_uri = job["html_uri"]
    frames_dir = Path(job["frames_dir"])
    w, h = job["width"], job["height"]
    fps = job["fps"]
    indices = job["indices"]
    worker_id = job["worker_id"]
    rendered = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_exe, headless=True)
        page = browser.new_page(viewport={"width": w, "height": h})
        page.goto(html_uri, wait_until="networkidle")
        stage = page.locator("#mv-stage, canvas").first
        total = len(indices)
        for pos, idx in enumerate(indices, 1):
            out_png = frames_dir / f"frame_{idx:06d}.png"
            t = idx / fps
            page.evaluate("async (ts) => { if (window.__renderAt) await window.__renderAt(ts); }", t)
            stage.screenshot(path=str(out_png), type="png")
            rendered += 1
            if pos % max(1, fps) == 0 or pos == total:
                pct = pos / max(1, total) * 100
                print(f"[W{worker_id}] 进度: {pos}/{total} ({pct:.1f}%) | frame={idx} (t={t:.2f}s)", flush=True)
        browser.close()
    return worker_id, rendered


def main() -> None:
    parser = argparse.ArgumentParser(description="确定性 60fps 离线渲染与双版 MP4 封包")
    parser.add_argument("--html", required=True, help="studio.html 路径")
    parser.add_argument("--audio", required=True, help="原始音频路径（只读不改）")
    parser.add_argument("--out", required=True, help="输出目录（如 dist/）")
    parser.add_argument("--name", default=None, help="输出文件名前缀（默认取音频文件名）")
    parser.add_argument("--fps", type=int, default=60, help="输出帧率，默认 60")
    parser.add_argument("--start", type=float, default=0.0, help="渲染起始秒数")
    parser.add_argument("--end", type=float, default=-1.0, help="渲染结束秒数 (-1 为全长)")
    parser.add_argument("--workers", type=int, default=1, help="并发渲染进程数，推荐 4")
    parser.add_argument("--resume", action="store_true", help="跳过已存在的 PNG 帧（断点续渲）")
    parser.add_argument("--force", action="store_true", help="强制覆写指定区间内的 PNG 帧（局部返修）")
    parser.add_argument("--frames-only", action="store_true", help="仅渲染 PNG 帧，不执行 FFmpeg 封包")
    parser.add_argument("--chrome", default=None, help="可选：Chrome/Edge 路径")
    parser.add_argument("--ffmpeg", default=None, help="可选：ffmpeg 可执行文件路径")
    args = parser.parse_args()

    html_path = Path(args.html).resolve()
    audio_path = Path(args.audio).resolve()
    out_dir = Path(args.out).resolve()
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.name or audio_path.stem

    browser_exe = find_browser(args.chrome)
    if not browser_exe:
        raise SystemExit("未找到本机 Chrome 或 Edge，请通过 --chrome 指定路径。")

    html_uri = html_path.as_uri() + "?headless=1"

    # Probe metadata once
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_exe, headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(html_uri, wait_until="networkidle")
        meta = page.evaluate("() => window.__MV_META || { width: 1920, height: 1080, fps: 60, duration: 30 }")
        browser.close()

    w, h = int(meta["width"]), int(meta["height"])
    fps = args.fps or int(meta.get("fps", 60))
    total_dur = float(meta["duration"])
    end_sec = total_dur if args.end < 0 else min(total_dur, args.end)

    start_f = int(round(args.start * fps))
    end_f = int(round(end_sec * fps))
    total_f = max(0, end_f - start_f)

    todo = []
    skipped = 0
    for idx in range(start_f, end_f):
        out_png = frames_dir / f"frame_{idx:06d}.png"
        if args.resume and not args.force and out_png.exists():
            skipped += 1
        else:
            todo.append(idx)

    workers = max(1, min(args.workers, len(todo) or 1))
    print(f"准备渲染: 总帧数 {total_f}，待渲 {len(todo)}，跳过 {skipped}，并发进程 {workers}", flush=True)

    rendered = 0
    if todo:
        if workers == 1:
            _, rendered = _render_chunk({
                "browser_exe": browser_exe,
                "html_uri": html_uri,
                "frames_dir": str(frames_dir),
                "width": w,
                "height": h,
                "fps": fps,
                "indices": todo,
                "worker_id": 1,
            })
        else:
            chunks = [todo[i::workers] for i in range(workers)]
            jobs = [
                {
                    "browser_exe": browser_exe,
                    "html_uri": html_uri,
                    "frames_dir": str(frames_dir),
                    "width": w,
                    "height": h,
                    "fps": fps,
                    "indices": ch,
                    "worker_id": wid + 1,
                }
                for wid, ch in enumerate(chunks) if ch
            ]
            with concurrent.futures.ProcessPoolExecutor(max_workers=len(jobs)) as ex:
                for _, cnt in ex.map(_render_chunk, jobs):
                    rendered += cnt

    print(f"帧渲染完成：新渲染 {rendered} 帧，跳过 {skipped} 帧 -> {frames_dir}", flush=True)
    if args.frames_only:
        return

    ffmpeg = find_ffmpeg(args.ffmpeg)
    if not ffmpeg:
        print("\n[提示] 本机未检测到 ffmpeg，所有高清 PNG 帧已完整保存。")
        print("如需封包 MP4，请经用户同意后安装其一：")
        print("  1) pip install imageio-ffmpeg （PyPI 官方包，约 35MB，内置静态 ffmpeg）")
        print("  2) winget install Gyan.FFmpeg （Windows 官方包管理器，约 90MB）")
        return

    silent_mp4 = out_dir / f"{prefix}_MV_无音乐发布版.mp4"
    preview_mp4 = out_dir / f"{prefix}_MV_带音乐预览版.mp4"

    # 1) Silent release MP4 (for swapping licensed music in Jianying/platform)
    cmd_silent = [
        ffmpeg, "-y",
        "-framerate", str(fps),
        "-start_number", str(start_f),
        "-i", str(frames_dir / "frame_%06d.png"),
        "-frames:v", str(total_f),
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-an",
        str(silent_mp4),
    ]
    subprocess.run(cmd_silent, check=True)

    # 2) Preview MP4 with original audio (cropped to start..end if partial)
    cmd_preview = [
        ffmpeg, "-y",
        "-i", str(silent_mp4),
        "-ss", f"{args.start:.3f}", "-t", f"{max(0.1, end_sec - args.start):.3f}",
        "-i", str(audio_path),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",
        "-shortest", "-movflags", "+faststart",
        str(preview_mp4),
    ]
    subprocess.run(cmd_preview, check=True)

    print(f"\nOK! 双版 MP4 已输出：", flush=True)
    print(f"  - 预览版（带原音乐）: {preview_mp4}", flush=True)
    print(f"  - 发布版（无音乐，进剪映换正版曲）: {silent_mp4}", flush=True)


if __name__ == "__main__":
    main()
