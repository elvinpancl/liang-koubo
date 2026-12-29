"""只读检查全屏实拍和动画的帧区间。输入不含抬头贴片，帧号从零开始，左闭右开。"""
import argparse
import json
from bisect import bisect_left, bisect_right
from fractions import Fraction
from pathlib import Path


def check_item(number, item, shots, fps, index_fps, gap_seconds):
    def stamp(frame):
        minutes, ms = divmod(round(1000 * frame / fps), 60000)
        return f"{minutes:02d}:{ms / 1000:06.3f}"

    tag = f"第 {number} 条"
    clips = item["clips"]
    if not isinstance(clips, list) or not clips or not isinstance(shots, list):
        raise ValueError(f"{tag} 需要非空主轨片段列表和空镜列表")
    cuts, total = [], 0
    for i, clip in enumerate(clips, 1):
        start, length = clip["frame"], clip["frames"]
        if type(start) is not int or type(length) is not int or start != total or length <= 0:
            raise ValueError(f"{tag} 主轨第 {i} 段帧号不连续或长度无效")
        if start:
            cuts.append(start)
        total += length
    if type(item.get("frames", total)) is not int or item.get("frames", total) != total:
        raise ValueError(f"{tag} 主轨总帧数不符")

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
            warnings.append(f"{stamp(a)} 至 {stamp(b)}，{reason}，相差 {b-a} 主轨帧")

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
    print(f"{tag}，{len(shots)} 镜头合并为 {len(groups)} 组，"
          f"覆盖 {float(covered / fps):.2f} 秒（{float(covered / total):.2%}），"
          f"最长连续露脸 {float(length / fps):.2f} 秒（{stamp(start)} 至 {stamp(end)}），"
          f"短间隙待复看 {len(warnings)} 处")
    for warning in warnings:
        print(f"  {warning}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="含 fps 和 items[].clips 的主时间线 JSON")
    parser.add_argument("cutaways", type=Path, help="按主轨条目排列的空镜列表 JSON，每条为含 a、b 帧号的镜头列表")
    parser.add_argument("--index-fps", help="空镜帧号时基，默认同主时间线，支持分数")
    parser.add_argument("--gap-seconds", default="0.8", help="短间隙复看上限，默认 0.8 秒")
    parser.add_argument("--item", type=int, help="只检查第几条，从 1 起")
    args = parser.parse_args()
    try:
        data = json.loads(args.timeline.read_text(encoding="utf-8"))
        shots = json.loads(args.cutaways.read_text(encoding="utf-8"))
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
        print(f"主轨 {fps} 帧/秒，空镜索引 {index_fps} 帧/秒。仅按时间线推算，提示供复看，不判定画面质量。")
        selection = [args.item] if args.item else range(1, len(items) + 1)
        for n in selection:
            check_item(n, items[n - 1], shots[n - 1], fps, index_fps, gap_seconds)
    except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError) as error:
        parser.error(f"无法检查，{error}")


if __name__ == "__main__":
    main()
