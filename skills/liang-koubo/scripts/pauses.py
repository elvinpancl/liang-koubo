"""只读气口试听建议。时间用毫秒，剪前帧号对应原片，剪后帧号对应本版时间线。"""
import argparse
import array
from bisect import bisect_left, bisect_right
from difflib import SequenceMatcher
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from check_timeline import marked, pause_joins, span_cuts, words
from media_tools import ffmpeg
from voice import read_words


KEEP_MS = 40
TARGETS = {"句中": KEEP_MS, "句间": 70, "结论": 70, "转折": 40, "数字或分点": 125, "提问或反问": 70}
REVIEW_MS = 180  # Review all longer silences, including intentional ones.
ORDINAL = r"第[零〇一二两三四五六七八九十百\d]+"


def levels(path):
    # 10 ms peaks. Keep channels separate so phase cancellation cannot hide speech.
    cmd = [ffmpeg(), "-v", "error", "-nostdin", "-xerror",
           "-i", str(path), "-map", "0:a:0", "-af", "aresample=16000:first_pts=0",
           "-ac", "2", "-f", "s16le", "-"]
    peaks = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while block := proc.stdout.read(640):
            samples = array.array("h", block)
            if sys.byteorder != "little":
                samples.byteswap()
            peaks.append(max(max(samples), -min(samples)))
        if proc.wait() or not peaks:
            raise ValueError("音轨解码失败或为空")
    return peaks


def quiet_runs(peaks, db):
    low, high = [32768 * 10 ** (d / 20) for d in (db, db + 5)]
    runs = []
    start = None
    for i, v in enumerate(peaks + [65536]):
        if v < low:
            if start is None:
                start = i
        elif start is not None:
            if runs and start - runs[-1][1] <= 4 and max(peaks[runs[-1][1]:start], default=0) < high:
                runs[-1][1] = i
            else:
                runs.append([start, i])
            start = None
    return [(a*10, b*10) for a, b in runs if b-a >= 8]


def alignment(raw, text):
    """Only exact, ordered neighbours can anchor a cut. A changed word has no anchor."""
    source, target = (marked(t.lower()) for t in (raw, text))
    if source == target:
        return list(range(len(source)))
    error = "词戳与审定稿保留字不符，请取同一段、同一顺序并核对数字"
    if [t for ch, t in source if ch.isdigit()] != [t for ch, t in target if ch.isdigit()]:
        raise ValueError(error)
    # Keep a short Roman word as a single substitution even if its spelling differs considerably.
    left, right = [list(re.finditer(r"[a-z]+|\d+|.", words(t.lower()))) for t in (raw, text)]
    table = [None] * len(source)
    changes = 0
    matcher = SequenceMatcher(None, [x[0] for x in left], [x[0] for x in right], autojunk=False)
    for tag, i, j, k, l in matcher.get_opcodes():
        if tag == "equal":
            start, stop = left[i].start(), left[j-1].end()
            table[start:stop] = range(right[k].start(), right[l-1].end())
            continue
        width = max(j-i, l-k)
        changes += width
        if width > 2 or any(x[0] in "不没否未无别零〇一二两三四五六七八九十百千万亿"
                            for x in left[i:j]+right[k:l]):
            raise ValueError(error)
    if changes*4 > max(len(left), len(right)):
        raise ValueError(error)
    return table


def speech_boundaries(stamps, script, duration):
    """Align approved text with the actual words. Do not distribute sentence-level timestamps."""
    body = re.split(r"(?m)^##[ \t]*原片定位与取舍.*$", script, maxsplit=1)[0]
    lines = []
    for line in body.splitlines():
        if line.lstrip().startswith(("#", ">")):
            continue
        if "~~~" in line or line.count("~~") % 2:
            raise ValueError("审定稿删除线未闭合，请核对保留字")
        lines.append(re.sub(r"~~.+?~~", "", line))
    text = "\n".join(lines).strip()
    if not stamps or stamps[-1]["end"] > duration + 10:
        raise ValueError("词戳为空或超出音轨，请核对同版毫秒时间")
    raw = "".join(w["text"] for w in stamps)
    mapping = alignment(raw, text)
    raw = words(raw)
    positions = [i for i, c in enumerate(text) if c.isalnum()]
    centers, boundaries, count = [], [], 0
    previous = ""
    for i, word in enumerate(stamps):
        current = words(word["text"])
        n = len(current)
        if not n:
            raise ValueError("请用实际发声的词戳，不给标点单独分时")
        if i:
            end, start = stamps[i-1]["end"], word["start"]
            centers.append((end+start)/2)
            # Both neighbouring tokens must match in full. Never assign a timestamp to changed text.
            pair = mapping[count-len(previous):count+n]
            if None in pair or pair[-1] - pair[0] != len(pair) - 1:
                boundaries.append((end, start, raw[max(0,count-12):count], None, raw[count:count+12]))
            else:
                x, y = positions[mapping[count-1]] + 1, positions[mapping[count]]
                boundaries.append((end, start, text[max(0,x-12):x], text[x:y], text[y:y+12]))
        previous = current
        count += n
    return centers, boundaries


def boundary_kind(before, punct, after):
    if punct is None:
        return "接点旁识别有出入"
    # A demonstrated hesitation includes the reaction after the filler as well.
    if re.search(r"…|\.{2,}|——", punct) or re.search(r"(?:…|\.{2,}|——)\s*[嗯呃唔啊]+$", before):
        return "示范或刻意停顿"
    if re.search(r"[?？]", punct) or re.match(r"(难道|岂不|怎么可能|是不是|凭什么)", after):
        return "提问或反问"
    pivots = ("但", "然而", "不过", "可是", "相反", "否则", "反而", "反过来", "而是", "尽管", "虽然", "即便")
    summary = ("所以", "总之", "结论", "最后", "也就是说", "这说明", "因此", "综上", "重点是", "关键是")
    if after.startswith(pivots):
        return "转折"
    if after.startswith(summary) or (before.endswith(summary) and re.search(r"[，,：:]", punct)):
        return "结论"
    if (re.search(r"[\d零〇二两三四五六七八九十百千万亿%％]", before[-1:]+punct+after[:1])
            or re.match(ORDINAL + r"|一[、十百千万亿]", after)
            or re.search(ORDINAL + r"$", before)):
        return "数字或分点"
    if re.search(r"[。.!！；;：:\n]", punct):
        return "句间"
    return "句中"


def describe(a, b, duration, protected, speech):
    why, context, limits = [], "", None
    if a == 0 or b >= duration:
        kind = "片头" if a == 0 else "片尾"
    elif speech is None:
        kind = "未对稿"
    else:
        centers, boundaries = speech
        i = bisect_left(centers, a)
        j = bisect_right(centers, b)
        if i == j:
            # An asymmetric ASR gap may begin before the measured low-level window.
            overlap = [k for k in (i-1, i) if 0 <= k < len(boundaries) and
                       min(b, boundaries[k][1]) - max(a, boundaries[k][0]) >= (b-a)/2]
            if len(overlap) == 1:
                i, j = overlap[0], overlap[0]+1
            elif not overlap:
                # A punctuated break can round just outside the 10 ms peak grid. Require
                # one unique nearby word boundary and never relocate an ambiguous word.
                lo, hi = bisect_left(centers, a-20), bisect_right(centers, b+20)
                if hi-lo == 1 and (boundaries[lo][3] or "").strip():
                    i, j = lo, hi
        if j-i != 1:
            kind = "词内或词界不明"
        else:
            end, start, before, punct, after = boundaries[i]
            kind = boundary_kind(before, punct, after)
            # Touching ASR timestamps need an independent break in the approved text.
            # Without it this may just be two syllables of the same word.
            if end == start and punct == "" and not re.search(ORDINAL + r"(步|点|条|项|章|节|部分)$", before):
                kind = "词内或词界不明"
            context = " ".join((before + (punct or "") + "▏" + after).split())
            limits = end, start
    if kind not in TARGETS and kind != "未对稿":
        why.append(kind)
    if any(a < y and x < b for x, y in protected):
        why.append("保护区")
    return dict(quiet_ms=[a,b], kind=kind, context=context, listen_only=why), limits


def frame_span(a, b, fps, target, count, seam=None):
    """Centre whole frames inside quiet audio and keep both speech edges intact."""
    guard = min(20, target/4)
    first = math.ceil((a + guard) * fps / 1000)
    last = math.floor((b - guard) * fps / 1000)
    count = min(count, last-first)
    if count <= 0:
        return None
    lo, hi = first, last-count
    if seam is not None:
        # A joined tail and head must be shortened at their existing cut.
        # Never turn this into an extra jump in one of the takes.
        lo, hi = max(lo, seam-count), min(hi, seam)
        if lo > hi:
            return None
    left = max(lo, min(hi, round(((a+b)*fps/1000-count)/2)))
    return [left, left+count]


def propose(peaks, db, fps, keep, speed, protected, *, speech=None):
    result = []
    # Unaligned input can only suggest a conservative audition, never the short in-sentence target.
    for a, b in quiet_runs(peaks, db):
        row, limits = describe(a, b, len(peaks)*10, protected, speech)
        why, kind = row["listen_only"], row["kind"]
        goal = keep if kind == "句中" else TARGETS.get(kind, max(keep, REVIEW_MS))
        target = goal * speed
        count = round((b - a - target) * fps / 1000)
        # Do not trim an already brief in-sentence breath for the sake of matching the median.
        if not why and (count < 1 or (kind == "句中" and (b-a)/speed <= 80)):
            continue
        if speech is None and result and a - result[-1]["quiet_ms"][1] < 350:
            why.append("密集停顿")
        lo, hi = limits or (a, b)
        # Timestamps locate the phrase, not the cut. Only cut inside the measured quiet window.
        span = None if why else frame_span(a, b, fps, target, count)
        if span is None and not why:
            why.append("静段与词戳相交，复听字头字尾")
        saved = 0 if not span else float((span[1]-span[0])*1000/fps)/speed
        row.update(frames=span, target_ms=None if why else goal,
                   pause_ms=None if why else [round(float(f*1000/fps), 3) for f in span],
                   saved_ms=round(saved,1), remaining_ms=round((b-a)/speed-saved,1))
        if not why:
            row["review"] = ("词戳覆盖静段，核实轻声字头字尾，听后定" if span[0]*1000/fps < lo or span[1]*1000/fps > hi
                             else "连听前后完整分句，听后定")
        result.append(row)
    return result


def joins(data, item, peaks, db):
    fps = Fraction(str(data["fps"]))
    if not 1 <= item <= len(data["items"]):
        raise ValueError("条目越界")
    row = data["items"][item-1]
    if abs(len(peaks)*10 - row["frames"]*1000/fps) > 10 + 1000/fps:
        raise ValueError("成片音轨与时间线长度不符，先核对条目")
    points = []
    for i, clip in enumerate(row["clips"]):
        start = float(clip["frame"]*1000/fps)
        if i:
            points.append((start, "拼接", clip["frame"]))
        for t, frame in pause_joins(data, clip, fps, span_cuts(clip)):
            points.append((t, "收气口", frame))
    out = []
    for t, kind, frame in sorted(points, key=lambda p: p[0]):
        i = round(t/10)
        flags = []
        if out and t-out[-1]["at_ms"] < 450:
            flags.append("密集剪点")
        if 0 < i < len(peaks) and min(peaks[i-1:i+1]) > 32768 * 10**((db+8)/20):
            flags.append("两侧有声，复听字尾字头")
        out.append(dict(at_ms=round(t, 1), kind=kind, flags=flags))
        if frame is not None:
            out[-1]["frame"] = frame
        else:
            out[-1]["estimated"] = True
    return out


def advise_joins(remaining, points, fps):
    """The rough cut already includes speed changes. Never reuse these frames as source ms."""
    for row in remaining:
        target = TARGETS.get(row["kind"])
        if not target or row["listen_only"]:
            continue
        a, b = row["quiet_ms"]
        nearby = [p for p in points if a <= p["at_ms"] <= b]
        if len(nearby) != 1 or nearby[0]["kind"] != "拼接":
            continue
        point = nearby[0]
        seam = point["frame"]
        span = frame_span(a, b, fps, target, round((b-a-target)*fps/1000), seam)
        if not span:
            continue
        note = f'{row["kind"]}，两段合计试留 {target} 毫秒，核实字头字尾，听后定'
        row.update(join_frame=seam, timeline_trim_frames=span, target_ms=target, review=note)
        point["flags"].append(note)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--db", type=float, default=-38)
    parser.add_argument("--fps", type=Fraction)
    parser.add_argument("--speed", type=float, default=1)
    parser.add_argument("--keep", type=int, default=KEEP_MS, help="句中停顿的成片试听目标，默认 40 毫秒")
    parser.add_argument("--protect", nargs=2, type=int, action="append", default=[])
    parser.add_argument("--words", type=Path, help="同版保留词戳，当前音轨绝对毫秒")
    parser.add_argument("--script", type=Path, help="与词戳对应的审定稿或原话节选，保留标点")
    parser.add_argument("--post", type=Path, nargs="?", const=True,
                        help="剪后复听。传时间线和 --item 查接点，配合同版词戳和稿件可试收拼接两端的静音")
    parser.add_argument("--item", type=int)
    args = parser.parse_args()
    if not -70 <= args.db <= -15 or not 0.1 <= args.speed <= 8 or args.keep < 40:
        parser.error("检查阈值、速度和保留气口，句中目标至少 40 毫秒")
    if args.post and (args.fps is not None or args.speed != 1 or args.keep != KEEP_MS):
        parser.error("剪后按实际音轨复听，不传 --fps、--speed 或 --keep")
    if isinstance(args.post, Path) != (args.item is not None):
        parser.error("--post 时间线和 --item 编号须一起传")
    if bool(args.script) != bool(args.words):
        parser.error("分辨句中停顿需同时传同版 --words 词戳和 --script 审定稿")
    if not args.post and (not args.fps or not 0 < args.fps <= 1000 or args.item is not None):
        parser.error("剪前须指定原片 --fps，可传分数")
    peaks = levels(args.media)
    if any(not 0 <= a < b <= len(peaks)*10 for a, b in args.protect):
        parser.error("保护区越界")
    speech = None
    if args.words:
        speech = speech_boundaries(read_words(args.words), args.script.read_text(encoding="utf-8-sig"),
                                   len(peaks)*10)
    if args.post:
        remaining = [describe(a,b,len(peaks)*10,args.protect,speech)[0]
                     for a,b in quiet_runs(peaks, args.db) if b-a >= REVIEW_MS]
        report = dict(remaining_ms=[r["quiet_ms"] for r in remaining], remaining_details=remaining,
                      review_ms=REVIEW_MS, listen=[], checked_joins=args.post is not True)
        if args.post is not True:
            data = json.loads(args.post.read_text(encoding="utf-8-sig"))
            report["listen"] = joins(data, args.item, peaks, args.db)
            report["fps"] = str(data["fps"])
            report["frames"] = data["items"][args.item-1]["frames"]
            if speech is not None:
                advise_joins(remaining, report["listen"], Fraction(report["fps"]))
    else:
        rows = propose(peaks, args.db, args.fps, args.keep, args.speed, args.protect, speech=speech)
        total = sum(r["saved_ms"] for r in rows)
        report = dict(candidates=rows, saved_ms=round(total, 1), fps=str(args.fps),
                      speed=args.speed, keep_ms=args.keep if speech else max(args.keep, REVIEW_MS),
                      warning="拟删过半，先复核电平" if total*args.speed > len(peaks)*5 else "")
    if speech is None:
        report["warning"] = (report.get("warning","") + " 未对稿，只供试听，不据此判断句中或批量缩短。").strip()
    print(json.dumps(dict(media=str(args.media), db=args.db, **report), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as e:
        sys.exit(str(e))
