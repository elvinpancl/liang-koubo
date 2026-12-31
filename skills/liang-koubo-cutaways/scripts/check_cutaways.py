"""只读检查全屏实拍和动画的帧区间。输入不含抬头贴片，帧号从零开始，左闭右开。"""
import argparse
import json
import math
import re
import subprocess
import sys
from bisect import bisect_left, bisect_right
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "liang-koubo" / "scripts"))
from check_timeline import inserted_timeline, pause_joins, span_cuts, words
from check_srt import millis


def speech_lines(path, by_word, clips, duration):
    """Milliseconds in the *current* preview, never interpreted as source times."""
    content = path.read_text(encoding="utf-8-sig").strip()
    if not by_word:
        lines = []
        stamp = r"(\d{2,}:[0-5]\d:[0-5]\d,\d{3})"
        for i, block in enumerate(re.split(r"\n[ \t]*\n+", content), 1):
            rows = block.splitlines()
            m = re.fullmatch(stamp+r"\s+-->\s+"+stamp, rows[1].strip()) if len(rows) >= 3 else None
            if not m or not rows[0].strip().isdigit():
                raise ValueError(f"第 {i} 条字幕格式不符，请提供同版 SRT")
            lines.append((*map(millis, m.groups()), " ".join(rows[2:])))
    else:
        tokens = json.loads(content)
        if not isinstance(tokens, list) or not tokens:
            raise ValueError("须传本版词戳数组，含 text、start、end（毫秒）")
        lines = [(w["start"], w["end"], w["text"]) for w in tokens]
    last = 0
    for i, (a, b, text) in enumerate(lines, 1):
        if (type(a) is not int or type(b) is not int or not last <= a < b <= duration + 1
                or not isinstance(text,str) or not text.strip()):
            raise ValueError(f"第 {i} 条字幕或词戳越界、重叠或文字为空，先核对审片版本")
        last = b
    if not by_word:
        return lines

    # Ordinary transcript tokens often have no punctuation. Restore only verified
    # boundaries from the approved wording, never treat every word as a sentence.
    labels = [t.get("clause") for t in tokens]
    if any(x is not None for x in labels):
        if not all(type(x) in (int, str) and str(x).strip() for x in labels):
            raise ValueError("分句编号 clause 须逐词填写")
    else:
        spoken = "".join(w[2] for w in lines)
        approved = "".join(c.get("text","") for c in clips)
        punct = r"[，。！？；：!?;]|(?<!\d)[.,]|[.,](?!\d)"
        if re.search(punct, spoken):
            source = spoken
        elif approved and words(spoken).casefold() == words(approved).casefold():
            source = approved
        else:
            raise ValueError("无分句标记的词戳无法对齐审定稿，请传同版 SRT 或逐词标 clause")
        ends, size = set(), 0
        for clause in re.split(punct, source):
            size += len(words(clause))
            ends.add(size)
        labels, size, group = [], 0, 0
        for _, _, text in lines:
            # A stand-alone comma belongs with the preceding words. Never split
            # inside a timed token whose internal word boundaries are unknown.
            length = len(words(text))
            if length and size and size in ends:
                group += 1
            labels.append(group)
            size += length
    merged = []
    for i, (a, b, text) in enumerate(lines):
        if i and labels[i] == labels[i-1]:
            a, _, before = merged.pop()
            text = before + text
        merged.append((a, b, text))
    return merged


def speech_edges(groups, fps, lines):
    starts = [row[0] for row in lines]
    for a, b, first, last in groups:
        for at, shot, kind, name in ((a, first, "entry", "入点"), (b, last, "exit", "出点")):
            ms = at * 1000 / fps
            i = bisect_right(starts, ms)-1
            if i < 0:
                continue
            left, right, text = lines[i]
            elapsed, remaining = ms-left, right-ms
            if min(elapsed, remaining) > 100:
                yield dict(frame=round(at), kind="mid_sentence", edge=kind, shot=shot,
                           elapsed_ms=round(float(elapsed), 3), remaining_ms=round(float(remaining), 3),
                           issue=f"空镜 {shot} {name}在句中「{text}」，距句首 {round(elapsed)} 毫秒，"
                                 f"距句尾 {round(remaining)} 毫秒")


def check_item(number, item, shots, fps, index_fps, gap_seconds, *, data=None, edit_map=None, report=False,
               srt=None, word_file=None, video=None):
    def stamp(frame):
        minutes, ms = divmod(round(1000 * frame / fps), 60000)
        return f"{minutes:02d}:{ms / 1000:06.3f}"

    tag = f"第 {number} 条"
    clips = item["clips"]
    if not isinstance(clips, list) or not clips or not isinstance(shots, list):
        raise ValueError(f"{tag} 需要非空主轨片段列表和空镜列表")
    if "base_frames" in item and any("base_frame" in c for c in clips):
        raise ValueError("插入段映射缺原主轨的片内接点。首参改传当前剪辑时间线，另加 --edit-map 本表")
    cuts, total = [], 0
    inner = estimated = 0
    for i, clip in enumerate(clips, 1):
        start, length = clip["frame"], clip["frames"]
        if type(start) is not int or type(length) is not int or start != total or length <= 0:
            raise ValueError(f"{tag} 主轨第 {i} 段帧号不连续或长度无效")
        if start:
            cuts.append(start)
        total += length
        joins = span_cuts(clip)
        if joins is None and clip.get("pause_cuts"):
            joins = [round(t * fps / 1000) for t, _ in pause_joins(data or {}, clip, fps, None)]
            if any(not start < j < total for j in joins):
                raise ValueError(f"{tag} 第 {i} 段估算接点越界，请补保留段 spans 的真实帧号")
            estimated += len(joins)
        if joins:
            inner += len(joins)
            cuts.extend(joins)
    if type(item.get("frames", total)) is not int or item.get("frames", total) != total:
        raise ValueError(f"{tag} 主轨总帧数不符")
    if edit_map:
        total, shifts = inserted_timeline(edit_map, data, number)
        # Only the main track moves. Shots already use the edited timeline.
        cuts = [c + sum(n for at, n in shifts if at <= c) for c in cuts]
        offset = 0
        for at, length in shifts:
            cuts.extend((at + offset, at + offset + length))
            offset += length
    cuts = sorted(set(cuts))

    # 用有理数换算到主轨帧单位，避免时基不同时提前取整掩盖越界或错切。
    scale = fps / index_fps
    spans = []
    for i, shot in enumerate(shots, 1):
        a, b = shot["a"], shot["b"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b or b * scale > total:
            raise ValueError(f"{tag} 空镜 {i} 区间 [{a}, {b}) 无效或越界")
        spans.append((a * scale, b * scale, i))
    groups = []
    for a, b, i in sorted(spans):
        if groups and a < groups[-1][1]:
            raise ValueError(f"{tag} 空镜 {i} 在 {stamp(a)} 与空镜 {groups[-1][3]} 重叠")
        if groups and a == groups[-1][1]:
            groups[-1] = (groups[-1][0], b, groups[-1][2], i)
        else:
            groups.append((a, b, i, i))

    # 只查空镜外露出的主轨。与空镜边界重合的主剪点本身不可见。
    warnings = []

    def inspect(a, b, reason):
        if 0 < b - a <= gap_seconds * fps:
            warnings.append(dict(frame=math.floor(a), b=math.ceil(b), kind="gap",
                                 issue=f"{stamp(a)} 至 {stamp(b)}，{reason}，相差 {b-a} 主轨帧"))

    left, previous = 0, None
    longest = (0, 0, 0)
    for right, end, first, last in groups + [(total, total, None, None)]:
        if right - left > longest[0]:
            longest = (right - left, left, right)
        lo, hi = bisect_right(cuts, left), bisect_left(cuts, right)
        if lo < hi:
            if previous:
                inspect(left, cuts[lo], f"空镜 {previous} 切回后遇主剪点")
            if first:
                inspect(cuts[hi - 1], right, f"主剪点后切入空镜 {first}")
        elif previous and first:
            inspect(left, right, f"空镜 {previous} 和 {first} 之间短暂露脸")
        left, previous = end, last

    covered = sum(b - a for a, b, _, _ in groups)
    length, start, end = longest
    result = dict(item=number, fps=str(fps), frames=total, inner_cuts=inner, estimated_cuts=estimated,
                  groups=len(groups), covered_seconds=round(float(covered/fps), 3),
                  longest_visible=[math.floor(start), math.ceil(end)], gaps=len(warnings), issues=warnings)
    if srt or word_file:
        lines = speech_lines(srt or word_file, word_file is not None, clips, total*1000/fps)
        edges = list(speech_edges(groups, fps, lines))
        result.update(entries=sum(x["edge"] == "entry" for x in edges),
                      exits=sum(x["edge"] == "exit" for x in edges))
        warnings.extend(edges)
    if video:
        from cutaway_faces import scan
        result["movie"] = str(video.resolve())
        result["faces"], findings = scan(video, spans, shots, fps, total)
        warnings.extend(findings)
        thumbnails = result["faces"]["thumbnails"]
        if thumbnails:
            width = result["faces"]["thumbnail_width"]
            result["points"] = [dict(frame=thumbnails[0]["frame"], b=thumbnails[0]["b"],
                                     kind="thumbnail_summary",
                                     label=f"另有 {len(thumbnails)} 处疑似静止缩略图（脸宽不足画宽 {width:.0%}），"
                                           "仅提示，明细见报告 faces.thumbnails")]
    warnings.sort(key=lambda w: w["frame"])
    if report:
        return result
    print(f"{tag}，计入片内 {inner} 个接点（估算 {estimated} 个），{len(shots)} 镜头合并为 {len(groups)} 组，"
          f"覆盖 {float(covered / fps):.2f} 秒（{float(covered / total):.2%}），"
          f"最长连续露脸 {float(length / fps):.2f} 秒（{stamp(start)} 至 {stamp(end)}），"
          f"短间隙待复看 {result['gaps']} 处")
    if srt or word_file:
        print(f"  句中入点 {result['entries']} 处，句中出点 {result['exits']} 处")
    if video:
        stats = result["faces"]
        print(f"  已查 {stats['samples']} 帧，未查 {len(stats['unchecked'])} 帧，"
              f"疑似人脸定格 {sum(w['kind'] == 'frozen_face' for w in findings)} 处，"
              f"已说明原因 {len(stats['explained'])} 处。未检出人脸或时长不足的镜头需另复看。")
        for point in result.get("points", []):
            print(f"  {point['label']}")
    for warning in warnings:
        print(f"  {warning['issue']}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="含 fps 和 items[].clips 的主时间线 JSON")
    parser.add_argument("cutaways", type=Path, help="按主轨条目排列的空镜列表 JSON，每条为含 a、b 帧号的镜头列表")
    parser.add_argument("--index-fps", help="空镜帧号时基，默认同主时间线，支持分数")
    parser.add_argument("--gap-seconds", default="0.8", help="短间隙复看上限，默认 0.8 秒")
    parser.add_argument("--item", type=int, help="只检查第几条，从 1 起")
    parser.add_argument("--edit-map", type=Path, help="加过插入段时传审片时间线，空镜使用插入后的帧号")
    parser.add_argument("--json", action="store_true", help="只输出单条视频的工作台复看报告")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--srt", type=Path, help="按本版 SRT 查空镜组进出点是否切在分句中间")
    speech.add_argument("--words", type=Path, help="本版词戳数组，按 clause、标点或与审定稿一致的原话分句")
    parser.add_argument("--video", type=Path, help="用 macOS Vision 和 Pillow 检查同版实画中的定格人脸")
    args = parser.parse_args()
    try:
        data = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
        shots = json.loads(args.cutaways.read_text(encoding="utf-8-sig"))
        fps = Fraction(str(data["fps"]))
        index_fps = fps if args.index_fps is None else Fraction(args.index_fps)
        gap_seconds = Fraction(args.gap_seconds)
        items = data["items"]
        if fps <= 0 or index_fps <= 0 or gap_seconds < 0:
            raise ValueError("两种帧率必须为正，间隙上限不可为负")
        if not isinstance(items, list) or not items or not isinstance(shots, list) or len(items) != len(shots):
            raise ValueError("主时间线与空镜必须按条对应，空镜用嵌套列表，无镜头的条目填 []")
        if args.item is not None and not 1 <= args.item <= len(items):
            raise ValueError("条目编号越界")
        selection = [args.item] if args.item else range(1, len(items) + 1)
        if args.json and len(selection) != 1:
            raise ValueError("每份工作台报告只对应一条视频，请用 --item 指定条目")
        if (args.srt or args.words or args.video) and len(selection) != 1:
            raise ValueError("字幕、词戳和审片视频各对应一条，请用 --item 指定条目")
        if not args.json:
            print(f"主轨 {fps} 帧/秒，空镜索引 {index_fps} 帧/秒。提示供复看，需听原话并核对实际画面。")
        for n in selection:
            result = check_item(n, items[n - 1], shots[n - 1], fps, index_fps, gap_seconds,
                                data=data, edit_map=args.edit_map, report=args.json,
                                srt=args.srt, word_file=args.words, video=args.video)
            if args.json:
                print(json.dumps(result, ensure_ascii=False))
            if args.video:
                if result["faces"]["unchecked"]:
                    return 2
                if any(w["kind"] == "frozen_face" for w in result["issues"]):
                    return 1
    except (OSError, KeyError, IndexError, TypeError, ValueError, ArithmeticError,
            ImportError, subprocess.SubprocessError) as error:
        parser.error(f"无法检查，{error}")


if __name__ == "__main__":
    sys.exit(main())
