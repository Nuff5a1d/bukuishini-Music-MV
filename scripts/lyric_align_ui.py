#!/usr/bin/env python3
"""lyric_align_ui.py — 生成零依赖本地网页歌词打轴与时间微调器 (bukuishini-Music-MV)

用法:
  python lyric_align_ui.py --audio song.mp3 --lyrics lyrics.txt --out review/lyric_aligner.html
打开生成的 HTML 即可边听歌边按空格打轴、±0.05s 微调每句 start/end，并一键导出 song.lrc 和 lyrics.json。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>歌词打轴与校对器 — bukuishini-Music-MV</title>
<style>
  :root { --bg: #0f1220; --card: #171c30; --accent: #fb7185; --cyan: #38bdf8; --text: #f1f5f9; --muted: #94a3b8; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: var(--bg); color: var(--text); padding: 24px; }
  .wrap { max-width: 1080px; margin: 0 auto; }
  h1 { margin: 0 0 8px; font-size: 24px; }
  .hint { color: var(--muted); font-size: 14px; margin-bottom: 16px; line-height: 1.6; }
  .bar { position: sticky; top: 0; z-index: 10; background: var(--card); border: 1px solid #2b3352; border-radius: 12px; padding: 14px; margin-bottom: 16px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  audio { flex: 1 1 320px; height: 38px; }
  button { background: #263052; color: #fff; border: 1px solid #3c4a7a; border-radius: 8px; padding: 8px 14px; cursor: pointer; font-size: 13px; }
  button:hover { background: #33406e; }
  button.primary { background: var(--accent); border-color: var(--accent); font-weight: 700; }
  button.cyan { background: #0284c7; border-color: #0284c7; font-weight: 700; }
  .time-badge { font-family: Consolas, monospace; font-size: 18px; color: var(--cyan); min-width: 96px; text-align: center; font-weight: 700; }
  table { width: 100%; border-collapse: collapse; background: var(--card); border-radius: 12px; overflow: hidden; }
  th, td { padding: 10px 12px; border-bottom: 1px solid #242b47; text-align: left; font-size: 14px; }
  th { background: #1e243d; color: var(--muted); font-weight: 600; }
  tr.active { background: rgba(251, 113, 133, 0.18); }
  tr.cursor { outline: 2px solid var(--cyan); }
  input[type=number] { width: 78px; background: #0f1220; color: #fff; border: 1px solid #334155; border-radius: 6px; padding: 4px 6px; font-family: Consolas, monospace; }
  input[type=text] { width: 100%; background: transparent; color: #fff; border: 1px solid transparent; border-radius: 6px; padding: 4px 6px; font-size: 14px; }
  input[type=text]:focus { background: #0f1220; border-color: #475569; outline: none; }
  .mini { padding: 4px 7px; font-size: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>歌词时间轴打轴与微调器</h1>
  <div class="hint">
    快捷键：<b>空格</b> 播放/暂停 ｜ <b>Enter</b> 记录当前行 <code>start</code>（并自动结束上一行）并跳到下一行 ｜ <b>E</b> 单独记录当前行 <code>end</code> ｜ 点击任意行可从该句前 0.5 秒试听。若浏览器因本地安全限制未自动加载音频，点“手动选 MP3”。
  </div>

  <div class="bar">
    <audio id="player" controls src="__AUDIO_SRC__"></audio>
    <span class="time-badge" id="nowTime">0.00s</span>
    <label style="cursor:pointer"><button type="button" onclick="document.getElementById('filePick').click()">手动选 MP3</button><input id="filePick" type="file" accept="audio/*" style="display:none"></label>
    <button class="primary" onclick="markStartAndNext()">打下当前行起点 (Enter)</button>
    <button onclick="markEndOnly()">打下当前行终点 (E)</button>
    <button class="cyan" onclick="downloadJSON()">导出 lyrics.json</button>
    <button class="cyan" onclick="downloadLRC()">导出 song.lrc</button>
  </div>

  <table>
    <thead>
      <tr>
        <th style="width:48px">#</th>
        <th style="width:155px">Start (s)</th>
        <th style="width:155px">End (s)</th>
        <th>歌词文本</th>
        <th style="width:92px">试听</th>
      </tr>
    </thead>
    <tbody id="tbody"></tbody>
  </table>
</div>

<script>
const rows = __INITIAL_ROWS__;
let cursor = 0;
const player = document.getElementById('player');
const nowTimeEl = document.getElementById('nowTime');
const tbody = document.getElementById('tbody');

document.getElementById('filePick').addEventListener('change', (e) => {
  const f = e.target.files[0];
  if (f) player.src = URL.createObjectURL(f);
});

function renderTable() {
  tbody.innerHTML = '';
  rows.forEach((r, i) => {
    const tr = document.createElement('tr');
    tr.dataset.idx = i;
    if (i === cursor) tr.classList.add('cursor');
    tr.onclick = () => { cursor = i; highlightCursor(); };
    tr.innerHTML = `
      <td>${i + 1}</td>
      <td>
        <input type="number" step="0.05" value="${r.start.toFixed(2)}" onchange="rows[${i}].start=parseFloat(this.value)||0">
        <button class="mini" onclick="event.stopPropagation();nudge(${i},'start',-0.05)">-</button>
        <button class="mini" onclick="event.stopPropagation();nudge(${i},'start',0.05)">+</button>
      </td>
      <td>
        <input type="number" step="0.05" value="${r.end.toFixed(2)}" onchange="rows[${i}].end=parseFloat(this.value)||0">
        <button class="mini" onclick="event.stopPropagation();nudge(${i},'end',-0.05)">-</button>
        <button class="mini" onclick="event.stopPropagation();nudge(${i},'end',0.05)">+</button>
      </td>
      <td><input type="text" value="${r.text.replace(/"/g, '&quot;')}" onchange="rows[${i}].text=this.value"></td>
      <td><button class="mini" onclick="event.stopPropagation();playLine(${i})">▶ 试听</button></td>
    `;
    tbody.appendChild(tr);
  });
}

function highlightCursor() {
  [...tbody.children].forEach((tr, i) => tr.classList.toggle('cursor', i === cursor));
}

function nudge(i, key, delta) {
  rows[i][key] = Math.max(0, +(rows[i][key] + delta).toFixed(2));
  renderTable();
}

function playLine(i) {
  cursor = i;
  player.currentTime = Math.max(0, rows[i].start - 0.35);
  player.play();
  highlightCursor();
}

function markStartAndNext() {
  const t = +(player.currentTime).toFixed(2);
  if (cursor > 0 && rows[cursor - 1].end <= rows[cursor - 1].start) {
    rows[cursor - 1].end = Math.max(rows[cursor - 1].start + 0.2, +(t - 0.05).toFixed(2));
  }
  rows[cursor].start = t;
  if (cursor < rows.length - 1) cursor++;
  renderTable();
}

function markEndOnly() {
  rows[cursor].end = +(player.currentTime).toFixed(2);
  renderTable();
}

function fmtLrc(sec) {
  const m = Math.floor(sec / 60);
  const s = (sec - m * 60).toFixed(2).padStart(5, '0');
  return `[${String(m).padStart(2, '0')}:${s}]`;
}

function downloadBlob(name, content, mime) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], { type: mime }));
  a.download = name;
  a.click();
}

function downloadJSON() {
  const out = rows.map((r, i) => ({ index: i + 1, start: +r.start.toFixed(2), end: +r.end.toFixed(2), text: r.text }));
  downloadBlob('lyrics.json', JSON.stringify(out, null, 2), 'application/json');
}

function downloadLRC() {
  const out = rows.map(r => `${fmtLrc(r.start)}${r.text}`).join('\n');
  downloadBlob('song.lrc', out, 'text/plain;charset=utf-8');
}

document.addEventListener('keydown', (e) => {
  if (['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
  if (e.code === 'Space') { e.preventDefault(); player.paused ? player.play() : player.pause(); }
  else if (e.code === 'Enter') { e.preventDefault(); markStartAndNext(); }
  else if (e.key.toLowerCase() === 'e') { e.preventDefault(); markEndOnly(); }
});

function tick() {
  const t = player.currentTime || 0;
  nowTimeEl.textContent = t.toFixed(2) + 's';
  [...tbody.children].forEach((tr, i) => {
    const r = rows[i];
    tr.classList.toggle('active', t >= r.start && t <= (r.end > r.start ? r.end : r.start + 2.5));
  });
  requestAnimationFrame(tick);
}

renderTable();
requestAnimationFrame(tick);
</script>
</body>
</html>
"""


def load_initial_rows(lyrics_path: Path, existing_json: Path | None) -> list[dict]:
    if existing_json and existing_json.exists():
        data = json.loads(existing_json.read_text(encoding="utf-8"))
        return [
            {"start": float(r.get("start", 0)), "end": float(r.get("end", 0)), "text": str(r.get("text", ""))}
            for r in data
        ]
    lines = [ln.strip() for ln in lyrics_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return [{"start": 0.0, "end": 0.0, "text": ln} for ln in lines]


def main() -> None:
    parser = argparse.ArgumentParser(description="生成本地网页歌词打轴与校对器")
    parser.add_argument("--audio", required=True, help="音频文件路径")
    parser.add_argument("--lyrics", required=True, help="纯文本歌词路径 (一行一句)")
    parser.add_argument("--existing-json", default=None, help="可选：已有初版 lyrics.json 用于微调")
    parser.add_argument("--out", required=True, help="输出 HTML 文件路径")
    args = parser.parse_args()

    audio_path = Path(args.audio).resolve()
    lyrics_path = Path(args.lyrics).resolve()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        rel_audio = audio_path.relative_to(out_path.parent).as_posix()
    except ValueError:
        rel_audio = audio_path.as_uri()

    rows = load_initial_rows(lyrics_path, Path(args.existing_json) if args.existing_json else None)
    html = (
        HTML_TEMPLATE
        .replace("__AUDIO_SRC__", rel_audio)
        .replace("__INITIAL_ROWS__", json.dumps(rows, ensure_ascii=False))
    )
    out_path.write_text(html, encoding="utf-8")
    print(f"OK! 已生成歌词打轴器: {out_path} ({len(rows)} 句)")


if __name__ == "__main__":
    main()
