---
name: social-publisher
command: /发布
description: 通用多平台自媒体发布能力引擎。以确定性 CDP 脚本替代反复页面探索，支持视频号、抖音、小红书、YouTube 等平台的多类型发布与多平台停靠确认。
---

# 🚀 多平台自媒体发布引擎 (`social-publisher`)

本 Skill 是全仓库唯一的**发布清单 (`publish_manifest.json`)** 契约维护者与多平台浏览器发布执行器，采用 **确定性 `playwright-core` CDP 脚本 + 语义优先定位 + 多平台停靠确认** 架构。

---

## 1. 上游协同与契约指针（SSOT）

- **唯一契约文件**：`schemas/publish_manifest.schema.json`（由本 Skill 独家维护，其他 Skill 严禁复制）。
- **平台约束矩阵**：各 `adapters/<platform>/manifest.json` 沉淀了实测校准的字段上限（如视频号短标题 ≤ 16 字、小红书标题 ≤ 20 字、抖音标题 ≤ 30 字）。上游生成多平台文案前，可运行 `node ../social-publisher/scripts/publish_cli.mjs --capabilities` 一次性获取最新各平台约束 JSON；执行期脚本亦会自动安全截断并输出 `warnings`。
- **直连模式（推荐新/改版工作流）**：上游工作流的 `SKILL.md` 只需通过相对路径指针按需读取：
  `如需生成发布清单，先读取 ../social-publisher/schemas/publish_manifest.schema.json`
  生成后可调用 `node scripts/validate_manifest.mjs <path>` 校验。
- **零侵入模式（兼容既有老工作流）**：直接将产物目录传给本 Skill，由 `scripts/assemble_manifest.mjs` 自动解析 `02_script_and_copy.json`（短视频）或 `poster_post.md`（图文海报）组装出标准 `publish_manifest.json`。

---

## 2. 常规执行流程（确定性低耗路径）

1. **一键执行（推荐）**：
   - 运行统一入口脚本 `scripts/publish_cli.mjs`，自动串联“组装/校验 → CDP 连接 → 多平台停靠截图 → 确认提交”：
     `node scripts/publish_cli.mjs --dir <产物目录> --stage-only`
   - 如需手动分步调试：若传入目录不含 `publish_manifest.json`，可先运行 `node scripts/assemble_manifest.mjs <dir> --write` 与 `node scripts/validate_manifest.mjs <dir>/publish_manifest.json`。
2. **连接真实 Chrome（CDP）**：
   - 使用 `scripts/cdp_session.mjs` 连接 `http://127.0.0.1:9222`（桌面端本机直连与 VPS SSH 反向隧道通用），支持 `account -> cdpPort` 映射与 3 秒快速失败探测。
3. **多平台停靠确认（默认）**：
   - 由 `scripts/adapter_registry.mjs` 过滤不支持当前 `content_type` 的平台并输出显式跳过原因。
   - 由 `scripts/publish_runner.mjs` 依次打开各目标平台标签页执行确定性上传与填表，停在最终“发布”按钮前并截图；单平台遇登录过期或人机验证时保留该标签页并记录阻塞状态，继续处理其余平台。
   - 统一呈报就绪截图、字段截断 `warnings` 与阻塞提示；收到用户确认（如“全部发布”或指定平台列表）后，切回对应标签页点击提交（或显式开启 `autoPublish` 直接提交）。

---

## 3. 探测 / 学习模式（Inspect Mode — 扩平台与改版修复 SOP）

当需要接入新平台（如 B站、微信公众号），或某平台改版导致既有适配器报错时，执行一次轻量探测校准：

1. **复制模板**：新平台从 `adapters/_template/` 复制为 `adapters/<new_platform>/`，填写 `manifest.json`（`creator_url`、`capabilities`）。
2. **单次页面探测**：用 `chrome-devtools` MCP 打开目标后台页面：
   - 先用 `take_snapshot` 识别无障碍树角色、标签、占位符与按钮文案；
   - 若涉及 Shadow DOM（如视频号 `<wujie-app>`）或需实测输入框 `maxlength` / 计数提示，用 `evaluate_script` 补全检查并记录到 `manifest.json`。
3. **固化定位器**：按“无障碍 Role / Label / Placeholder / 文本优先，避开编译后随机 CSS 类名”原则更新 `adapters/<platform>/<type>.mjs`。
4. **回归确定性执行**：校准完成后即恢复零探索 Token 的确定性脚本执行。
