---
name: daily-alpha
description: 每日 AI/科技 与 财经/投资 情报聚合及 Deep Research 选题技能。当用户触发“daily-alpha”、“每日情报”、“今日 Alpha”、“海外科技财经日报”或需要从 Techmeme、Hacker News、Hugging Face Daily Papers、GitHub Trending、Bloomberg、FT、CNBC、WSJ 提取高价值选题并生成 Deep Research Prompt 时调用。
---

# Daily Alpha Skill

本技能指导 AI Agent 动态抓取全球 **AI / 科技** 与 **财经 / 投资** 两大核心赛道的 8 个高信噪比海外数据源（7 个标准 RSS + 1 个官方 JSON API），完成 24 小时清洗、语义去重与跨平台共振加权、按需联网补全、深度价值评分，最终在 Agent 当前实际工作的工作区目录下落盘全量清洗池 `{YYYY-MM-DD}.md`，并直接在对话中完整输出精选 Top 10 选题报告。

> **执行原则**：
> - **自适应抓取**：根据当前运行环境选择最可靠的工具拉取各数据源（优先 Python `requests`/`urllib` + `xml.etree.ElementTree`/`json` 或 `feedparser`；无 Python 环境时使用 PowerShell `Invoke-WebRequest` 或 `curl`，必要时辅以网页/搜索工具）。
> - **事实核验与按需补全**：对仅有标题或一句话摘要的高热条目（尤其是 Bloomberg、FT、WSJ），严禁凭标题臆测内容，必须按需联网检索核实关键事实与数据后再做评估。
> - **单源容错与零阻断**：任一信源请求超时、被限流或解析异常时，记录失败原因并基于其余成功信源继续完成聚合，严禁中断整个日报产出。

---

## 一、 8 大核心数据源与逐源获取指南

所有条目统一提取以下 6 个核心字段：
`title`（标题）、`link`（原文链接）、`summary`（摘要/描述清洗文本）、`published`（发布时间，统一换算为本地时间或标明时区）、`source`（信源名称）、`category`（赛道分类：`AI/科技` 或 `财经/投资`）。

### 赛道 A：AI / 科技（4 个信源）

| 序号 | 信源名称 | 生态位与价值 | 标准抓取地址 |
| :--- | :--- | :--- | :--- |
| 1 | **Techmeme** | 硅谷科技圈“第一头条”，人工+算法精选，几乎零水文 | `https://www.techmeme.com/feed.xml` |
| 2 | **Hacker News** | 全球极客与创投风向标，自带投票机制，技术与商业争议度高 | `https://hnrss.org/frontpage` |
| 3 | **Hugging Face Daily Papers** | 开源大模型与前沿 AI 研究大本营，自带社区 Upvotes 投票与机构/代码库标注 | `https://huggingface.co/api/daily_papers` |
| 4 | **GitHub Trending** | 捕捉突发爆火的开源 AI 工具/框架，比主流媒体早 3-7 天 | `https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml` |

**AI / 科技赛道逐源解析规则**：

1. **Techmeme** (`https://www.techmeme.com/feed.xml`)
   - **格式与字段**：标准 RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（带 `-0500` 时区）、`description`。
   - **清洗要点**：`description` 为 HTML 片段，常包含主文章导语与多家媒体的关联评论链接，需剥离 HTML 标签保留纯文本核心摘要。
   - **时间判定**：严格按 `pubDate` 过滤过去 24 小时（允许 ±1 小时时区/抓取缓冲）。

2. **Hacker News** (`https://hnrss.org/frontpage`)
   - **格式与字段**：标准 RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（`+0000`）、`description`、`comments`。
   - **清洗要点**：`link` 指向原文外链，`comments` 指向 HN 讨论帖；`description` 中包含 `Points`（点赞数）与 `Comments`（评论数），**务必提取这两个热度指标**用于后续加权。**噪音过滤**：凡是标题包含 `Is Hiring` 或 `Hiring` 的 YC 招聘广告条目直接丢弃。
   - **时间判定**：榜单类信源，保留过去 24 小时内发布或当前仍在 Frontpage 的高热条目。

3. **Hugging Face Daily Papers** (`https://huggingface.co/api/daily_papers`)
   - **格式与字段**：官方公开 JSON API，返回数组，每个元素包含 `title`、`summary`、`numComments`、`organization.fullname` 及嵌套 `paper` 对象（含 `paper.id`、`paper.upvotes`、`paper.submittedOnDailyAt`、`paper.githubRepo`、`paper.githubStars`）。
   - **字段映射与清洗要点**：
     - 原文链接统一构造为 `https://huggingface.co/papers/{paper.id}`；若存在 `paper.githubRepo` 一并保留。
     - **务必提取 `paper.upvotes`（社区点赞数）与 `organization.fullname`（所属实验室/机构）**用于热度加权与价值判断。
     - 按 `paper.upvotes` 降序筛选前 15 条高热条目，`summary` 仅截取前 300 字符提炼核心突破，避免学术摘要过长挤占上下文。
   - **时间判定**：以 `paper.submittedOnDailyAt`（入选当日精选榜时间，而非 arXiv 原始 `publishedAt`）为准，保留当前日榜的高赞论文。

4. **GitHub Trending** (`https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml`)
   - **格式与字段**：RSS 2.0，`<item>` 包含 `title`、`link`、`description`、`content`。
   - **关键注意**：**`<item>` 节点本身通常没有 `pubDate`**（仅 `<channel><pubDate>` 标示榜单生成时间）。严禁因缺少条目级 `pubDate` 而误过滤！保留当前在榜的全部项目。
   - **清洗与截断要点**：该源的 `description` 常内嵌整份 README（单条可达 5KB~25KB），**必须剥离 HTML 标签并截断至前 300~500 字符**，提取仓库名、核心用途与技术亮点，重点关注 AI/Agent/LLM/Infra 类项目，剔除纯刷榜或无清晰用途的空壳仓库。

---

### 赛道 B：财经 / 投资（4 个信源）

| 序号 | 信源名称 | 生态位与价值 | 标准 RSS 抓取地址 |
| :--- | :--- | :--- | :--- |
| 5 | **Bloomberg Markets** | 机构视角，全球宏观与市场权威信源（RSS 标题+摘要免费，足够发现选题） | `https://feeds.bloomberg.com/markets/news.rss` |
| 6 | **Financial Times (FT) Markets** | 全球资本市场与宏观政策权威机构视角，深度聚焦主权债、汇率、并购与跨国监管 | `https://www.ft.com/markets?format=rss` |
| 7 | **CNBC World** | 欧美最快财经突发媒体之一，无付费墙，可直接读取全文 | `https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362` |
| 8 | **WSJ Markets** | 华尔街一线机构与美股/科技资本核心信源，深度聚焦财报估值、交易结构与产业资本博弈 | `https://feeds.content.dowjones.io/public/rss/RSSMarketsMain` |

**财经 / 投资赛道逐源解析规则**：

5. **Bloomberg Markets** (`https://feeds.bloomberg.com/markets/news.rss`)
   - **格式与字段**：RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（`GMT`）、`description`。
   - **清洗与补全要点**：摘要通常极简（仅一句话），进入 Top 10 候选时**必须触发联网补全**，搜索该事件的关键数据（涨跌幅、估值、政策口径、涉及主体）。
   - **时间判定**：严格按 `pubDate` 过滤过去 24 小时（±1h 缓冲）。

6. **Financial Times (FT) Markets** (`https://www.ft.com/markets?format=rss`)
   - **格式与字段**：标准 RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（`GMT`）、`description`。
   - **清洗与补全要点**：`description` 为一句话精炼导语，进入 Top 10 候选时按需联网检索补全关键数据与市场背景。
   - **时间判定**：严格按 `pubDate` 过滤过去 24 小时（±1h 缓冲）。

7. **CNBC World** (`https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362`)
   - **格式与字段**：RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（`GMT`）、`description`、`sponsored`、`type`。
   - **清洗要点**：**直接检查 `sponsored` 字段**，若为 `true` 或含广告/推广标识，直接剔除；同时过滤纯地缘政治快讯与无实质增量的大盘滚动直播帖（`Live updates`）。CNBC 通常无付费墙，需要时可直接读取 `link` 原文补全 Bloomberg/FT/WSJ 同题材的完整数据与引述。
   - **时间判定**：严格按 `pubDate` 过滤过去 24 小时（±1h 缓冲）。

8. **WSJ Markets** (`https://feeds.content.dowjones.io/public/rss/RSSMarketsMain`)
   - **格式与字段**：标准 RSS 2.0，`<item>` 包含 `title`、`link`、`pubDate`（`GMT`）、`description`。
   - **清洗与补全要点**：摘要简练（约 80~150 字符）且原文有付费墙，进入 Top 10 候选时**必须触发联网补全**，核实财报口径、估值倍数、监管进展与争议焦点；剔除与市场/产业投资关联度低的生活消费类专栏。
   - **时间判定**：严格按 `pubDate` 过滤过去 24 小时（±1h 缓冲）。

---

## 二、 核心执行流程

### 阶段 1：并发拉取与字段标准化

1. 确定当前基准时间（UTC 与本地时间）及目标日期 `{YYYY-MM-DD}`。
2. 对上述 8 个信源发起 HTTP GET 请求（建议设置 10~15 秒超时，携带标准 `User-Agent: Mozilla/5.0 (compatible; DailyAlphaBot/1.0)`，并发执行以提高效率）：
   - **Python 环境可用时**：优先使用 `urllib.request`/`requests` + `xml.etree.ElementTree`/`json`（或 `feedparser`）拉取并解析为统一的 JSON 结构。
   - **无 Python 环境时**：在 Windows 下可使用 PowerShell `Invoke-WebRequest` + `[xml]`/`ConvertFrom-Json` 解析，macOS/Linux 下可使用 `curl` 或内置网页读取工具。
3. 执行各源的**时间窗口过滤**与**基础去噪**（剔除 HTML 标签、空条目、`sponsored` 广告、超出 24 小时窗口的新闻条目）。
4. 记录每个信源的抓取状态（成功条数、失败/限流原因），确保任何单源失败不阻断后续阶段。

---

### 阶段 2：落盘全量抓取清洗池 `{YYYY-MM-DD}.md`

将阶段 1 清洗后的全部有效条目，直接写入 Agent 当前实际工作的工作区目录下的 **`{YYYY-MM-DD}.md`**（若用户指定了其他输出目录，则写入指定目录）。

**`{YYYY-MM-DD}.md` 规范结构**：
- **顶部概览**：生成时间、覆盖时间窗口（过去 24 小时）、8 个信源的抓取状态汇总表（信源名称 / 赛道 / 状态 / 有效条目数 / 备注）。
- **正文分组**：按 `一、AI / 科技赛道` 和 `二、财经 / 投资赛道` 两大板块组织，板块内按信源分小节列出全部有效条目。
- **单条格式**：保留英文原标题并附简明中文翻译、直达原文链接、发布时间、一句话摘要。

```markdown
# {YYYY-MM-DD}

> **抓取时间**：{YYYY-MM-DD HH:mm} | **时间窗口**：过去 24 小时及当前在榜 | **有效条目**：共 N 条

## 信源抓取状态
| 信源 | 赛道 | 状态 | 有效条目 | 备注 |
| :--- | :--- | :--- | :--- | :--- |
| Techmeme | AI/科技 | ✅ 成功 | 15 | - |
| ... | ... | ... | ... | ... |

---

## 一、AI / 科技赛道
### 1. Techmeme
- **[英文原标题](原文链接)** — 中文简译
  - 发布时间：`YYYY-MM-DD HH:mm` | 摘要：...
...

## 二、财经 / 投资赛道
### 5. Bloomberg Markets
...
```

---

### 阶段 3：语义去重、共振加权与按需联网补全

Agent 通读全量清洗池，执行以下三步深度加工：

1. **语义去重与共振加权**：
   - 将不同信源报道的同一底层事件合并为单一候选话题（例如 Techmeme、Hacker News 和 Bloomberg 同时报道同一家 AI 公司的融资、产品发布或监管事件）。
   - 合并所有关联信源与链接，并根据共振范围标注层级：
     - **🔥 跨界高热**：同时出现在 `AI/科技` 与 `财经/投资` 两大赛道（说明事件兼具技术突破与资本/宏观影响）。
     - **⚡ 同赛道共振**：在同一赛道内的 2 个及以上顶级信源同时出现。
     - **📌 单源独家/首发**：仅单一信源出现，但具备极高原创深度或早期信号价值（如 GitHub Trending 突发爆火项目、Hugging Face Daily Papers 高赞前沿论文、FT/WSJ 独家深度报道）。
2. **过滤与三维度综合打分**：
   - **剔除噪音**：彻底剔除纯水文、社区口水仗、无实质进展的公关通稿或花边八卦。
   - **打分选出 Top 10**：
     1. **跨平台影响力**：是否在多个顶级源引发共振，或拥有极高的社区互动量（HN Points/Comments、HF Daily Papers Upvotes、GitHub 开源热度）？
     2. **深度挖掘潜力**：背后是否有技术范式突破、商业逻辑重构、产业链冲击或宏观趋势变化（是否值得投入时间做 Deep Research）？
     3. **赛道相关性**：是否强相关于 AI/科技 或 财经/投资 核心命题？
3. **按需联网补全**：
   - 对进入 Top 10 候选但原文仅给了一句话摘要或信息不全的条目（常见于 Bloomberg、FT、WSJ、Hacker News 纯外链），**Agent 必须主动调用联网搜索或网页读取工具**，核实核心数据（金额、基准测试指标、财报数字、官方口径、多方争议焦点），确保后续“一句话核心事件”和“入选理由”言之有物、事实准确。

---

### 阶段 4：在对话中直接输出精选 Top 10 选题报告

将最终选出的当日最有价值的 10 个选题，直接在当前对话回复中以完整 Markdown 输出，全中文编写，其中 Deep Research Prompt 使用英文编写以获得最佳的一手英文信源检索深度，并附简短中文切入说明。

**对话输出严格格式规范**：
顶部简要交代信源抓取状态与全量清洗池文件链接，紧接展开 Top 1 ~ Top 10。每条选题**必须严格包含以下 4 项**，缺一不可：

```markdown
# {YYYY-MM-DD} Daily Alpha Top 10

> **信源状态**：8 个信源成功 X 个，受限或降级源简要注明原因 | **全量情报池**：[`{YYYY-MM-DD}.md`](file:///绝对路径/{YYYY-MM-DD}.md)
> **筛选基准**：跨平台影响力 × 深度挖掘潜力 × 赛道相关性

---

### Top 1. [话题中文标题]
1. **话题标题与信源**：[英文原标题 / 中文标题](主信源原文链接)
   - **共振标签**：🔥 跨界高热（或 ⚡ 同赛道共振 / 📌 单源首发）
   - **覆盖信源**：Techmeme ([链接](...))、Hacker News ([讨论](...))、Bloomberg ([链接](...))
2. **一句话核心事件**：用一句客观、高信息密度的话讲清“谁在什么时间做了什么，核心数据/结果是什么”。
3. **入选理由**：阐述为什么值得花时间做深度研究（例如：技术壁垒如何被打破、对上下游商业模式的冲击、资本市场定价逻辑的变化或潜藏的二阶效应）。
4. **Deep Research 切入角度建议**：
   - *研究切入点*：（1~2 句中文说明建议切入的独特视角）
   - *Deep Research Prompt*（可直接复制使用，**严禁套用千篇一律的八股文，必须根据该话题的本质动态定制追问与结构**）：
     ```text
     Conduct a deep research analysis on [Topic/Event with exact date, entities, and key verified anchors].
     Tailor your investigation to the core tension of this specific topic (2–4 sharp, non-generic research questions covering its key mechanism, industry/market impact, and the strongest counter-argument or falsification risk—explicitly separating verified primary facts from speculation).

     Standards & style:
     - Prioritize primary sources (official filings, engineering blogs, papers, benchmarks, transcripts, or developer threads) over secondary summaries, citing exact sources for key numbers.
     - Write in Chinese (keep technical terms, tickers, and proper nouns in English).
     - Lead with a sharp core takeaway, use clear conclusion-driven headings, and adapt the layout naturally to the topic (use tables or timelines where they clarify comparisons, and deeper prose where nuance matters). Cut generic background filler and keep the signal-to-noise ratio high.
     ```

---
（Top 2 ~ Top 10 格式同上）
```

---

## 三、 交付与交互规范

1. **全量文件落盘**：确保 Agent 当前工作区目录下的全量清洗池 `{YYYY-MM-DD}.md` 已成功写入，对话中不要复述全量清洗池的内容。
2. **Top 10 对话直出**：严格按阶段 4 格式在对话回复中直接输出完整 Top 10 内容，顶部附 8 个信源抓取状态摘要与 `{YYYY-MM-DD}.md` 可点击链接，随后直接展开 Top 1 ~ Top 10 的全部 4 项及可直接复制的英文 Deep Research Prompt。
