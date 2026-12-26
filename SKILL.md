---
name: skill-chatgpt-attach-image-gen
slug: skill-chatgpt-attach-image-gen
displayName: ChatGPT 分镜生图与零弹窗落盘
version: 1.3.0
summary: 按分镜 JSON 或通用生图任务 JSON（含 AI 视频关键帧、白底道具/角色原图、故事图与封面）在 ChatGPT 网页版逐张生图，支持参考图挂载与缓存/剪贴板零弹窗落盘校验。
license: MIT
description: 按分镜 JSON（cover/scenes/keyframes）或通用生图任务 JSON（image_tasks）中的英文提示词，在 ChatGPT 网页版逐张生成插画、AI 视频首尾关键帧、白底道具原图或角色设定图，从 Chromium 磁盘缓存（首选）或「复制图像」剪贴板（次选）把图取回后直接写成目标文件，并校验 PNG 头、尺寸与哈希；保存全程不弹「另存为」窗口、不需要用户介入。适用于短视频故事分镜配图、AI 视频 16:9 纯白底关键帧、SVG/封面复用的白底道具原图、公众号封面与图文笔记配图；需要 Windows 内置浏览器、已登录的 ChatGPT Plus 账号。不适用于 Midjourney/DALL·E API、本地抠图建账（走 skill-short-video-asset-library）或视频合成。
disable-model-invocation: true
user-invocable: true
argument-hint: [storyboard-json-path]
---

# ChatGPT 网页版分镜生图与零弹窗落盘

## Goal

读取一份分镜 JSON，把其中每条带 `prompt` 的分镜送进 ChatGPT 网页版逐张出图，
再把生成的图**从本地取回、直接写成目标文件**，并逐张校验 PNG 头、像素尺寸与 SHA256。

产出是可直接被 markdown `![[N-K.png]]` 引用的 PNG 文件；markdown 文本与口播文案本身不在本技能范围内。

**保存环节的设计目标：全程零弹窗、零用户介入。** 不弹 agent 的确认问卷，
**也不弹 Windows 原生「另存为」框**——不走「下载」这条路。

两条取图路线，按优先级：

| 优先级 | 路线 | 原理 | 适用 |
|-------|------|------|------|
| **首选** | **缓存提取** `extract_from_cache.py` | ChatGPT 用 `/backend-api/estuary/content` 返回 PNG，响应体落进 Chromium 磁盘缓存 | 通用，最稳，不依赖焦点也不依赖剪贴板 |
| 次选 | 剪贴板 `pull_clipboard_image.py` | 点「复制图像」把 PNG 字节写进剪贴板 | 缓存提取找不到目标图时 |

---

## Required Inputs

1. **输入 JSON 路径**（必需，唯一硬输入）：支持以下任一结构（可混合共存，详见 `references/storyboard-json-schema.md`）：
   - 传统分镜 JSON：含 `cover` 与 `scenes[]`（及 `scenes[].keyframes[]` AI 视频关键帧）；
   - 通用生图任务 JSON：含 `image_tasks[]`（`task_type` 可为 `ai_keyframe` / `prop_cutout` / `character_sheet` / `story_illustration` / `cover`，支持每条任务指定 `reference_images[]` 与 `aspect_ratio`）。
2. **落盘目标目录**（可选）：用户本轮指定的目录；未指定时默认使用任务自带 `target_dir` / `default_target_dir`，否则回退 `<JSON 所在目录>\attachments`（`scenes[].keyframes[]` 默认回退 `<JSON 所在目录>\references`）。
3. **范围筛选**（可选）：`--only 59-1,62_1v_kf1`（按 `shot_id`/`task_id` 白名单）或 `--task-type ai_keyframe,prop_cutout`（按任务类型白名单）。
4. **环境**（必需，缺任一项先补齐再开工）：
   - Windows + 内置浏览器已打开 `https://chatgpt.com/`
   - ChatGPT Plus 账号已登录
   - 思考强度可调至「高」
   - Python 3.8+ 可用（脚本依赖）
   - Windows 剪贴板可读写（`health_check.py` 会验证 Win32 剪贴板 API 入口）

---

## Workflow

```mermaid
flowchart TD
    A[分镜 JSON] --> B[scripts/extract_prompts.py<br/>导出逐字 prompt + manifest]
    B --> C{浏览器新对话<br/>思考强度=高}
    C --> D[填入 prompt 并回车]
    D --> E{出图完成?}
    E -- 否 --> D
    E -- 是 --> F[extract_from_cache.py --workdir<br/>扫描缓存列出候选 sha16]
    F --> G[目视确认新图对应哪个 sha16]
    G --> H[extract_from_cache.py --map --target<br/>直接写成目标文件]
    H --> I{落盘成功?}
    I -- 否 --> J[退回复贴板路线<br/>probe → 点「复制图像」→ 取图]
    I -- 是 --> K[下一张]
    K --> D
    H --> L[校验 PNG 头 / 尺寸 / SHA256]
    L --> M[汇报落盘清单]
    M --> N[rm -- 可恢复清理临时目录]
```

### Step 0 — 环境自检与档位设定

1. 跑一次健康探活：`python scripts/health_check.py`（详见 `INSTALL.md`）。Python、剪贴板 API、
   目标目录任一项不通过就先修，不进生图环节。
2. **确认模型与思考强度，并读回来验证，不靠印象。**
   - **看什么**：输入框上方的模型芯片，菜单关闭后应显示 `6 高`。
   - **怎么读**：用 `query kind="text"` + 选择器 `[aria-label='选择 ChatGPT 模型']` 读芯片文本，
     实测返回 `思考强度6 高`——确认同时包含 `6`（模型号）与 `高`（思考强度）即可。
   - **不符怎么调**：点模型芯片 → 顶部「6 即时 ›」行（`aria-label="选择模型"`）→ 滑块
     （`role=menuitem`，`aria-label="强度"`）→ 用 `ArrowLeft` / `ArrowRight` 移到「高」→
     关闭菜单 → **再读一次芯片文本确认**。
   - **模型号不是 6**：先在「选择模型」里把模型切到 6，再调强度。不同模型的档位数量可能不同，
     找不到「强度」滑块多半是模型不对。
   - **卡通 2D 讲解插画必须用「高」档**，「即时」档会自作主张改成 3D 写实渲染风。
   - 档位对后续新对话持续生效；**每批开工前验一次即可**，不用每张重设。
   详细控件与选择器见 `references/browser-sop.md`。

### Step 1 — 导出提示词（逐字，不改写）

```bash
python scripts/extract_prompts.py "<分镜 JSON 路径>" --target-dir "<落盘目标目录>"
```

脚本会：逐条写出 `prompt` 原文到临时目录下的 `prompts/<shot_id>.txt`，并生成 `manifest.json`
（含 `shot_id` / `filename` / 提示词长度 / 首尾摘要）。**prompt 原文以脚本产物为准，不要手工转述。**

临时目录默认在系统 TEMP 下（如 `C:\Users\pc\AppData\Local\Temp\storyboard_prompts`），
任务结束即清理；不要把提示词临时文件写进 Downloads 或交付目录。

### Step 2 — 逐张生图

对 manifest 中每一张（`prompt` 为空的 `real_footage` / `dynamic_svg` 自动跳过）：

**批次策略：整批在同一个会话里连着做，不需要每张开新对话。**
关键纪律是 **生成一张 → 立刻保存一张 → 再做下一张**，绝不攒到最后回头统一保存。

1. 开一个新对话开工；生成第一张之前读一次模型芯片，确认是「6 高」（见 Step 0）。
   - **若本条任务在 `manifest.json` 中带有 `reference_images[]`**（例如生成 AI 视频关键帧或白底道具原图时挂载 `CC_2D扁平人物设定_白底.png` 或前一关键帧 `62_1v_kf1.png`）：先将参考图上传/附加到当前 ChatGPT 对话输入框，确保角色造型与线条风格 100% 锁定，再发送 prompt；同一镜头连续关键帧（`kf1 -> kf2 -> kf3`）在**同一会话**内顺次生成可最大化人物与构图一致性。
   - **缓存筛选宽高比提示**：`story_illustration` / `ai_keyframe`（16:9）用 `--ratio 1.778`；`prop_cutout`（方形白底道具 1:1）请改用 `--ratio 1.0`（或省略 `--ratio` 仅用 `--min-bytes`）。
2. 用 `query kind="editable"` 取输入框 ref（placeholder 为「询问 ChatGPT」），把
   `prompts/<shot_id>.txt` 全文填入并回车。
3. 等出图（「高」档通常 30–60 秒，最长按 3 分钟耐心等，不要中途降档）。
   `fill` 会返回 `ACTION_EFFECT_MISMATCH`、长度比原文多 1~2 字符，属换行展开的**正常现象，不要重填**。
   校验填入内容用 `screenshot`（`query kind="text"` 对 contenteditable 输入框会返回空，读不到文字）。
4. **立刻保存这一张**（Step 3），确认输入框恢复，再填下一张的 prompt。
5. 循环到本批做完。

**只有「重做某张」才必须开新对话**：同一 `file_id` 会被后端异步更新，在旧会话里重新取图
可能拿到缓存旧版。正确做法是用文档原版 prompt 开新会话重新生成，拿到新 `file_id` 再保存。

### Step 3 — 保存（缓存提取主路线 / 剪贴板次选，零弹窗）

**不要点灯箱里的「下载」。** 下载会走 Electron 默认 `DownloadItem` 代理，弹 Windows 原生
「另存为」框，agent 点不到。改走下面两条路线之一。

#### Step 3-A 缓存提取（首选）

**原理**：ChatGPT 用 `https://chatgpt.com/backend-api/estuary/content` 把生成图以 `image/png` 返回，
页面转成 `blob:` URL 渲染，**响应体字节落进 Chromium 的 HTTP 磁盘缓存**。
从缓存里把原始 PNG 切出来直接写盘，**不碰剪贴板、不走下载、不需要窗口焦点**。

```bash
# ① 扫描缓存，列出所有候选 PNG（按 sha256 去重），并导出到临时工作目录
#    ⚠️ 用 --ratio 按宽高比筛，不要用 --only 精确尺寸：ChatGPT 偶发输出 1671x941
#       这类 1~2 像素差异，精确过滤会静默漏图
python scripts/extract_from_cache.py --workdir "$env:TEMP\ep_cache" --ratio 1.778 --min-bytes 500000

# ② 目视确认本轮新出的那张对应哪个 sha16（见下方定位规则）
#    批量场景可先拼一张 contact sheet，一次看完整批：
python scripts/contact_sheet.py --workdir "$env:TEMP\ep_cache" \
    --out "$env:TEMP\ep_cache\sheet.png" --shas "<sha16,sha16,...>"

# ③ 按分镜号/task_id 落盘（含道具/关键帧推荐传 --manifest 以保留中文文件名与逐条 target_dir）
python scripts/extract_from_cache.py --workdir "$env:TEMP\ep_cache" `
    --manifest "$env:TEMP\storyboard_prompts\manifest.json" `
    --map "57-2=8e7302dca309d38b" --map "57-3=8bfa4ec2d7eb4727"
```

**候选图与分镜号的定位规则**（按可靠性排序）：

1. **目视比对**（最可靠）——每条 prompt 都有明确视觉特征，对号入座：

   | 分镜 | prompt 视觉特征 |
   |------|----------------|
   | 57-1 | 主角**托腮**，四周 AI logo 与模型界面**环绕旋转** |
   | 57-2 | **左侧**密集文字墙，**右侧**主角抱头看笔记本 |
   | 57-3 | 主角**摸太阳穴**，头顶**乱线球理成齿轮/流程图** |

2. **缓存文件序号**——生成越晚序号越大，同批连续生成的图序号连号。
3. **字节数交叉验证**——若某条下载件曾落地，其字节数与缓存条目**完全一致**。
4. **像素比对**——同一张图的不同来源字节不同但**像素完全一致**，用 `PIL.ImageChops` 确认：

   ```python
   from PIL import Image, ImageChops
   a = Image.open("已落盘.png").convert("RGB")
   b = Image.open("候选.png").convert("RGB")
   print(a.size == b.size and ImageChops.difference(a, b).getbbox() is None)  # True = 同一张
   ```

**注意**：缓存会被浏览器定期清理，**生成后尽快提取**；缓存里混着历史图与图标，
必须过滤 + 目视确认，**不要凭序号盲选**。

#### Step 3-B 剪贴板（次选，缓存提取找不到目标图时）

**每张图固定三步，顺序不可换：**

```bash
# ① 点「复制图像」之前，先采样剪贴板序号
python scripts/pull_clipboard_image.py --probe
#   → 记下输出里的 "seq"

# ② 在浏览器点该图的「复制图像」（见下方定位规则）

# ③ 紧接下一步就取图，不要插入任何其他操作
python scripts/pull_clipboard_image.py --out "<落盘目标目录>\59-7.png" --min-seq <上一步的 seq>
```

**为什么必须先 probe 再点**：Windows 剪贴板是全局共享的，用户或别的程序随时可能复制东西把它顶掉。
`--min-seq` 会校验剪贴板序号在点击之后确实变化过，没变就报错退出（exit 3），
避免把**上一张的旧图**当成这张写进磁盘。

**为什么第 ③ 步要紧挨着第 ② 步**：实测剪贴板在两次操作之间被抢走过（PNG 消失，变成 HTML 富文本）。
取图命令自带完整诊断，抢占时会报 exit 2 并列出当时剪贴板里的全部格式，不会静默写错文件。

**已知失效模式**：Mavis 窗口失去 OS 焦点时，Chromium 会**静默拒绝**写剪贴板——
序号完全不变、PNG 根本没写入（**不是被抢占**）。
判别实验：对同一张**此前成功过**的图再点一次「复制图像」，同样不写入 → 即为焦点问题，
**agent 侧无法修复**，直接转 Step 3-A，不要反复重试。

**「复制图像」按钮的定位规则**：

- 按钮 `aria-label="复制图像"`，出现在**每条含图的助手消息下方**的工具条里。
- 同一会话里多张图时，按钮不止一个。按「本轮新出的那张图」定位，规则与找图片一致：
  取 `query kind="semantic"` text=`已生成图像` 结果中 `rect.y` **最大**（最靠下）的那张图，
  再取**它下方那条工具条**里的「复制图像」按钮。
- 兜底判据：`img` 的 `src` 是 `blob:https://chatgpt.com/<uuid>`，每张各不相同。

**保存成功后的校验**：脚本已输出 `width` / `height` / `sha256`，直接用于汇报表；
文件名同名时脚本自动改写为 `_v2` / `_v3`（与 `land_images.py` 规则一致）。

浏览器端的完整操作细节、剪贴板抢占排查见 `references/browser-sop.md`。

### Step 4 — 备用路线：下载落盘（仅在缓存提取与剪贴板都不可用时）

两条零弹窗路线都失败且重试无果时，才退回「点灯箱下载 → 脚本统一搬盘」：

```bash
python scripts/land_images.py --manifest "<临时目录>\manifest.json" \
  --downloads "C:\Users\pc\Downloads" --target "<落盘目标目录>" --since "<本批第一张下载时间>"
```

此路线**每个文件会弹一次 Windows 原生「另存为」框**，需要用户点掉（默认值即 Downloads +
自动文件名 `<uuid>.tmp`，按 Enter 即可）。脚本按下载时间顺序把候选文件配对到 manifest 条目，
写入目标文件名，校验 PNG 头与 IHDR 尺寸，计算 SHA256，遇到同名目标自动改写为 `_v2` / `_v3`。

### Step 5 — 校验与汇报

按 `Validation` 一节的检查项逐张核对，并在回复里给出落盘清单表（文件名 / 尺寸 / 字节数 / SHA256 前 12 位）。

### Step 6 — 清理

1. 用**可恢复删除**清掉临时目录（提示词目录 + 缓存工作目录）：
   `rm -- "<临时目录>" "<另一个目标>"`（一次必须给两个以上目标，只给一个会被运行时拒绝）。
2. 走缓存提取 / 剪贴板路线时 Downloads 目录**不会新增任何文件**，无需清理；
   走下载路线时则需一并清掉本次下载物。
3. 目标目录里旧版本图片保持原样，不要删除或覆盖。

---

## Decision Rules

| 场景 | 决策 | 理由 |
|------|------|------|
| 需要卡通 / 扁平 2D 讲解插画 | 思考强度用「高」 | 「即时」档实测会偏 3D 写实风，丢掉 2D 讲解感 |
| 想省时间赶进度 | 仍用「高」档，宁可等 | 降档带来的返工成本高于等待成本 |
| 芯片读出来不是「6 高」 | 按 Step 0 调整后**再读一次**确认 | 「即时」档会偏 3D 写实风；模型不是 6 时可能压根没有「强度」滑块 |
| 批量生成多张 | 同一会话连做，**生成一张立刻保存一张** | 攒到最后回头统一保存才会踩灯箱缓存坑 |
| 保存图片 | **先走缓存提取**（Step 3-A），不行再走剪贴板（Step 3-B），不点灯箱「下载」 | 下载必然弹 Windows 原生「另存为」框，agent 无法代劳 |
| 缓存里候选图很多 | 用 `--only` / `--min-bytes` 过滤 + **目视比对** prompt 特征 | 缓存混着历史图与图标，凭序号盲选会错配 |
| 缓存提取找不到新出的那张 | 确认浏览器缓存没被清理；仍不行转剪贴板路线 | 缓存会被浏览器定期清理，生成后要尽快提取 |
| 取图前（剪贴板路线） | 先 `--probe` 记 seq，取图时带 `--min-seq` | 剪贴板是全局共享的，不校验序号会静默取到上一张的旧图 |
| 剪贴板取图报 exit 3 | 序号没变 → 「复制图像」没点中 | 重新定位按钮再点一次，不要直接复用旧图 |
| 剪贴板取图报 exit 2 | 剪贴板被抢占，已无 PNG | 重新点「复制图像」，然后**立刻**取图，中间不要插别的操作 |
| 剪贴板序号**完全不变**且重试无效 | 窗口失去 OS 焦点，Chromium 静默拒写 | agent 侧无法修复，**直接转 Step 3-A 缓存提取** |
| 零弹窗路线连续失败 2 次 | 退回 Step 4 下载路线 | 别在同一条路上反复试 |
| 分镜 `prompt` 为空（`real_footage` / `dynamic_svg`） | 跳过，不生成 | 这类分镜走录屏或 SVG，不走生图 |
| 目标目录已有同名文件 | 写成 `_v2` / `_v3`，保留旧图 | 不覆盖用户已有素材 |
| 用户要求重做某张 | 必须开新对话重新生图，再用文档原版 prompt | 同一 `file_id` 存在异步更新，灯箱会缓存旧版 |
| 保存图片 | 不弹 agent 自己的确认问卷（`ask_user`） | 用户已明确要求保存环节零确认 |
| 用户本轮换了落盘目录 | 以本轮指令为准 | 本轮指令优先于历史会话设定 |
| 浏览器未登录 | `ask_user` 请用户登录，不自点登录 | 涉及账号授权 |
| 需要写临时提示词 / 中间产物 | 写到系统 TEMP，用完即删 | Downloads 只留最终交付物 |

---

## Output Requirements

1. **命名**：目标文件名取 JSON 的 `filename` 字段（如 `59-1.png`），落在目标目录根下，不建额外子目录。
2. **格式**：PNG，PNG 魔数头完整，IHDR 宽高可解析。
3. **完整性**：单张文件大小 > 0；同批不同分镜的 SHA256 不得相同。
4. **汇报**：回复中给出表格 —— `分镜 | 目标文件 | 像素尺寸 | 字节数 | SHA256(前12) | 备注`，
   并说明跳过项（`real_footage` / `dynamic_svg`）与重名改写项。
5. **不留残渣**：走缓存提取 / 剪贴板路线时 Downloads 目录不产生任何下载物；临时目录清理干净。

---

## 弹窗实况（2026-10-31 实测，已解决）

### 走「下载」路线时的两个遮罩层

| # | 是什么 | 谁能处理 |
|---|--------|----------|
| 1 | **ChatGPT 全屏灯箱**（`role="dialog"`），带「下载 / 分享 / 在侧面板中打开」、左侧缩略图条、底部「标注 / 移除背景 / 擦除」工具条 | agent 点关闭；**必然出现，躲不掉** |
| 2 | **Windows 原生「另存为 / 选择保存位置」窗口** | **只有用户能点**，agent 无法操作原生窗口 |

第 2 个的根因（已查证）：MiniMax Code 的 `app.asar` 里 `will-download` / `setSavePath` **零命中**，
即 Electron session 没有接管下载，走默认 `DownloadItem` 代理 → 每次下载都弹原生保存框。
Chromium 偏好 `download.prompt_for_download` 未设置，但那只管浏览器自带提示，管不了 Electron 的原生框。

### 走「缓存提取」路线：两个遮罩层都没有，且零外部依赖

ChatGPT 用 `https://chatgpt.com/backend-api/estuary/content` 把生成图以 `image/png` 返回，
页面转成 `blob:` URL 渲染，**响应体字节落进 Chromium 的 HTTP 磁盘缓存**。
`scripts/extract_from_cache.py` 直接从缓存里切出原始 PNG 写盘——
**不开灯箱、不碰剪贴板、不触发原生保存框、不需要窗口持有 OS 焦点。**

### 走「复制图像」路线：两个遮罩层都没有

改点图片工具条的「**复制图像**」后，Chromium 把 PNG 字节写进 Windows 剪贴板
（注册格式 `PNG`，另附 `CF_DIB` / `CF_BITMAP` / `CF_DIBV5`），由 `scripts/pull_clipboard_image.py`
直接取回写盘。**灯箱不用开，原生保存框也不出现。**

实测证据（第 59 集，两次独立验证）：

| 分镜 | 剪贴板取回 | 下载所得 | 全分辨率像素 SHA256 | 结论 |
|------|-----------|----------|----------------------|------|
| 59-7 | 1,988,690 B / 1672×941 | 1,582,868 B / 1672×941 | `67ddb0a0d5ff…`（两者相同） | **像素完全一致**（MAD=0） |
| 59-8 | 1,508,424 B / 1672×941 | 1,278,325 B / 1672×941 | `db3969e59879…`（两者相同） | **像素完全一致** |

字节数不同是因为 Chromium 重新编码过，**像素没有任何差异**。
第 57 集再次验证：剪贴板版 57-1（2,316,209 B）与缓存版（1,818,543 B）**像素完全一致**（MAD=0）。

**已知失效模式**：Mavis 窗口失去 OS 焦点时，Chromium 会**静默拒绝**写剪贴板——
序号完全不变、PNG 根本没写入（**不是被抢占**）。判别实验：对同一张**此前成功过**的图再点一次
「复制图像」，同样不写入 → 即为焦点问题，**agent 侧无法修复**，此时直接转缓存提取路线。

**因此「零确认 / 零弹窗」的准确说法是**：
- ✅ 不弹 **agent 自己的** `ask_user` 问卷
- ✅ **不弹 Windows 原生「另存为」**（走缓存提取 / 剪贴板路线时）
- ✅ 不需要为「存到哪里」反复问用户（目录一次定好，整批复用）

---

## Validation

逐张执行，任一项不通过就停下排查，不要继续下一张：

```powershell
$bytes = [System.IO.File]::ReadAllBytes($dst)
$bytes[0..7] -join ' '          # 期望 89 50 4E 47 13 10 26 10
(Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
```

| 检查项 | 通过标准 | 不通过时的动作 |
|--------|----------|----------------|
| 模型与档位 | 模型芯片文本含 `6` 且含 `高` | 按 Step 0 调整后重读；仍不符就停下汇报，不要带着错误档位开跑 |
| 取图成功 | 脚本退出码 0 并输出 `width` / `height` / `sha256` | 缓存路线见 Fallback「候选图找不到」；剪贴板路线 exit 2 → 被抢占，exit 3 → 按钮没点中 |
| PNG 魔数头 | `89 50 4E 47 0D 0A 1A 0A` | 停止，查取到的字节是否被截断或拿到非图片文件 |
| 文件大小 | > 0 | 停止，重取该张 |
| 像素尺寸 | 与 prompt 声明比例一致（16:9 ≈ 1.777），实测 ChatGPT 出图为 1672×941 | 记录偏差，不阻塞；但风格明显偏离要重做 |
| SHA256 | 同批内互不相同 | 查是否写入了同一份文件（常见于候选图选错、或「复制图像」点错到上一张） |
| 清单覆盖 | manifest 条目数 = 落盘文件数 | 缺哪张补哪张，补完重新走 Step 2 |

---

## Fallback

| 现象 | 处理 |
|------|------|
| 1 分钟仍在 thinking | 先等（「高」档通常 30–60 秒出图）。卡通 2D 场景**不要**降档 |
| 填入后长度对不上 | 用 `screenshot` 看输入框画面；差异只在换行符展开时可继续 |
| 灯箱显示的图和主对话流不是同一版 | 不要保存，关掉开新对话重做（同 `file_id` 会被缓存旧版） |
| `pull_clipboard_image.py` 报 exit 3 | 剪贴板序号没变 →「复制图像」没点中。重新用语义查询拿按钮 ref 再点 |
| `pull_clipboard_image.py` 报 exit 2 | 剪贴板被抢占（用户复制了别的内容）。重新点「复制图像」，然后**立刻**取图 |
| `pull_clipboard_image.py` 报 exit 4 | 剪贴板被别的程序占用，等 1~2 秒重试，或调大 `--timeout` |
| 剪贴板序号完全不变且重试无效 | 窗口失去 OS 焦点，Chromium 静默拒写。**agent 侧无法修复**，改走 Step 3-A 缓存提取 |
| 缓存扫描找不到本轮新图 | 浏览器可能已清理缓存 → 转剪贴板路线；同时确认该图确实已在页面渲染出来 |
| 缓存候选图太多分不清 | 用 `--only 1672x941 --min-bytes 500000` 过滤，再**目视比对** prompt 视觉特征 |
| `extract_from_cache.py` 报「找不到 sha 前缀」 | sha 写错或该图已被缓存清理；重跑扫描拿准确 sha16 |
| 取回的图和上一张一模一样 | 候选图选错了（缓存路线）或点错按钮了（剪贴板路线）。按 prompt 特征重新核对 |
| 零弹窗路线连续失败 2 次 | 改走 Step 4 下载路线（需用户点一次原生框），别在同一条路上反复试 |
| 下载后没找到新文件 | 按 `LastWriteTime` 倒序列 Downloads 目录；确认浏览器下载目录是否被改 |
| 浏览器卡在全屏 | 刷新页面或开新对话，不要强点浮层 |
| `land_images.py` 报候选文件不足 | 用 `--since` 收窄时间窗，或重新下载缺失分镜后重跑 |
| 落盘报权限/路径错误 | 先 `New-Item -ItemType Directory -Force` 建目标目录 |
| ChatGPT 侧出图被风控/额度提示 | 停下并 `ask_user` 用户，由用户决定换账号或等待 |

完整排查表见 `references/troubleshooting.md`。

---

## Examples

### 例 1 — 用户直接给 JSON 让出图

> 用户：「这是第 59 集的分镜 JSON，把能生图的都生成出来，存到 `E:\Temp\video_pics`。」

```bash
python scripts/extract_prompts.py "E:\...\第59集....json" --target-dir "E:\Temp\video_pics"
# 浏览器逐张：开新对话 → 填 prompts\59-1.txt → 回车 → 等出图
#   → extract_from_cache.py --workdir "%TEMP%\ep_cache" --only 1672x941 --min-bytes 500000
#     （目视确认本轮新图对应哪个 sha16）
#   → extract_from_cache.py --workdir "%TEMP%\ep_cache" --map "59-1=<sha16>" --target "E:\Temp\video_pics"
#   → 下一张
```

### 例 2 — 只补做某几张

> 用户：「59-3 风格不对，用『高』档重做。」

```bash
python scripts/extract_prompts.py "<JSON 路径>" --only 59-3 --out "%TEMP%\ep59_fix"
```

开新对话重生成（不复用旧会话），保存后同名文件自动写成 `59-3_v2.png`。

### 例 3 — 手动触发话术

| 能力名称 | 用户自然语言话术 | 底层命令 |
|----------|------------------|----------|
| 批量分镜生图 | 「用 ChatGPT 按这个分镜 JSON 逐张生图，存到 `<目录>`」 | `python scripts/extract_prompts.py <JSON> --target-dir <目录>` |
| 缓存取图（首选） | 「把刚生成的那张图存成 `<目录>\59-3.png`」 | `python scripts/extract_from_cache.py --workdir <目录> --map "59-3=<sha16>" --target <目录>` |
| 剪贴板取图（次选） | 「把刚复制的那张图存成 `<目录>\59-3.png`」 | `python scripts/pull_clipboard_image.py --out <路径> --min-seq <seq>` |
| 追加落盘（下载路线） | 「把刚下载的图按分镜文件名存到 `<目录>`」 | `python scripts/land_images.py --manifest <manifest.json> --downloads <Downloads> --target <目录>` |
| 健康探活 | 「检查一下生图环境是否正常」 | `python scripts/health_check.py` |

---

## 范围边界

- 改写 / 翻译 / 精简 prompt：不在范围，需先与用户对齐再动。
- 调整分镜文档结构、段落顺序、口播文案：不在范围。
- 生图后的视频剪辑、配音合成、字幕对齐：不在范围，由其他技能负责。
- 导出 ChatGPT 之外的图片（Midjourney / DALL·E API / 本地模型）：不在范围。

---

## 配套文件索引

| 文件 | 何时读 |
|------|--------|
| `references/browser-sop.md` | 操作浏览器、调整档位、取图（缓存 / 剪贴板）与灯箱出问题时 |
| `references/storyboard-json-schema.md` | 需要确认字段含义、判断哪些分镜可生图时 |
| `references/troubleshooting.md` | 生图或落盘环节报错、需要完整排查路径时 |
| `scripts/extract_prompts.py` | Step 1 导出提示词 |
| `scripts/extract_from_cache.py` | Step 3-A 从 Chromium 缓存取图落盘（主路线） |
| `scripts/pull_clipboard_image.py` | Step 3-B 剪贴板取图落盘（次选） |
| `scripts/land_images.py` | Step 4 下载路线批量落盘（备用） |
| `scripts/health_check.py` | Step 0 环境自检 |
| `INSTALL.md` | 安装、导入上游系统、发布到 GitHub |
