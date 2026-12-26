# 技能安装与环境配置指南（`INSTALL.md`）

技能名：`skill-chatgpt-attach-image-gen`
仓库地址：`https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen`

---

## 1. 前置依赖

| 依赖 | 要求 | 校验命令 |
|------|------|----------|
| Python | 3.8 或更高 | `python --version` |
| 操作系统 | Windows | `systeminfo` |
| 浏览器 | Mavis 内置浏览器（Electron FilePanel） | 打开 `https://chatgpt.com/` |
| 账号 | ChatGPT Plus 已登录 | 页面上能看到输入框 |

**不需要**安装任何第三方 Python 包，也**不需要**任何 API Key / Token。

---

## 2. 安装步骤

### 2.1 克隆

```bash
git clone https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git
cd skill-chatgpt-attach-image-gen
```

### 2.2 复制环境变量模板（可选）

```bash
copy .env.example .env
```

`.env.example` 只包含**路径类配置**，不含任何密钥：

| 变量 | 作用 | 默认 |
|------|------|------|
| `CHATGPT_DOWNLOAD_DIR` | 浏览器下载目录 | `%USERPROFILE%\Downloads` |
| `STORYBOARD_PROMPT_TEMP_DIR` | 提示词导出目录 | `%TEMP%\storyboard_prompts` |
| `STORYBOARD_IMAGE_TARGET_DIR` | 图片落盘目录 | `<JSON 目录>\attachments` |
| `CHATGPT_THINKING_LEVEL` | 思考强度偏好 | `high` |
| `HEALTH_CHECK_NETWORK` | 探活是否检查网络 | `0` |

`.env` 已被 `.gitignore` 忽略，不会入库。

### 2.3 健康探活

```bash
python scripts/health_check.py --network
```

全部 `[PASS]` 后再开始生图。

---

## 3. 导入上游系统

### 3.1 Mavis / Claude Code

把本仓库根目录（或其克隆副本）作为技能包导入上游系统；技能目录名与 frontmatter 的
`name` 均为 `skill-chatgpt-attach-image-gen`，满足 `^[a-z0-9]+(-[a-z0-9]+)*$` 命名规则。

技能已声明：

```yaml
disable-model-invocation: true
user-invocable: true
argument-hint: [storyboard-json-path]
```

即**只允许用户手动调用**，不会被子模型自动触发。

### 3.2 手动调用示例

```text
/skill-chatgpt-attach-image-gen E:\BaiduSyncdisk\WorkSpace\社交媒体\短视频\第59集\第59集.json
```

或用自然语言：

```text
用 ChatGPT 按这个分镜 JSON 逐张生图，存到 E:\Temp\video_pics
```

---

## 4. GitHub 发布流程（非交互）

本技能目录本身即仓库根目录，按下列步骤发布即可。

### 4.1 是否需要 git init

**需要**（首次发布时）。若目录内已存在 `.git`，跳过本步。

```bash
cd E:\BaiduSyncdisk\WorkSpace\ForAgent\SKILLS-自媒体\skill-chatgpt-attach-image-gen
git init
```

### 4.2 首次提交

```bash
git add .
git commit -m "feat: initial release of skill-chatgpt-attach-image-gen v1.0.0"
```

### 4.3 绑定远程仓库

若远程仓库尚未创建，先创建再绑定：

```bash
gh repo create JasonCai2024/skill-chatgpt-attach-image-gen --public --description "ChatGPT 分镜生图与批量落盘技能"
git remote add origin https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git
```

### 4.4 发布前敏感信息检查

```bash
git ls-files | Select-String -Pattern "\.env$|credentials|token|secret|password|\.key$|\.pem$"
```

预期结果为空。同时人工确认：

1. `.env` 未入库，`.env.example` 已入库
2. 仓库内没有真实 token / 密码 / 认证片段
3. 没有本地缓存、临时媒体、运行时目录被加入索引

### 4.5 本机 GitHub 凭证

只引用路径，**不转抄其中的值**：

```text
E:\BaiduSyncdisk\WorkSpace\Personal\外部API与服务管理\API调用信息.md
```

### 4.6 非交互推送

`E:\BaiduSyncdisk\WorkSpace\ForAgent\` 下的技能仓库，推送**默认必须走非交互方式**：

```bash
git push -u origin main
```

若本机未配置可用凭据，允许在**单次命令**中临时使用 token：

```bash
git push https://<TOKEN>@github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git main
```

推送完成后必须保证 `origin` 是不带凭证的干净 URL：

```bash
git remote set-url origin https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git
git remote -v
```

### 4.7 打标签（可选）

```bash
git tag -a v1.0.0 -m "v1.0.0"
git push origin v1.0.0
```

---

## 5. 常见问题排查

| 现象 | 处理 |
|------|------|
| `python` 找不到 | 安装 Python 3.8+ 并加入 PATH，或改用 `py -3` |
| 探活报「技能包文件缺失」 | 克隆不完整，重新 `git clone` |
| 探活报「浏览器下载目录不存在」 | 在 `.env` 里设 `CHATGPT_DOWNLOAD_DIR` 指向真实下载目录 |
| 探活报「Windows 剪贴板 API」不通过 | 当前不是 Windows，或剪贴板 API 被限制；剪贴板保存路线不可用，退回下载路线 |
| 生图一直 thinking | 「高」档正常 30~60 秒，先等；卡通 2D 场景不要降档 |
| 出图偏 3D 写实风 | 思考强度被切到「即时」档，重设为「高」后**开新对话**重新生图 |
| 剪贴板取图报 exit 2 / exit 3 | exit 2 = 剪贴板被抢占，重点「复制图像」后立刻取；exit 3 = 按钮没点中，重新定位 |
| 弹出了 Windows「另存为」框 | 点的是灯箱「下载」；改点图片工具条上的「复制图像」走剪贴板路线 |
| 下载后找不到文件 | 按 `LastWriteTime` 倒序查 Downloads；文件名可能是 `<hash>.tmp` 或中文标题 `.png` |
| 落盘报「可用文件不足」 | 补下载缺失分镜，或用 `--since` 收窄时间窗后重跑 |
| 删文件被拒 | 可恢复删除一次必须给两个以上目标：`rm -- "<A>" "<B>"` |
| 导入上游后技能不出现 | 确认目录名与 frontmatter `name` 一致，且目录名为小写 kebab-case |
