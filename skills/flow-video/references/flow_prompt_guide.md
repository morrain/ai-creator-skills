# Google Flow (Veo / Gemini Omni Flash) 分镜契约与 Prompt 编写指南

本指南用于指导 `flow-video` 在 Step 3 生成高表现力、高一致性的双语版 `FLOW_BRIEF.md` 契约文件，解决 AI 视频片段“画面单调、缺乏时间演进、画风漂移、构图挤占字幕区”等问题。

---

## 1. 档位与时长匹配规则

根据 Step 2 `audio_meta.json` / `timestamps.json` 中该单元的实际配音时长 $A_i$，选择最匹配的离散档位 $T_{\text{tier}}$：

| 实际口播时长 $A_i$ | 推荐 Flow 时长档位 | 适用模型 |
| :--- | :--- | :--- |
| $A_i \le 4.5\text{s}$ | **4s** | Veo 3.1 / Omni Flash |
| $4.5\text{s} < A_i \le 6.5\text{s}$ | **6s** | Veo 3.1 / Omni Flash |
| $6.5\text{s} < A_i \le 8.5\text{s}$ | **8s** | Veo 3.1 / Omni Flash |
| $8.5\text{s} < A_i \le 10.5\text{s}$ | **10s** | Gemini Omni Flash |

> 若单单元 $A_i > 10.5\text{s}$，应回到 Step 1 拆分剧本，严禁硬塞入单个 Flow 镜头。

---

## 2. 富细节 `FLOW_BRIEF.md` 标准双语模板

每一个 `unit_XX/FLOW_BRIEF.md` 必须严格包含以下元数据、中文审阅方案与 6 段式英文生视频 Prompt：

```markdown
---
unit_id: Unit XX
audio_duration: 9.62
flow_duration_tier: 10s
aspect: 9:16
ingredient_ref: ../mascot_ref.png
visual_theme_ref: ../../video_script.json#metadata.visual_theme
---

## 🔵 中文确认版分镜方案

- **对应口播**：`本单元完整口播台词...`
- **景别与运镜**：例如「中远景起幅 ➔ 缓推至中景特写（9:16 竖屏，底部留白供字幕安全区）」
- **视觉画风与色调**：继承 `visual_theme`（如：2D 极简手绘杂志几何风、暖米白纸感底色、朱红与深蓝高对比色块、纯平无 3D 金属高光）
- **三幕时间轴动作编排 (Multi-Beat Choreography)**：
  - **起（0s–3s）**：环境建立与主体入场动作...
  - **承（3s–7s）**：核心物理隐喻演变与 IP 角色关键交互（含机械回弹、光束/气流等次级动效）...
  - **转/合（7s–10s）**：动作定格落位、情绪/视觉锚点收束...
- **字幕安全区留白**：底部三分之一保持纯净浅色留白，严禁道具或角色脚部落入字幕遮挡区。

## 🟢 英文生视频 Prompt (Google Flow Prompt)

```text
[Style & Palette Lock]: 2D minimalist hand-drawn editorial vector animation, flat matte paper texture on a bright warm off-white background, bold crimson red and deep navy blue geometric accents, crisp 4px black ink outlines, strictly NO 3D rendering, NO photorealism, NO metallic gradients or heavy drop shadows.
[Shot & Spatial Layout]: Medium-wide to medium shot in vertical 9:16 portrait framing. Keep all main action and props centered in the upper-middle focal zone, leaving the entire bottom third completely clean, bright, and uncluttered as negative space for burned-in subtitles.
[Subject & Ingredient Continuity]: The exact square-headed white robot mascot from the reference image (1:1 rounded square head, vertical single antenna with ball tip, symmetric black dot eyes, flat straight line mouth, thin black line limbs with dot feet, plain white body) maintains a calm deadpan expression with its mouth strictly closed and flat.
[Multi-Beat Action & Metaphor]:
- Opening beat (0s-3s): [Establish scene, props, and mascot initial posture/action].
- Middle beat (3s-7s): [Core physical metaphor transformation, mascot mechanical interaction with realistic secondary motion such as slight antenna bobbing, mechanical recoil, rolling wheels, or flowing energy lines].
- Closing beat (7s-10s): [Action settles firmly into place with a crisp visual payoff and clean silhouette hold].
[Camera & Motion]: Smooth, purposeful slow dolly-in (or subtle horizontal pan), crisp 24fps 2D animation timing, consistent bright even studio lighting throughout.
[Audio & Text Guardrails]: Completely silent video with NO spoken dialogue, NO narration, NO background music, and NO sound effects. Strictly NO random text, NO Chinese characters, NO letters, NO numbers, NO watermarks, and NO UI overlays anywhere on screen.
```
```

---

## 3. 核心编写原则与禁忌

1. **三幕时间轴节拍（Multi-Beat Choreography）**：
   - 严禁只写一句静态动作概括 8~10 秒镜头！必须拆分为 **Opening beat (0s–3s) ➔ Middle beat (3s–7s) ➔ Closing beat (7s–end)**，确保镜头有起承转合与物理反馈。
2. **画风与色板强锁定（Style & Palette Lock）**：
   - 必须从 `video_script.json` 的 `metadata.visual_theme` 提取色彩与质感描述写入 `[Style & Palette Lock]`，并显式声明 `strictly NO 3D rendering, NO photorealism`，防止 Google Flow 模型漂移为写实 3D 或暗黑画风。
3. **次级物理动效（Secondary Motion & Micro-Physics）**：
   - 除主动作外，必须补充至少 1~2 处次级细节（如车轮滚动、道闸轻微机械回弹、天线微颤、风浪线条绕流、光线脉冲、纸面质感微光），显著提升成片质感。
4. **9:16 竖屏构图与字幕安全区**：
   - 必须显式要求 `leaving the entire bottom third completely clean, bright, and uncluttered as negative space for burned-in subtitles`，避免主体或道具被底部 ASS 字幕遮挡。
5. **⚠️ 英文 Prompt 防文字噪点与防对口型铁律**：
   - **禁止要求画面渲染任何文字/数字/百分比**：英文 Prompt 中**绝对禁止出现百分比符号或数字比例**（如 `30%`、`15%`），防止模型把数字直接印在画面上；所有文字信息均由后续 `compose_flow_unit.py` 烧录的 ASS 字幕承载。
   - **禁止人物对口型说话**：必须显式声明 `mouth strictly closed and flat` 及 `NO spoken dialogue`，避免与 Edge-TTS 配音产生口型冲突。
