#!/usr/bin/env python3
"""lyrics_to_js.py — 把 lyrics.json 转成 src/lyrics_data.js (bukuishini-Music-MV)

原因：双击 studio.html 走 file:// 协议时，fetch('lyrics.json') 会被浏览器 CORS 拦截。
转成 `window.__LYRICS = [...]` 后用 <script src="src/lyrics_data.js"> 引入即可零服务器预览。

用法:
  python lyrics_to_js.py --json lyrics.json --out src/lyrics_data.js
每次修改 lyrics.json（打轴微调、改错字）后重新运行一次。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="lyrics.json -> src/lyrics_data.js")
    parser.add_argument("--json", required=True, help="lyrics.json 路径")
    parser.add_argument("--out", required=True, help="输出 JS 路径，如 src/lyrics_data.js")
    args = parser.parse_args()

    src = Path(args.json).resolve()
    out = Path(args.out).resolve()
    data = json.loads(src.read_text(encoding="utf-8"))

    rows = []
    for i, r in enumerate(data, 1):
        start, end = float(r["start"]), float(r["end"])
        if end <= start:
            raise SystemExit(f"第 {i} 句 end({end}) <= start({start})，请先修正 lyrics.json")
        rows.append({
            "index": int(r.get("index", i)),
            "start": round(start, 2),
            "end": round(end, 2),
            "text": str(r["text"]),
            "accent": str(r.get("accent", "")),
        })

    out.parent.mkdir(parents=True, exist_ok=True)
    body = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows)
    out.write_text(
        "// 自动生成自 lyrics.json（勿手改，改 lyrics.json 后重新运行 lyrics_to_js.py）\n"
        f"window.__LYRICS = [\n{body}\n];\n",
        encoding="utf-8",
    )
    print(f"OK! {len(rows)} 句 -> {out}")


if __name__ == "__main__":
    main()
