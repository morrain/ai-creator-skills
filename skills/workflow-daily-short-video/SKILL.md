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

### Step 1：选题与切口提炼（研报绝对优先 + 三源漏斗兜底）

1. **第一优先级：检查过去 12 小时内生成的 `deep-research/` 深度研报（绝对优先）**：
   - 扫描 `/root/gdrive/daily-alpha-studio/deep-research/*.md`，仅检查**文件修改时间（`mtime`）在过去 12 小时内**的研报（无需记录或判断是否拍过，按时间从新到旧取最新一篇）。
   - 若存在过去 12 小时内生成的研报（或用户显式指定某篇研报），**直接跳过三源筛选，优先采用该研报**作为今日唯一选题（可顺带参考当日 `hot-topics` 寻找大众情绪切入词，核心事实与数据完全以研报为准）。
   - **单切口提炼法则（严禁贪多求全）**：万字研报绝不可压缩成流水账摘要，必须只提炼 **1 个最反常识、最具利益冲击或对比最尖锐的小切口**，其余枝节果断舍弃。
2. **兜底轨道：跨源融合选题（当过去 12 小时内无新研报时触发）**：
   - **读取当日 3 份信源**（若某份当日未生成则跳过，不报错）：
     - `/root/gdrive/daily-alpha-studio/hot-topics/{YYYY-MM-DD}.md`（**流量入口**：抓大众情绪公约数——今天人们正在讨论、焦虑或吐槽什么）
     - `/root/gdrive/daily-alpha-studio/daily-alpha/{YYYY-MM-DD}.md`（**信息差武器**：抓海外一线刚刚发生、国内大众还不知道的技术/资本真相）
     - `/root/gdrive/daily-alpha-studio/ai-stock/{YYYY-MM-DD}.md`（**硬核实锤**：工作日补充，提供芯片产能、涨价、订单等无法反驳的物理事实）
   - **三步筛选漏斗（挑选唯一 1 个当日最佳话题）**：
     - **第一步：淘汰噪音**：剔除纯娱乐八卦（无科技认知增量）、纯晦涩代码细节/孤立财务数字（大众无感）、以及需要超过 30 秒仍讲不透的超复杂事件。
     - **第二步：锁定「认知冲突点」（必须命中以下 4 种结构之一）**：
       1. **反常识反转**：大众都在说 A，但海外进展或底层数据证明其实是 B。
       2. **切身利益关联**：看似遥远的海外技术/芯片新闻，直接影响普通人的手机价格、工作方式或常用工具。
       3. **跨界降维对比**：国内热议某痛点，而海外刚刚出现极致颠覆的新解法/开源工具。
       4. **极端里程碑**：首次突破、成本骤降一个数量级、行业巨头罕见转向。
     - **第三步：30 秒叙事密度测试 + 跨日去重**：检查 `/root/gdrive/daily-alpha-studio/short-videos/` 最近 5 天历史目录，避开同类话题；确保能从今日报告中提炼出 **「强冲突钩子 + 2–3 条硬核数据/事实证据 + 底层结论」**（所有数字与事实必须严格溯源自报告，严禁编造）。
3. 将筛选依据、淘汰项说明与最终切口写入 `{YYYY-MM-DD}/01_topic_selection.md`。

### Step 2：动态多镜头剧本与高完播密度规范

1. **动态拆分原则（总时长 ≤ 30s，单个 `unit` ≤ 10s）**：
   - 根据当天内容与叙事逻辑，自由拆分为 **2–4 个 `unit`**，每个 `unit` 选择匹配的 Flow 档位（`4s` / `6s` / `8s` / `10s`），累计总时长 **不超过 30 秒**。
2. **刚性屏幕字数与阅读节奏约束（宁可留白也不堆字）**：
   - **按时长控字数**（确保观众在背景切换前轻松读完）：`4s` 镜头全屏总字数 **≤ 20 字**；`6s` 镜头 **≤ 32 字**；`8s–10s` 镜头 **≤ 45 字**（含卡片内文字）。
   - **字段级硬上限**：`headline` **≤ 12 字**；`subtitle` **≤ 18 字**；`metrics` 最多 3 项且每项 `note` **≤ 10 字**；`contrast` 每栏正文 **≤ 18 字**。
   - **高完播写作要求**：拒绝书面研报腔与新闻播报腔。`unit_01` 前 2 秒直接抛反常识冲突或数字反差；中间镜头每镜只打 **1 个核心信息点**；收尾镜头给出一句能引发评论区讨论的底层判断或提问。
3. **4 大多态信息组件与去模板化排版（按话题气质自由组合，严禁套用固定公式）**：
   - **排版皮肤（`typography_style`）**：支持 `editorial_minimal`（极简杂志无框大字，适合深度思考/趋势）、`breaking_punch`（锐利直角高对比快讯，适合突发/并购）、`data_dashboard`（硬核数据看板，支持单指标超大数字主视觉或 2–3 列对比）、`geek_radar`（极客开源/论文风，带终端圆点装饰，适合 GitHub Trending / HF Daily Papers / HN 硬核技术帖）。
   - **节奏与转场（`pace`）**：支持 `cinematic`（`0.35s` 柔和叠化 + 错峰上浮）、`punchy`（`0.25s` `smoothleft` 快切 + 快速弹出）、`steady`（`0.30s` `dissolve` 稳重过渡）。
   - **语义关键词高亮（`[[关键词]]`）**：在 `headline`、`subtitle`、`contrast`、`cover.subtitle` 中用 `[[...]]` 包裹核心动词或实体（如 `"[[145亿美元]]现金收购，三星赌上[[液冷]]"`），脚本会自动以主题强调色高亮（同时仍自动高亮数字）。
   - **4 大组件（所有 `kicker`、`card_tag`、`subtitle` 均可选，留空则不渲染；`card_anchor` 支持 `"lower"` 或 `"center"`）**：
     - **`hook`（钩子大字）**：适合开篇。若 `subtitle` 留空，则仅在 1/3 处展示干净大字，不强制叠加下部卡片。
     - **`metrics`（数据指标卡）**：支持 **1 个超大数字主视觉**（`104px`）或 **2–3 个高对比指标卡**。
     - **`contrast`（正反对比栏）**：双栏对比，两侧标题（`left_title` / `right_title`）由剧本按话题自由命名，无固定套话；若为 Polymarket 赔率等概率博弈，可附带 `left_pct` 与 `right_pct`（如 `72` 与 `28`），自动渲染双色概率占比条。
     - **`conclusion`（收尾金句）**：`card_tag` 可选（无硬编码前缀），可居中或靠下呈现一句底层判断或互动提问。
4. **写入 `02_script_and_copy.json`**（严格遵守此 Schema，供 `compose_short_video.py` 渲染）：

```json
{
  "date": "2026-12-10",
  "topic": "一句话选题标题",
  "aspect": "9:16",
  "visual_style": "cinematic_surreal",
  "typography_style": "editorial_minimal",
  "pace": "cinematic",
  "cover": {
    "layout": "top_editorial",
    "eyebrow": "DAILY ALPHA · 2026-12-10",
    "title": "封面主标题(6-10字)",
    "subtitle": "核心证据副标(≤14字，支持[[关键词]])"
  },
  "units": [
    {
      "unit_id": "unit_01",
      "duration_tier": "6s",
      "layout": "hook",
      "kicker": "可选话题短标签(可为空，按话题自由适配，不加序号前缀)",
      "headline": "画面1/3处居中核心标题(≤12字，支持[[关键词]]，可为空)",
      "subtitle": "中下部核心钩子(≤18字，留空则纯展示1/3大字)",
      "visual_metaphor": "镜头1物理隐喻简述"
    },
    {
      "unit_id": "unit_02",
      "duration_tier": "8s",
      "layout": "metrics",
      "kicker": "",
      "headline": "算力狂飙[[根本没停]]",
      "subtitle": "三大产业链实锤",
      "card_anchor": "lower",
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
      "kicker": "",
      "headline": "不是熄火，而是[[换挡]]",
      "card_tag": "可选小标签(可为空)",
      "subtitle": "巨头正疯狂加码[[定制ASIC]]，你看好吗？",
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

5. 同步将多平台发布文案整理为可读版写入 `{YYYY-MM-DD}/publish_copy.md`。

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
     - `[Shot & Spatial Layout]`：9:16 竖屏构图，视频主要作为氛围背景。**画面 1/3 处（`Y: 500 ~ 760px`）与中下部（`Y: 1100 ~ 1460px`）将叠加高对比度文字与卡片**，构图时保持背景层次干净、避免在文字叠加区出现杂乱高光细节；**底部 `1460 ~ 1920px`（含 320px+ 平台 UI 避让区）保持低干扰留白**。
     - `[Subject & Continuity]`：锁定多镜头的视觉主体一致性（若为风格 D 则引用 `mascot_ref.png` 并声明 `mouth strictly closed and flat`；若为风格 A/B/C 则保持同一核心意象与色调延续）。
     - `[Multi-Beat Action & Motion]`：每段镜头只专注 **1 个核心视觉动作**，拆分为 3 个时间节拍并补充次级物理微动效（如光线脉冲、粒子漂浮、机械回弹、景深变化）。
     - `[Camera & Lighting]`：明确运镜（开篇冲击推镜/急停、证据镜头稳推或全景揭示、收尾拉远），24fps 电影级质感。
     - `[Audio & Text Guardrails]`：要求生成**贴合画风的原生环境音效、物理触发音与极简节奏配乐**，**严禁任何人声对话或旁白（NO spoken dialogue, NO narration）**；**严禁画面出现任何文字、汉字、英文字母、数字、百分比或水印（Strictly NO text, NO letters, NO numbers, NO watermarks）**。
3. **生成 `cover/COVER_BRIEF.md`（9:16 竖屏封面，3 种版式按画面重心任选）**：
   - 继承今日选定的同款视觉风格生成极具点击欲的 `9:16` 视觉底图 Prompt；并在 `02_script_and_copy.json` 的 `cover.layout` 中指定匹配的封面版式：`top_editorial`（顶部三分之一留白压字）、`center_poster`（中央大字海报）、`bottom_magazine`（左下角杂志竖条排版）；**严禁图片内生成任何文字、字母或数字**。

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
1. **分辨率与编码统一 + 响度均衡**：将所有镜头统一缩放/裁剪为 `1080x1920`（9:16）、`30fps`、`yuv420p`、`48kHz stereo` 音频，保留 Flow 原生音效与 BGM 并执行 `-16 LUFS` 响度均衡（若某段无音轨则自动补静音轨）。
2. **SVG 多态信息卡片 + 分拍错峰动效**：根据每个 `unit` 的 `layout`（`hook` / `metrics` / `contrast` / `conclusion`），生成画面 1/3 处居中标题图层（0.25s 渐显，含可选话题标签与局部柔光遮罩）与中下部证据/对比/结论图层（1.5s 延迟错峰上浮渐显），保留所有中间产物于 `build/`。
3. **音画交叉淡化拼接成品**：使用 `0.35s` `xfade` 柔和叠化与等功率 `acrossfade`（`qsin`）平滑衔接各段 `unit_XX_sub.mp4`，并叠加片头 `0.15s` / 片尾 `0.35s` 音频淡入淡出，输出 `final_9x16.mp4` 并校验总时长 **≤ 30.5 秒**。
4. **合成发布封面**：将 `cover/cover_raw.png` 适配为 `1080x1920`，在顶部渐变融图区压印双层中文大标题与副标题胶囊，输出 `cover/cover_9x16.png`（完整保留无字底图 `cover_raw.png`）。
5. **最终呈报**：在对话中附上 `final_9x16.mp4`、`cover/cover_9x16.png` 与 `publish_copy.md` 的可点击绝对路径链接，并附多平台发布文案。
