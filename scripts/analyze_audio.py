#!/usr/bin/env python3
"""analyze_audio.py — 零下载音频测量与双能量曲线绘图脚本 (bukuishini-Music-MV)

利用本机 Chrome/Edge 的 Web Audio API 解码 MP3/WAV 为 PCM 波形，无需安装 librosa/ffmpeg/matplotlib：
1. 测量精确 BPM（含半速/双倍速参考）、每一拍、每小节第一拍时间
2. 每 0.5 秒计算全频 RMS + 低频底鼓 (<150Hz) 能量，并绘成 1920x1080 双曲线折线图 PNG
3. 自动检测“鼓停 (Beat Stop)”与“鼓回来 (Beat Return)”区间
4. 提取全曲 Top 15-20 个最强鼓点/重音卡点
5. 生成 music_metrics.json、energy_curve.png 与《音乐分析_初稿.md》（明确区分算出来的 vs 待听验的）
"""

from __future__ import annotations

import argparse
import base64
import json
import os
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


JS_ANALYZER = r"""
async ({ mp3Base64, title }) => {
  const binStr = atob(mp3Base64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);

  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const ctx = new AudioCtx();
  const audioBuf = await ctx.decodeAudioData(bytes.buffer);

  const sr = audioBuf.sampleRate;
  const duration = audioBuf.duration;
  const n = audioBuf.length;
  const chCount = audioBuf.numberOfChannels;

  const mono = new Float32Array(n);
  for (let c = 0; c < chCount; c++) {
    const ch = audioBuf.getChannelData(c);
    for (let i = 0; i < n; i++) mono[i] += ch[i] / chCount;
  }

  function biquadFilter(input, type, f0, Q = 0.7071) {
    const w0 = 2 * Math.PI * f0 / sr;
    const cosw0 = Math.cos(w0);
    const sinw0 = Math.sin(w0);
    const alpha = sinw0 / (2 * Q);
    let b0, b1, b2, a0, a1, a2;
    if (type === 'lowpass') {
      b0 = (1 - cosw0) / 2; b1 = 1 - cosw0; b2 = (1 - cosw0) / 2;
      a0 = 1 + alpha; a1 = -2 * cosw0; a2 = 1 - alpha;
    } else if (type === 'highpass') {
      b0 = (1 + cosw0) / 2; b1 = -(1 + cosw0); b2 = (1 + cosw0) / 2;
      a0 = 1 + alpha; a1 = -2 * cosw0; a2 = 1 - alpha;
    } else {
      b0 = alpha; b1 = 0; b2 = -alpha;
      a0 = 1 + alpha; a1 = -2 * cosw0; a2 = 1 - alpha;
    }
    b0 /= a0; b1 /= a0; b2 /= a0; a1 /= a0; a2 /= a0;
    const out = new Float32Array(input.length);
    let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    for (let i = 0; i < input.length; i++) {
      const x0 = input[i];
      const y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
      out[i] = y0;
      x2 = x1; x1 = x0; y2 = y1; y1 = y0;
    }
    return out;
  }

  const subBass = biquadFilter(mono, 'lowpass', 150, 0.7071);
  const vocalBand = biquadFilter(mono, 'bandpass', 1100, 0.8);
  const hiBand = biquadFilter(mono, 'highpass', 3500, 0.7071);

  // 1) 0.5s full-band + sub-bass RMS energy
  const halfSamples = Math.round(sr * 0.5);
  const numHalf = Math.ceil(n / halfSamples);
  const energy05 = [];
  let maxFull = 1e-9, maxSub = 1e-9;
  for (let i = 0; i < numHalf; i++) {
    const s = i * halfSamples;
    const e = Math.min(n, s + halfSamples);
    let sumSq = 0, subSq = 0, vocSq = 0;
    for (let j = s; j < e; j++) {
      sumSq += mono[j] * mono[j];
      subSq += subBass[j] * subBass[j];
      vocSq += vocalBand[j] * vocalBand[j];
    }
    const len = Math.max(1, e - s);
    const rms = Math.sqrt(sumSq / len);
    const subRms = Math.sqrt(subSq / len);
    const vocRms = Math.sqrt(vocSq / len);
    if (rms > maxFull) maxFull = rms;
    if (subRms > maxSub) maxSub = subRms;
    energy05.push({
      index: i,
      start: +(i * 0.5).toFixed(2),
      end: +Math.min(duration, (i + 1) * 0.5).toFixed(2),
      mid: +Math.min(duration, i * 0.5 + 0.25).toFixed(2),
      rms: +rms.toFixed(6),
      dbfs: +(20 * Math.log10(Math.max(rms, 1e-7))).toFixed(2),
      subRms: +subRms.toFixed(6),
      vocRms: +vocRms.toFixed(6),
    });
  }
  for (const item of energy05) {
    item.norm = +(item.rms / maxFull * 100).toFixed(1);
    item.subNorm = +(item.subRms / maxSub * 100).toFixed(1);
  }

  // 2) 10ms onset envelope for BPM, beats, beat stops & top hits
  const hopSec = 0.01;
  const hop = Math.round(sr * hopSec);
  const win = Math.round(sr * 0.025);
  const nFrames = Math.max(1, Math.floor((n - win) / hop));
  const fullEnv = new Float32Array(nFrames);
  const subEnv = new Float32Array(nFrames);
  const hiEnv = new Float32Array(nFrames);
  for (let f = 0; f < nFrames; f++) {
    const s = f * hop;
    let a = 0, b = 0, d = 0;
    for (let j = s; j < s + win; j++) {
      a += mono[j] * mono[j];
      b += subBass[j] * subBass[j];
      d += hiBand[j] * hiBand[j];
    }
    fullEnv[f] = Math.sqrt(a / win);
    subEnv[f] = Math.sqrt(b / win);
    hiEnv[f] = Math.sqrt(d / win);
  }

  const onset = new Float32Array(nFrames);
  const kickOnset = new Float32Array(nFrames);
  const C = 30.0;
  for (let f = 1; f < nFrames; f++) {
    const dFull = Math.max(0, Math.log1p(C * fullEnv[f]) - Math.log1p(C * fullEnv[f - 1]));
    const dSub = Math.max(0, Math.log1p(C * 2.5 * subEnv[f]) - Math.log1p(C * 2.5 * subEnv[f - 1]));
    const dHi = Math.max(0, Math.log1p(C * 2.0 * hiEnv[f]) - Math.log1p(C * 2.0 * hiEnv[f - 1]));
    onset[f] = dSub * 2.2 + dFull * 1.0 + dHi * 0.7;
    kickOnset[f] = dSub * 2.5 + dFull * 0.6;
  }
  let maxOnset = 1e-9;
  for (let f = 0; f < nFrames; f++) if (onset[f] > maxOnset) maxOnset = onset[f];
  for (let f = 0; f < nFrames; f++) onset[f] /= maxOnset;

  const acScores = [];
  for (let bpm = 65; bpm <= 175; bpm += 0.5) {
    const lag = Math.round((60.0 / bpm) / hopSec);
    if (lag >= nFrames) continue;
    let acc = 0, cnt = 0;
    for (let f = 0; f < nFrames - lag; f++) { acc += onset[f] * onset[f + lag]; cnt++; }
    const lag2 = lag * 2;
    let acc2 = 0, cnt2 = 0;
    for (let f = 0; f < nFrames - lag2; f++) { acc2 += onset[f] * onset[f + lag2]; cnt2++; }
    acScores.push({
      bpm: +bpm.toFixed(1),
      score: (acc / Math.max(1, cnt)) + 0.6 * (acc2 / Math.max(1, cnt2)),
    });
  }
  acScores.sort((a, b) => b.score - a.score);

  function evalBpmPhase(bpm) {
    const period = 60.0 / bpm;
    let bestScore = -1, bestPhase = 0;
    for (let phase = 0; phase < period; phase += 0.005) {
      let s = 0, cnt = 0;
      for (let t = phase; t < duration; t += period) {
        const idx = Math.round(t / hopSec);
        let localMax = 0;
        for (let k = Math.max(0, idx - 2); k <= Math.min(nFrames - 1, idx + 2); k++) {
          if (onset[k] > localMax) localMax = onset[k];
        }
        s += localMax; cnt++;
      }
      const avg = s / Math.max(1, cnt);
      if (avg > bestScore) { bestScore = avg; bestPhase = phase; }
    }
    return { bpm: +bpm.toFixed(2), phase: +bestPhase.toFixed(3), score: +bestScore.toFixed(4) };
  }

  const checked = new Set();
  let bestGrid = { bpm: 120, phase: 0, score: -1 };
  for (const c of acScores.slice(0, 6)) {
    const base = Math.round(c.bpm);
    for (let b = base - 1.5; b <= base + 1.5; b += 0.1) {
      const k = b.toFixed(1);
      if (checked.has(k)) continue;
      checked.add(k);
      const r = evalBpmPhase(+k);
      if (r.score > bestGrid.score) bestGrid = r;
    }
  }
  const halfCheck = bestGrid.bpm / 2 >= 60 ? evalBpmPhase(bestGrid.bpm / 2) : null;
  const doubleCheck = bestGrid.bpm * 2 <= 190 ? evalBpmPhase(bestGrid.bpm * 2) : null;

  const period = 60.0 / bestGrid.bpm;
  const beats = [];
  for (let k = 0; ; k++) {
    const t = bestGrid.phase + k * period;
    if (t > duration) break;
    const idx = Math.round(t / hopSec);
    let strength = 0, subStr = 0;
    for (let j = Math.max(0, idx - 3); j <= Math.min(nFrames - 1, idx + 3); j++) {
      if (onset[j] > strength) strength = onset[j];
      if (subEnv[j] > subStr) subStr = subEnv[j];
    }
    beats.push({
      beatIndex: k + 1,
      time: +t.toFixed(3),
      strength: +strength.toFixed(3),
      subEnergy: +subStr.toFixed(4),
    });
  }

  const barScores = [0, 0, 0, 0];
  for (let i = 0; i < beats.length; i++) {
    barScores[i % 4] += beats[i].strength * 0.6 + beats[i].subEnergy * 1.5;
  }
  let bestBarPhase = 0;
  for (let p = 1; p < 4; p++) if (barScores[p] > barScores[bestBarPhase]) bestBarPhase = p;
  const downbeats = [];
  let barNum = 1;
  for (let i = bestBarPhase; i < beats.length; i += 4) {
    downbeats.push({ bar: barNum++, beatIndex: beats[i].beatIndex, time: beats[i].time });
  }

  // 3) Beat Stops (鼓停) & Beat Returns (鼓回来)
  const smoothSub = new Float32Array(nFrames);
  const sw = 12;
  for (let f = 0; f < nFrames; f++) {
    let s = 0, c = 0;
    for (let j = Math.max(0, f - sw); j <= Math.min(nFrames - 1, f + sw); j++) {
      s += subEnv[j]; c++;
    }
    smoothSub[f] = s / c;
  }
  const sortedSub = Array.from(smoothSub).sort((a, b) => a - b);
  const medianSub = sortedSub[Math.floor(sortedSub.length * 0.5)] || 1e-6;
  const stopThresh = medianSub * 0.42;

  const beatStops = [];
  let inStop = false, stopStart = 0, minVal = 999;
  for (let f = 0; f < nFrames; f++) {
    if (smoothSub[f] < stopThresh) {
      if (!inStop) { inStop = true; stopStart = f; minVal = smoothSub[f]; }
      else if (smoothSub[f] < minVal) minVal = smoothSub[f];
    } else if (inStop) {
      const dur = (f - stopStart) * hopSec;
      if (dur >= 0.22) {
        let reIdx = f, reMax = 0;
        for (let j = f; j < Math.min(nFrames, f + 45); j++) {
          if (kickOnset[j] > reMax) { reMax = kickOnset[j]; reIdx = j; }
        }
        beatStops.push({
          start: +(stopStart * hopSec).toFixed(2),
          end: +(f * hopSec).toFixed(2),
          duration: +dur.toFixed(2),
          minSubRatio: +(minVal / medianSub).toFixed(2),
          returnTime: +(reIdx * hopSec).toFixed(2),
          returnStrength: +reMax.toFixed(3),
        });
      }
      inStop = false;
    }
  }

  // 4) Top 18 strongest hits (min spacing proportional to duration)
  const minGap = Math.max(1.0, Math.min(2.5, duration / 28));
  const rawPeaks = [];
  for (let f = 3; f < nFrames - 3; f++) {
    if (onset[f] > onset[f - 1] && onset[f] >= onset[f + 1] && onset[f] > 0.35) {
      let isMax = true;
      for (let j = Math.max(0, f - 8); j <= Math.min(nFrames - 1, f + 8); j++) {
        if (onset[j] > onset[f]) { isMax = false; break; }
      }
      if (isMax) {
        rawPeaks.push({
          time: +(f * hopSec).toFixed(2),
          onset: +onset[f].toFixed(3),
          kick: +kickOnset[f].toFixed(3),
        });
      }
    }
  }
  rawPeaks.sort((a, b) => (b.onset + b.kick * 0.5) - (a.onset + a.kick * 0.5));
  const topHits = [];
  for (const p of rawPeaks) {
    if (topHits.every(h => Math.abs(h.time - p.time) >= minGap)) {
      topHits.push(p);
      if (topHits.length >= 18) break;
    }
  }
  topHits.sort((a, b) => a.time - b.time);

  // Loudest / Quietest 0.5s windows (grouped into top 3 loudest & 3 quietest)
  const byLoud = [...energy05].sort((a, b) => b.norm - a.norm).slice(0, 5);
  const byQuiet = [...energy05].sort((a, b) => a.norm - b.norm).slice(0, 5);

  // 5) Draw 1920x1080 dual-curve Energy PNG right on Canvas
  const W = 1920, H = 1080;
  const canvas = document.createElement('canvas');
  canvas.width = W; canvas.height = H;
  const g = canvas.getContext('2d');

  // Dark studio background
  const bg = g.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, '#0f1220');
  bg.addColorStop(1, '#171b2e');
  g.fillStyle = bg;
  g.fillRect(0, 0, W, H);

  const padL = 110, padR = 70, padT = 140, padB = 140;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const xOf = t => padL + (t / duration) * plotW;
  const yOf = pct => padT + plotH * (1 - pct / 100);

  // Grid
  g.strokeStyle = 'rgba(255,255,255,0.08)';
  g.lineWidth = 1;
  g.font = '20px "Microsoft YaHei", "PingFang SC", sans-serif';
  g.fillStyle = '#9aa4c4';
  for (let p = 0; p <= 100; p += 20) {
    const y = yOf(p);
    g.beginPath(); g.moveTo(padL, y); g.lineTo(W - padR, y); g.stroke();
    g.textAlign = 'right';
    g.fillText(p + '%', padL - 16, y + 7);
  }
  const tickStep = duration > 180 ? 20 : duration > 90 ? 10 : 5;
  for (let t = 0; t <= duration; t += tickStep) {
    const x = xOf(t);
    g.beginPath(); g.moveTo(x, padT); g.lineTo(x, H - padB); g.stroke();
    g.textAlign = 'center';
    g.fillText(t + 's', x, H - padB + 34);
  }

  // Beat stop shaded bands (鼓停)
  for (const bs of beatStops) {
    const x1 = xOf(bs.start), x2 = xOf(bs.end);
    g.fillStyle = 'rgba(56, 189, 248, 0.16)';
    g.fillRect(x1, padT, Math.max(3, x2 - x1), plotH);
    g.strokeStyle = 'rgba(56, 189, 248, 0.55)';
    g.beginPath(); g.moveTo(xOf(bs.returnTime), padT); g.lineTo(xOf(bs.returnTime), H - padB); g.stroke();
  }

  // Downbeat subtle ticks at top
  g.strokeStyle = 'rgba(250, 204, 21, 0.25)';
  for (const db of downbeats) {
    const x = xOf(db.time);
    g.beginPath(); g.moveTo(x, padT); g.lineTo(x, padT + 14); g.stroke();
  }

  // Sub-bass curve (<150Hz)
  g.beginPath();
  energy05.forEach((pt, idx) => {
    const x = xOf(pt.mid), y = yOf(pt.subNorm);
    if (idx === 0) g.moveTo(x, y); else g.lineTo(x, y);
  });
  g.strokeStyle = '#38bdf8';
  g.lineWidth = 3;
  g.stroke();

  // Full-band RMS area + curve
  g.beginPath();
  energy05.forEach((pt, idx) => {
    const x = xOf(pt.mid), y = yOf(pt.norm);
    if (idx === 0) g.moveTo(x, y); else g.lineTo(x, y);
  });
  g.strokeStyle = '#fb7185';
  g.lineWidth = 4;
  g.stroke();

  // Top hit dots along full-band curve
  for (const h of topHits) {
    const idx = Math.min(energy05.length - 1, Math.floor(h.time / 0.5));
    const x = xOf(h.time);
    const y = yOf(energy05[idx]?.norm ?? 50);
    g.fillStyle = '#facc15';
    g.beginPath(); g.arc(x, y, 6, 0, Math.PI * 2); g.fill();
  }

  // Header & Legend
  g.textAlign = 'left';
  g.fillStyle = '#f8fafc';
  g.font = 'bold 38px "Microsoft YaHei", "PingFang SC", sans-serif';
  g.fillText(`音乐能量曲线图 — ${title}`, padL, 62);
  g.fillStyle = '#cbd5e1';
  g.font = '22px "Microsoft YaHei", "PingFang SC", sans-serif';
  g.fillText(
    `时长: ${duration.toFixed(2)}s  |  主测 BPM: ${bestGrid.bpm}  |  小节数: ${downbeats.length}  |  检测鼓停: ${beatStops.length} 处  |  强卡点: ${topHits.length} 个`,
    padL, 102
  );

  // Legend row
  const ly = H - 56;
  const legendItems = [
    ['#fb7185', '全频 RMS 音量 (每0.5s)'],
    ['#38bdf8', '低频底鼓 <150Hz (捕捉鼓停/鼓回来)'],
    ['rgba(56,189,248,0.45)', '浅蓝阴影 = 鼓停区间'],
    ['#facc15', '黄点 = Top 强卡点'],
  ];
  let lx = padL;
  g.font = '22px "Microsoft YaHei", "PingFang SC", sans-serif';
  for (const [color, label] of legendItems) {
    g.fillStyle = color;
    g.fillRect(lx, ly - 16, 26, 14);
    g.fillStyle = '#e2e8f0';
    g.fillText(label, lx + 34, ly - 2);
    lx += g.measureText(label).width + 82;
  }

  const pngDataUrl = canvas.toDataURL('image/png');
  await ctx.close();

  return {
    sampleRate: sr,
    channels: chCount,
    duration: +duration.toFixed(3),
    bestGrid,
    halfCheck,
    doubleCheck,
    bestBarPhase,
    beats,
    downbeats,
    beatStops,
    topHits,
    loudestWindows: byLoud,
    quietestWindows: byQuiet,
    energy05,
    pngBase64: pngDataUrl.split(',')[1],
  };
}
"""


def write_markdown_report(out_md: Path, audio_name: str, m: dict) -> None:
    half_str = f"{m['halfCheck']['bpm']} BPM" if m.get("halfCheck") else "无"
    double_str = f"{m['doubleCheck']['bpm']} BPM" if m.get("doubleCheck") else "无"
    lines = [
        f"# 《音乐分析》初稿 — {audio_name}",
        "",
        "## 一、核心指标概览（✅ 程序算出来的）",
        f"- **音频时长**：`{m['duration']:.3f}s`（采样率 `{m['sampleRate']}Hz`，`{m['channels']}` 声道）",
        f"- **主测 BPM**：`{m['bestGrid']['bpm']}`（首拍相位 `{m['bestGrid']['phase']}s`；半速参考：`{half_str}`，双倍速参考：`{double_str}`）",
        f"- **总拍数 / 小节数**：`{len(m['beats'])}` 拍 / `{len(m['downbeats'])}` 小节（每小节 4 拍）",
        "- **能量曲线图**：见同目录 `energy_curve.png`（红线=全频音量，蓝线=低频底鼓 `<150Hz`，浅蓝阴影=鼓停）",
        "",
        "### 最响的 0.5s 片段（Top 5）",
    ]
    for w in m["loudestWindows"]:
        lines.append(f"- `{w['start']:.1f}s – {w['end']:.1f}s`：相对音量 `{w['norm']}%`（`{w['dbfs']} dBFS`，低频 `{w['subNorm']}%`）")
    lines.append("\n### 最安静的 0.5s 片段（Top 5）")
    for w in m["quietestWindows"]:
        lines.append(f"- `{w['start']:.1f}s – {w['end']:.1f}s`：相对音量 `{w['norm']}%`（`{w['dbfs']} dBFS`，低频 `{w['subNorm']}%`）")

    lines.append("\n## 二、鼓停与鼓回来检测（✅ 程序算出来的）")
    if m["beatStops"]:
        lines.append("| 编号 | 鼓停区间 | 持续 | 低频骤降比 | 鼓回来强拍 |")
        lines.append("|---|---|---|---|---|")
        for i, bs in enumerate(m["beatStops"], 1):
            lines.append(
                f"| S{i:02d} | `{bs['start']:.2f}s – {bs['end']:.2f}s` | `{bs['duration']:.2f}s` | `{bs['minSubRatio']}` | **`{bs['returnTime']:.2f}s`** |"
            )
    else:
        lines.append("- 未检测到显著低频鼓停（若全曲偏抒情轻鼓，请结合听感补充）。")

    lines.append("\n## 三、Top 强卡点表（✅ 程序算出来的）")
    lines.append("| 编号 | 秒数 | 瞬态强度 | 底鼓冲击 | 建议视觉动作（❓ 待结合听感微调） |")
    lines.append("|---|---|---|---|---|")
    for i, h in enumerate(m["topHits"], 1):
        lines.append(f"| H{i:02d} | `{h['time']:.2f}s` | `{h['onset']}` | `{h['kick']}` | 切镜 / 弹跳 / 爆字 |")

    lines.append("\n## 四、每小节第一拍（Downbeats）")
    db_text = "、".join(f"B{d['bar']}=`{d['time']:.2f}s`" for d in m["downbeats"])
    lines.append(db_text or "无")

    lines.extend([
        "",
        "---",
        "## 五、诚实边界说明（哪些算出来的 vs 哪些需你听验）",
        "- **✅ 程序客观算出来的**：音频时长、主测 BPM 与节拍网格、每 0.5 秒全频与低频能量值、鼓停与鼓回来时间、Top 强卡点秒数。",
        "- **❓ 需你听一遍确认的**：",
        "  1. 实际体感拍速是主测 BPM 还是半速/双倍速（Trap 说唱常见体感为半速）。",
        "  2. 第一小节第一拍（Downbeat）的起始落点是否与歌曲第一句重音完全一致。",
        "  3. 段落划分（前奏/主歌/副歌或 Flow 变速段）与每句歌词精确起止时间（若尚未提供 LRC）。",
    ])
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="零下载音频测量与双曲线绘图脚本")
    parser.add_argument("--audio", required=True, help="音频文件路径 (MP3/WAV)")
    parser.add_argument("--out", required=True, help="输出目录 (如 analysis/)")
    parser.add_argument("--chrome", default=None, help="可选：Chrome/Edge 可执行文件路径")
    args = parser.parse_args()

    audio_path = Path(args.audio).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    browser_exe = find_browser(args.chrome)
    if not browser_exe:
        raise SystemExit("未找到本机 Chrome 或 Edge，请通过 --chrome 指定路径。")

    mp3_b64 = base64.b64encode(audio_path.read_bytes()).decode("ascii")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_exe, headless=True)
        page = browser.new_page()
        page.set_content("<!doctype html><html><body></body></html>")
        res = page.evaluate(JS_ANALYZER, {"mp3Base64": mp3_b64, "title": audio_path.stem})
        browser.close()

    png_bytes = base64.b64decode(res.pop("pngBase64"))
    (out_dir / "energy_curve.png").write_bytes(png_bytes)
    (out_dir / "music_metrics.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_markdown_report(out_dir / "音乐分析_初稿.md", audio_path.name, res)
    print(f"OK! 已输出至: {out_dir}")
    print(f"  - music_metrics.json (BPM={res['bestGrid']['bpm']}, duration={res['duration']}s)")
    print(f"  - energy_curve.png")
    print(f"  - 音乐分析_初稿.md")


if __name__ == "__main__":
    main()
