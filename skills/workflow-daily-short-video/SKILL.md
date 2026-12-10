---
name: workflow-daily-short-video
command: /每日短视频
description: 零依赖的每日 10-15s 泛科技短视频全自动编排 Skill。读取每日热点、AI硬件早报与 Daily Alpha 三源报告，跨源筛选 1 个高传播话题，生成双镜头微剧本、Google Flow 9:16 分镜与封面 Prompt，并保留全部中间产物；支持 VPS 自动执行或人工补跑 Flow 后一键合成成品视频与封面。
---

# 🎬 每日 10–15 秒短视频全自动工作流 (`workflow-daily-short-video`)

本 Skill 为 **100% 零外部 Skill 依赖** 的独立编排工作流，专为每天将三份日报（`hot-topics`、`ai-stock`、`daily-alpha`）转化为一条 **10–15 秒、9:16 竖屏、Google Flow 原生音画 + 中文大字字幕** 的泛科技自媒体短视频而设计。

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
    ├── 02_script_and_copy.json        # [中间产物] 双镜头剧本、大字幕文案、封面标题与多平台文案结构化数据
    ├── publish_copy.md                # [最终交付] 视频号 / 抖音 / 小红书 / Shorts 标题、正文与标签
    ├── cover/                         # [封面工作区]
    │   ├── COVER_BRIEF.md             # [中间产物] 9:16 封面构图说明 + 可直接复制的 Google Flow 英文生图 Prompt
    │   ├── cover_raw.png              # [Flow 产出] Google Flow 生成的无字视觉底图
    │   └── cover_9x16.png             # [最终交付] 压印中文主标题后的最终发布封面图
    ├── unit_01/                       # [镜头 1 工作区（6s）]
    │   ├── FLOW_BRIEF.md              # [中间产物] 镜头 1 中文分镜 + Google Flow 英文 Prompt (6s, 9:16)
    │   └── unit_01_raw.mp4            # [Flow 产出] Google Flow 生成的原始带音效视频
    ├── unit_02/                       # [镜头 2 工作区（8s）]
    │   ├── FLOW_BRIEF.md              # [中间产物] 镜头 2 中文分镜 + Google Flow 英文 Prompt (8s, 9:16)
    │   └── unit_02_raw.mp4            # [Flow 产出] Google Flow 生成的原始带音效视频
    ├── build/                         # [渲染中间产物区（全保留）]
    │   ├── unit_01_sub.mp4            # 镜头 1 烧录中文大字幕后的中间片
    │   └── unit_02_sub.mp4            # 镜头 2 烧录中文大字幕后的中间片
    └── final_9x16.mp4                 # [最终交付] 10-15s 成品视频（含原生音效与双段中文大字幕）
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
   - **第一步：淘汰噪音**：剔除纯娱乐八卦（无科技认知增量）、纯晦涩代码细节/孤立财务数字（大众无感）、以及需要铺垫 3 层以上背景才能听懂的复杂事件（15s 讲不完）。
   - **第二步：锁定「认知冲突点」（必须命中以下 4 种结构之一）**：
     1. **反常识反转**：大众都在说 A，但海外进展或底层数据证明其实是 B。
     2. **切身利益关联**：看似遥远的海外技术/芯片新闻，直接影响普通人的手机价格、工作方式或常用工具。
     3. **跨界降维对比**：国内热议某痛点，而海外刚刚出现极致颠覆的新解法/开源工具。
     4. **极端里程碑**：首次突破、成本骤降一个数量级、行业巨头罕见转向。
   - **第三步：15 秒两句话测试 + 跨日去重**：检查 `/root/gdrive/daily-alpha-studio/short-videos/` 最近 5 天历史目录，避开同类话题；确保能压缩为「1 句强冲突钩子（≤14字）+ 1 句硬核真相/金句（≤18字）」。
3. 将筛选依据、淘汰项说明与最终选题写入 `{YYYY-MM-DD}/01_topic_selection.md`。

### Step 2：双镜头微剧本与文案落盘

1. **严格控字（保证手机竖屏一眼看完）**：
   - **封面主标题（`cover.title`）**：**6–10 个汉字**（如：`AI 算力正在暗中涨价？`），极具点击欲，不写标点堆砌。
   - **镜头 1 字幕（`unit_01.subtitle`）**：**10–14 个汉字**，对应 `6s` 档位，负责抛出强情绪/反常识 Hook。
   - **镜头 2 字幕（`unit_02.subtitle`）**：**12–18 个汉字**，对应 `8s` 档位，负责给出海外硬核事实背书与金句收尾。
2. **写入 `02_script_and_copy.json`**（必须严格遵守此 JSON Schema，供 `compose_short_video.py` 读取）：

```json
{
  "date": "2026-12-10",
  "topic": "一句话选题标题",
  "aspect": "9:16",
  "cover": {
    "title": "封面主标题(6-10字)",
    "subtitle": "可选副标(≤10字，可为空字符串)"
  },
  "units": [
    {
      "unit_id": "unit_01",
      "duration_tier": "6s",
      "subtitle": "镜头1中文大字字幕(10-14字)",
      "visual_metaphor": "镜头1物理隐喻简述"
    },
    {
      "unit_id": "unit_02",
      "duration_tier": "8s",
      "subtitle": "镜头2中文大字字幕(12-18字)",
      "visual_metaphor": "镜头2物理隐喻简述"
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

3. 同步将多平台发布文案整理为可读版写入 `{YYYY-MM-DD}/publish_copy.md`。

### Step 3：匹配动态视觉风格与生成 Flow 分镜/封面 Brief

**核心原则：视觉风格必须服务于当天选题的情绪，拒绝每天千篇一律。**

1. **选择今日视觉风格（4 大动态视觉风格矩阵，写入 `02_script_and_copy.json` 的 `visual_style`）**：
   - **风格 A · 电影级超现实隐喻 (`cinematic_surreal`)**：适合算力竞赛、AI 泡沫争议、行业洗牌、宏观危机预警。强张力大片质感（如荒漠中升起的发光服务器矩阵、倒向城市的金色多米诺骨牌），**无需使用 `mascot_ref.png`**，纯文生视频释放光影与尺度感。
   - **风格 B · 微距工业/科技美学 (`macro_tech`)**：适合芯片突破、消费电子新品、硬件涨价、材料革命。极近景硅晶圆虹彩光泽、精密机械咬合、暗黑实验室激光刻蚀，**无需使用 `mascot_ref.png`**。
   - **风格 C · 高能赛博/数据流 (`cyber_kinetic`)**：适合开源模型屠榜、算法效率暴涨、安全攻防。暗夜穿梭的蓝色数据洪流、重组玻璃立方体、高节奏光影脉冲，**无需使用 `mascot_ref.png`**。
   - **风格 D · 2D 极简手绘科普 (`editorial_2d`)**：仅当选题适合商业逻辑拆解、职场/生活幽默吐槽时选用。此时才按需读取项目 `character_ip.md` 复用/生成全局 `/root/gdrive/daily-alpha-studio/short-videos/mascot_ref.png` 作为参考图。
2. **生成 `unit_01/FLOW_BRIEF.md`（4s 或 6s, 9:16）与 `unit_02/FLOW_BRIEF.md`（6s 或 8s, 9:16）**：
   - 每个文件必须包含：**中文分镜核对表**（今日选定画风、景别、黄金双拍节奏：`unit_01` 强动态抢前 2 秒完播 / `unit_02` 尺度拉远或特写揭示真相、字幕留白区说明）+ **可直接复制进 Google Flow 的 6 段式英文 Prompt**：
     - `[Style & Palette Lock]`：严格锁定今日选定的单一视觉风格与色板（如选择 `cinematic_surreal` 则锁定电影级光影与材质；选择 `editorial_2d` 则锁定 2D 手绘纸感与严禁 3D）。
     - `[Shot & Spatial Layout]`：9:16 竖屏构图，主体集中在中上部，**底部三分之一保持干净、低干扰留白**以承载后期烧录的中文大字幕。
     - `[Subject & Continuity]`：锁定两镜头的视觉主体一致性（若为风格 D 则引用 `mascot_ref.png` 并声明 `mouth strictly closed and flat`；若为风格 A/B/C 则保持同一核心意象与色调延续）。
     - `[Multi-Beat Action & Motion]`：每段镜头只专注 **1 个核心视觉动作**，拆分为 3 个时间节拍并补充次级物理微动效（如光线脉冲、粒子漂浮、机械回弹、景深变化）。
     - `[Camera & Lighting]`：明确运镜（`unit_01` 强冲击推镜/急停，`unit_02` 宏大拉远或精密特写揭示），24fps 电影级质感。
     - `[Audio & Text Guardrails]`：要求生成**贴合画风的原生环境音效、物理触发音与极简节奏配乐**（如 `unit_01` 清脆触发音效，`unit_02` 情绪上扬节奏配乐），**严禁任何人声对话或旁白（NO spoken dialogue, NO narration）**；**严禁画面出现任何文字、汉字、英文字母、数字、百分比或水印（Strictly NO text, NO letters, NO numbers, NO watermarks）**。
3. **生成 `cover/COVER_BRIEF.md`（9:16 竖屏封面）**：
   - 继承今日选定的同款视觉风格生成极具点击欲的 `9:16` 视觉底图 Prompt；画面主体居中偏下，**顶部三分之一保持大面积干净留白**（用于后期脚本压印 6–10 字中文封面大标题）；**严禁图片内生成任何文字、字母或数字**。

### Step 4：执行 Google Flow（方案 2 隧道优先，失败秒切方案 1 人工接力）

1. **2 秒快速探测本地 Chrome 反向隧道**：
   - 运行 `curl -sf --max-time 2 http://127.0.0.1:9222/json/version`（并确认当前已启用 `chrome-devtools` MCP）。
2. **分支 A · 隧道连通（走方案 2 自动执行）**：
   - 通过 `chrome-devtools` MCP 控制用户本地 Chrome 打开 `https://flow.google.com`：
     - 若今日选用 `editorial_2d`（风格 D），上传 `mascot_ref.png` 作为参考图；其余风格（`cinematic_surreal` / `macro_tech` / `cyber_kinetic`）直接纯文本生成。
     - 依次提交 `cover_raw.png`（Image, 9:16）、`unit_01_raw.mp4`（4s 或 6s, 9:16）、`unit_02_raw.mp4`（6s 或 8s, 9:16）。
     - 若本地 Chrome 下载目录已按 `README.md` 指向同步盘，或通过脚本/人工移入对应目录，确认 3 个 `raw` 文件落盘至 `{YYYY-MM-DD}/cover/cover_raw.png`、`{YYYY-MM-DD}/unit_01/unit_01_raw.mp4`、`{YYYY-MM-DD}/unit_02/unit_02_raw.mp4` 后，立即自动进入 **Step 5**。
   - **中途异常秒切**：若在自动操作过程中遇到 Google 登录失效、人机校验（CAPTCHA）、隧道断开或配额报错，**立即停止自动重试**，转入下方分支 B。
3. **分支 B · 隧道未连通或中途异常（秒切方案 1 人工接力，绝不降级）**：
   - 完整保留阶段一生成的全部中间产物，并在对话中输出清晰的 **「今日 Flow 创作素材包」**：
     - 若为风格 D，列出 `mascot_ref.png` 路径；
     - 直接内嵌 3 段可一键复制的英文 Prompt（封面、`unit_01`、`unit_02`）与画幅/时长参数（`9:16`、`4s/6s/8s`）；
     - 明确告知 3 个生成文件的存放目标路径：
       - `cover/cover_raw.png`
       - `unit_01/unit_01_raw.mp4`
       - `unit_02/unit_02_raw.mp4`
     - 提示用户放好文件后回复 **「合成 {YYYY-MM-DD} 视频」** 即可完成最终交付。

---

## 阶段二：本地合成与质量验收（Step 5）

当 `cover/cover_raw.png`、`unit_01/unit_01_raw.mp4`、`unit_02/unit_02_raw.mp4` 均已就位时，运行内置合成脚本：

```bash
python3 /root/codes/ai-creator-skills/skills/workflow-daily-short-video/scripts/compose_short_video.py \
  --day-dir /root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}
```

### 脚本自动完成的质检与合成动作
1. **分辨率与编码统一**：将两段视频统一缩放/裁剪为 `1080x1920`（9:16）、`30fps`、`yuv420p`、`48kHz stereo` 音频，保留 Flow 原生音效与 BGM（若某段无音轨则自动补静音轨以防拼接报错）。
2. **烧录高对比中文大字幕**：从 `02_script_and_copy.json` 读取 `unit_01.subtitle` 与 `unit_02.subtitle`，生成带半透明深色底框/白字黑描边的 ASS 字幕，烧录至底部安全区，中间结果永久保留于 `build/unit_01_sub.mp4` 与 `build/unit_02_sub.mp4`。
3. **拼接成品视频**：将 `unit_01_sub.mp4` 与 `unit_02_sub.mp4` 拼接输出为 `final_9x16.mp4`，并校验总时长落在 **10–15.5 秒** 区间内。
4. **合成发布封面**：将 `cover/cover_raw.png` 适配为 `1080x1920`，在顶部安全留白区压印 `02_script_and_copy.json` 中的中文大标题，输出 `cover/cover_9x16.png`（同时完整保留无字底图 `cover_raw.png`）。
5. **最终呈报**：在对话中附上 `final_9x16.mp4`、`cover/cover_9x16.png` 与 `publish_copy.md` 的可点击绝对路径链接，并附多平台发布文案。
