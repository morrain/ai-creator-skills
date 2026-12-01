# 🧠 自进化反哺业务编排 - 阶段规程与路由映射表

## 确定性环节 ID 路由与增量目标映射表

| 环节 ID (`phase_id`) | 对应创作环节 | 审查目标资产 | 技能默认基线标准 (default_standards) | 项目级增量规则路径 (learnings_file) |
| :--- | :--- | :--- | :--- | :--- |
| **`article_outline`** | 文章大纲阶段 | `./<slug>/outline.md` | `skills/article-writer/references/reviewer_standards.md` | `./learnings/article_outline.md` |
| **`article_content`** | 文章正文阶段 | `./<slug>/<slug>.md` | `skills/article-writer/references/reviewer_standards.md` | `./learnings/article_content.md` |
| **`illustrations`** | 正文插图阶段 | `./<slug>/assets/illustration_*.md` | `skills/illustration-designer/references/illustration_reviewer_standards.md` | `./learnings/illustrations.md` |
| **`weixin`** | 微信公众号阶段 | `./<slug>/mp_article.html` | `skills/wx-formatter/references/mp_reviewer_standards.md` | `./learnings/weixin.md` |
| **`poster_blueprint`**| 海报故事线阶段 | 海报故事线草案 | `skills/poster-designer/references/poster_reviewer_standards.md` | `./learnings/poster_blueprint.md` |
| **`poster_config`** | 单张海报配置阶段 | `./<slug>/assets/poster_*.md` | `skills/poster-designer/references/poster_reviewer_standards.md` | `./learnings/poster_config.md` |
| **`poster_post`** | 海报社媒文案阶段 | `./<slug>/poster_post.md` | `skills/poster-designer/references/poster_reviewer_standards.md` | `./learnings/poster_post.md` |
| **`video_script`** | 讲解剧本阶段 | `./<slug>/assets/video/video_script.json` | `skills/video-script-writer/references/script_reviewer_standards.md` | `./learnings/video_script.md` |
| **`video_unit`**| 视频单元设计阶段 | `./<slug>/assets/video/unit_XX/BRIEF.md` | `skills/video-storyboard-designer/references/storyboard_reviewer_standards.md` | `./learnings/video_unit.md` |

---

## 🔍 意见通用度研判算法 (Feedback Generalization Analysis Algorithm)

当主编在人工卡点（Human Gate）提供修改意见或直接更新磁盘资产时，Agent **隐式运行通用度研判**：

1. **通用标准 (General Standard) 判定依据**（置信度 ≥ 80% 则提炼）：
   - **格式与语法规范**：如“标题禁止使用冒号”、“正文首句禁止过度包装”、“行文段落不能超过3行”。
   - **美学与视觉风格**：如“插图背景必须纯白无杂物”、“海报莫兰迪配色避免高饱和色彩”。
   - **避坑与表达黑名单**：如“禁用‘赋能/闭环/抓手’等虚妄词汇”。
   - **结构与模式要求**：如“案例拆解必须包含‘背景-行动-结果’三要素”。

2. **特例修改 (Topic-Specific Edit) 判定依据**（自动过滤，不发起提炼）：
   - 针对本次特定主题事实的替换（如“把第3段改为M4芯片发布”）。
   - 特定数据或专有名词的纠错（如“GDP增长率修正为5.2%”）。
   - 针对单次实例的字词删减。

---

## 💡 非阻断式“提炼规则候选卡片”呈现格式

若研判出可沉淀的通用标准，Agent 在成果交付/推进下一步的回复**最末尾**附加如下卡片（绝对不阻断主线流程推进）：

```markdown
> 💡 **【自进化规则提炼卡片】** (检测到本次修改包含可沉淀的通用标准)
> - **规则 1** ❌ `[黑名单]` 标题及 H2 级标题中严格禁止使用冒号
> - **规则 2** 🌟 `[风格偏好]` 案例拆解统一采用“背景-行动-结果”三段式
> 
> 💬 *回复“`确认沉淀`”或“`沉淀1`”将自动存盘至 `./learnings/<phase_id>.md`；如无需要请直接忽略或回复下一步指令。*
```

---

## ⚡ 异步确认解析与静默落盘协议 (Asynchronous Confirmation Parser)

1. **状态快照**：Agent 呈报提炼卡片时，在 Session 状态中保留 `unconfirmed_learnings` 规则列表及对应的 `phase_id`。
2. **模糊指令匹配**：当主编在后续任意一轮对话中回复包含 `确认沉淀` / `同意` / `沉淀规则` / `沉淀编号`（如 `沉淀1` 或 `同意1,2`）时：
   - 提取匹配的规则实体，与 `./learnings/<phase_id>.md` 中的已有规则蒸馏去重。
   - 执行 **FIFO 容量淘汰**（黑名单上限 10 条、范例上限 5 条、硬指标上限 5 条，超限淘汰最旧规则）。
   - 写入 `./learnings/<phase_id>.md`。
   - 仅在输出尾部打印一行静默通知：`✅ 已成功将 N 条偏好规则沉淀至 ./learnings/<phase_id>.md`，同时正常处理主编发送的其他业务指令。

---

## 🛠️ 手动触发模式 (`/workflow-learn`)

当用户显式发送 `/workflow-learn` 指令时：
1. 识别当前工作区活跃的 `phase_id`。
2. 收集最近一轮审稿记录与修改历史。
3. 结构化归纳候选规则清单，呈报带编号选项卡片并暂停等待用户选择。
4. 根据用户回复的编号落盘至 `./learnings/<phase_id>.md`。

