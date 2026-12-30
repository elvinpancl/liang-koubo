# liang-koubo · 横竖屏口播剪辑

把真人口播从原片剪到成片。适用于 Codex 和 Claude Code，支持**竖屏 9∶16、横屏 16∶9 和 4∶3**。先按每条视频定画幅，再按画面重新安排人物、字幕和图示。

从头开始时，先拿到一份可手改的完整逐字稿，拟删的原话用删除线标出。每次只交当前一步，改好再继续。也可以从某一步开始，检查已经剪好的视频。

## 安装

[总入口](skills/liang-koubo/SKILL.md)和 7 个分步 Skill 共用脚本。**安装时保留全部 8 个同级目录。** 已装过旧版或有手改时，先核对来源，保留自己的改动。新版的流程到第 7 步结束。

在**视频项目目录**打开终端。下面的命令需要 Node.js 和 npx，按使用的助手选一条。

```sh
# Codex
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a codex --skill 'liang-koubo*'

# Claude Code
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a claude-code --skill 'liang-koubo*'
```

也可以[下载 ZIP](https://github.com/elvinpancl/liang-koubo/archive/refs/heads/main.zip)。解压后，把 `skills/` 下的 8 个文件夹一起放进项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。重新打开项目，在技能列表中查找 `liang-koubo`。原片、工程和导出文件请留在视频项目里。

## 第一次使用

把实际素材放进项目，告诉助手位置和画幅。

> 用 liang-koubo 剪「原片」文件夹里的这条口播。横屏 4∶3，按步骤来。先给我看全文删减稿，保留论证过程和案例，不预设时长。

已有视频需要单独检查时，可以直接指定分步。

> 用 liang-koubo-captions 对照「成片.mp4」和「字幕.srt」，查折行、漏字和起音不齐。先不改工程。

## 七步剪辑

| 步骤 | 本步交付 |
|---|---|
| 1 · [审稿](skills/liang-koubo-script/SKILL.md) | 带删除线的全文、重录取舍和原片定位 |
| 2 · [粗剪](skills/liang-koubo-cut/SKILL.md) | 调好气口、人声、构图和肤色的无字主轨及剪辑时间线 |
| 3 · [字幕](skills/liang-koubo-captions/SKILL.md) | 可编辑的单行字幕，按实际画幅检查字宽和起音 |
| 4 · [花字与贴片](skills/liang-koubo-effects/SKILL.md) | 随语音出现的重点文字、标注和按需制作的章节导航 |
| 5 · [空镜与解释动画](skills/liang-koubo-cutaways/SKILL.md) | 实拍、举证截图或解释动画，带切入和切回真人画面的预览 |
| 6 · [声音设计与混音](skills/liang-koubo-sound/SKILL.md) | 按动作选音效，分段处理用户选定的配乐，保留手调并对听 |
| 7 · [导出](skills/liang-koubo-export/SKILL.md) | 成片、同版字幕及对帧率、画面、混音的核对结果 |

**画面**　按[画幅与布局](skills/liang-koubo/references/画幅与布局.md)取景和验读。第 5 步可参考 [11 种实物动作](skills/liang-koubo-cutaways/assets/physical/README.md)和[预览图](skills/liang-koubo-cutaways/assets/physical/动作一览.jpg)。

**声音**　先把人声听清，再按物件和动作选声音。连续动作可以用一段声音带过。音乐由你选，没选就不加。已经手动改过的音效、配乐和音量，以实际保存的工程为准。

**逐帧批注**　第 2 至 7 步交付视频时，打开项目里的[审核工作台](skills/liang-koubo/references/审核工作台.md)，左右键逐帧看，按 I、O 选时间段，圈出问题后点「添加批注」。选「导出给 AI」，再告诉助手「按工作台批注改」。工作台和批注保留在本机。只移动网页可能导致视频无法播放。

## 运行条件

- 逐字稿或词戳可直接提供。词戳用毫秒，例如 `[{"text":"建议","start":100,"end":480}]`。从音频生成词戳另需本地 FunASR 及相应模型，详见[审稿说明](skills/liang-koubo-script/SKILL.md)。
- 建议使用 Python 3.12、Pillow、NumPy、FFmpeg 和 ffprobe。完整流程面向 macOS，原生识字和人脸检测使用 Vision，透明轨和实物动画用系统框架及 clang、clang++。其他系统可以单独使用适用的步骤。
- 剪映原生工程、收藏音效、美颜预设和字体需要使用者自行准备。包内不含原片、音乐、字体、模型、个人预设或账号信息。字幕检查按示例样式给出提示，请对照手调实画判断。
- 请遵守[界面操作与授权](skills/liang-koubo/references/界面操作_脱敏版.md)。[剪映连接器](skills/liang-koubo/references/剪映连接器.md)为可选项。涉及提交素材或消耗积分时，先说明并核对授权。

## 本地测试

从工具包根目录运行，测试使用合成素材。完整测试需要上面的 macOS 媒体环境。

```sh
python3 -B scripts/test-koubo.py --media
python3 -B scripts/test-koubo-canvas.py --media
python3 -B scripts/test-koubo-motion.py --media
python3 -B scripts/test-koubo-footage.py --media
python3 -B scripts/test-koubo-scene.py --media
python3 -B scripts/test-koubo-av.py
python3 -B scripts/test-koubo-export.py
python3 -B scripts/test-koubo-speech.py
python3 -B scripts/test-koubo-review.py
```

已准备好 Node.js、Playwright 和 Chromium 时，可运行 `python3 -B scripts/test-koubo-review.py --browser`，在独立无界面浏览器中验证工作台播放、圈注和导出回读。

## 许可

从 [liang-skill](https://github.com/elvinpancl/liang-skill) 独立打包，沿用 [PolyForm Noncommercial 1.0.0](LICENSE)。参考资料见[逐词分镜与动效](skills/liang-koubo/references/逐词分镜与动效.md)。包中不附带参考作品或第三方模型。

Required Notice: Copyright 2026 Chunliang Pan (https://github.com/elvinpancl/liang-skill)
