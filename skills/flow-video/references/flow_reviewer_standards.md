# Flow Video 质检标准 (`flow_reviewer_standards.md`)

## 1. `FLOW_BRIEF.md` 契约审查

- [ ] **双语结构完整**：同时包含 YAML Frontmatter 元数据、`## 🔵 中文确认版分镜方案` 与 `## 🟢 英文生视频 Prompt` 三个完整区块。
- [ ] **时长上限合规**：`audio_duration` ($A_i$) $\le 10.5\text{s}$，且 `flow_duration_tier` 为 `4s` / `6s` / `8s` / `10s` 之一。
- [ ] **Ingredient 与主题引用存在**：`ingredient_ref` 指向有效的 `mascot_ref.png` 路径，且 `[Style & Palette Lock]` 忠实继承 `video_script.json` 的 `visual_theme` 浅色画风与色板（显式禁止 3D 与写实风格）。
- [ ] **三幕时间轴节拍（Multi-Beat Choreography）**：`[Multi-Beat Action & Metaphor]` 必须包含 `Opening beat`、`Middle beat`、`Closing beat` 三阶段动态演进，严禁单句静态概括；且须包含次级物理动效细节（如机械回弹、车轮/齿轮转动、气流/光束等）。
- [ ] **构图与字幕安全区**：明确锁定主体处于中上部焦区，底部三分之一为干净浅色留白（negative space for burned-in subtitles）。
- [ ] **去文字与静音护栏**：`prompt_en` 中明确包含 `NO random text, NO Chinese characters`、`NO spoken dialogue, mouth strictly closed and flat`，且全文不含任何会误触发画面印字的百分比数字（如 `30%`）。

## 2. 单元成品 (`unit_XX_<aspect>.mp4`) 审查

- [ ] **音画同步**：视频时长与 `public/audio.mp3` 时长误差 $< 0.1\text{s}$。
- [ ] **字幕清晰度与基准线一致**：无背景黑框，字号清晰、无遮挡、无截断，相邻字幕时间轴无重叠导致的跳行抬高现象。
- [ ] **角色与画风一致性**：IP Mascot 外观与 `mascot_ref.png` 基本一致，保持 2D 浅色极简手绘质感，无严重畸变或乱码文字贴图。
