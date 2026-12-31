# 口播剪辑skills

**[第一步，先处理文字](skills/liang-koubo-script/SKILL.md)。** 把每一遍口播都转成文字，口误、试说和重复的地方直接画删除线。你能看见完整的原话，改完再剪。

> ~~今天我想跟大家讲一下，呃，重来。~~ 今天聊聊我怎么用 AI 剪口播。

想保留哪句话，就取消它的删除线。想再剪掉一句，就在原文上划掉它。粗剪以你最后保存的稿子为准。

| 8 个 Skill | 可以做什么 |
| --- | --- |
| [1 · 文字处理](skills/liang-koubo-script/SKILL.md) | 整理全文，比较重录，在原话上标删减，保留论证、条件和案例。 |
| [2 · 粗剪](skills/liang-koubo-cut/SKILL.md) | 按定稿选镜头，缩短句中停顿，调整语速、情绪节奏、人声与构图，完成调色和美颜。 |
| [3 · 字幕](skills/liang-koubo-captions/SKILL.md) | 对齐剪后人声，按语义断句，核对专名和数字，保留可编辑字幕。 |
| [4 · 花字](skills/liang-koubo-effects/SKILL.md) | 先在同段视频里选花字风格，再跟着口播出字，按需加顶部细进度条。 |
| [5 · 空镜与动画](skills/liang-koubo-cutaways/SKILL.md) | 单独选解释方式。比较实拍、截图或动画，选定后按内容搭配。 |
| [6 · 声音设计](skills/liang-koubo-sound/SKILL.md) | 按主动作配音效、给附带动作留白，优先沿用你留过的声音。音乐由你选，交试听和可调分轨。 |
| [7 · 成片导出](skills/liang-koubo-export/SKILL.md) | 导出视频和同版字幕，检查黑屏、卡顿、画面、字幕和声音。 |
| [8 · 审核工作台](skills/liang-koubo-review/SKILL.md) | 打开已有视频，同帧对比选款、逐帧圈注、串看镜头，按批注定位返修。 |

支持横屏 16∶9、4∶3 和竖屏 9∶16。剪辑从文字处理到成片导出共 7 步。审核工作台从粗剪开始随片交付，也能单独审已有视频。

## 怎么用

把 [仓库链接](https://github.com/elvinpancl/liang-koubo) 发给 Codex 或 Claude Code，告诉它素材放在哪里。

> 把这套口播剪辑 skills 装进当前项目，包含总入口、7 个剪辑分步和审核工作台。用 liang-koubo 剪「原片」文件夹里的这条口播，画幅 4∶3。先给我看带删除线的完整逐字稿，不预设时长。

花字和解释画面分开选。没定风格时，AI 先拿同一段做不同样片，在工作台点 A、B 可以停在同一帧比较。直接回复「选 B」也行。已经指定或明确沿用的风格，按你的选择做。

只有文字稿，也可以直接用 `liang-koubo-script`，按段落标删和定位。已有视频，可以直接这样说。

> 用 `liang-koubo-review` 给这条视频开审核工作台，把同版字幕带上。我要在画面上圈出几处，再把意见导出给你。

<details>
<summary>手动安装与运行条件</summary>

在视频项目目录中选用一条命令。需要 Node.js 和 npx。

```sh
# Codex
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a codex --skill 'liang-koubo*'

# Claude Code
DISABLE_TELEMETRY=1 npx skills add elvinpancl/liang-koubo -a claude-code --skill 'liang-koubo*'
```

也可以[下载 ZIP](https://github.com/elvinpancl/liang-koubo/archive/refs/heads/main.zip)。把 `skills/` 下的 [总入口](skills/liang-koubo/SKILL.md)、7 个剪辑分步和[审核工作台](skills/liang-koubo-review/SKILL.md)一起放进项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。已有手改先保留。重新打开项目后，可用 `liang-koubo` 开始剪辑，用 `liang-koubo-review` 直接审片。只需审片时，把安装命令末尾的 `'liang-koubo*'` 换成 `liang-koubo-review` 即可。

- 文字稿可直接处理。从音视频生成词级时间戳需本地转写工具及模型，见[文字处理](skills/liang-koubo-script/SKILL.md)。
- 视频处理建议使用 Python 3.12、Pillow、NumPy、FFmpeg 和 ffprobe。工具从 `FFMPEG`、`FFPROBE` 环境变量、PATH、Homebrew 或剪映自带目录查找。还原原生导出时间戳需支持 `setts`。完整流程面向 macOS，识字和人脸检测依赖 Vision，透明轨与实物动画用到系统框架和 clang、clang++。
- 剪映、字体、音乐、美颜预设和收藏音效需自行准备。没有兼容草稿模板或登记工具时，按[声音设计](skills/liang-koubo-sound/SKILL.md)手动导入分轨。请核对[界面操作与授权](skills/liang-koubo/references/界面操作_脱敏版.md)。[剪映连接器](skills/liang-koubo/references/剪映连接器.md)为可选项，提交素材或消耗积分前先确认授权。
- [画幅与布局](skills/liang-koubo/references/画幅与布局.md) · [实物动画示例](skills/liang-koubo-cutaways/assets/physical/README.md) · [动作预览](skills/liang-koubo-cutaways/assets/physical/动作一览.jpg)

</details>

<details>
<summary>本地测试</summary>

从工具包根目录运行，测试使用合成素材。完整测试需要上面的 macOS 媒体环境。

```sh
python3 -B scripts/test-koubo.py --media
python3 -B scripts/test-koubo-canvas.py --media
python3 -B scripts/test-koubo-pauses.py
python3 -B scripts/test-koubo-edges.py --media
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
