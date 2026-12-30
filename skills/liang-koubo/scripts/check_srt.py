"""Check single-line Chinese SRT files and flag clusters of short cues."""
import argparse
import contextlib
import io
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

def millis(stamp):
    h, m, s, ms = map(int, re.split("[:,]", stamp))
    return (((h*60)+m)*60+s)*1000+ms

def check(source, label, phrases=(), phrase_counts=(), *, project=None, item=None, words=None,
          video=None, ocr=None, zone=None, exceptions=None, slack=100,
          dry_words=None, listen=False, terms=(), unchecked=None, visual=None, edit_map=None):
    cues = []
    durations, errors, runs, texts = [], [], [], []
    previous = short = count = 0
    stamp = r"\d{2,}:[0-5]\d:[0-5]\d,\d{3}"
    for index, block in enumerate(re.split(r"\n[ \t]*\n+", source.strip("\r\n")), 1):
        lines = block.splitlines()
        tag = f"{label} 第 {index} 条"
        if len(lines) != 3 or not lines[0].isdigit() or not lines[2].strip():
            errors.append(f"{tag} 须为编号、时间和非空单行文字")
            continue
        match = re.fullmatch(fr"({stamp})\s+-->\s+({stamp})", lines[1].strip())
        if not match:
            errors.append(f"{tag} 时间格式有误")
            continue
        start, end = map(millis, match.groups())
        if start < previous or start >= end:
            errors.append(f"{tag} 重叠、倒序或零时长")
        previous = end
        text = lines[2]
        # Keep the space between English terms, never between Chinese and AI.
        if text != text.strip() or re.search(
                r"(?<![A-Za-z0-9])\s+AI|AI\s+(?![A-Za-z0-9])|A\s+I(?![a-z])|"
                r"[\u200b\ufeff\t]|\\[Nn]|(?i:<br\s*/?>)", text):
            errors.append(f"{tag} AI 空格、隐藏空白或换行")
        cues.append((start, end, text))
        texts.append(text)
        count += len(text)
        durations.append(end - start)
        short = short + 1 if end - start < 1000 else 0
        if short == 2:
            runs.append(index-1)
    # Require the exact spelling wherever the specified English phrase occurs,
    # even if an unwanted punctuation mark or cue boundary separates its words.
    if phrase_counts and (len(phrase_counts) != len(phrases) or any(n < 1 for n in phrase_counts)):
        raise ValueError("词组与已确认的出现次数需一一对应，次数为正整数")
    joined = "\n".join(texts)
    for i, phrase in enumerate(phrases):
        tokens = phrase.split()
        if not tokens or not all(re.fullmatch(r"[a-zA-Z0-9]+", t) for t in tokens):
            raise ValueError("请指定英文术语或用空格分开的词组")
        pattern = r"(?<![a-zA-Z0-9])" + r"[\W_]*".join(tokens) + r"(?![a-zA-Z0-9])"
        # Find all variants first. Only the exact requested spelling may pass.
        matches = list(re.finditer(pattern, joined, flags=re.IGNORECASE))
        if not matches:
            errors.append(f"{label} 找不到指定词组「{phrase}」")
        elif phrase_counts and len(matches) != phrase_counts[i]:
            errors.append(f"{label}「{phrase}」应有 {phrase_counts[i]} 处，找到 {len(matches)} 处")
        for match in matches:
            if match.group() != phrase:
                at = joined.count("\n", 0, match.start()) + 1
                errors.append(f"{label} 第 {at} 条需核对「{phrase}」的大小写、标点、空格或跨屏")
    linked = any((project is not None, words, dry_words, listen, video, ocr, exceptions))
    if linked and errors and unchecked is not None:
        unchecked.append(f"{label} 请先处理字幕格式或词组疑点，本次未做后续联查")
    if linked and not errors:
        from sync_checks import audit
        if zone is None:
            import canvas
            ratio = None
            if project and item:
                data = json.loads((project/"制作过程/当前剪辑时间线.json").read_bytes())
                if not 1 <= item <= len(data["items"]):
                    raise ValueError("时间线条目越界")
                ratio = canvas.item_aspect(data["items"][item-1])
            if video and not ratio and video.is_file():
                ratio = canvas.aspect_of(canvas.source_size(video))
            zone = canvas.ZONES.get(ratio, (.60,.90))
        errors.extend(audit(cues, project, item, words=words, video=video, ocr=ocr,
                            zone=zone, exceptions=exceptions, slack=slack, dry_words=dry_words,
                            listen=listen, terms=(*terms,*phrases), unchecked=unchecked, visual=visual, edit_map=edit_map))
    if durations:
        print(f"{label} {len(durations)} 条，均长 {count/len(durations):.1f} 字，"
              f"中位 {statistics.median(durations)/1000:.2f} 秒，短于 1 秒 {sum(d<1000 for d in durations)} 条，"
              f"连续短句起始编号 {runs}")
    return errors

def position(issue, source):
    match = re.search(r"第 \d+ 条(?:附近)? (\d+) 毫秒", issue)
    if match:
        return int(match[1])
    cue = re.search(r"第 (\d+) 条", issue)
    if cue:
        blocks = re.split(r"\n[ \t]*\n+", source.strip())
        if 1 <= int(cue[1]) <= len(blocks):
            at = re.search(r"(\d{2,}:\d\d:\d\d,\d\d\d) -->", blocks[int(cue[1])-1])
            if at:
                return millis(at[1])
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--phrase", action="append", default=[], help="每份字幕都应完整保留的英文词组，可重复")
    parser.add_argument("--phrase-count", type=int, action="append", default=[],
                        help="有审定依据时按 --phrase 的顺序给出各词组出现次数")
    parser.add_argument("--edit-map", type=Path, help="原话未改、另插画面时的同版时间线")
    parser.add_argument("--project", type=Path, help="按审定时间线检查保留字、数字、单位和片尾")
    parser.add_argument("--item", type=int, help="与单个字幕文件对应的时间线条目，从 1 起")
    parser.add_argument("--listen", action="store_true", help="按时间线保留顺序联查原片转写")
    parser.add_argument("--dry-words", type=Path, help="同时间线干声词戳，优先于原片和成片")
    parser.add_argument("--words", type=Path, help="没有干声和原片转写时使用的清晰成片词戳")
    parser.add_argument("--term", action="append", default=[], help="人名、产品名等，同音也复听，可重复")
    parser.add_argument("--json", action="store_true", help="输出供成片联查使用的结构化结果")
    parser.add_argument("--slack", type=int, default=100, help="起音偏差复听阈值，单位毫秒")
    parser.add_argument("--exceptions", type=Path, help="已有依据的逐条口语换写记录")
    parser.add_argument("--zone", nargs=2, type=float, help="自动定位不可靠时的字幕带上下边界，默认按本条画幅")
    frames = parser.add_mutually_exclusive_group()
    frames.add_argument("--video", type=Path, help="原生导出成片，先查中间帧，有疑点再补帧")
    frames.add_argument("--ocr", type=Path, help="同一成片的已识别样本")
    args = parser.parse_args()
    if any((args.words, args.dry_words, args.listen, args.video, args.ocr, args.exceptions)) and len(args.files) != 1:
        parser.error("联查每次仅指定同一条成片的一个字幕文件")
    if (args.project is not None or args.item is not None or args.edit_map) and (
            args.project is None or not args.item or len(args.files) != 1):
        parser.error("联查时指定一个字幕文件、--project 项目根目录和 --item 序号")
    issues, errors, unchecked, summary = [], [], [], io.StringIO()
    visual = {} if args.json and (args.video or args.ocr) else None
    for path in args.files:
        try:
            source = path.read_text(encoding="utf-8-sig")
            with contextlib.redirect_stdout(summary):
                found = check(source, path.name, args.phrase, args.phrase_count, project=args.project,
                              item=args.item, words=args.words, video=args.video, ocr=args.ocr,
                              zone=args.zone, exceptions=args.exceptions, slack=args.slack,
                              dry_words=args.dry_words, listen=args.listen, terms=args.term, unchecked=unchecked,
                              visual=visual, edit_map=args.edit_map)
            issues.extend(dict(at_ms=position(msg,source), issue=msg) for msg in found)
        except (OSError, ValueError, ImportError, KeyError, TypeError, AttributeError, IndexError,
                ArithmeticError, subprocess.SubprocessError) as error:
            errors.append(f"{path.name} 检查未完成，{error}")
    notes = summary.getvalue()
    if args.json:
        print(json.dumps(dict(issues=issues, errors=errors, unchecked=unchecked, visual=visual,
                              summary=notes.splitlines()), ensure_ascii=False))
    else:
        print(notes, end="")
        for note in unchecked:
            print(note)
        for msg in [item["issue"] for item in issues] + errors:
            print(msg, file=sys.stderr)
    return 2 if errors else int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
