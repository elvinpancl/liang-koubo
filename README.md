# 口播剪辑skills

**[第一步，先处理文字](skills/liang-koubo-script/SKILL.md)。** 把每一遍口播都转成文字，口误、试说和重复的地方直接画删除线。你能看见完整的原话，改完再剪。

> ~~今天我想跟大家讲一下，呃，重来。~~ 今天聊聊我怎么用 AI 剪口播。

想保留哪句话，就取消它的删除线。想再剪掉一句，就在原文上划掉它。粗剪以你最后保存的稿子为准。

| 剪辑流程 | 这一环节做什么 |
| --- | --- |
| [1 · 文字处理](skills/liang-koubo-script/SKILL.md) | 整理全文，比较重录，在原话上标删减，保留论证、条件和案例。 |
| [2 · 粗剪](skills/liang-koubo-cut/SKILL.md) | 按定稿选镜头，缩短句中停顿，调语速、情绪起伏、人声、构图和色彩。 |
| [3 · 字幕](skills/liang-koubo-captions/SKILL.md) | 对齐剪后人声，按语义断句，核对专名和数字，保留可编辑字幕。 |
| [4 · 花字](skills/liang-koubo-effects/SKILL.md) | 用同一帧试样，选定后跟着口播出字，避开人脸和字幕。 |
| [5 · 空镜与动画](skills/liang-koubo-cutaways/SKILL.md) | 用实拍、截图和动画讲清过程，遮住跳切，结论说到再出现。 |
| [6 · 声音设计](skills/liang-koubo-sound/SKILL.md) | 按动作配音效。你来选曲，AI 分段混音，保留你手调的声音。 |
| [7 · 成片导出](skills/liang-koubo-export/SKILL.md) | 导出视频和同版字幕，检查黑屏、卡顿、画面、字幕和声音。 |

支持横屏 16∶9、4∶3 和竖屏 9∶16。审片时打开[审核工作台](skills/liang-koubo/references/审核工作台.md)，左右键逐帧看，圈出问题，点「导出给 AI」后让助手按批注修改。

## 怎么用

把 [仓库链接](https://github.com/elvinpancl/liang-koubo) 发给 Codex 或 Claude Code，告诉它素材放在哪里。

> 把这套口播剪辑 skills 装进当前项目，保留总入口和全部分步。用 liang-koubo 剪「原片」文件夹里的这条口播，画幅 4∶3。先给我看带删除线的完整逐字稿，不预设时长。

只有文字稿，也可以直接用 `liang-koubo-script`，按段落标删和定位。已有成片时，可以直接指定要改的环节。

<details>
<summary>手动安装与运行条件</summary>

在视频项目目录中选用一条命令。需要 Node.js 和 npx。

```sh
# Codex
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a codex --skill 'liang-koubo*'

# Claude Code
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a claude-code --skill 'liang-koubo*'
```

也可以[下载 ZIP](https://github.com/elvinpancl/liang-koubo/archive/refs/heads/main.zip)。把 `skills/` 下的 [总入口](skills/liang-koubo/SKILL.md) 和 7 个分步目录一起放进项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。已有手改先保留。重新打开项目后查找 `liang-koubo` 和 `liang-koubo-script`。

- 文字稿可直接处理。从音视频生成词级时间戳需本地转写工具及模型，见[文字处理](skills/liang-koubo-script/SKILL.md)。
- 视频处理建议使用 Python 3.12、Pillow、NumPy、FFmpeg 和 ffprobe。完整流程面向 macOS，识字和人脸检测依赖 Vision，透明轨与实物动画用到系统框架和 clang、clang++。
- 剪映、字体、音乐、美颜预设和收藏音效需自行准备。请核对[界面操作与授权](skills/liang-koubo/references/界面操作_脱敏版.md)。[剪映连接器](skills/liang-koubo/references/剪映连接器.md)为可选项，提交素材或消耗积分前先确认授权。
- [画幅与布局](skills/liang-koubo/references/画幅与布局.md) · [实物动画示例](skills/liang-koubo-cutaways/assets/physical/README.md) · [动作预览](skills/liang-koubo-cutaways/assets/physical/动作一览.jpg)

</details>

<details>
<summary>本地测试</summary>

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

</details>

## 许可

从 [liang-skill](https://github.com/elvinpancl/liang-skill) 独立打包，沿用 [PolyForm Noncommercial 1.0.0](LICENSE)。参考资料见[逐词分镜与动效](skills/liang-koubo/references/逐词分镜与动效.md)。包中不附带参考作品或第三方模型。

Required Notice: Copyright 2026 Chunliang Pan (https://github.com/elvinpancl/liang-skill)
