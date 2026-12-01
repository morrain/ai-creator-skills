# Step 4: 逐单元渲染 9:16 竖屏视频片段（及可选 16:9 宽屏片段）

> **引擎分叉**：默认使用 **Google Flow 引擎 (`--engine flow`)**，执行下方 **B. Google Flow 引擎规程**；若显式指定 `--engine hyperframes`，执行 **A. HyperFrames 引擎规程**。

---

## A. HyperFrames 引擎规程（`--engine hyperframes`）

### 详细渲染规程与 SubAgent 调度原则

1. **⚠️ Step 4 核心调度原则 (SubAgent Batch Dispatch Mandate)**：
   - **🔒 主 Agent 工具排他锁 (Main Agent Tool Lock Mandate)**：在 Step 4 渲染阶段，**主 Agent 自身的唯一许可工具动作是调用 `invoke_subagent`**！**绝对禁止主 Agent 亲自调用 `write_to_file`、`replace_file_content` 或 `multi_replace_file_content` 撰写、创建或编辑 `unit_XX/index.html` 文件**！主 Agent 必须严格扮演“调度指挥官”的角色，把所有 HTML 代码编写、GSAP 动画挂载与 MP4 渲染导出任务，封包移交给 `invoke_subagent` 唤起的 SubAgent 独立进程执行。
   - **首单元独立渲染与确认后意见分析继承 (Unit 01 Review & Post-Approval Inheritance Mandate)**：
     - **第一个单元 `unit_01` 必须单独渲染并率先提交人工审核**（Batch 0：仅包含 `unit_01`），在对话框呈报视频 MP4 超链接路径 `[unit_01.mp4](file://<workspace-abs-path>/<article-slug>/assets/video/unit_01/unit_01.mp4)` 给人类主编。
     - **极速修改迭代**：若主编对 `unit_01` 提出修改意见，Agent 仅对 `unit_01` 进驻修改并重新呈报，直至主编满意。
     - **确认通过后的通用规则提炼与落盘固化 (Mandatory Disk Persistence of Style Rules)**：**只有当 `unit_01` 最终获得主编显式“确认/通过”后，主 Agent 才可以集中分析此前针对 `unit_01` 提出的全部修改意见与定稿特征**。主 Agent 将其中适用于全片的通用规则（如调整全局花字字号、背景高光强度、IP Mascot 默认缩放/位置、动画平滑度或特定主题色）提炼汇总为 `[inherited_style_rules]` 契约，**强制落盘写入 `./assets/video/inherited_style.md` 文件**。
   - **后续单元免打扰批量连续渲染 (Uninterrupted Batch Rendering for Unit 02..N)**：
     - 主编确认 `unit_01` 并输出通用风格规则后，对于 `unit_02` 至 `unit_N`，主 Agent 将其划分为每 3 ~ 4 个单元为一个 Batch (如 Batch 1: `unit_02` ~ `unit_05`, Batch 2: `unit_06` ~ `unit_09`)。
     - **全 Batch 强制契约继承 (Mandatory Multi-Batch Inheritance)**：主 Agent 唤起**每一个** Batch（包括 Batch 1, Batch 2, Batch 3 ... Batch N）的 SubAgent 时，必须在 Prompt 中重复透传 `[inherited_style_rules]` 文本，且要求 SubAgent 进驻时显式 `view_file` 读取 `./assets/video/inherited_style.md`，确保后续所有批次 100% 承接通用样式契约！
     - **后续 Batch 渲染过程中绝对不进行人工停顿审核**！主 Agent 连续自动唤起 SubAgent，每个 Batch 渲染成功后直接自动开启下一 Batch，直至 `unit_N` 全部完成，最大化提升效率并封堵 Token 膨胀。
   - **⚠️ 全量单元完成统一人工终审卡点 (Final Full-Video Human Gate)**：
     - 当全量单元（`unit_01` 至 `unit_N`）渲染导出全部完成后，主 Agent **必须强制停顿**，在对话框结构化呈报全量单元视频切片 MP4 超链接路径 `[unit_XX.mp4](file://<workspace-abs-path>/<article-slug>/assets/video/unit_XX/unit_XX.mp4)`，等待人类主编进行全片第二次（最终）审核。主编确认“确认”、“通过”或“同意”后，方可切入 Step 5 合成成品视频。若主编对特定单元提出修改意见，仅针对该单元重新渲染呈报。
   - **极简 SubAgent 交付协议 (Compact Tool Output Protocol)**：SubAgent 完成渲染后，**严禁将详细的代码、抓帧日志或排查过程返回给主 Agent**，只允许返回最简状态标记与产物路径，彻底封堵主 Agent 侧的对话历史膨胀。
   - **强制 SubAgent 写入权限 (SubAgent TypeName Mandate)**：唤起 SubAgent 时**必须显式设置 `TypeName: "self"`**，确保具备文件写入与代码编辑权限。
   - **严禁编写批量 Shell 脚本**：绝对禁止 Agent 编写替代渲染的 Python 脚本或在主进程中直接批量 Shell 渲染，必须逐批次唤起 SubAgent 执行。

2. **批次渲染与 SubAgent 提示词模板**：
   - 调用 `invoke_subagent`（**必须设置 `TypeName: "self"`**），传入超紧凑提示词模板：
     ```text
     请处理批次单元目录：./assets/video/unit_XX 至 ./assets/video/unit_YY。
     【继承首单元通用样式规则】: 显式读取 ./assets/video/inherited_style.md 与文本：[inherited_style_rules]

     针对批次内的每一个单元：
     1. 进驻单元目录，读取 BRIEF.md、./assets/video/inherited_style.md 及 HyperFrames 主控技能（.agents/skills/hyperframes/SKILL.md），并严格遵守 [inherited_style_rules]。
     2. 严格按 BRIEF.md 契约完成 index.html 代码编写。
     3. ⚠️ **静态原点代码审查**：渲染前核验 index.html，确认所有 SVG 旋转/缩放/倾斜动画构件均**强制使用 GSAP svgOrigin: "X Y" 锁死 viewBox 绝对轴心（绝对禁止使用 CSS transformOrigin，避免包围盒偏移导致脱臼甩尾）**，且禁止 CSS 与 GSAP 同时控制同一构件导致闪烁争用。
     4. 运行渲染命令：
        npx hyperframes render "./assets/video/unit_XX" --output="./assets/video/unit_XX/unit_XX.mp4" --resolution portrait
     5. ⚠️ **动态撕裂与脱离自检**：使用 ffmpeg 在 0.5s、mid、end 抽取 3 张自检截图存入 ./assets/video/unit_XX/frames/ 目录，执行视效硬检（核验无小字、无异常遮挡、原点无甩飞、阀门/指针等构件无脱离底座现象，以及 IP 手臂节点无闪烁跳变与撕裂）。
     6. 若需生成 16:9 宽屏版 (仅在用户显式指令时)，先将 9:16 产物与契约备份存盘（unit_XX.mp4 -> unit_XX_9x16.mp4、BRIEF.md -> BRIEF_9x16.md、index.html -> index_9x16.html），再将 BRIEF.md Frontmatter aspect 改为 1920x1080 并重新渲染导出 unit_XX_16x9.mp4。

     【极简交付契约】全部单元完成后，请严格仅回复以下最简格式（严禁包含代码或长日志）：
     `[BATCH SUCCESS] Batch unit_XX..unit_YY 制作完成。产物路径: ./assets/video/unit_XX/unit_XX.mp4 等。自检结论: 均通过。`
     ```

---

## B. Google Flow 引擎规程（默认 `--engine flow`）

1. **专职 SubAgent 定义与浏览器底座（目标地址：`https://flow.google.com`）**：
   - **定义 `flow-operator` 专家 SubAgent**：主 Agent 通过 `define_subagent`（必须开启 `EnableMCPTools: true` 与 `EnableWriteTools: true`）定义 Google Flow 端到端操作专家 `flow-operator`，主 Agent 自身**不直接操作网页、不直接轮询、不直接跑 FFmpeg**，仅负责调度与接收极简交付结果，彻底隔离 DOM 快照与渲染日志。
   - **优先使用 `chrome-devtools` MCP**：`flow-operator` 连接本机已登录 Google 账号的 Chrome 访问 `https://flow.google.com`，上传 `./<article-slug>/assets/video/mascot_ref.png` 作为角色参考图。
   - **若环境无 `chrome-devtools` MCP（降级使用内置 `browser` SubAgent）**：先将 `mascot_ref.png` 拷贝至 `<Artifact Directory Path>/browser_sandbox/uploads/mascot_ref.png`（仅传文件名 `mascot_ref.png`），使用 `Model: "flash"` 打开 `https://flow.google.com`。若遇登录、人机校验或域名拦截，立即暂停请用户接管（或由用户人工下载 `unit_XX_raw.mp4` 后交由 `flow-operator` 执行本地固化）。
   - **默认单比例策略**：仅生成主目标比例（默认 `9:16`，或 `--aspect 16:9`），**不在每单元后询问是否生成第二比例**（仅当用户显式要求双比例时才额外生成）。

2. **首单元 `unit_01` 优先生成与验片定调**：
   - 主 Agent 单独唤起 `flow-operator` 处理 `unit_01`：
     1. 读取 `unit_01/FLOW_BRIEF.md`，在 `https://flow.google.com` 上传 `mascot_ref.png`、填入英文 Prompt、选择对应比例与时长档位，下载生成视频存为 `unit_01/unit_01_raw.mp4`。
     2. 本地执行单元级音画字幕固化脚本：
        ```bash
        python3 skills/flow-video/scripts/compose_flow_unit.py \
          --raw-video ./<article-slug>/assets/video/unit_01/unit_01_raw.mp4 \
          --audio ./<article-slug>/assets/video/unit_01/public/audio.mp3 \
          --timestamps ./<article-slug>/assets/video/unit_01/public/timestamps.json \
          --unit-id "Unit 01" \
          --aspect 9:16 \
          --output ./<article-slug>/assets/video/unit_01/unit_01_9x16.mp4
        ```
     3. 对 `unit_01_9x16.mp4` 抽取首/中/尾帧自检（对照 `skills/flow-video/references/flow_reviewer_standards.md`）；若遇生成失败、严重文字噪点或画风崩坏，自动微调参数或重试最多 1~2 次。
     4. 仅向主 Agent 返回极简状态与产物路径。
   - 主 Agent 呈报 `[unit_01_9x16.mp4](file://<workspace-abs-path>/<article-slug>/assets/video/unit_01/unit_01_9x16.mp4)` 给主编审核。通过后方可继续批量生成 `unit_02..N`。

3. **后续单元 Batch 队列并发与异常自愈 (`unit_02..N`)**：
   - 主编确认 `unit_01` 定调后，主 Agent 将 `unit_02` 至 `unit_N` 划分为每 **3~4 个单元为一个 Batch**，每次唤起**单个** `flow-operator` SubAgent（避免多个 SubAgent 同时抢占同一 `chrome-devtools` MCP 会话导致页面焦点冲突）。
   - `flow-operator` 在单批内执行流水线批处理：
     - 在 Chrome 内按队列批量提交 **2~4 个任务**并轮询下载各自的 `unit_XX_raw.mp4`；
     - 逐个运行 `compose_flow_unit.py` 产出 `unit_XX_<aspect>.mp4` 并抽帧自检（遇坏片自动重试最多 1~2 次，若达重试上限仍异常则在极简回报中标记该单元需人工介入）；
     - **极简交付契约**：严禁返回 DOM 快照或长日志，仅返回 `[FLOW BATCH SUCCESS] Batch unit_XX..unit_YY 完成，产物路径: ...`。

4. **全片终审卡点**：
   - 全量单元完成后，主 Agent 结构化呈报全部 `unit_XX_<aspect>.mp4` 超链接等待主编终审，获批后切入 Step 5（[`render_final_video.py`](../../video-renderer/scripts/render_final_video.py) 无损拼接，无需任何改动）。
