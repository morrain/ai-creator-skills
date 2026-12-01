---
name: workflow-learn
command: /workflow-learn
description: 审稿规则自动研判与自进化沉淀 Protocol。在人工审核/修饰环节自动研判意见通用度并呈报提炼卡片，经过确认后沉淀落盘为长期规则；亦支持用户发送 /workflow-learn 手动触发提炼。
---

# 🧠 审稿规则自动研判与自进化沉淀 Skill (Targeted Review Tuner Skill)

本 Skill 为 `ai-creator-skills` 项目的多环节精准自进化闭环管道。它既作为各业务 Workflow 在人工审核环节调用的**通用规则研判与沉淀 Protocol**，也保留 `/workflow-learn` 作为手动提炼命令。

---

## 核心设计原则

1. **人工审核意见自动研判**：在人工卡点（Human Gate）接收用户修饰意见或磁盘修改后，自动区分“通用审核标准”（格式/美学/避坑）与“单次特例修改”（特定新闻/数据纠错），仅对高置信度（≥ 80%）通用标准发起沉淀。
2. **非阻断式提炼卡片呈报**：在成果交付/推进下一阶段的回复末尾，以非阻断方式附加 `💡 【自进化规则提炼卡片】`，不中断主流程生成。
3. **异步确认与静默落盘 (Asynchronous Confirmation Parser)**：在随后的对话中捕获主编回复的“确认沉淀”、“同意”或规则编号，静默写入 `./learnings/<phase_id>.md`。
4. **动态蒸馏去重与冲突覆盖**：最新选中的规则自动覆盖旧冲突规则。
5. **硬性容量上限与滑动淘汰**：黑名单上限 10 条、范例上限 5 条、硬指标上限 5 条，超限 FIFO 淘汰。
6. **底层 Skill 零污染**：演进规则全量独立落盘在项目根目录 `./learnings/` 中。

---

## 阶段流程与 Reference 映射

详细步骤说明、通用度研判算法与 `phase_id` 路由表请参阅：
[references/stage_details.md](file:///Users/morrain/Documents/codes/ai-creator-skills/skills/workflow-learn/references/stage_details.md)

1. **步骤一 (自动研判)**：在人审节点识别 `phase_id`，对比磁盘最新文件与修饰意见，运行通用度研判算法。
2. **步骤二 (非阻断卡片呈报)**：若存在通用标准，在回复尾部呈现 `💡 【自进化规则提炼卡片】`。
3. **步骤三 (异步确认)**：在后续对话中监听“确认沉淀/同意”关键字，匹配候选快照。
4. **步骤四 (蒸馏落盘)**：蒸馏去重并淘汰，落盘写入 `./learnings/<phase_id>.md`，输出一行静默确认提示。
5. **手动模式 (`/workflow-learn`)**：用户手动发送指令时，对最近一轮审核历史全量归纳呈报并交互选择。

