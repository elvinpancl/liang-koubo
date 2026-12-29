"""Read-only pause proposals and listening cues. All input/output times are milliseconds."""
import argparse
import array
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
import sys


def levels(path):
    # 10 ms peaks. Keep channels separate so phase cancellation cannot hide speech.
    cmd = [os.getenv("FFMPEG", "ffmpeg"), "-v", "error", "-nostdin", "-xerror",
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


def propose(peaks, db, fps, keep, speed, protected):
    result = []
    # Retain at least half of the requested (playback) breath on either side.
    margin = math.ceil(keep * speed / 2)
    for a, b in quiet_runs(peaks, db):
        left = math.ceil((a + margin) * fps / 1000)
        right = math.floor((b - margin) * fps / 1000)
        if left >= right:
            continue
        why = []
        if a == 0 or b >= len(peaks)*10:
            why.append("片头片尾")
        if any(a < y and x < b for x, y in protected):
            why.append("保护区")
        if result and a - result[-1]["quiet_ms"][1] < 350:
            why.append("密集停顿")
        result.append(dict(quiet_ms=[a, b], listen_only=why,
                           frames=None if why else [left, right],
                           pause_ms=None if why else [round(float(f*1000/fps), 3) for f in (left, right)],
                           saved_ms=0 if why else round(float((right-left)*1000/fps)/speed, 1)))
    return result


def joins(data, item, peaks, db):
    fps = Fraction(str(data["fps"]))
    if not 1 <= item <= len(data["items"]):
        raise ValueError("条目越界")
    row = data["items"][item-1]
    if abs(len(peaks)*10 - row["frames"]*1000/fps) > 10 + 1000/fps:
        raise ValueError("成片音轨与时间线长度不符，先核对条目")
    if any(c.get("pause_cuts") for c in row["clips"]) and data.get("pause_unit") != "source_ms":
        raise ValueError("先核实气口为原片绝对毫秒，再使用 pause_unit=source_ms")
    points = []
    for i, clip in enumerate(row["clips"]):
        start = float(clip["frame"]*1000/fps)
        if i:
            points.append((start, "拼接"))
        pos, removed = clip["audio_start"], 0
        for a, b in clip.get("pause_cuts", []):
            if not pos <= a < b <= clip["audio_end"]:
                raise ValueError("气口须用原片绝对毫秒，按顺序位于该音段内")
            t = start + (a-clip["audio_start"]-removed)/clip.get("speed", data["speed"])
            points.append((t, "收气口"))
            pos, removed = b, removed+b-a
    out = []
    for t, kind in sorted(points):
        i = round(t/10)
        flags = []
        if out and t-out[-1]["at_ms"] < 450:
            flags.append("密集剪点")
        if 0 < i < len(peaks) and min(peaks[i-1:i+1]) > 32768 * 10**((db+8)/20):
            flags.append("两侧有声，复听字尾字头")
        out.append(dict(at_ms=round(t, 1), kind=kind, flags=flags))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--db", type=float, default=-38)
    parser.add_argument("--fps", type=Fraction)
    parser.add_argument("--speed", type=float, default=1)
    parser.add_argument("--keep", type=int, default=200, help="试听起点，成片毫秒")
    parser.add_argument("--protect", nargs=2, type=int, action="append", default=[])
    parser.add_argument("--post", type=Path, help="粗剪后传入当前剪辑时间线")
    parser.add_argument("--item", type=int)
    args = parser.parse_args()
    if not -70 <= args.db <= -15 or not 0.1 <= args.speed <= 8 or args.keep < 80:
        parser.error("检查阈值、速度、保留气口，至少保留 80 毫秒")
    if args.post and (args.item is None or args.protect or args.fps or args.speed != 1):
        parser.error("剪后只传 --post 时间线 --item 编号，可调 --db")
    if not args.post and (not args.fps or not 0 < args.fps <= 1000 or args.item is not None):
        parser.error("剪前须指定原片 --fps，可传分数")
    peaks = levels(args.media)
    if args.post:
        data = json.loads(args.post.read_text(encoding="utf8"))
        report = dict(remaining_ms=[r for r in quiet_runs(peaks, args.db) if r[1]-r[0] >= 450],
                      listen=joins(data, args.item, peaks, args.db))
    else:
        if any(not 0 <= a < b <= len(peaks)*10 for a, b in args.protect):
            parser.error("保护区越界")
        rows = propose(peaks, args.db, args.fps, args.keep, args.speed, args.protect)
        total = sum(r["saved_ms"] for r in rows)
        report = dict(candidates=rows, saved_ms=round(total, 1), fps=str(args.fps),
                      speed=args.speed, keep_ms=args.keep,
                      warning="拟删过半，先复核电平" if total*args.speed > len(peaks)*5 else "")
    print(json.dumps(dict(media=str(args.media), db=args.db, **report), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as e:
        sys.exit(str(e))
