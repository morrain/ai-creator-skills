# 每日泛科技短视频工作流 (`workflow-daily-short-video`)

> **100% 零外部 Skill 依赖** · **Google Flow 原生音画驱动** · **总时长 ≤ 30s 动态多镜头 + 多态信息卡片** · **方案 2（本地 Chrome 反向隧道全自动）+ 方案 1（同步盘人工接力）双模无缝切换**

---

## 一、 架构与反向隧道原理

本 Skill 采用 **「VPS 大脑调度 + 本地真实浏览器执行」** 的混合架构：

1. **为什么用反向隧道（方案 2）？**
   - 正常 SSH 是本地连 VPS；**SSH 反向隧道（`-R 9222:127.0.0.1:9222`）** 会在 VPS 本机虚拟出一个 `127.0.0.1:9222` 端口。
   - 当 VPS 上的 Agent（通过 `chrome-devtools` MCP）向 `127.0.0.1:9222` 发送指令时，指令会通过加密隧道传回你**当前正在使用的本地电脑**，由你本地的 Chrome 真实执行。
   - **你将亲眼看到**：本地 Chrome 自动打开 `https://flow.google.com`、填入 Prompt、点击生成并下载。
   - **核心优势**：使用你本地电脑的真实住宅 IP 与现成 Google 登录态，极少触发风控；万一弹出人机验证，你可直接用本地鼠标点一下过掉。
2. **如果隧道未开或中途失败（方案 1 兜底）**：
   - VPS 会保留所有中间产物（选题、剧本、3 段现成英文 Prompt、多平台文案），并呈报给你；你在本地浏览器手动生成 3 个 `raw` 文件放入同步目录后，回复一句 **「合成今日视频」** 即可完成最终压字与拼接。

---

## 二、 VPS 端一次性准备

1. **媒体与中文字体环境**（已安装可跳过）：
   ```bash
   apt update && apt install -y ffmpeg fonts-noto-cjk
   ```
   验证：`ffmpeg -version` 与 `fc-list :lang=zh`（应包含 `Noto Sans CJK SC`）。
2. **Chrome DevTools MCP 插件**：
   - 在 Antigravity 插件市场安装官方 **Chrome DevTools** 插件（`antigravity-plugins-official/plugin/chrome-devtools-plugin`）。
   - 确保其连接参数指向反向隧道入口：`--browserUrl=http://127.0.0.1:9222`。

---

## 三、 macOS（MacBook）配置指南

### 1. 启动专用调试版 Chrome
Chrome 安全策略规定，开启远程调试端口时**必须使用独立的 `--user-data-dir`**（首次打开需登录一次 Google 账号，之后会永久记住登录态）：

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.chrome-flow-profile"
```

> **💡 效率小技巧 1（做成终端快捷命令）**：
> 把下面这行加到 `~/.zshrc`，以后只需在终端输入 `chrome-flow` 即可启动：
> ```bash
> alias chrome-flow='/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.chrome-flow-profile" &'
> ```

### 2. 登录 Flow 与设置下载目录小技巧
1. 在弹出的专用 Chrome 窗口中打开 `https://flow.google.com`，登录你的 Google 账号。
2. **💡 效率小技巧 2（下载即同步）**：
   - 在这个专用 Chrome 的 `设置 -> 下载内容` 中，将默认下载位置设为你的 Google Drive 本地同步目录（例如 `~/Google Drive/我的云端硬盘/daily-alpha-studio/short-videos/`），或开启「下载前询问每个文件的保存位置」，这样生成素材后可直接存进当天日期目录，无需二次搬运。

### 3. 建立 SSH 反向隧道
在 MacBook 终端执行（替换 `<user>`、`<vps_ip>`、`<ssh_port>` 与私钥路径；若为默认 22 端口可省略 `-p`）：

```bash
ssh -N -p <ssh_port> -i ~/.ssh/<你的私钥> -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -R 9222:127.0.0.1:9222 <user>@<vps_ip>
```

> **💡 简化写法（写入 `~/.ssh/config`）**：
> ```sshconfig
> Host vps-flow
>     HostName <vps_ip>
>     Port <ssh_port>                # 默认 22，如有自定义端口请修改
>     User <user>                    # 如 ubuntu 或 root
>     IdentityFile ~/.ssh/<你的私钥>  # 例如 ~/.ssh/id_ed25519
>     RemoteForward 9222 127.0.0.1:9222
>     ExitOnForwardFailure yes
>     ServerAliveInterval 30
>     ServerAliveCountMax 3
> ```
> 以后在 Mac 终端只需运行 `ssh -N vps-flow` 即可。

---

## 四、 Windows 电脑配置指南

### 1. 启动专用调试版 Chrome（二选一）

- **方式 A：PowerShell 命令启动**（按实际 Chrome 安装路径调整，常见为 `Program Files`）：
  ```powershell
  & "C:\Program Files\Google\Chrome\Application\chrome.exe" `
    --remote-debugging-port=9222 `
    --user-data-dir="$env:USERPROFILE\.chrome-flow-profile"
  ```
- **方式 B：创建专用桌面快捷方式（推荐，双击即用）**：
  1. 右键桌面空白处 → **新建** → **快捷方式**。
  2. 位置填写（注意引号与空格）：
     ```text
     "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%USERPROFILE%\.chrome-flow-profile"
     ```
  3. 命名为 `Chrome-Flow`，以后双击它即可。

### 2. 登录 Flow 与设置下载目录小技巧
1. 在新打开的 `Chrome-Flow` 窗口中访问 `https://flow.google.com` 并登录 Google 账号。
2. 同样建议在 `设置 -> 下载内容` 中开启「下载前询问每个文件的保存位置」或指向 Google Drive 同步盘中的 `daily-alpha-studio\short-videos\`，方便自动/手动素材直接落盘同步。

### 3. 建立 SSH 反向隧道（Windows 10/11 原生支持 OpenSSH / Git Bash）
打开 Windows PowerShell 或 Git Bash，执行（替换 `<user>`、`<vps_ip>`、`<ssh_port>` 与私钥路径；若为默认 22 端口可省略 `-p`）：

```powershell
ssh -N -p <ssh_port> -i ~/.ssh/<你的私钥> -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -R 9222:127.0.0.1:9222 <user>@<vps_ip>
```

> **💡 简化写法（写入 `C:\Users\<你的用户名>\.ssh\config`）**：
> ```sshconfig
> Host vps-flow
>     HostName <vps_ip>
>     Port <ssh_port>                # 默认 22，如有自定义端口请修改
>     User <user>                    # 如 ubuntu 或 root
>     IdentityFile ~/.ssh/<你的私钥>  # 例如 ~/.ssh/id_ed25519
>     RemoteForward 9222 127.0.0.1:9222
>     ExitOnForwardFailure yes
>     ServerAliveInterval 30
>     ServerAliveCountMax 3
> ```
> 以后在 PowerShell 或 Git Bash 中只需运行 `ssh -N vps-flow` 即可。

---

## 五、 在 MacBook 与 Windows 之间无缝切换

**VPS 端不需要做任何修改！** VPS 永远只连接 `127.0.0.1:9222`。

当你从一台电脑切换到另一台电脑时，只需遵守一个原则：**同一时间只能有 1 台电脑开启反向隧道**。

1. **在旧电脑上**：按 `Ctrl + C` 关闭正在运行的 `ssh -N vps-flow` 窗口。
2. **在新电脑上**：打开专属调试版 Chrome（确保处于运行状态），然后运行 `ssh -N vps-flow`。
3. **验证是否连通**：在 VPS 上执行：
   ```bash
   curl -sf http://127.0.0.1:9222/json/version
   ```
   若返回包含 `"Browser": "Chrome/..."` 的 JSON，即代表新电脑已成功接管！

> **常见问题：如果新电脑报错 `Warning: remote port forwarding failed for listen port 9222`**
> 说明旧电脑的 SSH 连接还没彻底断开，占着 VPS 的 `9222` 端口。在 VPS 上运行以下任一命令查看并释放即可：
> ```bash
> ss -tlnp | grep 9222
> ```

---

## 六、 日常使用流程

1. **启动阶段一（生成选题、剧本、Flow Prompt 与封面 Brief）**：
   - 在对话中发送 `/每日短视频`（可指定日期，默认当天）。
   - Agent 会先完成跨源选题与微剧本，随后 **2 秒探测 `http://127.0.0.1:9222/json/version`**：
     - **隧道在线**：自动驱动你当前电脑的 Chrome 打开 `flow.google.com` 生成素材，并自动合成成品。
     - **隧道离线 / 验证受阻**：自动切为人工接力模式，把 3 段英文 Prompt 与目标路径呈报给你。
2. **人工补跑后一键合成（仅在走方案 1 时需要）**：
   - **无需手动改随机文件名**：按「封面 → 镜头 1 → 镜头 2…」顺序在 Google Flow 下载后，直接把随机命名的图片和 `.mp4` 文件放进 `/root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}/`（或 `{YYYY-MM-DD}/raw/`）即可；脚本会自动按文件类型与下载时间顺序归位至 `cover/cover_raw.png` 和 `unit_XX/unit_XX_raw.mp4`。
   - 在对话中回复 **「合成今日视频」**（或直接运行内置脚本）：
     ```bash
     python3 /root/codes/ai-creator-skills/skills/workflow-daily-short-video/scripts/compose_short_video.py \
       --day-dir /root/gdrive/daily-alpha-studio/short-videos/{YYYY-MM-DD}
     ```
   - 最终交付成品位于 `{YYYY-MM-DD}/final_9x16.mp4` 与 `{YYYY-MM-DD}/cover/cover_9x16.png`，所有中间产物永久保留在 `{YYYY-MM-DD}/build/` 下。
