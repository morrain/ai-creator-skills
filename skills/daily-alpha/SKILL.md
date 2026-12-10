---
name: daily-alpha
description: 每日 AI/科技 与 财经/投资 情报聚合、Top 10 选题及交互式深度研究闭环技能。当用户触发“daily-alpha”、“每日情报”、“今日 Alpha”、“海外科技财经日报”或需要从 Techmeme、Hacker News、Hugging Face Daily Papers、GitHub Trending、Bloomberg、FT、CNBC、WSJ、Polymarket 聚合高信噪比情报、生成 Top 10 选题并按需展开中文深度研究时调用。
---

# Daily Alpha Skill

本技能指导 AI Agent 通过确定性脚本并发抓取全球 **AI / 科技** 与 **财经 / 投资** 两大核心赛道的 9 个高信噪比海外数据源（7 个标准 RSS + 2 个官方 JSON API），完成 24 小时清洗与跨日 `[延续]` 软标记，直接落盘纯英文原始清洗池 `daily-alpha/raw/{YYYY-MM-DD}.md`，并将全中文精选 **Top 10** 日报同步存档至 `daily-alpha/{YYYY-MM-DD}.md` 及在对话中完整直出；用户回复选题编号后，可无缝进入多代理并行深度研究并将中文研报落盘至 `deep-research/{YYYY-MM-DD}-{话题名}.md`。

> **产物目录约定（基于 `--output-dir`，默认当前工作区）**：
> - **原始清洗池（纯英文，脚本自动写入）**：`<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md`
> - **Top 10 精选日报（中文存档 + 对话直出）**：`<output-dir>/daily-alpha/{YYYY-MM-DD}.md`
> - **深度研究研报（中文，按需触发）**：`<output-dir>/deep-research/{YYYY-MM-DD}-{话题名}.md`

> **核心执行原则**：
> - **确定性脚本优先，零 URL 幻觉**：优先直接运行本技能目录下的 `scripts/fetch_daily_alpha.py` 一步完成抓取、清洗、跨日软标记与纯英文原始池 `daily-alpha/raw/{YYYY-MM-DD}.md` 落盘，**严禁由 LLM 手写全量清洗池或逐条转录 URL**。仅在无 Python 3.9+ 环境时降级使用 PowerShell / `curl` / 网页工具。
> - **事实核验与按需补全**：对进入 Top 10 候选但仅有极简摘要的高热条目（尤其是 Bloomberg、FT、WSJ、HN 纯外链），严禁凭标题臆测内容，必须调用联网检索工具核实关键数据与事实后再作评估。
> - **单源容错与零阻断**：任一信源请求超时、被限流或解析异常时，脚本自动记录失败原因并基于其余成功信源继续完成聚合，严禁中断日报产出。

---

## 一、 9 大核心数据源与清洗规则（已固化于脚本）

全部抓取与清洗逻辑已封装于 [fetch_daily_alpha.py](scripts/fetch_daily_alpha.py)（纯 Python 标准库，无第三方依赖）。下表用于审计与无 Python 环境降级参考：

### 赛道 A：AI / 科技（4 个信源）

| 序号 | 信源名称 | 抓取地址 | 核心清洗规则 |
| :--- | :--- | :--- | :--- |
| 1 | **Techmeme** | `https://www.techmeme.com/feed.xml` | RSS 2.0；24h（±1h 缓冲）时间窗；剥离 HTML 保留核心摘要 |
| 2 | **Hacker News** | `https://hnrss.org/frontpage` | RSS 2.0；保留 Frontpage 在榜条目；剔除标题含 `Is Hiring`/`Hiring` 的招聘帖；提取 `Points`、`Comments` 与 HN 讨论链接 |
| 3 | **Hugging Face Daily Papers** | `https://huggingface.co/api/daily_papers` | 官方 JSON API；按 `paper.upvotes` 降序取 Top 15；构造 `https://huggingface.co/papers/{paper.id}`，保留机构名、`upvotes` 与 `githubRepo`/Stars；以 `submittedOnDailyAt` 为时间基准 |
| 4 | **GitHub Trending** | `https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml` | RSS 2.0；**无条目级 `pubDate`**，保留当日全部在榜项目；剥离 HTML 并截断超长 README 至 ~320 字符 |

### 赛道 B：财经 / 投资（5 个信源）

| 序号 | 信源名称 | 抓取地址 | 核心清洗规则 |
| :--- | :--- | :--- | :--- |
| 5 | **Bloomberg Markets** | `https://feeds.bloomberg.com/markets/news.rss` | RSS 2.0；24h（±1h 缓冲）时间窗；摘要极简，入选 Top 10 候选必须联网补全 |
| 6 | **Financial Times (FT) Markets** | `https://www.ft.com/markets?format=rss` | RSS 2.0；24h（±1h 缓冲）时间窗；一句话导语，入选 Top 10 候选按需联网补全 |
| 7 | **CNBC World** | `https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362` | RSS 2.0；24h（±1h 缓冲）时间窗；检查 `sponsored=true` 剔除推广；过滤 `Live updates`/`Live blog` 滚动直播帖；无付费墙可辅助交叉核验 |
| 8 | **WSJ Markets** | `https://feeds.content.dowjones.io/public/rss/RSSMarketsMain` | RSS 2.0；24h（±1h 缓冲）时间窗；剔除 `Buyside` / 生活消费导购与滚动直播帖；入选 Top 10 候选必须联网补全 |
| 9 | **Polymarket** | `https://gamma-api.polymarket.com/events?active=true&closed=false&limit=50&order=volume24hr&ascending=false` | 官方 Gamma JSON API；按标签白名单/黑名单保留 AI/科技与宏观/财经/地缘事件（剔除体育/电竞/娱乐/短线币价赌局），过滤 24h 成交额/流动性 `< $5K` 盘口；优先入选 24h 赔率异动（`≥8%`）或 24h 新上线事件，再按 24h 成交额补足 Top 10，仅展示最领先选项赔率与 24h 变化 |

---

## 二、 核心执行流程

### 阶段 1 & 2：运行确定性脚本落盘纯英文原始清洗池 `daily-alpha/raw/{YYYY-MM-DD}.md`

直接执行本技能附带的抓取脚本（以实际安装路径为准，默认输出根目录为当前工作区 `.`，默认时区 `Asia/Shanghai`）：

```bash
python3 <skill_dir>/scripts/fetch_daily_alpha.py \
  --output-dir <工作区根目录，默认 .> \
  --tz Asia/Shanghai
```

可选参数：`--window-hours`（默认 `25`，即 24h + 1h 缓冲）、`--history-days`（默认 `2`，跨日去重扫描天数）、`--timeout`（默认 `15` 秒）。

**脚本自动完成以下工作**：
1. 按指定 `--tz` 确定基准日期 `{YYYY-MM-DD}`（避免 UTC `00:00` 跨日偏移）。
2. 并发拉取 9 大信源并按逐源规则清洗，单源失败自动记录原因不阻断。
3. 扫描 `<output-dir>/daily-alpha/raw/` 下前 `--history-days` 天的历史 `{YYYY-MM-DD}.md`（兼容回退扫描 `<output-dir>/{YYYY-MM-DD}.md` 旧路径），对规范化后的历史链接执行比对：若条目已在近两日出现过，**保留条目但打上 `` `[延续]` `` 软标记**。
4. 直接将**纯英文原始清洗池**写入 `<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md`（目录自动创建，同名文件直接覆盖），包含顶部概览、9 信源抓取状态汇总表与两大板块全量条目（原始英文标题、精确原文链接、发布时间、关键热度指标与清洗摘要），并在 stdout 输出汇总 JSON（含 `raw_output_path`、`top10_output_path` 与统计计数）。

> 若运行环境无 Python 3.9+，可按第一节逐源规则降级使用 PowerShell / `curl` 抓取并按相同纯英文结构落盘 `<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md`。

---

### 阶段 3：语义去重、共振加权、跨日降权与联网补全

使用 `read_file` 读取阶段 1 & 2 落盘的 `<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md`，通读全量清洗池并执行以下四步加工：

1. **语义去重与共振加权**：
   - 将不同信源报道的同一底层事件合并为单一候选话题，汇总关联信源与链接，并标注共振层级：
     - **🔥 跨界高热**：同时出现在 `AI/科技` 与 `财经/投资` 两大赛道（兼具技术突破与资本/宏观影响）。
     - **⚡ 同赛道共振**：在同一赛道内 2 个及以上顶级信源同时出现。
     - **📌 单源首发**：仅单一信源出现，但具备极高原创深度或早期信号价值（如 GitHub Trending 突发爆火项目、HF Daily Papers 高赞前沿论文、FT/WSJ 独家深度报道）。
2. **跨日 `[延续]` 降权**：
   - 对带有 `[延续]` 标记的历史在榜条目**默认降低评选权重**，避免同一旧闻或常规开源项目连续霸榜；仅当该事件在过去 24 小时出现**重大新进展、关键数据反转或跨赛道新爆发**时，才允许再次入选并注明最新增量。
3. **去噪与三维度综合打分，精选 Top 10**：
   - 剔除水文、口水仗、无实质增量公关通稿、花边八卦及低相关性个人理财/生活专栏。
   - 综合以下三维度动态择优精选 **Top 10**（**不硬卡两赛道固定配比**，周末或海外休市日自然向高信噪比 AI/科技条目倾斜）：
     1. **跨平台影响力**：多源共振范围与社区互动量（HN Points/Comments、HF Upvotes、GitHub 热度）。
     2. **深度挖掘潜力**：背后是否存在技术范式突破、商业逻辑重构、产业链冲击或宏观定价变化。
     3. **赛道相关性**：是否强相关于 AI/科技 或 财经/投资 核心命题。
4. **按需联网补全**：
   - 对进入 Top 10 候选但全量池仅有一句话摘要或信息不全的条目（常见于 Bloomberg、FT、WSJ、HN 纯外链），**必须调用联网搜索工具**核实核心数据（金额、估值、基准指标、财报口径、官方公告与争议焦点），确保事实准确、言之有物。

---

### 阶段 4：落盘 Top 10 精选日报并同步在对话完整直出

将最终选出的当日 Top 10 选题完成**双重交付**（全中文编写，**严禁输出任何中英文 Deep Research Prompt 代码块**，也不要复述原始清洗池内容）：

1. **写入 Top 10 存档文件**：将完整 Top 10 报告写入 `<output-dir>/daily-alpha/{YYYY-MM-DD}.md`（同名直接覆盖）。存档文件为干净的独立日报（不含末尾“请回复编号...”的对话互动提示语），顶部元信息中使用相对链接 `[raw/{YYYY-MM-DD}.md](raw/{YYYY-MM-DD}.md)` 指向当天原始清洗池，便于在网盘、Git 或笔记软件中跨端跳转。
2. **在当前对话完整直出 Top 10**：将同样的 Top 10 内容在当前对话回复中完整输出，顶部同时附上**Top 10 存档**与**原始情报池**两个可点击的 `file://` 链接，并在末尾追加选号引导。

**严格格式规范**：
顶部简要交代 9 信源抓取状态与文件链接，紧接展开 Top 1 ~ Top 10。每条选题**必须严格包含以下 4 项**，缺一不可：

```markdown
# {YYYY-MM-DD} Daily Alpha Top 10

> **信源状态**：9 个信源成功 X 个（受限或降级源简要注明原因；共清洗 N 条，其中延续 M 条） | **Top 10 存档**：[`daily-alpha/{YYYY-MM-DD}.md`](file:///绝对路径/daily-alpha/{YYYY-MM-DD}.md) | **原始情报池**：[`daily-alpha/raw/{YYYY-MM-DD}.md`](file:///绝对路径/daily-alpha/raw/{YYYY-MM-DD}.md)
> **筛选基准**：跨平台影响力 × 深度挖掘潜力 × 赛道相关性（`[延续]` 条目默认降权）

---

### Top 1. [话题中文标题]
1. **话题标题与信源**：[英文原标题 / 中文标题](主信源原文链接)
   - **共振标签**：🔥 跨界高热（或 ⚡ 同赛道共振 / 📌 单源首发）
   - **覆盖信源**：Techmeme ([链接](...))、Hacker News ([讨论](...))、Bloomberg ([链接](...))
2. **一句话核心事件**：用一句客观、高信息密度的话讲清“谁在什么时间做了什么，核心数据/结果是什么”。
3. **入选理由**：阐述为什么值得花时间做深度研究（例如：技术壁垒如何被打破、对上下游商业模式的冲击、资本市场定价逻辑的变化或潜藏的二阶效应）。
4. **研究切入点建议**：1~2 句中文说明建议切入的独特研究视角与核心追问方向。

---
（Top 2 ~ Top 10 格式同上）
```

**对话末尾互动引导**：
在对话输出的 Top 10 末尾用清晰提示语邀请用户选择要做深度研究的话题（例如回复 `1`、`Top 2`，支持多选如 `1, 3`，也可附带自定义追问角度），随后**结束当前回复并等待用户指令**（**严禁未经用户选择自动启动深度研究**）。

---

### 阶段 5（可选）：用户选定话题后的深度研究闭环

当用户在后续消息中选定一个或多个 Top 话题时，按以下规程执行深度研究并落盘：

1. **多选顺序执行**：若用户一次选择多个话题，按用户指定顺序逐个完成深度研究并分别落盘。
2. **加载深度研究工作流（自动检测 + 优雅降级）**：
   - 优先检测并使用当前工作区或环境中的 `deep-research` 技能（例如 `<output-dir>/.agents/skills/deep-research/SKILL.md` 或全局已加载的 `deep-research` 技能），遵循其多代理并行研究与一手信源核验流程；
   - 若当前环境未安装 `deep-research` 技能，则自行将话题拆解为 3~4 个非重叠研究维度，并行调用研究子代理（或分段联网检索）围绕一手信源（官方公告、财报/SEC 文件、论文、技术博客、基准测试）完成交叉取证。
3. **组装研究输入**：
   - 先回读当天原始清洗池 `<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md`（以及按需参考 Top 10 存档 `<output-dir>/daily-alpha/{YYYY-MM-DD}.md`），提取与所选话题相关的全部信源条目、关键指标与原文链接；
   - 结合 Top 10 报告中该话题的一句话核心事件、入选理由、研究切入点建议以及用户附带的自定义追问角度，在内部动态拆解核心研究问题、正反论点与证伪风险作为检索起点。
4. **中文研报规范（优先于 `deep-research` 默认英文与 Artifact 目录设置）**：
   - **语言**：全中文撰写（保留英文专有名词、技术术语、代码与股票 Ticker）；
   - **结构**：包含顶部 2 句核心摘要、结论导向的结构化深度分析、内联可点击一手出处链接，以及针对信源冲突或信息缺口的「未解问题 / 信息缺口」小节。
5. **写入工作区文件**：
   - 落盘路径：`<output-dir>/deep-research/{YYYY-MM-DD}-{话题名}.md`
   - 命名清洗：`{YYYY-MM-DD}` 与当天全量清洗池日期一致；`{话题名}` 取精炼准确的中文标题，并清除 `/ \ : * ? " < > |` 等非法文件名字符；`deep-research/` 目录不存在时自动创建，同名文件直接覆盖。
6. **对话简要反馈**：
   - 落盘完成后，仅在对话中输出核心结论摘要与可点击的 `file://` 报告链接（不重复贴出全文），并提示用户可继续选择其余 Top 话题开展深度研究。
