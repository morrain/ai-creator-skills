---
name: workflow-daily-short-video
command: /每日短视频
description: 零依赖的每日短视频（≤30s）全自动编排 Skill。读取每日热点、AI硬件早报与 Daily Alpha 三源报告，跨源筛选 1 个高传播话题，按叙事逻辑动态拆分多个 ≤10s 镜头，生成多态信息卡片剧本与 Google Flow 9:16 分镜/封面 Prompt，并保留全部中间产物。
---

# 🎬 每日短视频全自动工作流 (`workflow-daily-short-video`)

本 Skill 为 **100% 零外部 Skill 依赖** 的独立编排工作流，专为每天将三份日报（`hot-topics`、`ai-stock`、`daily-alpha`）转化为一条 **总时长 ≤ 30 秒（单个镜头 ≤ 10 秒）、9:16 竖屏、Google Flow 原生音画 + 叙事驱动多态信息卡片** 的泛科技自媒体短视频而设计。

---

## 核心设计原则

1. **零外部 Skill 依赖**：选题、剧本、Prompt 编写、多平台文案全部内聚在本 Skill；视频与封面合成全部由内置脚本 `scripts/compose_short_video.py`（仅依赖 Python 标准库 + `ffmpeg`）完成。
2. **100% Google Flow 驱动（无降级）**：视频镜头（`unit_01`、`unit_02`）与封面底图（`cover`）全部使用 Google Flow 生成，原生自带环境音效与 BGM，无需单独 TTS 配音。
3. **中间产物永久全保留**：无论 VPS 是否能自动连通浏览器完成 Flow，所有中间产物（选题依据、剧本 JSON、分镜 Brief、原始 raw 素材、带字幕中间片）必须 100% 保留在当日目录中，绝不清理，方便随时人工接力或局部重制。
4. **先泛科技热榜破圈，再海外硬核背书**：以 `hot-topics` 寻找大众高传播情绪点，用 `daily-alpha`（及工作日 `ai-stock`）提供信息差与硬核支撑。

---

## 目录结构规范（每日独立成仓）

默认工作根目录：`/root/gdrive/daily-alpha-studio/short-videos/`

```text
/root/gdrive/daily-alpha-studio/short-videos/
├── mascot_ref.png                     # [全局资产] IP 角色定妆参考图（首次生成后跨日复用）
└── {YYYY-MM-DD}/                      # [每日独立工程目录]
    ├── 01_topic_selection.md          # [中间产物] 3 源摘要对比、四维打分与跨日去重记录
    ├── 02_script_and_copy.json        # [中间产物] 动态多镜头剧本（含多态组件与证据链）、封面标题与多平台文案
    ├── publish_copy.md                # [最终交付] 视频号 / 抖音 / 小红书 / Shorts 标题、正文与标签
    ├── cover/                         # [封面工作区]
    │   ├── COVER_BRIEF.md             # [中间产物] 9:16 封面构图说明 + 可直接复制的 Google Flow 英文生图 Prompt
    │   ├── cover_raw.png              # [Flow 产出] Google Flow 生成的无字视觉底图
    │   └── cover_9x16.png             # [最终交付] 压印中文主标题后的最终发布封面图
    ├── unit_01..0N/                   # [动态镜头工作区（按叙事拆 2–4 个，单个 ≤ 10s）]
    │   ├── FLOW_BRIEF.md              # [中间产物] 中文分镜 + Google Flow 英文 Prompt (4s/6s/8s/10s, 9:16)
    │   └── unit_XX_raw.mp4            # [Flow 产出] Google Flow 生成的原始带音效视频
    ├── build/                         # [渲染中间产物区（全保留）]
    │   ├── unit_XX_top.png / _card.png # 分层 SVG/PNG 动效图层
    │   └── unit_XX_sub.mp4            # 叠加多态信息卡片后的中间片
    └── final_9x16.mp4                 # [最终交付] ≤ 30s 成品视频（含原生音效与多态信息卡片）
```

---

## 执行模式判断

收到任务时，先检查当日目录 `/root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}/` 状态：
- **模式 A（阶段一：生成分镜与素材包）**：若 `02_script_and_copy.json` 尚不存在，从 **Step 1** 开始执行至 **Step 4**。
- **模式 B（阶段二：合成最终视频与封面）**：若用户指令为「合成今日视频 / 合成 {YYYY-MM-DD} 视频」，且 `unit_01/unit_01_raw.mp4`、`unit_02/unit_02_raw.mp4`、`cover/cover_raw.png` 已就位，直接跳至 **Step 5** 执行本地合成与验收。

---

## 阶段一：每日分镜与素材包生成（Step 1 – Step 4）

### Step 1：跨源融合选题（三步认知冲突筛选漏斗）

1. **读取当日 3 份信源**（若某份当日未生成则跳过，不报错）：
   - `/root/gdrive/daily-alpha-studio/hot-topics/{YYYY-MM-DD}.md`（**流量入口**：抓大众情绪公约数——今天人们正在讨论、焦虑或吐槽什么）
   - `/root/gdrive/daily-alpha-studio/daily-alpha/{YYYY-MM-DD}.md`（**信息差武器**：抓海外一线刚刚发生、国内大众还不知道的技术/资本真相）
   - `/root/gdrive/daily-alpha-studio/ai-stock/{YYYY-MM-DD}.md`（**硬核实锤**：工作日补充，提供芯片产能、涨价、订单等无法反驳的物理事实）
2. **三步筛选漏斗（挑选唯一 1 个当日最佳话题）**：
   - **第一步：淘汰噪音**：剔除纯娱乐八卦（无科技认知增量）、纯晦涩代码细节/孤立财务数字（大众无感）、以及需要超过 30 秒仍讲不透的超复杂事件。
   - **第二步：锁定「认知冲突点」（必须命中以下 4 种结构之一）**：
     1. **反常识反转**：大众都在说 A，但海外进展或底层数据证明其实是 B。
     2. **切身利益关联**：看似遥远的海外技术/芯片新闻，直接影响普通人的手机价格、工作方式或常用工具。
     3. **跨界降维对比**：国内热议某痛点，而海外刚刚出现极致颠覆的新解法/开源工具。
     4. **极端里程碑**：首次突破、成本骤降一个数量级、行业巨头罕见转向。
   - **第三步：30 秒叙事密度测试 + 跨日去重**：检查 `/root/gdrive/daily-alpha-studio/short-videos/` 最近 5 天历史目录，避开同类话题；确保能从今日报告中提炼出 **「强冲突钩子 + 2–3 条硬核数据/事实证据 + 底层结论」**（所有数字与事实必须严格溯源自当日 3 份报告，严禁编造）。
3. 将筛选依据、淘汰项说明与最终选题写入 `{YYYY-MM-DD}/01_topic_selection.md`。

### Step 2：动态多镜头剧本与多态信息组件落盘

1. **动态拆分原则（总时长 ≤ 30s，单个 `unit` ≤ 10s）**：
   - 根据当天内容与叙事逻辑，自由拆分为 **2–4 个 `unit`**，每个 `unit` 选择匹配的 Flow 档位（`4s` / `6s` / `8s` / `10s`），累计总时长 **不超过 30 秒**。
2. **4 大多态信息组件（每个 `unit` 通过 `layout` 字段指定版式，顶部锚定观点、中下部错峰弹出证据）**：
   - **`hook`（钩子大字）**：适合开篇 `unit_01`。顶部阶段标签 + 中下部高冲击反常识大字提问。
   - **`metrics`（数据指标卡）**：适合硬核实锤镜头。顶部核心短观点 + 中下部错峰弹出 **2–3 个高对比指标卡**（`metrics`: `[{"label": "博通AI芯片", "value": "+245%", "note": "单季223亿美元"}, ...]`）。
   - **`contrast`（正反对比栏）**：适合认知反转镜头。顶部核心观点 + 中下部双栏对比（`contrast`: `{"left_title": "市场传言", "left_text": "...", "right_title": "真实订单", "right_text": "..."}`）。
   - **`conclusion`（底层结论金句卡）**：适合收尾镜头。顶部收束标签 + 中下部「底层逻辑拆解 + 一句话金句/互动提问」。
3. **写入 `02_script_and_copy.json`**（严格遵守此 Schema，供 `compose_short_video.py` 渲染）：

```json
{
  "date": "2026-12-10",
  "topic": "一句话选题标题",
  "aspect": "9:16",
  "visual_style": "cinematic_surreal",
  "cover": {
    "eyebrow": "DAILY ALPHA · 2026-12-10",
    "title": "封面主标题(6-10字)",
    "subtitle": "核心证据副标(≤14字)"
  },
  "units": [
    {
      "unit_id": "unit_01",
      "duration_tier": "6s",
      "layout": "hook",
      "kicker": "核心争议",
      "headline": "顶部短观点(≤12字，可为空)",
      "subtitle": "中下部核心钩子大字(10-16字)",
      "visual_metaphor": "镜头1物理隐喻简述"
    },
    {
      "unit_id": "unit_02",
      "duration_tier": "8s",
      "layout": "metrics",
      "kicker": "硬核实锤",
      "headline": "博通领衔，算力狂飙根本没停",
      "subtitle": "三大产业链实锤打脸见顶论",
      "metrics": [
        { "label": "博通Q4 AI芯片", "value": "+245%", "note": "单季223亿美元" },
        { "label": "明年AI营收指引", "value": "1250亿", "note": "美元级持续翻倍" },
        { "label": "美光隔夜股价", "value": "+11%", "note": "台链营收大增60-90%" }
      ],
      "visual_metaphor": "镜头2物理隐喻简述"
    },
    {
      "unit_id": "unit_03",
      "duration_tier": "6s",
      "layout": "conclusion",
      "kicker": "底层真相",
      "headline": "不是熄火，而是换挡",
      "subtitle": "巨头正疯狂加码定制ASIC与高速互连，你看好吗？",
      "visual_metaphor": "镜头3物理隐喻简述"
    }
  ],
  "publish_copy": {
    "wechat_channels": { "title": "...", "desc": "...", "tags": ["#...", "#..."] },
    "douyin": { "title": "...", "desc": "...", "tags": ["#...", "#..."] },
    "xiaohongshu": { "title": "...", "desc": "...", "tags": ["#...", "#..."] },
    "youtube_shorts": { "title": "...", "desc": "...", "tags": ["#...", "#..."] }
  }
}
```

4. 同步将多平台发布文案整理为可读版写入 `{YYYY-MM-DD}/publish_copy.md`。

### Step 3：匹配动态视觉风格与生成 Flow 分镜/封面 Brief

**核心原则：视觉风格必须服务于当天选题的情绪，拒绝每天千篇一律。**

1. **选择今日视觉风格（4 大动态视觉风格矩阵，写入 `02_script_and_copy.json` 的 `visual_style`）**：
   - **风格 A · 电影级超现实隐喻 (`cinematic_surreal`)**：适合算力竞赛、AI 泡沫争议、行业洗牌、宏观危机预警。强张力大片质感（如荒漠中升起的发光服务器矩阵、倒向城市的金色多米诺骨牌），**无需使用 `mascot_ref.png`**，纯文生视频释放光影与尺度感。
   - **风格 B · 微距工业/科技美学 (`macro_tech`)**：适合芯片突破、消费电子新品、硬件涨价、材料革命。极近景硅晶圆虹彩光泽、精密机械咬合、暗黑实验室激光刻蚀，**无需使用 `mascot_ref.png`**。
   - **风格 C · 高能赛博/数据流 (`cyber_kinetic`)**：适合开源模型屠榜、算法效率暴涨、安全攻防。暗夜穿梭的蓝色数据洪流、重组玻璃立方体、高节奏光影脉冲，**无需使用 `mascot_ref.png`**。
   - **风格 D · 2D 极简手绘科普 (`editorial_2d`)**：仅当选题适合商业逻辑拆解、职场/生活幽默吐槽时选用。此时才按需读取项目 `character_ip.md` 复用/生成全局 `/root/gdrive/daily-alpha-studio/short-videos/mascot_ref.png` 作为参考图。
2. **逐个生成 `unit_01..0N/FLOW_BRIEF.md`（每个 `unit` 独立档位 `4s / 6s / 8s / 10s`, `9:16`）**：
   - 每个文件必须包含：**中文分镜核对表**（今日选定画风、景别、三幕节奏、上下安全区留白说明）+ **可直接复制进 Google Flow 的 6 段式英文 Prompt**：
     - `[Style & Palette Lock]`：严格锁定今日选定的单一视觉风格与色板（如选择 `cinematic_surreal` 则锁定电影级光影与材质；选择 `editorial_2d` 则锁定 2D 手绘纸感与严禁 3D）。
     - `[Shot & Spatial Layout]`：9:16 竖屏构图，主体集中在画面中上部偏中央（`Y: 480 ~ 1050px` 黄金视觉带），**顶部 `0 ~ 220px`（约 12%）与底部 `1460 ~ 1920px`（约 24%，含 320px+ 平台 UI 避让区）保持干净、低干扰留白**以承载后期叠加的顶部标签与中下部多态信息卡片。
     - `[Subject & Continuity]`：锁定多镜头的视觉主体一致性（若为风格 D 则引用 `mascot_ref.png` 并声明 `mouth strictly closed and flat`；若为风格 A/B/C 则保持同一核心意象与色调延续）。
     - `[Multi-Beat Action & Motion]`：每段镜头只专注 **1 个核心视觉动作**，拆分为 3 个时间节拍并补充次级物理微动效（如光线脉冲、粒子漂浮、机械回弹、景深变化）。
     - `[Camera & Lighting]`：明确运镜（开篇冲击推镜/急停、证据镜头稳推或全景揭示、收尾拉远），24fps 电影级质感。
     - `[Audio & Text Guardrails]`：要求生成**贴合画风的原生环境音效、物理触发音与极简节奏配乐**，**严禁任何人声对话或旁白（NO spoken dialogue, NO narration）**；**严禁画面出现任何文字、汉字、英文字母、数字、百分比或水印（Strictly NO text, NO letters, NO numbers, NO watermarks）**。
3. **生成 `cover/COVER_BRIEF.md`（9:16 竖屏封面）**：
   - 继承今日选定的同款视觉风格生成极具点击欲的 `9:16` 视觉底图 Prompt；画面主体居中偏下，**顶部三分之一保持大面积干净留白**（用于后期脚本压印 6–10 字中文封面大标题）；**严禁图片内生成任何文字、字母或数字**。

### Step 4：执行 Google Flow（方案 2 隧道优先，失败秒切方案 1 人工接力）

1. **2 秒快速探测本地 Chrome 反向隧道**：
   - 运行 `curl -sf --max-time 2 http://127.0.0.1:9222/json/version`（并确认当前已启用 `chrome-devtools` MCP）。
2. **分支 A · 隧道连通（走方案 2 自动执行）**：
   - 通过 `chrome-devtools` MCP 控制用户本地 Chrome 打开 `https://flow.google.com`：
     - 若今日选用 `editorial_2d`（风格 D），上传 `mascot_ref.png` 作为参考图；其余风格（`cinematic_surreal` / `macro_tech` / `cyber_kinetic`）直接纯文本生成。
     - 依次提交 `cover_raw.png`（Image, 9:16）以及 `02_script_and_copy.json` 中定义的全部 `unit_XX_raw.mp4`（各自对应 `4s/6s/8s/10s`, `9:16`）。
     - **同源直传落盘（绕过 CORS 且不占上下文）**：由于 `flow.google.com` 页内直接 `fetch` 重定向源站 `googlevideo.com` 会触发跨域 CORS，生成完成后先用 `evaluate_script` 读取目标 `<video>` / `<img>` 的 `currentSrc` / `src` 链接（仅返回 URL 字符串），再调用内置脚本通过 `127.0.0.1:9222` 临时打开同源标签页直传落盘：
       ```bash
       node /root/codes/ai-creator-skills/skills/workflow-daily-short-video/scripts/fetch_flow_media.mjs \
         --url "<flow_media_url>" \
         --out "/root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}/unit_01/unit_01_raw.mp4"
       ```
       （`cover_raw.png` 与各 `unit_XX_raw.mp4` 均按此方式落盘，脚本执行完毕会自动关闭临时标签页。）
     - 确认 `cover/cover_raw.png` 及全部 `unit_XX/unit_XX_raw.mp4` 落盘后，立即自动进入 **Step 5**。
   - **中途异常秒切**：若在自动操作过程中遇到 Google 登录失效、人机校验（CAPTCHA）、隧道断开或配额报错，**立即停止自动重试**，转入下方分支 B。
3. **分支 B · 隧道未连通或中途异常（秒切方案 1 人工接力，绝不降级）**：
   - 完整保留阶段一生成的全部中间产物，并在对话中输出清晰的 **「今日 Flow 创作素材包」**：
     - 若为风格 D，列出 `mascot_ref.png` 路径；
     - 直接内嵌全部可一键复制的英文 Prompt（封面 + `unit_01..0N`）与各自画幅/时长参数（`9:16`、`4s/6s/8s/10s`）；
     - 明确告知**无需修改随机文件名**：只需按「封面 → 镜头 1 → 镜头 2…」顺序下载后，直接丢进 `{YYYY-MM-DD}/`（或 `{YYYY-MM-DD}/raw/`），脚本会自动按文件类型与下载时间先后归位至 `cover/cover_raw.png` 与各 `unit_XX/unit_XX_raw.mp4`；
     - 提示用户放好文件后回复 **「合成 {YYYY-MM-DD} 视频」** 即可完成最终交付。

---

## 阶段二：本地合成与质量验收（Step 5）

当 `cover/cover_raw.png` 与 `02_script_and_copy.json` 中所有 `unit_XX/unit_XX_raw.mp4` 均已就位时，运行内置合成脚本：

```bash
python3 /root/codes/ai-creator-skills/skills/workflow-daily-short-video/scripts/compose_short_video.py \
  --day-dir /root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}
```

### 脚本自动完成的质检与合成动作
1. **分辨率与编码统一**：将所有镜头统一缩放/裁剪为 `1080x1920`（9:16）、`30fps`、`yuv420p`、`48kHz stereo` 音频，保留 Flow 原生音效与 BGM（若某段无音轨则自动补静音轨）。
2. **SVG 多态信息卡片 + 分拍错峰动效**：根据每个 `unit` 的 `layout`（`hook` / `metrics` / `contrast` / `conclusion`），生成顶部锚点图层（0.25s 上浮渐显）与中下部证据/对比/结论图层（1.8s 延迟错峰上浮渐显），保留所有中间产物于 `build/`。
3. **拼接成品视频**：将所有 `unit_XX_sub.mp4` 拼接输出为 `final_9x16.mp4`，并校验总时长 **≤ 30.5 秒**。
4. **合成发布封面**：将 `cover/cover_raw.png` 适配为 `1080x1920`，在顶部渐变融图区压印双层中文大标题与副标题胶囊，输出 `cover/cover_9x16.png`（完整保留无字底图 `cover_raw.png`）。
5. **最终呈报**：在对话中附上 `final_9x16.mp4`、`cover/cover_9x16.png` 与 `publish_copy.md` 的可点击绝对路径链接，并附多平台发布文案。
