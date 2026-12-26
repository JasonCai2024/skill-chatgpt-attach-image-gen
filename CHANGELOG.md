# Changelog

本文件记录本 skill 的所有用户可见变更。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本 2.0.0](https://semver.org/lang/zh-CN/)。

## [1.3.0] - 2026-12-06

### 新增
- `scripts/extract_prompts.py` 扩展支持通用生图任务数组 `image_tasks[]`（涵盖 `ai_keyframe` / `prop_cutout` / `character_sheet` / `story_illustration` / `cover`）与分镜内嵌 `scenes[].keyframes[]`，新增 `--task-type` 类型筛选开关。
- `manifest.json` 新增 `task_type`、`aspect_ratio`、`reference_images[]` 与逐条 `target_dir` 字段，全面承接 AI 视频首尾关键帧生成与跨集白底道具/角色原图补货任务。
- `SKILL.md` 与 `references/storyboard-json-schema.md` 补充参考图挂载规范（如锁定 `CC_2D扁平人物设定_白底.png` 与同会话接力出 `kf1 -> kf2 -> kf3`）及 `1:1` 道具图的缓存提取 `--ratio` 指引。

## [1.2.0] - 2026-11-03

### 新增
- `scripts/extract_from_cache.py`：**从 Chromium 磁盘缓存提取分镜图落盘**（主路线）。
  纯标准库实现（`hashlib` + `struct` + 文件 IO），零第三方依赖。
  - ChatGPT 用 `https://chatgpt.com/backend-api/estuary/content` 以 `image/png` 返回生成图，
    页面转成 `blob:` URL 渲染，**响应体字节落进 Chromium 的 HTTP 磁盘缓存**。
    该脚本按 PNG 魔数 + IHDR 长度字段 + IEND 结束块三重校验，从缓存文件中切出完整 PNG。
  - `--workdir`：缓存图的导出工作目录（临时目录）。
  - `--only WxH` / `--min-bytes`：按尺寸与体积过滤候选，滤掉图标与历史图。
  - `--map "<shot_id>=<sha16>"`：按分镜号落盘；同名自动改写 `_v2` / `_v3`。
  - 默认扫描目录：Mavis 内置浏览器分区 → 其它 Electron 应用分区 → Chrome → Edge。
  - 浏览器正在运行时被锁的缓存文件自动跳过，不影响其余候选。
- `references/browser-sop.md` 新增 **3.8 节「缓存提取路线」**，含原理、三路线依赖对比表、
  候选图与分镜号的四条定位规则（目视比对 / 缓存序号 / 字节数交叉验证 / 像素比对）与注意事项。
- `references/troubleshooting.md` 新增「缓存提取阶段」排查表；原剪贴板章节降级为次选路线，
  并补入「窗口失去 OS 焦点 → Chromium 静默拒写剪贴板」这一新失效模式。

### 调整
- **保存路线优先级重排：缓存提取（首选）→ 剪贴板（次选）→ 下载（备用）**。
  缓存路线同时绕开三个已知不稳定点：剪贴板被抢占、窗口焦点失效导致剪贴板静默拒写、
  以及下载必然弹出的 Windows 原生「另存为」框。**全程不需要用户介入。**
- Step 3 拆分为 **Step 3-A（缓存提取）** 与 **Step 3-B（剪贴板）** 两节，工作流图同步重绘。
- `SKILL.md` / `README.md` 同步更新版本号、路由表、决策表、文件索引与示例。
- `scripts/pull_clipboard_image.py` 新增 `--wait-ms N`：在剪贴板里轮询 PNG，一旦出现立刻取走，
  把「点击 → 取图」之间的捕获窗口压到毫秒级，缓解剪贴板抢占竞态。

### 实测回填（第 57 集 57-1 / 57-2 / 57-3）
- 剪贴板路线在 Mavis 窗口失去 OS 焦点时**整体失效**：点「复制图像」后剪贴板序号**完全不变**，
  PNG 根本没写入。判别实验——对同一张**此前成功过**的 57-1 再点一次「复制图像」，同样不写入
  → 判定为环境状态变化，**不是**剪贴板被抢占，agent 侧无法修复 OS 窗口焦点。
- 缓存提取路线在同批次成功定位全部三张图：57-2 的缓存条目字节数 1,819,735 B 与此前下载件
  **完全一致**，构成交叉验证。
- 三张图与 prompt 视觉特征一一对应：57-1 托腮 + AI logo 环绕 / 57-2 左侧文字墙 + 右侧抱头 /
  57-3 摸太阳穴 + 头顶乱线球理成齿轮流程图。
- 再次验证**像素一致性**：剪贴板版 57-1（2,316,209 B）与缓存版 57-1（1,818,543 B）
  **全分辨率像素完全相同**（MAD=0），字节差异仅来自 Chromium 重新编码。

## [1.1.0] - 2026-10-31

### 新增
- `scripts/pull_clipboard_image.py`：**剪贴板取图落盘**（主路线）。纯标准库 `ctypes` 直调 Win32
  剪贴板 API，不依赖 pywin32 / Pillow。
  - `--probe`：采样剪贴板序号与全部格式，用于诊断。
  - `--out` / `--min-seq`：取图落盘。同名自动改写 `_v2` / `_v3`（与 `land_images.py` 规则一致）。
  - 按 PNG chunk 结构裁到 IEND 结束，读 IHDR 校验尺寸，支持 `--expect-width/--expect-height`。
  - 退出码语义化：`0` 成功 / `2` 剪贴板无 PNG / `3` 序号未变（点击没生效）/ `4` 剪贴板被占用 /
    `5` 字节非法或尺寸不符 / `6` 写入失败。
- `scripts/health_check.py` 新增 **Windows 剪贴板 API** 检查项，并把 `pull_clipboard_image.py`
  纳入必备脚本清单。

### 调整
- 思考强度从「文字描述」升级为**硬检查点**：开工前读模型芯片文本，确认同时含 `6` 与 `高`，
  不符则按既定路径调整并**再读一次**确认；模型号不对时先切模型再调强度。
- 批量策略放宽为**单会话连做多张**：不再要求每张开新对话，改为「生成一张 → 立刻保存 →
  再做下一张」；仅「重做某张」时强制新会话（避免同一 `file_id` 的灯箱缓存旧版）。
- `references/browser-sop.md` 同步补齐批次纪律与开工前档位自检，并标注未实测项。
- **实测回填（第 59 集 59-6/59-7/59-8，单会话连做 3 张，全成功）**：
  - 模型芯片文本实测为 `思考强度6 高`，已写入校验标准。
  - 新增「定位本轮新图」规则：同会话多图的 `aria-label` 全是「已生成图像 1」，
    **不能用「已生成图像 2」查找**（返回 0 匹配），改取 `rect.y` 最大者或「最新一条回复」之后那一个。
  - 灯箱下载按钮改用 `query kind="semantic"` text=`下载` 一步定位，不再翻 `inspect` 分页。
  - 记录 `query kind="text"` 对 contenteditable 输入框**返回空**，填入内容改用 `screenshot` 校验。
  - 记录 `fill` 报 `ACTION_EFFECT_MISMATCH` 且长度 +1 属换行展开的正常现象，不要重填。
  - 确认落地文件名实测为 `<uuid>.tmp`，与脚本的「魔数 + IEND」完整性校验路径一致。
- **保存路线由「下载」翻转为「复制图像」**（主路线），下载降级为备用路线。
  - 原「下载」路线必然弹 **Windows 原生「另存为」框**（根因：`app.asar` 中 `will-download` /
    `setSavePath` 零命中，Electron session 未接管下载，走默认 `DownloadItem` 代理），
    该框在浏览器 DOM 之外，**agent 无法代劳**。
  - 新路线点图片工具条的「复制图像」，Chromium 把 PNG 字节写进剪贴板
    （注册格式 `PNG` + `CF_DIBV5` / `CF_BITMAP` / `CF_DIB`），脚本直接取回写盘，
    **既不开灯箱也不弹原生框**。
- **「零确认」表述再次收敛**：上一版说的是「不弹 agent 问卷 / 会弹原生框 / 不必反复问保存位置」，
  本版改为「不弹 agent 问卷 / **不弹原生框** / 不必反复问保存位置」。
  原因：换路线后原生框确实不再出现，没必要再保留降级表述。
- **新增剪贴板抢占防护**：Windows 剪贴板是全局共享资源，实测取图期间被抢占过两次
  （PNG 消失，变成 `HTML Format` 网页富文本）。
  SOP 固定为「`--probe` 记 seq → 点「复制图像」→ `--min-seq` 取图」三步，
  序号未变报 exit 3、剪贴板无 PNG 报 exit 2，**不会静默把上一张旧图写进磁盘**。
- SKILL.md 工作流图、Step 3/4、Decision Rules、Validation、Fallback、Examples 全部按新路线重写；
  `references/browser-sop.md` 新增 3.6「剪贴板保存路线」与 3.7「取图报错判读」两节，
  并修订 4.9「弹窗实况」为「下载路线 vs 复制图像路线」对照表。

### 实测证据
第 59 集 59-7 / 59-8 两次独立验证：剪贴板取回的 PNG 与下载所得的同名图
**全分辨率像素 SHA256 完全一致**（MAD=0），仅字节数因 Chromium 重新编码而不同
（59-7：1,988,690 B vs 1,582,868 B；59-8：1,508,424 B vs 1,278,325 B，均 1672×941）。

## [1.0.0] - 2026-10-31

### 新增
- 初始版本发布：按分镜 JSON 的英文提示词，在 ChatGPT 网页版逐张生图并批量落盘。
- `scripts/extract_prompts.py`：从分镜 JSON 导出提示词原文与 `manifest.json`，自动跳过
  `prompt` 为空的分镜（`real_footage` / `dynamic_svg`）。
- `scripts/land_images.py`：按下载时间顺序配对候选文件，批量写入目标目录，逐张校验
  PNG 魔数头、IHDR 尺寸与 SHA256，同名自动改写 `_v2` / `_v3`。
- `scripts/health_check.py`：一键环境健康探活，覆盖 Python 版本、包内文件、下载目录、
  落盘目录与可选的 `chatgpt.com` 连通性。
- `references/browser-sop.md`：思考强度三档操作路径、关键选择器速查、灯箱缓存坑说明。
- `references/storyboard-json-schema.md`：分镜 JSON 字段定义与提示词提取规则。
- `references/troubleshooting.md`：生图、下载、落盘、清理四类故障排查表。
- `README.md` / `INSTALL.md` / `.env.example` / `.gitignore` / `LICENSE` / `CHANGELOG.md`
  等仓库文件齐备，可直接作为独立仓库根目录交付。

### 调整
- 正文重写为规范要求的八段式结构（Goal / Required Inputs / Workflow / Decision Rules /
  Output Requirements / Validation / Fallback / Examples），细节下沉到 `references/`。
- 技能名由 `chatgpt-attach-image-gen` 改为 `skill-chatgpt-attach-image-gen`，
  满足 `skill-` 前缀约定与 `^[a-z0-9]+(-[a-z0-9]+)*$` 命名规则。

### 移除
- 移除旧版技能目录 `chatgpt-attach-image-gen` 在 agent 注册表中的注册项，
  技能以独立仓库形态交付，不再随 agent 预置。

[Unreleased]: https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen
[1.1.0]: https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen/releases/tag/v1.1.0
[1.0.0]: https://github.com/JasonCai2024/skill-chatgpt-attach-image-gen/releases/tag/v1.0.0
