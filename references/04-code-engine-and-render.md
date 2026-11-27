# 阶段 4b & 6：代码动画工程架构（`Frame = f(t)`）与 60fps 离线渲染

> 核心原则：**实时预览与离线渲染共用同一份纯函数渲染核**；按章节拆文件防止代码爆炸与上下文衰退。

---

## 一、三大渲染引擎选型指南

| 引擎方案 | 推荐场景 | 优势 | 依赖成本 |
|---|---|---|---|
| **HTML5 Canvas + 内联 SVG（默认首选）** | 绝大多数 2D 手绘/涂鸦/几何小人/粒子/说唱爆字 MV | **零 npm 安装、秒开 `studio.html`、原生支持粒子/光效/离屏缓存**，直接配合 `render_mv.py` 导出 60fps | **零下载**（本机 Chrome + Playwright 即可） |
| **Remotion + SVG** | 偏 React 组件化、需要多角色精细矢量 SVG 动画与时间轴剪辑感 | React 生态组件复用极爽，矢量放大无限清晰 | 需安装 `remotion` 及 Node 依赖（安装前必须征求用户同意） |
| **p5.js + p5.brush** | 水彩绘本、油画笔触、粉笔/蜡笔手绘质感 | 天然手绘笔触与纸张渗透质感，几乎看不出是代码画的 | 需加载 p5/p5.brush 脚本，WebGL 渲染速度略慢于纯 2D Canvas |

---

## 二、`Frame = f(t)` 纯函数铁律（防闪烁、防音画错位）

无论选哪种引擎，渲染主入口 `renderFrame(ctx, t, state)` 必须遵守 **5 条死规矩**：
1. **严禁增量状态**：禁止 `x += speed`、`alpha -= 0.01`、`particles.push(...)` 累积状态。所有坐标、缩放、透明度、粒子轨迹必须直接由当前时间 `t`（或段落内局部时间 `lt = t - chStart`）解析算出！
2. **严禁原生 `Math.random()`**：渲染路径里禁止调用 `Math.random()`，必须使用确定性哈希随机函数 `hash(seed)`（如 `sin(seed * 12.9898) * 43758.5453` 取小数），保证第 `N` 帧重渲 100 次像素完全一致。
3. **禁止依赖 `setTimeout` / `setInterval`**：所有动画时间源唯一来自外部传入的 `t`（实时预览时来自 `<audio>.currentTime`，离线渲染时来自 `frameIndex / fps`）。
4. **使用电影感缓动函数**：严禁生硬匀速直线移动，统一调用 `easeOutCubic`、`easeInOutQuart`、`easeOutBack`（弹性过冲，极适合 Q 版角色与爆字入场）。
5. **暴露标准渲染钩子**：预览页面必须挂载 `window.__renderAt(t)` 和 `window.__MV_META = { width, height, fps, duration }`，让 `make_contact_sheet.py` 和 `render_mv.py` 无缝接管。

---

## 三、防 AI 失忆的模块化工程目录

**严禁把整首歌塞进一个 2000 行的单文件！** 固定按以下结构拆分：

```text
<project>/
├── <原始音频>.mp3                # 只读，绝不改动
├── song.lrc                      # 标准 LRC 歌词
├── lyrics.json                   # 结构化起止时间歌词
├── PIPELINE_STATE.md             # 当前阶段与已验收章节
├── STYLE_DNA.md                  # 锁定方案、配色、字体、安全区
├── STORYBOARD.md                 # 鼓点优先分镜脚本
├── analysis/
│   ├── music_metrics.json        # BPM/每拍/能量/鼓停/卡点
│   ├── energy_curve.png          # 全频+低频双曲线图
│   └── 音乐分析.md
├── src/
│   ├── engine.js                 # 缓动、确定性随机、beatTools、章节调度器
│   ├── palette.js                # 段落配色插值
│   ├── components/               # 主角组件（三视图/6表情/6动作/待机微动作）
│   ├── props/                    # 舞台背景、情绪符号、纸纹层、歌词条、大特效
│   └── ch/                       # 按段落拆分，每次只改出问题的那一章！
│       ├── c01_intro.js
│       ├── c02_verse1.js
│       └── ...
├── studio.html                   # 浏览器实时预览壳（空格播放/拖动/跳章）
├── review/                       # 样式对比图、角色三视图、道具表、1fps Contact Sheet
└── dist/                         # 最终 1080P 60fps MP4（带音乐预览版 + 无音乐发布版）
```

---

## 四、分段生产与 60fps 离线导出流程

1. **分段写、分段审**：每写完 1 个章节 `src/ch/cNN_*.js`，立即截取该段 3~5 张关键帧或在 `studio.html` 试看，确认无误再写下一章。
2. **先试渲 5 秒**：全片定稿并通过 Contact Sheet 后，先跑：
   ```bash
   python "<skill_dir>/scripts/render_mv.py" --html studio.html --audio "<song.mp3>" --out dist --start 0 --end 5 --fps 60
   ```
   确认分辨率、中文字体、音频同步无误，再跑全片！
3. **断点续渲与局部重渲**：
   - 全片渲染将帧 PNG 缓存到 `dist/frames/`，中断后加 `--resume` 自动跳过已渲染帧；
   - 若仅修改了第 12–18 秒，只需加 `--start 12 --end 18 --force` 覆写那 360 帧，再重新封装 MP4，几秒钟搞定。
