# bukuishini-Music-MV

一套**代码驱动 2D 动画歌词 MV** 的 AI Agent Skill（`SKILL.md` + 方法论参考卡 + 确定性 Python 脚本 + 预览模板）。

不依赖抽卡式 AI 视频生成模型，而是用纯代码（HTML5 Canvas + SVG / Remotion + SVG / p5.js）以 `Frame = f(t)` 纯函数绘制每一帧，输出 **1080P 60fps、风格全程统一、角色不崩、精准踩鼓点、支持无声版换正版曲库避版权** 的 2D 动画歌词 MV。

## 核心特点

- **6 阶段 + 4 道人工门禁**：测拍与听感分离 → 3 套视觉方案样图盲选 → 主角三视图/待机微动作 + 道具表验收 → 鼓点优先模块化编写 → 每秒 1 帧全片 Contact Sheet 查穿帮 → 60fps 双版 MP4 导出。
- **零额外依赖测拍**：内置 `scripts/analyze_audio.py` 直接用本机 Chrome/Edge Web Audio API 解码 MP3，输出精确 BPM、小节线、全频 + 低频 `<150Hz` 双能量曲线图 PNG、鼓停/鼓回来检测与卡点表。
- **网页歌词打轴与免服务器预览**：内置 `scripts/lyric_align_ui.py` 与 `scripts/lyrics_to_js.py`，支持本地双击 `studio.html` 边听歌边实时预览 60fps 动画。
- **4 进程并发 60fps 渲染 + 双版交付**：内置 `scripts/render_mv.py --workers 4 --resume` 支持断点续渲与局部秒数返修，默认同时输出 **带音乐预览版.mp4** 和 **无音乐发布版.mp4**（供剪映换正版曲库避版权）。
- **实战避坑与真人 Q 版/客串规范**：内置 `references/06-pitfalls-and-cases.md` 与 `Cameos.js` 客串角色组件规范。

## 目录结构

```text
bukuishini-Music-MV/
├── SKILL.md                              # 核心入口：触发词 + 6阶段带门禁主工作流 + 红线
├── references/
│   ├── 01-music-analysis-and-notes.md    # 歌词对齐、双曲线测拍、曲风适配与《听感笔记》
│   ├── 02-visual-style-and-cast.md       # 3方案样图、主角三视图、真人Q版化与客串组件规范
│   ├── 03-props-and-storyboard.md        # 公共零件道具表、鼓点优先分镜与安全区
│   ├── 04-code-engine-and-render.md      # Frame=f(t)纯函数架构、章节拆分与60fps渲染
│   ├── 05-qa-and-publish.md              # 1fps Contact Sheet 查穿帮与版权安全发布
│   └── 06-pitfalls-and-cases.md          # 实战避坑卡与案例库
├── scripts/
│   ├── analyze_audio.py                  # 零下载音频测量 + 双能量曲线 PNG
│   ├── lyric_align_ui.py                 # 本地网页歌词打轴与时间微调器
│   ├── lyrics_to_js.py                   # lyrics.json -> src/lyrics_data.js (免CORS)
│   ├── make_contact_sheet.py             # 每秒 1 帧全片 Contact Sheet 拼图
│   └── render_mv.py                      # 60fps 并发/断点续渲 + 双版 MP4 封包
├── templates/
│   ├── listening-notes.md                # 《听感笔记》填空模板
│   └── studio-skeleton.html              # Frame=f(t) 实时预览壳骨架
└── evals/
    └── trigger-and-task-evals.json       # 触发与阶段任务评测集
```

## 快速安装

将本仓库放入你的 AI Agent 全局 Skill 目录（如 Antigravity 的自定义 Skill 目录、Claude Code 的 `~/.claude/skills/` 等）：

```bash
git clone https://github.com/Nuff5a1d/bukuishini-Music-MV.git
```

之后直接对你的 Agent 说：*“用 bukuishini-Music-MV 帮我把这首歌和歌词做成 1080P 60fps 代码动画 MV”* 即可触发完整工作流。

## 运行环境

- Python 3.10+ 与 `playwright`（调用本机已安装的 Chrome 或 Edge）
- 最终封包 MP4 时需要 `ffmpeg`（或 `pip install imageio-ffmpeg`）
