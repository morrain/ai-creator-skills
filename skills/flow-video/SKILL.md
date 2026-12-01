---
name: flow-video
description: Google AI Flow 视频生成与单元级音画字幕固化技能。当使用 --engine flow 制作讲解视频时，负责生成 IP 定妆参考图、构建 FLOW_BRIEF.md 契约、调度 browser SubAgent 驱动 Google Flow 生成片段，并通过 FFmpeg 完成单单元时长对齐与 ASS 字幕烧录。
---

# Flow Video Skill (`flow-video`)

本技能是 `ai-creator-skills` 在默认 `flow` 引擎模式（`--engine flow`）下的核心原子技能，与 `workflow-video`（Step 3 & Step 4）协同工作，输出与 HyperFrames 完全一致的自包含单元成品 `unit_XX_<aspect>.mp4`，从而保持 Step 5 [`render_final_video.py`](../video-renderer/scripts/render_final_video.py) 100% 零改动。

---

## 核心设计原则

1. **1 单元 = 1 镜头 ($\le 10$ 秒)**：
   - Google Flow 底层模型支持离散整数秒档位（Veo 3.1 支持 **4 / 6 / 8 秒**；Gemini Omni Flash 支持 **4 / 6 / 8 / 10 秒**）。
   - 每个单元选择 $\ge A_i$（或最接近 $A_i$）的离散档位 $T_{tier} \in \{4, 6, 8, 10\}$，避免使用 `Extend` 导致画风漂移。
2. **Visual Ingredient 角色一致性**：
   - 先基于 `character_ip.md`（主题级 ➔ 项目级 ➔ 默认）调用 `generate_image` 生成固定 IP 定妆参考图 `./<slug>/assets/video/mascot_ref.png`，作为 Flow `Ingredients to Video` 的视觉锚点。
3. **默认单比例按需交付**：
   - 默认仅生成目标主比例（默认 `9:16`，或 `--aspect 16:9`），不在每单元后主动提示渲染第二比例，防止 Flow 配额翻倍消耗。
4. **单元级音画字幕固化 (Per-Unit Baking)**：
   - Flow 下载的 `unit_XX_raw.mp4` 为原生未对齐片段，必须调用 `scripts/compose_flow_unit.py` 将其对齐至 `public/audio.mp3` 的精确浮点时长 $A_i$、替换音轨并烧录单元局部 `subtitles.ass`，输出自包含的 `unit_XX_<aspect>.mp4`。

---

## 关联参考规范

- [`references/flow_prompt_guide.md`](references/flow_prompt_guide.md)：Google Flow (Veo / Omni Flash) 镜头 Prompt 编写与去文字噪点指南。
- [`references/flow_reviewer_standards.md`](references/flow_reviewer_standards.md)：`FLOW_BRIEF.md` 盲审与单元成品质检标准。

---

## 执行协议

### 阶段 A：构建 `mascot_ref.png` 与 `unit_XX/FLOW_BRIEF.md`（对应 Step 3）

1. **生成 IP 视觉参考资产**：若 `./<slug>/assets/video/mascot_ref.png` 尚不存在，读取 `character_ip.md` 的 `Master Visual Prompt`，调用 `generate_image` 生成纯白/浅色背景的正面+侧面动作定妆图并保存至 `./<slug>/assets/video/mascot_ref.png`。
2. **初始化单元目录与公共音频契约**：
   - 创建 `./<slug>/assets/video/unit_XX/public/`，拷贝 `audio.mp3`（来自 `audio/unit_XX.mp3`）与 `timestamps.json`（来自 `audio/timestamps.json`）。
3. **调度 `flow-brief-designer` 专家 SubAgent 编写与盲审 `FLOW_BRIEF.md`**：
   - 通过 `define_subagent`（`EnableWriteTools: true`）定义 Google Flow 提示词专家 `flow-brief-designer`，按每 4 单元为一个 Batch（或单专家顺序）传入 `video_script.json`、`visual_theme`、`mascot_ref.png` 特征及前序镜头衔接摘要，确保全片动作与景别连贯。
   - **双语富细节 `unit_XX/FLOW_BRIEF.md`**（严格对齐 `references/flow_prompt_guide.md` 模板）：
     - **YAML Frontmatter 元数据**：`unit_id`、`audio_duration` ($A_i$)、`flow_duration_tier` (`4s` / `6s` / `8s` / `10s`)、`aspect` (`9:16` 或 `16:9`)、`ingredient_ref` (`../mascot_ref.png`)、`visual_theme_ref`；
     - **`## 🔵 中文确认版分镜方案`**：包含对应口播、景别与运镜、继承自 `visual_theme` 的画风色调、**三幕时间轴动作编排（起 0s–3s / 承 3s–7s / 转合 7s–end）**及字幕安全区留白说明，供主编在配额卡点快速审阅；
     - **`## 🟢 英文生视频 Prompt (Google Flow Prompt)`**：严格遵循 `references/flow_prompt_guide.md` 的 **6 段式结构**（`[Style & Palette Lock]`、`[Shot & Spatial Layout]`、`[Subject & Ingredient Continuity]`、`[Multi-Beat Action & Metaphor]`、`[Camera & Motion]`、`[Audio & Text Guardrails]`），明确锁定 2D 浅色手绘质感与禁止 3D 写实、补全次级物理动效、预留底部字幕留白区并禁止出现百分比数字与对口型说话。
   - **静态盲审闭环**：`FLOW_BRIEF.md` 落盘后，自动串联 `blind-reviewer` 对照 `references/flow_reviewer_standards.md` 进行规范盲审，通过后再呈报主编过配额卡点。

### 阶段 B：调度 `flow-operator` 端到端生成与固化单元视频（对应 Step 4）

目标地址：**`https://flow.google.com`**。主 Agent 通过 `define_subagent`（`EnableMCPTools: true`, `EnableWriteTools: true`）定义专职 Google Flow 操作专家 `flow-operator`，将浏览器交互、队列轮询与本地 FFmpeg 后处理彻底隔离在 SubAgent 内执行（主 Agent 仅接收极简状态与最终产物路径）：

1. **浏览器执行底座（优先 1，其次 2，或由用户手动 3 兜底）**：
   - **方式 1（优先推荐）：`chrome-devtools` MCP 操作本机 Chrome**：`flow-operator` 直接连接本机已登录 Google 账号的 Chrome 打开 `https://flow.google.com`，上传 `./<slug>/assets/video/mascot_ref.png` 作为角色参考图，填入 `FLOW_BRIEF.md` 中的英文 Prompt，设置目标画幅（`9:16` / `16:9`）与时长档位（`4s`/`6s`/`8s`/`10s`），在单批内按队列并发提交 2~4 个任务并下载保存为 `./<slug>/assets/video/unit_XX/unit_XX_raw.mp4`。
   - **方式 2：内置 `browser` SubAgent（无 MCP 时降级）**：调用 `invoke_subagent(TypeName="browser", Model="flash", ...)` 前，必须先将 `mascot_ref.png` 拷贝至 `<Artifact Directory Path>/browser_sandbox/uploads/mascot_ref.png`（仅传入文件名 `mascot_ref.png` 用于网页上传；`browser` 子代理无法直接读取工作区路径）。若遇到登录、人机校验或域名拦截提示，立即暂停请用户在浏览器完成或改用方式 1/3。
   - **方式 3：人工生成 + 本地全自动后处理**：主编直接在个人浏览器打开 `https://flow.google.com` 生成片段并下载保存为 `./<slug>/assets/video/unit_XX/unit_XX_raw.mp4`，随后自动进入阶段 C。
2. **首单元定调与 Batch 队列并发**：
   - `unit_01` 单独唤起 `flow-operator` 完成生成与固化后，先呈报主编审核定调；通过后，按每 3~4 单元为一个 Batch 唤起**单个** `flow-operator`（避免多 SubAgent 抢占同一 MCP 会话），在 Chrome 内队列并发处理 `unit_02..N`。
3. **异常自愈与极简交付**：
   - `flow-operator` 在每个单元下载 `unit_XX_raw.mp4` 后，直接执行阶段 C 脚本产出 `unit_XX_<aspect>.mp4`，并抽取首/中/尾帧自检（对照 `references/flow_reviewer_standards.md`）；若遇生成失败、严重文字噪点或画风崩坏，自动微调参数或重试最多 1~2 次，最终仅向主 Agent 返回极简状态标记与产物路径。

### 阶段 C：单元级音画对齐与字幕烧录（对应 Step 4 - 本地固化，由 `flow-operator` 自动调用）

运行内置脚本 `scripts/compose_flow_unit.py`：

```bash
python3 skills/flow-video/scripts/compose_flow_unit.py \
  --raw-video ./<slug>/assets/video/unit_XX/unit_XX_raw.mp4 \
  --audio ./<slug>/assets/video/unit_XX/public/audio.mp3 \
  --timestamps ./<slug>/assets/video/unit_XX/public/timestamps.json \
  --unit-id "Unit XX" \
  --aspect 9:16 \
  --output ./<slug>/assets/video/unit_XX/unit_XX_9x16.mp4
```

脚本将自动对齐时长至 $A_i$、替换音轨、统一编码为 `30fps / yuv420p` 并烧录单元字幕，产出可直接被 Step 5 [`render_final_video.py`](../video-renderer/scripts/render_final_video.py) 无损拼接的成品片段。
