# skill-chatgpt-attach-image-gen

**仓库地址：** `https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen`

**一键克隆：**

```bash
git clone https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git
cd skill-chatgpt-attach-image-gen
```

![License](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-green.svg)
![Claude Code](https://img.shields.io/badge/Claude%20Code-Skill-orange.svg)

`skill-chatgpt-attach-image-gen` 把一份**分镜 JSON** 变成一批可直接被 markdown 引用的 PNG 插画：
逐条把 JSON 里的英文提示词送进 ChatGPT 网页版出图，再从本地把图取回直接写成目标文件，
并逐张校验 PNG 头、像素尺寸与 SHA256。

**三大卖点：**

1. **逐字保真** —— 提示词由脚本从 JSON 原文直接导出成文件，不改写、不意译、不拼接，杜绝「AI 顺手改写提示词」导致风格漂移。
2. **保存零弹窗** —— 绕开「下载」路线（必然弹 Windows 原生「另存为」框，agent 点不到），
   改走**Chromium 缓存提取**（首选）或**剪贴板直取**（次选），**既不开灯箱也不弹原生框、不需要用户介入**；
   两条路线取回的图与下载所得**全分辨率像素完全一致**。
3. **风格可控** —— 内置「思考强度 = 高」档位锁定规则，扁平 2D 卡通风不再被带偏成 3D 写实渲染。

---

## 1. 业务流程

```mermaid
flowchart TD
    A[分镜 JSON<br/>cover + scenes] --> B[extract_prompts.py<br/>导出 prompts/*.txt + manifest.json]
    B --> C{内置浏览器<br/>chatgpt.com 已登录}
    C --> D[新对话 + 思考强度=高]
    D --> E[逐条填入 prompt 并回车]
    E --> F{出图完成?}
    F -- 否 --> E
    F -- 是 --> G[extract_from_cache.py --workdir<br/>扫描缓存列出候选 sha16]
    G --> H[目视确认新图对应哪个 sha16]
    H --> I[extract_from_cache.py --map --target<br/>零弹窗直接写盘]
    I --> J[PNG 魔数 / IHDR 尺寸 / SHA256 校验]
    J --> K[汇报落盘清单]
    K --> L[rm -- 可恢复清理临时目录]
```

---

## 2. 文件目录结构

```text
skill-chatgpt-attach-image-gen/
├─ SKILL.md                        # 主指令文档（八段式工作说明书）
├─ README.md                       # 本文件
├─ INSTALL.md                      # 安装、环境依赖、手动调用、GitHub 发布
├─ CHANGELOG.md                    # 用户可见版本变更
├─ LICENSE                         # MIT
├─ .env.example                    # 环境变量模板（无任何密钥）
├─ .gitignore                      # 凭证与临时产物忽略规则
├─ references/
│  ├─ browser-sop.md               # 浏览器操作 SOP：档位、选择器、灯箱缓存坑
│  ├─ storyboard-json-schema.md    # 分镜 JSON 字段定义与提示词提取规则
│  └─ troubleshooting.md            # 故障排查手册
└─ scripts/
   ├─ extract_prompts.py           # 分镜 JSON → 提示词文件 + manifest
   ├─ extract_from_cache.py        # Chromium 缓存 → PNG 直接落盘（主路线，零弹窗）
   ├─ pull_clipboard_image.py      # 剪贴板 → PNG 直接落盘（次选路线）
   ├─ land_images.py               # 下载目录 → 批量落盘（备用路线）
   └─ health_check.py              # 一键环境健康探活
```

---

## 3. 获取与安装配置

### 3.1 环境依赖

| 依赖 | 版本要求 | 用途 |
|------|----------|------|
| Python | 3.8+ | 运行 `scripts/` 下五个脚本 |
| 操作系统 | Windows | 内置浏览器 + PowerShell + Win32 剪贴板 API |
| 浏览器 | Mavis 内置浏览器 | 操作 `https://chatgpt.com/` |
| 账号 | ChatGPT Plus 已登录 | 出图与取图 |

### 3.2 安装

```bash
git clone https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen.git
cd skill-chatgpt-attach-image-gen
python scripts/health_check.py --network
```

### 3.3 一键健康探活

```bash
python scripts/health_check.py              # 本地检查
python scripts/health_check.py --network    # 额外探测 chatgpt.com 连通性
```

输出示例：

```text
=== skill-chatgpt-attach-image-gen 健康探活 ===

[PASS] Python 版本 — 3.12.9
[PASS] 技能包文件 — 6 个关键文件齐全
[PASS] 技能包目录 — scripts, references
[PASS] 脚本文件 — extract_prompts.py, land_images.py, pull_clipboard_image.py, health_check.py
[PASS] 浏览器下载目录 — C:\Users\pc\Downloads
[PASS] 落盘目标目录 — E:\Temp\video_pics
[PASS] Windows 剪贴板 API — 序号 114530，PNG 格式号 49349
[SKIP] chatgpt.com 可达 — 加 --network 或设 HEALTH_CHECK_NETWORK=1 启用

探活结果: 全部通过，可以开始生图。
```

任一项 `[FAIL]` 时先修复，不要进入生图环节。

### 3.4 导入上游系统（Mavis / Claude Code）

把仓库根目录作为技能包导入，或克隆到本机技能目录后按上游系统的技能发现规则加载。
详见 `INSTALL.md`。

---

## 4. 使用说明

### 4.1 能做什么，怎么对 AI 助理说

| 能力名称 | 自然语言提示词触发话术 | 底层 CLI 执行命令 |
|----------|------------------------|------------------|
| 批量分镜生图 | 「用 ChatGPT 按这个分镜 JSON 逐张生图，存到 `E:\Temp\video_pics`」 | `python scripts/extract_prompts.py "<JSON>" --target-dir "E:\Temp\video_pics"` |
| 只做指定分镜 | 「只把 59-3、59-4 生成出来」 | `python scripts/extract_prompts.py "<JSON>" --only 59-3,59-4 --out "%TEMP%\ep59_fix"` |
| 缓存取图（首选） | 「把刚生成的那张图存成 `<目标目录>\59-3.png`」 | `python scripts/extract_from_cache.py --workdir "%TEMP%\ep_cache" --map "59-3=<sha16>" --target "<目标目录>"` |
| 剪贴板取图（次选） | 「把刚复制的那张图存成 `<目标目录>\59-3.png`」 | `python scripts/pull_clipboard_image.py --out "<路径>" --min-seq <seq>` |
| 剪贴板诊断 | 「剪贴板里现在有什么」 | `python scripts/pull_clipboard_image.py --probe` |
| 批量落盘并校验（备用） | 「把刚下载的图按分镜文件名存到 `<目标目录>`」 | `python scripts/land_images.py --manifest "<manifest.json>" --downloads "C:\Users\pc\Downloads" --target "<目标目录>" --since "<起算时间>"` |
| 单张重做 | 「59-3 风格不对，用『高』档重做」 | `python scripts/extract_prompts.py "<JSON>" --only 59-3`，浏览器端开新对话重生成 |
| 环境体检 | 「检查一下生图环境是否正常」 | `python scripts/health_check.py --network` |
| 落盘报告留档 | 「生完给我一份落盘清单和哈希」 | `python scripts/land_images.py ... --report "<report.json>"` |

### 4.2 典型实战场景

**场景一：短视频分镜批量配图**

1. AI 接到分镜 JSON 与目标目录，提示词由 `extract_prompts.py` 导出到 `%TEMP%\storyboard_prompts`
2. AI 逐张在同一会话里生图，每张出图后立刻 `extract_from_cache.py --workdir` 扫描缓存
   → 目视确认新图对应哪个 sha16 → `--map "<shot_id>=<sha16>" --target` 落盘
3. 落盘后核对 manifest 条目数 = 目标目录文件数，缺哪补哪
4. AI 汇报落盘表（文件名 / 尺寸 / 字节 / SHA256），`rm --` 清理临时目录

**场景二：单张风格纠偏**

1. 用户反馈某张图偏 3D 写实风 → 原因是思考强度停在「即时」档
2. AI 重设档位到「高」，**开新对话**用 JSON 原版 prompt 重新生成（同 `file_id` 有缓存坑，不能在旧对话重取）
3. 新图落盘为 `59-3_v2.png`，旧图保留不动
4. AI 汇报新旧两张的尺寸与 SHA256，便于用户比对

**场景三：图文笔记 / 公众号封面配图**

1. AI 用 `--include-cover` 导出 `cover.prompt`，封面落到 `cover.png`
2. 分镜插画落到 `<笔记目录>\attachments\`，与 markdown 里的 `![[59-1.png]]` 引用一一对应
3. 落盘前 AI 核对 manifest 条目数 = 目标目录文件数，缺哪补哪

---

## 5. 凭证安全与隔离规范

1. **本技能不需要任何 API Key 或 Token。** 出图走 ChatGPT 网页版已登录会话，
   认证完全由浏览器会话承担，脚本与配置里**不存在任何密钥**。
2. **仓库内零敏感信息**：`README.md`、`SKILL.md`、`references/`、`scripts/` 中不包含 token、密码或认证片段。
3. **环境变量隔离**：`.env.example` 只放路径类配置（下载目录、临时目录、落盘目录、档位偏好），
   不放凭证；`.env` 与 `.env.*` 已被 `.gitignore` 忽略，`.env.example` 保留入库。
4. **本机凭证文档只引用路径**：
   `E:\BaiduSyncdisk\WorkSpace\Personal\外部API与服务管理\API调用信息.md`
   （若将来需要接入 GitHub 推送等需要凭证的环节，凭据从该路径读取，**不转抄进仓库**）。
5. **临时产物不落交付目录**：提示词中间文件只写系统 TEMP，任务结束即删。

---

## 6. 核心设计决策

| 决策 | 理由 |
|------|------|
| 提示词由脚本导出成独立 `.txt` | 让「原文」成为可校验的文件，而不是模型重新叙述出来的字符串，根治改写问题 |
| `manifest.json` 作为脚本之间的契约 | `extract_prompts.py` 产、`land_images.py` 消费，两步解耦，支持只补做单张后追加落盘 |
| **保存走「缓存提取」/「复制图像」而不是「下载」** | 下载必然弹 Windows 原生「另存为」框（`app.asar` 无 `will-download` 接管），agent 无法代劳；零弹窗路线全程无原生框 |
| **缓存提取为首选路线** | 生成图的 PNG 响应体落在 Chromium 磁盘缓存里，直接切出即可，既不碰剪贴板（会被抢占 / 焦点失效静默拒写），也不需要用户点原生框 |
| **候选图必须目视确认，不能凭序号盲选** | 缓存里混着历史图与图标；用 prompt 的视觉特征对号入座才可靠 |
| **取图前 `--probe`、取图时 `--min-seq`** | 剪贴板是 Windows 全局共享资源，实测会被抢占；不校验序号会静默把上一张旧图写成这张 |
| 落盘只写一次，不逐张写 | 减少桌面端审批打扰，也避免中途失败留下半套文件 |
| 同名不覆盖、改写 `_v2` | 用户已有素材属于历史版本，不能被静默替换 |
| PNG 魔数 + IHDR 尺寸 + SHA256 三重校验 | 单看文件大小无法发现「下载未完成」和「写入同一份文件」两类问题 |
| 灯箱缓存坑写进 SOP 而非仅靠经验 | 同 `file_id` 异步更新是隐蔽故障，靠新对话从根上规避 |
| 思考强度锁定「高」档 | 「即时」档会自作主张改 3D 写实风，卡通 2D 场景必须显式约束 |
| 无脚本化的浏览器操作 | 当前浏览器不暴露 `run_script` / `page.evaluate`，确定性动作只能靠脚本 + 原生交互组合 |
| 剪贴板取图脚本只用标准库 | `ctypes` 直调 Win32，不引入 pywin32 / Pillow 依赖，`pip install` 即可跑 |
| 缓存提取脚本只用标准库 | 纯文件 IO + `hashlib` + `struct`，同样零第三方依赖 |

---

## 7. 开源协议

本项目采用 [MIT License](LICENSE) 协议开源。
