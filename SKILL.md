---
name: bukuishini-Music-MV
description: >-
  Code-driven 2D animated lyric music video (MV) production workflow combining
  human-in-the-loop director craft (beat/energy analysis, listening notes,
  3-option style boards, character turnaround & idle micro-motions, prop sheet,
  1fps contact-sheet QA, copyright-safe publishing) with deterministic
  Frame=f(t) engineering (HTML5 SVG/Canvas, Remotion+SVG, or p5.js/p5.brush,
  modular chapters, live studio preview, resumable 60fps headless rendering).
  Use when the user provides a song (MP3/WAV) and/or lyrics and asks to make a
  code-animated MV, 2D hand-drawn/illustration lyric video, beat-synced code
  animation, or music analysis for MV creation. Do NOT use for AI video-model
  prompting (Sora/Kling/Seedance/Muse — use muse-video-prompt-skill instead) or
  simple audio trimming alone.
metadata:
  version: "1.1.0"
  changelog: "1.1.0 — ROCKET-pg 实战回写：避坑卡与案例库、真人照片Q版化与客串组件规范、lyrics_to_js.py、render_mv.py --workers 并发渲染"
  distilled_from:
    - "Bilibili BV11uxg6TEXs (玩AI的阿正 - 从0-1用AI做音乐MV保姆级教程)"
    - "GitHub: Win-Hao/music-mv, lintsinghua/paint-mv-skills, tuzhechen2005/opus-video-skills, joeseesun/qiaomu-mtv-creator"
---

# bukuishini-Music-MV — 代码动画歌词 MV 实战工作流

用**纯代码绘制每一帧**（HTML5 SVG + Canvas / Remotion + SVG / p5.js），把一首歌做成 **1080P 60fps、风格全程统一、角色不崩、精准踩鼓点、零视频模型算力费** 的 2D 动画歌词 MV。

> **核心哲学**：把 **导演审美与验收门禁**（测拍与听感分离、3 方案选型、三视图与待机动作、道具表、每秒 1 帧拼图查穿帮、无声导出换正版曲）与 **确定性代码工程骨架**（`Frame = f(t)` 纯函数、鼓点优先切镜、按章节拆文件、`studio.html` 实时预览、断点续渲）合二为一。

---

## 适用边界

- ✅ **用本 Skill**：给一首歌做 2D 代码动画 MV、可爱/绘本/纸剧场/像素/涂鸦/动态排版歌词 MV、音乐节拍能量分析与分镜策划。
- ❌ **不用本 Skill**：调用 AI 视频生成模型（Muse / Seedance / Kling / Sora / Veo）抽卡生成写实视频（请走 `muse-video-prompt-skill`），或实拍素材混剪。

---

## 6 阶段主工作流（严守人工门禁，禁止一口气闷头写完）

执行前检查项目目录是否存在 `PIPELINE_STATE.md`；若存在则断点续跑，不从头重来。每完成一个阶段更新该文件，并在标注 **【门禁】** 处停下让用户确认后再推进。

**动手写代码前先扫一遍 `references/06-pitfalls-and-cases.md`**（Canvas 路径覆盖、帽檐遮眼、file:// 歌词加载、PowerShell `&&` 等实战坑）。每个门禁交付前，自己先把渲染图看一遍再给用户。

### 阶段 0：项目建档与安全承诺
1. 在目标歌曲目录下创建标准工程骨架：`analysis/`、`assets/`、`src/ch/`、`review/`、`dist/`。
2. **全程严禁修改原始音频文件**（只读原 MP3/WAV）。
3. **下载/安装红线**：任何需要下载的工具、Python/Node 包或模型，必须先向用户报明 **文件名/包名、来源、大小、用途**，获同意后再操作；优先使用本机零下载脚本。

### 阶段 1：时间与情绪分离（测拍 + 对齐 + 听感笔记）
> 详读 `references/01-music-analysis-and-notes.md`
1. **确定正确歌词**：优先采用用户提供的歌词文本，按实际演唱顺序排好（副歌唱几遍写几遍）。**严禁 AI 自编歌词，严禁直接把语音识别错字当字幕**。
2. **音乐客观测量**：运行 `scripts/analyze_audio.py`（零下载，利用本机 Chrome Web Audio API 解码 PCM）产出：
   - `analysis/music_metrics.json`（精确 BPM、每拍、每小节第一拍、0.5s 全频与低频能量、**鼓停与鼓回来**、Top 10–20 强卡点）
   - `analysis/energy_curve.png`（全频 + 低频底鼓 `<150Hz` 双能量折线图，标出最响/最安静段与鼓停区间）
   - `analysis/音乐分析.md`（**必须明确拆分“算法测得”与“推测待听验”两栏**）
3. **歌词精确打轴**：若无 `.lrc`，运行 `scripts/lyric_align_ui.py` 生成本地网页校对器（或经用户同意后用本地 Whisper 强制对齐），最终输出同目录 `song.lrc`、`lyrics.json`（每句含 `start`、`end`、`text`）与 `对齐报告.txt`。
4. **【门禁 1】《听感笔记》**：基于客观秒数，使用 `templates/listening-notes.md` 为用户生成针对本首歌的填空问卷（标注关键鼓停/炸开秒数），请用户填完核心感受、最想画的 3–5 句及**不想要的元素**后再进阶段 2。

### 阶段 2：视觉定调（3 方案 + 样图盲选）
> 详读 `references/02-visual-style-and-cast.md`
1. 先**不要直接写整支 MV**。根据《音乐分析》和《听感笔记》，产出 **3 个差异化视觉方案**（每案写清：一句话概念、简单几何拼装的主角、可复用的单一主舞台、按段落变化的色值表、质感层、副歌最高潮画面）。
2. 为 3 个方案各绘制 1 张静态代码样图（HTML/SVG/Canvas 截成 PNG 拼图展示）。
3. **【门禁 2】** 由用户选定 1 个方案（或融合微调）再锁定 `STYLE_DNA.md`。

### 阶段 3：角色组件三视图 + 公共零件道具表
> 详读 `references/02-visual-style-and-cast.md` 与 `references/03-props-and-storyboard.md`
1. **主角组件化**（若有角色）：
   - 先画**三视图**（正/侧/背横排，等高、脚踩同一基线、附身高刻度、记忆点位置一致）。
   - 至少 6 种表情（每张标明“用在第几句歌词”，脸型不变）+ 6 种基础姿势。
   - **必须内置待机微动作**（呼吸轻涨缩 + 每 ~3 秒眨眼 + 轻微晃动，禁止静止如贴纸）。
   - **单部件独立描边**（头/身/手/腿各自描边，严禁整体外发光/滤镜描边糊成一团）。
   - 封装成参数化复用组件（`emotion / pose / facing / scale / beatPulse`）。
   - 用户给真人照片时，先列 5–8 个穿搭记忆点逐条还原（见 `references/02-visual-style-and-cast.md` 第三节）。
2. **客串角色（可选）**：用户要求加入其他艺人/角色时，封装 `src/components/Cameos.js` 统一接口，只做正向 Q 版、不抢 C 位，先出 `review/cameos_sheet.png` 阵容表（见同文件第四节）。
3. **公共零件库与道具表**：集中完成舞台背景（天色随段落缓变）、情绪符号、全屏质感层、安全区歌词条（超长行自动缩字号）、节拍弹跳器、副歌大特效，拼成一张 **`review/props_sheet.png`（道具表）**。
4. **【门禁 3】** 将三视图（+ 客串阵容表）+ 道具表交用户验收通过，再开始写镜头。

### 阶段 4：鼓点优先分镜 + 模块化代码制作
> 详读 `references/03-props-and-storyboard.md` 与 `references/04-code-engine-and-render.md`
1. **编写 `STORYBOARD.md`**，遵守 **4 条分镜铁律**：
   - **鼓点优先**：切镜与视觉冲击死锁在鼓点 / 小节第一拍 / 鼓停恢复点，歌词贴在节拍骨架上，绝不“画面追着歌词漂”。
   - **字面直画**：能画出的词直接画出来（如“时差”= 半昼半夜、“万磁王”= 磁力线吸飞金属）。
   - **抽象转情绪**：画不出的抽象句用颜色、天气、构图张力、角色表情表达。
   - **一镜一事 + 副歌最大**：一个镜头只讲一件事；低能量处克制安静，副歌/最高能量处放全片最大视觉。
2. **严格按段落拆文件编写**（基于 `templates/studio-skeleton.html` + `src/ch/c01_*.js`...）：
   - 铁律：**`Frame = f(t)` 纯函数**（禁用 `setInterval`、逐帧累加状态、`Math.random()`；一切随机必须用确定性种子函数）。
   - **一段一段做，一段一段验收**：先做第 1 段并在 `studio.html` 预览或出小样图，确认无误再推进下一段，改错只动单章文件。
   - **歌词数据用 `<script>` 引入**：运行 `scripts/lyrics_to_js.py` 生成 `src/lyrics_data.js`，保证用户双击 `studio.html` 即可预览（`file://` 下 `fetch` 会被拦截）。每次改 `lyrics.json` 后重跑。

### 阶段 5：每秒 1 帧全片质检（Contact Sheet）与局部精修
> 详读 `references/05-qa-and-publish.md`
1. 运行 `scripts/make_contact_sheet.py`，直接驱动 `studio.html` 的 `window.__renderAt(t)` **每秒截 1 帧拼成全片巡检大图**（`review/contact_sheet_1fps.png`），耗时仅数秒，无需先渲全片。
2. 对照质检清单排查：字幕遮挡主角、元素跑出安全区、转场生硬、高潮不够炸、字体回退、闪烁撕裂。
3. **【门禁 4】** 展示 Contact Sheet 并列出发现的问题，按用户反馈只修改对应章节文件并局部复检。

### 阶段 6：60fps 确定性渲染与版权安全交付
> 详读 `references/04-code-engine-and-render.md` 与 `references/05-qa-and-publish.md`
1. 先试渲前 5 秒带音频短片（`--start 0 --end 5`）验证分辨率、编码、音画同步与中文字体。
2. 运行 `scripts/render_mv.py --workers 4 --resume` 执行 1080P 60fps 全量离线帧渲染（4 进程并发约提速 2.5 倍，自动复用试渲帧；支持 `--start X --end Y --force` 局部秒数重渲）。`dist/frames/` 保留，方便交付后秒级返修。
3. **默认输出双版本 MP4**（若需安装 `ffmpeg`，先报明来源与大小征得同意）：
   - `dist/<歌名>_MV_带音乐预览版.mp4`（本地复核/私藏）
   - `dist/<歌名>_MV_无音乐发布版.mp4`（导入剪映/平台曲库替换同一首正版音乐，避免版权下架）
4. 交付时提醒发布勾选 **“含 AI 生成内容”**。
5. **沉淀**：把本次新踩的坑和案例卡追加到 `references/06-pitfalls-and-cases.md`，通用的新组件/画风回写进本 Skill。

---

## 质量红线（违反任一条禁止交付）

1. **绝不凭空编造时间轴或歌词**：算法测得与 AI 推测必须白纸黑字分开标明。
2. **绝不修改原始音频文件**；**绝不未经同意私自下载软件或模型**。
3. **绝不跳过门禁一口气写完 3 分钟代码**：听感笔记、3 方案选型、角色/道具表、Contact Sheet 四个门禁缺一不可。
4. **绝不违反 `Frame = f(t)`**：严禁任何依赖帧率累加的物理/位置变量或非确定性 `Math.random()`。
5. **绝不把整支 MV 塞进单一巨型文件**：必须按段落拆分为独立章节模块（`src/ch/`）。
6. **绝不交付未经 Contact Sheet 肉眼检查的成片**；模型看不清的动态连贯性与听感细微卡拍必须明示交由用户终验。
7. **绝不擅改用户原稿**：疑似错字只列出来请用户确认。
8. **真人形象与客串只做正向 Q 版**：不丑化、不做负面联想，客串不抢主角 C 位。

---

## 配套工具与模板速查

| 文件 | 作用 |
|---|---|
| `scripts/analyze_audio.py` | 零下载音频测量（BPM、每拍、小节、0.5s 全频+低频能量曲线 PNG、鼓停/鼓回来、Top 卡点） |
| `scripts/lyric_align_ui.py` | 生成本地网页歌词打轴与微调器，一键导出标准 `song.lrc` 和 `lyrics.json` |
| `scripts/lyrics_to_js.py` | `lyrics.json` → `src/lyrics_data.js`，让 `studio.html` 双击即可加载歌词 |
| `scripts/make_contact_sheet.py` | 调用 `window.__renderAt(t)` 每秒截 1 帧并拼成全片巡检 Contact Sheet PNG |
| `scripts/render_mv.py` | 确定性 60fps 无头浏览器逐帧渲染（`--workers` 并发、`--resume` 断点续渲、局部重渲）+ FFmpeg 封包带声/无声双版 MP4 |
| `references/06-pitfalls-and-cases.md` | 实战避坑卡 + 案例库（ROCKET-pg 工程可作为下一支 MV 的代码起点） |
| `templates/listening-notes.md` | 《听感笔记》填空模板（含流行抒情 & 高燃说唱双变体） |
| `templates/studio-skeleton.html` | `Frame = f(t)` 实时预览壳（空格播放、进度拖动、节拍指示、标准离线渲染钩子） |
