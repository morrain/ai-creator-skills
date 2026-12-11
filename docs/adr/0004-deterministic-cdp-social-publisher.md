# 0004: 独立多平台发布引擎采用确定性 CDP 脚本与多标签停靠确认

将多平台自媒体发布能力拆分为独立 Skill `social-publisher`，采用 `playwright-core`（通过 `connectOverCDP` 连接独立 Profile 的真实 Chrome）编写各平台确定性发布脚本，配合统一契约 `publish_manifest.json`（由 `social-publisher` 独家维护）与「多标签页并行停靠 + 集中截图确认后由 Agent 提交」的安全卡点。

## Considered Options

- **纯 LLM `browser` 子代理循环（`take_snapshot` + `click`）**：每次发布都需反复传输无障碍树，多步累积 Token 成本高，不符合“学习一次后低成本复用”的诉求；仅保留作为平台改版或新平台接入时的“探测/学习模式（Inspect Mode）”手段。
- **Antigravity App 内置浏览器**：不支持外部确定性脚本通过 CDP 端口直连，且不支持任意页内 JS 执行，无法实现零浏览器 Token 的固定流程复用。
- **各平台官方开放 API**：个人账号在抖音、小红书、视频号等平台存在企业资质与审核门槛，本阶段暂不对接 API，全部统一走真实浏览器后台自动化。

## Consequences

- **极低日常 Token 消耗**：常规发布由确定性脚本直接执行语义优先定位与文件上传，几乎不消耗 LLM 浏览器交互 Token；平台改版时通过探测模式更新对应适配器脚本即可。
- **跨环境一致运行**：本机桌面端直连与 VPS SSH 反向隧道共用同一套 CDP 接口（默认 `127.0.0.1:9222`），脚本无需区分运行环境，但要求用户在独立 `--user-data-dir` Chrome 中提前维护登录态。
- **上游零侵入与 SSOT**：`social-publisher` 作为 `publish_manifest.json` 契约的唯一真理来源，既支持上游工作流通过相对路径指针直出清单，也支持零侵入读取老工作流产物目录后自动组装清单。
