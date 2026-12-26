# 分镜 JSON 数据结构与提示词提取规则

本文件说明本技能接受的输入文件格式。**提示词的唯一来源是 JSON 里的 `prompt` 字段**，
任何情况下都不得改写、翻译、精简或拼接。

---

## 1. 顶层结构

```json
{
  "source_md": "第59集：怎么搭建好用的智能体？分享一个我用了很久的捷径.md",
  "spec_version": "...",
  "content_type": "short_video",
  "production_tier": "...",
  "video_title": "怎么搭建好用的智能体？分享一个我用了很久的捷径",
  "cover": { "headline": "...", "prompt": "...", "expected_text_lines": ["..."] },
  "scenes": [ { "...": "..." } ]
}
```

| 字段 | 必读 | 说明 |
|------|------|------|
| `cover` | 视情况 | 封面提示词；`expected_text_lines` 是封面上的文字行 |
| `scenes` | 是 | 分镜数组，顺序即生成顺序 |

## 2. `scenes[]` 字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `shot_id` | string | 分镜编号，如 `59-1`。是默认命名与 `--only` 白名单的依据 |
| `narration` | string | 中文口播文案，**不在本技能范围内**，仅供人工核对 |
| `visual_role` | string | 分镜在叙事中的角色 |
| `visual_type` | string | 决定该分镜是否走生图，见第 3 节 |
| `filename` | string | 目标文件名，如 `59-1.png`。**落盘直接用这个值** |
| `prompt` | string \| null | 英文生图提示词。`null` 表示该分镜不生图 |
| `clip_note` | string | 录屏/动效备注，仅 `real_footage` / `dynamic_svg` 有意义 |

## 3. `visual_type` 三类

| 取值 | 含义 | 本技能处理方式 |
|------|------|----------------|
| `story_illustration` | 讲解插画 | **生成**，取 `prompt` 原文 |
| `real_footage` | 实拍录屏 | 跳过，按 `clip_note` 录制 |
| `dynamic_svg` | 动态 SVG 动效 | 跳过，按 `clip_note` 渲染 |

判据以 `prompt` 是否为空为准，`visual_type` 只用于报告里说明跳过原因。

## 4. 实测样例（第 59 集）

```text
scenes 总数         : 52
story_illustration  : 45   ← 走生图
real_footage        :  3   ← 59-21 / 59-22 / 59-40，prompt=null
dynamic_svg         :  4   ← 59-29d / 59-34d / 59-36d / 59-41d，prompt=null
```

该集第 59-1 分镜的 `prompt` 原文（481 字符，供格式参考）：

```text
A relatable young Chinese man with messy dark hair wearing a muted green hoodie sits at his office desk, staring pensively at a complex screen filled with tangled, confusing AI agent nodes and question marks, deeply pondering the core challenge of making AI work. Clean pure white background, modern 2D tech explainer video art style, expressive and warm, 16:9 aspect ratio.

Text rule: No visible text, no random letters, no English UI text, no placeholder text, and no gibberish.
```

注意结尾的 `Text rule` 段是防乱码关键，**不得删减**。

## 5. 提取规则

1. `scripts/extract_prompts.py` 逐条把 `prompt` 原文写进 `prompts/<shot_id>.txt`（UTF-8，无 BOM）。
2. `prompt` 为空的条目跳过，并记入 `manifest.json` 的 `skipped`（含原因）。
3. `filename` 缺失时按 `<shot_id>.png` 兜底。
4. `cover.prompt` 默认不导出，需要时加 `--include-cover`，落到 `cover.png`。
5. `manifest.json` 记录每条的 `prompt_chars`、`prompt_head`（前 60 字）、`prompt_tail`（后 80 字），
   用于填入浏览器后快速比对是否完整。

## 6. 与 markdown 的衔接

分镜文档里用 Obsidian 风格引用：

```markdown
![[59-1.png]]
![[59-2.png]]
```

因此落盘文件名必须与 `filename` 严格一致，图片放在 markdown 同级的 `attachments/` 目录
（或用户本轮指定目录）。若目标目录与 markdown 不同级，需要在文档里同步调整引用路径。

## 7. 通用生图任务扩展（v1.3.0 · 适配 AI 视频关键帧与白底道具原图）

除传统 `cover` + `scenes[]` 外，`extract_prompts.py` 从 `v1.3.0` 起原生支持以下两种扩展格式，使本技能统一承接所有 ChatGPT 网页端出图任务：

### 7.1 独立通用任务 JSON（`image_tasks[]`）

适用于 `skill-short-video-ai-clip` 产出的 AI 关键帧任务，或 `skill-short-video-asset-library` 缺口补货的白底道具/角色原图任务：

```json
{
  "schema_version": "1.3",
  "default_target_dir": "E:/BaiduSyncdisk/WorkSpace/社交媒体/素材库/配图元素",
  "image_tasks": [
    {
      "task_id": "prop_talisman",
      "task_type": "prop_cutout",
      "filename": "道具_听话符_白底.png",
      "aspect_ratio": "1:1",
      "reference_images": [
        "E:/BaiduSyncdisk/WorkSpace/社交媒体/素材库/角色设定/CC_2D扁平人物设定_白底.png"
      ],
      "prompt": "A cute 2D flat vector-style yellow paper talisman prop, bold clean dark ink outlines, pure solid #FFFFFF white background, no floor shadow, no cast shadow, no text, no watermark..."
    }
  ]
}
```

### 7.2 分镜内嵌 AI 视频关键帧（`scenes[].keyframes[]`）

当单集伴生 `.json` 的某条 `ai_video` 镜头包含 `keyframes` 数组时，`extract_prompts.py --task-type ai_keyframe` 会自动逐帧导出，且默认落盘目录为 `<JSON 所在目录>/references`：

```json
{
  "shot_id": "62-1v",
  "visual_type": "ai_video",
  "filename": "62-1v.mp4",
  "keyframes": [
    {
      "task_id": "62_1v_kf1",
      "filename": "62_1v_kf1.png",
      "aspect_ratio": "16:9",
      "reference_images": ["E:/BaiduSyncdisk/WorkSpace/社交媒体/素材库/角色设定/CC_2D扁平人物设定_白底.png"],
      "prompt": "..."
    }
  ]
}
```

## 8. 兼容性

- 字段名大小写敏感，按上表精确匹配；未知字段自动忽略。
- `scenes`、`image_tasks` 均缺失（且未开启 `--include-cover`）时，`extract_prompts.py` 以退出码 2 报错退出。
