# liang-koubo · 竖屏口播剪辑

给 Codex 和 Claude Code 使用的口播剪辑工具包。提供原片和逐字稿后，可以逐步审稿、粗剪、加字幕和动效，也可以直接检查已经剪好的视频。

**每次只交一个审阅项。** 从头开始时，先交一份能手改的完整逐字稿，拟删原话用删除线标出。你可以改稿或指定下一步。收到明确投稿指令后，才会上传视频。

## 安装

[总入口](skills/liang-koubo/SKILL.md)和 9 个分步 Skill 共用脚本，安装时请保留全部 10 个同级目录。已安装同名 Skill 的用户请先检查来源，避免覆盖自己的版本。

在你的**视频项目目录**打开终端，按使用的助手选择一条命令。需要 Node.js 和 npx。默认安装到当前项目，选择时保留全部 10 项。

```sh
# Codex
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a codex --skill 'liang-koubo*'

# Claude Code
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a claude-code --skill 'liang-koubo*'
```

也可以[下载 ZIP](https://github.com/elvinpancl/liang-koubo/archive/refs/heads/main.zip)。解压后，将包内 `skills/` 下的 10 个文件夹放到项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。重新打开项目，在技能列表中查找 `liang-koubo`。原片、工程和导出文件请保存在视频项目里，和工具包分开。

## 怎么用

**第一次剪一条口播**，把原片和已有转写放到项目里，告诉助手文件位置。

> 用 liang-koubo 处理「原片.mp4」和「原片词戳.json」。先给我看全文删减稿，保留论证过程和案例，不预设时长。

**只检查已有字幕**，可以直接指定步骤。

> 用 liang-koubo-captions 检查「成片.mp4」和「字幕.srt」，找出折行、漏字和起音不齐的地方，先不改工程。

| 步骤 | 可以拿到什么 |
|---|---|
| 1 · [审稿](skills/liang-koubo-script/SKILL.md) | 带删除线的全文、重录取舍和原片定位 |
| 2 · [粗剪](skills/liang-koubo-cut/SKILL.md) | 无字主轨、变速时间线和剪点复听 |
| 3 · [字幕](skills/liang-koubo-captions/SKILL.md) | 可编辑的单行字幕和逐句检查 |
| 4 · [顶部贴片](skills/liang-koubo-effects/SKILL.md) | 跟随语音出现的提示和按需制作的章节导航 |
| 5 · [音效](skills/liang-koubo-sound/SKILL.md) | 剪映收藏音效独立轨和混音对听 |
| 6 · [空镜与动画](skills/liang-koubo-cutaways/SKILL.md) | 实拍、举证或解释动画，含切回人物的连续预览 |
| 7 · [导出](skills/liang-koubo-export/SKILL.md) | 成片与工程、帧率、字幕和混音的核对结果 |
| 8 · [封面](skills/liang-koubo-cover/SKILL.md) | 先选标题和断行，确定后用稿定制作 3∶4 封面 |
| 9 · [投稿](skills/liang-koubo-publish/SKILL.md) | 按授权上传、存草稿或定时，逐平台核对状态 |

第 6 步附有 [11 种实物动作示例](skills/liang-koubo-cutaways/assets/physical/README.md)和[预览图](skills/liang-koubo-cutaways/assets/physical/动作一览.jpg)。可以先看静音分镜，再按自己的内容和原声调整动作。

## 运行条件

- **文字和转写**。可直接提供逐字稿或逐词时间戳。时间戳以毫秒计，例如 `[{"text":"建议","start":100,"end":480}]`。从音频生成词戳另需本地 FunASR 及语音识别、语音活动检测和标点模型，详见[原声工具](skills/liang-koubo-script/SKILL.md)。
- **媒体处理**。推荐 Python 3.12、Pillow、FFmpeg 和 ffprobe。完整流程面向 macOS，原生识字和人脸检测使用 Vision，透明轨及实物动画依赖系统框架和 clang、clang++。其他系统可按步骤使用可运行的部分。
- **编辑与账号**。剪映原生工程、收藏音效、美颜、稿定模板及平台投稿需要使用者自己的软件、素材或账号。包内不含字体、模型、真实原片、登录信息或个人预设。字幕工程检查脚本默认按第 3 步的示例样式核对，请结合自己的样式判断告警。
- **权限**。遵守[界面操作与授权](skills/liang-koubo/references/界面操作_脱敏版.md)。[剪映连接器](skills/liang-koubo/references/剪映连接器.md)可选。涉及提交素材或消耗积分时，先说明并取得授权。

## 本地测试

从克隆或解压后的工具包根目录运行。以下命令使用合成素材，不会向平台投稿。完整测试需要上面的 macOS 媒体环境。

```sh
python3 -B scripts/test-koubo.py --media
python3 -B scripts/test-koubo-motion.py --media
python3 -B scripts/test-koubo-footage.py --media
python3 -B scripts/test-koubo-scene.py --media
python3 -B scripts/test-koubo-av.py
python3 -B scripts/test-koubo-export.py
python3 -B scripts/test-koubo-speech.py
```

## 许可

从 [liang-skill](https://github.com/elvinpancl/liang-skill) 独立打包，沿用 [PolyForm Noncommercial 1.0.0](LICENSE)。参考资料见[逐词分镜与动效](skills/liang-koubo/references/逐词分镜与动效.md)。包中不附带参考作品或第三方模型。

Required Notice: Copyright 2026 Chunliang Pan (https://github.com/elvinpancl/liang-skill)
