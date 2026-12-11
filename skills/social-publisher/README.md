# 多平台自媒体发布引擎 (`social-publisher`)

> **确定性 CDP 执行（近零日常浏览器 Token 消耗）** · **统一发布清单契约（SSOT）** · **插件化平台适配器** · **多平台停靠确认**

---

## 一、快速配置（桌面端直连 vs. VPS 反向隧道）

无论你在本机桌面端运行，还是在 VPS 上通过 SSH 反向隧道运行，`social-publisher` 均通过 `http://127.0.0.1:9222`（或自定义端口）连接独立 Profile 的真实 Chrome：

### 1. 安装依赖（仅 `playwright-core`，不下载浏览器内核）
```bash
cd skills/social-publisher
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install
```

### 2. 启动独立调试版 Chrome
- **macOS**：
  ```bash
  /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
    --remote-debugging-port=9222 \
    --user-data-dir="$HOME/.chrome-flow-profile"
  ```
- **Windows (PowerShell)**：
  ```powershell
  & "C:\Program Files\Google\Chrome\Application\chrome.exe" `
    --remote-debugging-port=9222 `
    --user-data-dir="$env:USERPROFILE\.chrome-flow-profile"
  ```
在打开的 Chrome 窗口中手动登录一次微信视频号、抖音创作者中心、小红书创作服务平台、YouTube Studio，登录态会持久保留在该独立目录中。

### 3. VPS 远程运行（桌面端直接跳过此步）
在本地终端建立 SSH 反向隧道：
```bash
ssh -N -R 9222:127.0.0.1:9222 <user>@<vps_ip>
```
> **大视频上传建议（`path_mapping`）**：走 SSH 隧道时，直接通过内存 Buffer 传输数十 MB 视频会占用大量隧道带宽。若本地已挂载 Google Drive 等同步盘，可在运行配置中传入 `path_mapping`（例如 `{ "/root/gdrive": "G:\\我的云端硬盘" }`），脚本会直接向 Chrome 传递本地文件路径实现秒传。

### 4. 多账号端口映射（可选）
默认所有平台共用 `default -> 9222`。如需扩展矩阵号，可再启动一个监听 `9223` 端口的独立 `--user-data-dir` Chrome，并在清单的 `account` 字段指定对应账号名即可。

---

## 二、已校准平台与字段约束矩阵

| 平台 | 支持类型 | 标题上限 | 正文上限 | 其他关键实测约束 |
|---|---|---|---|---|
| **微信视频号** (`wechat_channels`) | `video` | **16 字**（超限硬阻塞） | 1000 字 | 表单位于 `<wujie-app>` Shadow DOM 内；最长 8 小时 / 20GB |
| **抖音** (`douyin`) | `video`, `image_text` | **30 字** | 1000 字 | 图文最多 35 张（单张 ≤ 50MB，不支持 GIF）；视频最长 1 小时 / 16GB |
| **小红书** (`xiaohongshu`) | `video`, `image_text` | **20 字**（超限硬阻塞） | 1000 字 | 图文最多 18 张（单张 ≤ 32MB，不支持 GIF/Live）；视频最长 4 小时 / 20GB |
| **YouTube** (`youtube`) | `video` | 100 字符 | 5000 字符 | 需勾选非儿童受众 (`VIDEO_MADE_FOR_KIDS_NOT_MFK`) 并推进 3 步向导至可见性页 |

---

## 三、常用命令与测试

### 1. 一键发布（默认停靠确认）
```bash
cd skills/social-publisher
# 仅停靠到发布按钮前并截图（适合 Agent 呈报截图后二次确认）
node scripts/publish_cli.mjs --dir /path/to/output --stage-only

# 交互式确认发布（支持输入 all 或指定平台如 douyin,xiaohongshu）
node scripts/publish_cli.mjs --dir /path/to/output

# 配合同步盘路径映射（VPS -> 本地盘秒传）
node scripts/publish_cli.mjs --dir /root/gdrive/daily-alpha-studio/short-videos/2026-12-11 \
  --path-mapping "/root/gdrive=G:\\我的云端硬盘" --stage-only
```

### 2. 运行测试
```bash
cd skills/social-publisher
npm test
```
