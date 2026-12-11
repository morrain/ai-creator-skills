# AI Creator Studio & Skills Suite

面向高级创作者与总编辑的 AI 全流程内容工程化套件，包含文章写作、认知隐喻插图设计、微信公众号离线 HTML 排版、海报设计与动画讲解视频生成。

## Language

**讲解脚本 (Explainer Script)**:
包含逐字口播文案（Voiceover）、画面视觉描述、时间轴划分及 IP 动作指示的结构化视频剧本。
_Avoid_: 视频文案, 剪辑脚本, 稿件

**音画时间轴 (Audio-Visual Timeline)**:
以 TTS 语音音频和字幕时间戳（SRT/JSON）为基准的时间对齐骨架，决定视频的总时长与画面切换切点。
_Avoid_: 时间线, 进度表

**视频单元关键帧 (Unit Keyframe)**:
根据脚本画面描述与 `character_ip.md` 规范在视频单元内部生成的视觉图片或动画片段，包含 IP 角色的具体动作场景。
_Avoid_: 视频画面, 插图, 配图

**IP 动作延续性 (IP Motion Continuity)**:
在从已有长文+插图转化为视频讲解时，继承原正文插图中 IP Mascot（IP 角色，支持自定义路由加载）已经建立的物理隐喻和动作设定，使视频单元中的动作成为文章插图动作的自然延伸。
_Avoid_: 角色重置, 动态重复

**动态动作链 (Motion Chain)**:
将正文插图中的静态 IP 动作解耦并扩展为“引出问题 -> 动作核心 -> 交付结果”的三幕式动态链，作为视频单元内部分镜动作生成的基础。
_Avoid_: 逐帧动画, 随机动作

**4轨脚本规范 (Four-Track Script Schema)**:
将讲解脚本解耦为时间轴 (Time Code & Unit ID)、口播文案 (Voiceover)、画面与 IP 动作描述 (Visual & IP Action)、屏幕花字与视觉组件 (On-Screen Elements) 四个独立轨道的结构化协议。
_Avoid_: 纯文本剧本, 自由格式文本

**单视频单元独立渲染与双比例导出 (Per-Unit Independent Rendering & Dual-Aspect Export)**:
将长视频拆分为按知识结构划分的视频单元（`unit_XX`），由 HyperFrames 按单元依次独立渲染导出 `16:9` (`unit_XX_16x9.mp4`) 与 `9:16` (`unit_XX_9x16.mp4`) 片段。视频单元内部的分镜设计与 3 幕动作链落盘于该单元的 `BRIEF.md` 中，并在比例切换时归档源码快照（`BRIEF_16x9.md` / `BRIEF_9x16.md`）。
_Avoid_: 全量合成, 长视频一次性渲染, 单比例覆盖, 硬编码固定短分镜

**动态 GSAP 动作脚本 (Dynamic GSAP Motion Code)**:
根据视频单元 `BRIEF.md` 中的物理隐喻和 3 幕动作链，由 AI 智能生成具体的 GSAP 动画代码注入单元 HTML，而非依赖静态硬编码的动作宏。
_Avoid_: 静态动作宏, 硬编码动画

**音画强制强对齐 (Strict TTS-Timeline Syncing)**:
以 `voiceover-generator` 导出的实际语音时间轴 `audio_meta.json` 作为 HyperFrames 单视频单元渲染的绝对帧率与时长基准。
_Avoid_: 预估时长渲染, 变频合成

**BRIEF 契约 (BRIEF Contract)**:
遵照 HyperFrames 官方规范导出的 `BRIEF.md` 文件，包含全局 YAML Frontmatter（单元时长 `length`、核心 Message 等）以及单元内分镜设计（Visual Census 与带时间轴的 3 幕动作演化），作为阶段三 HyperFrames 官方技能消费的标准契约。
_Avoid_: 自由分镜文本, 非标 Markdown

**audio_meta 契约 (audio_meta Contract)**:
遵照 HyperFrames 官方规范导出的 `audio_meta.json` 文件，包含全量 TTS 配音路径、视频单元绝对时长以及逐句/逐字字幕时间戳，用于 HyperFrames 画布在动画演化中的精确寻帧对齐。
_Avoid_: 纯文本字幕, 忽略时间轴

**合成渲染引擎 (Video Composite Engine)**:
基于代码（如 FFmpeg `render_final_video.py --output-name "<article-title>" --fast-concat`）将已包含声音与字幕花字的各视频单元 MP4 片段执行纯视频 stream copy 缝合，导出成品 MP4 视频。因为字幕与音频已在单元视频渲染中固化，合成阶段不重新压制任何字幕与音轨（仅在有 `bgm.mp3` 时追加背景音乐混音）。
_Avoid_: 视频剪辑软件, 导出器, 自动二次压字幕, 重算语音时间轴

**双节点人工审核卡点调度 (Two-Gate Human Review Orchestration)**:
视频编排流程（`workflow-video`）在 Step 1（剧本盲审后、落盘 `video_script.json` 前）与 Step 4（`unit_01` 首单元渲染审核及全量单元渲染终审）设置强制人工确认卡点；卡点之间（Step 2 配音、Step 3 分镜初始化、Step 4 批量渲染、Step 5 无损缝合）自动连续执行。
_Avoid_: 机械卡点打断, 交互式卡死, 无审核全量直出

**视频渲染引擎 (Video Render Engine)**:
`workflow-video` 在 Step 3 与 Step 4 可选的底层视频生成后端，目前支持 `hyperframes`（本地 SVG + GSAP 矢量代码渲染）与 `flow`（基于 Google AI Flow Web 端 Veo/Imagen 的生成式视频渲染）。
_Avoid_: 视频软件, 导出模式

**视觉参考资产 (Visual Ingredient)**:
在 `flow` 引擎模式下，基于 `character_ip.md` 预先生成的固定角色定妆/三视图（如 `mascot_ref.png`），作为 Google Flow `Ingredients to Video` 的输入参考图，以锁定跨单元的 IP 角色外观一致性。
_Avoid_: 矢量骨架, 随便找的图

**原生未对齐片段 (Raw Flow Clip)**:
由 Google Flow 生成并下载的原始单元视频文件（`unit_XX_raw.mp4`），其时长为 Veo 离散生成时长且未包含 Edge-TTS 口播音轨与单元字幕。
_Avoid_: 成品单元视频, 未剪辑素材

**单元级音画字幕固化 (Per-Unit Audio & Subtitle Baking)**:
在 `flow` 引擎的 Step 4 单元后处理阶段，将原生未对齐片段与对应 `unit_XX.mp3` 实际时长对齐、替换音轨并烧录单元局部 ASS 字幕，输出与 HyperFrames 契约完全一致的自包含 `unit_XX_<aspect>.mp4`。
_Avoid_: 全局重编码, 末尾统一压字幕

**发布清单 (Publish Manifest)**:
由 `social-publisher` 独家定义与维护的标准化发布输入契约（`publish_manifest.json`），描述内容类型、媒体资产、通用元数据、目标平台及平台差异化覆盖项，作为所有上游工作流与发布引擎之间的唯一接口。
_Avoid_: 发布配置, 平台参数表, 发布文案包

**平台适配器 (Platform Adapter)**:
`social-publisher` 中按目标平台组织的插件化目录单元，显式声明该平台支持的内容类型与约束矩阵，并封装对应类型的确定性执行逻辑。
_Avoid_: 平台脚本, 渠道插件

**多平台停靠确认 (Multi-Tab Staging Confirmation)**:
多平台发布时的默认安全卡点机制：依次在多个平台标签页完成上传与填表后，保留页面并停在最终发布按钮前集中截图呈报，待人工确认后再由执行器统一提交。
_Avoid_: 全自动盲发, 逐个弹窗打断



