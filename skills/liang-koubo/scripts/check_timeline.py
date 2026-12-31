"""Validate a koubo edit against the current Markdown and source paths. Read-only."""
import argparse
import hashlib
import json
import math
import re
import sys
import subprocess
from fractions import Fraction
from pathlib import Path


# Keep markers on their original letter/digit slot. The opening offsets in
# existing projects count only alphanumeric characters; never shift those.
SIGN_MAP = str.maketrans("−－＋．％／￥＄：　０１２３４５６７８９", "--+.%/¥$: 0123456789")
NUMBER_MARK = re.compile(
    r"(?P<left>(?:[+¥$€£-] *)+(?:\. *)?|(?<![\d.])\. *)(?=\d)|"
    r"(?<=\d) *(?P<middle>[./:]) *(?=\d)|"
    r"(?<=\d) *(?P<right>[%‰‱℃℉°])"
)


def marked(text):
    text = text.translate(SIGN_MAP)
    # Only spaces are transparent here. Do not turn a numbered list or the
    # next paragraph into a continuation of the previous decimal.
    before, after = {}, {}
    for m in NUMBER_MARK.finditer(text):
        if m["left"]:
            before[m.end()] = m["left"].replace(" ", "")
        else:
            after[m.start()-1] = m["middle"] or m["right"]
    return [(c, before.get(i, "") + c + after.get(i, ""))
            for i, c in enumerate(text) if c.isalnum()]


def words(text):
    return "".join(c for c in text.translate(SIGN_MAP) if c.isalnum())


def quantities(text):
    """Arabic numerals with adjacent common units, for a second check in captions."""
    normalized = "".join(value for _, value in marked(text))
    return re.findall(
        r"[+¥$€£.-]*\d+(?:[./:]\d+)*(?:[%‰‱℃℉°]|万亿元|亿元|万元|美元|人民币|"
        r"万|亿|倍|元|天|年|月|日|小时|分钟|秒|公里|千米|厘米|毫米|米|千克|公斤|克|[a-zA-Z]+)?",
        normalized)


def compare_review(source, clips, opening=None):
    """Only interpret the full-review format, never guess the layout of a legacy clean script."""
    parts = re.split(r"(?m)^##[ \t]*原片定位与取舍.*$", source, maxsplit=1)
    if len(parts) == 1 and opening:
        return "冷开场映射需要完整审阅稿"
    if len(parts) == 1 and "~~" not in source:
        return None
    if len(parts) == 1:
        return "有删除线但缺「原片定位与取舍」分界，请核对正文范围"
    kept = []
    for n, line in enumerate(parts[0].splitlines(), 1):
        if line.lstrip().startswith(("#", ">")):
            continue
        if line.count("~~") % 2 or "~~~" in line:
            return f"第 {n} 行删除线未正确闭合"
        kept.append(re.sub(r"~~.+?~~", "", line))
    reference = marked("\n".join(kept))
    script = "".join(a for a, _ in reference)
    actual = marked("".join(c["text"] for c in clips))
    cut = "".join(a for a, _ in actual)
    if not script:
        return "审阅稿没有可剪的保留字"
    if opening:
        # Offsets index the original kept text. Moved spans may be non-contiguous.
        prefix, used, removed = [], set(), set()
        for part in opening:
            a, b = part["a"], part["b"]
            if (type(a) is not int or type(b) is not int or not 0 <= a < b <= len(script)
                    or used.intersection(range(a, b)) or type(part["retain"]) is not bool
                    or words(part["text"]) != script[a:b]):
                return "冷开场原话、位置、重复范围或原位保留标记有误"
            if marked(part["text"]) != reference[a:b]:
                return f"冷开场第 {a+1} 至 {b} 字的数字符号与原稿不符"
            prefix.extend(reference[a:b])
            used.update(range(a, b))
            if not part["retain"]:
                removed.update(range(a, b))
        reference = prefix + [c for i, c in enumerate(reference) if i not in removed]
        script = "".join(a for a, _ in reference)
    if script != cut:
        pos = next((i for i, (a, b) in enumerate(zip(script, cut)) if a != b),
                   min(len(script), len(cut)))
        return (f"保留字第 {pos+1} 字起不同，稿件「{script[pos:pos+16]}」，"
                f"时间线「{cut[pos:pos+16]}」")
    for pos, (expected, received) in enumerate(zip(reference, actual)):
        if expected == received:
            continue
        n = pos
        for i, clip in enumerate(clips, 1):
            width = len(words(clip["text"]))
            if n < width:
                break
            n -= width
        def around(tokens):
            return "".join(b for _, b in tokens[max(pos-6, 0):pos+7])
        return (f"第 {i} 段保留字第 {pos+1} 字附近数字符号不同，"
                f"稿件「{around(reference)}」，时间线「{around(actual)}」")
    return None


def main_points(item):
    """主轨复看位置按剪后帧号记录。旧时间线无此项时照常使用。"""
    points = item.get("main_points", [])
    if not isinstance(points, list):
        raise ValueError("主轨定位点 main_points 需为数组")
    result = []
    for i, point in enumerate(points, 1):
        if not isinstance(point, dict) or type(point.get("frame")) is not int or not 0 <= point["frame"] < item["frames"]:
            raise ValueError(f"第 {i} 个主轨定位点须用剪后帧号，从 0 起且不能越界")
        label = point.get("label")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"第 {i} 个主轨定位点缺少复看说明")
        result.append(dict(frame=point["frame"], label=label.strip()))
    return result


def span_cuts(clip):
    """Absolute output frames of joins inside one clip, or None for an old timeline."""
    if "spans" not in clip:
        return None
    spans = clip["spans"]
    if not isinstance(spans, list) or not spans:
        raise ValueError("片内保留段 spans 不能为空")
    cursor = clip["frame"]
    cuts = []
    for i, row in enumerate(spans):
        if (not isinstance(row, dict) or type(row.get("frame")) is not int
                or row["frame"] != cursor or type(row.get("frames")) is not int or row["frames"] <= 0):
            raise ValueError(f"片内第 {i+1} 个保留段帧号不连续或长度无效")
        if i:
            cuts.append(cursor)
        cursor += row["frames"]
    if cursor != clip["frame"] + clip["frames"]:
        raise ValueError("片内保留段与主轨片段的总帧数不符")
    return cuts


def pause_joins(data, clip, fps, cuts):
    """Pair source pauses with rendered joins. Keep the old estimate when unpaired."""
    pairs = clip.get("pause_cuts", [])
    if not pairs:
        return
    if data.get("pause_unit") != "source_ms":
        raise ValueError("先核实气口为原片绝对毫秒，再使用 pause_unit=source_ms")
    pos, removed = clip["audio_start"], 0
    for i, (a, b) in enumerate(pairs):
        if not pos <= a < b <= clip["audio_end"]:
            raise ValueError("气口须用原片绝对毫秒，按顺序位于该音段内")
        if cuts is not None and len(cuts) == len(pairs):
            yield float(cuts[i] * 1000 / fps), cuts[i]
        else:
            speed = clip.get("speed", data.get("speed"))
            if type(speed) not in (float, int) or not math.isfinite(speed) or speed <= 0:
                raise ValueError("无法推算片内接点，需提供有效速度或逐段帧号")
            t = float(clip["frame"] * 1000 / fps) + (a - clip["audio_start"] - removed) / speed
            yield t, None
        pos, removed = b, removed + b - a


def inserted_timeline(path, timeline, item):
    """Map an approved main track through inserts. No deleted, repeated or reordered base frames."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    original = timeline["items"][item-1]
    edit = data["items"][item-1]
    if (Fraction(str(data["fps"])) != Fraction(str(timeline["fps"]))
            or edit["base_frames"] != original["frames"]
            or any(k in original and edit.get(k) != original[k] for k in ("size", "aspect"))):
        raise ValueError("插入段映射与原主轨的帧率、画幅或帧数不符")
    cursor = base = 0
    shifts = []
    for row in edit["clips"]:
        n = row["frames"]
        if type(n) is not int or n <= 0 or type(row["frame"]) is not int or row["frame"] != cursor:
            raise ValueError("插入段映射有空隙或重叠")
        if "insert" in row:
            if "base_frame" in row or not isinstance(row["insert"], str) or not row["insert"].strip():
                raise ValueError("插入段须标明素材，不能同时引用主轨帧")
            shifts.append((base, n))
        else:
            if type(row.get("base_frame")) is not int or row["base_frame"] != base:
                raise ValueError("插入段映射缺失、重复或调换了原主轨")
            base += n
        cursor += n
    if not shifts or type(edit["frames"]) is not int or cursor != edit["frames"] or base != original["frames"]:
        raise ValueError("插入段时长与完整主轨不符")
    return cursor, shifts


def check(root, item_number=None, *, verify_video=False):
    import canvas
    data = json.loads((root / "制作过程/当前剪辑时间线.json").read_text(encoding="utf-8"))
    fps = float(Fraction(str(data["fps"])))
    if not (0 < fps < 1000 and data["items"] and data["audio_hz"] > 0
            and math.isfinite(data["speed"]) and data["speed"] > 0):
        raise ValueError("时间线参数或条目无效")
    errors = []
    print(f'{fps:g} fps, {data["audio_hz"]} Hz, {data["speed"]} 倍')
    items = data["items"]
    if item_number is not None:
        if not 1 <= item_number <= len(items):
            raise ValueError("条目编号越界")
        items = [items[item_number - 1]]
    for item in items:
        md = root / item["script"]
        try:
            main_points(item)
        except ValueError as exc:
            errors.append(f"{md.name} {exc}")
        try:
            ratio = canvas.item_aspect(item)
            if verify_video:
                if not ratio:
                    raise ValueError("旧时间线缺交付宽高，核对手调画布后再比主轨")
                actual = canvas.source_size(root / item["video"])
                if actual != item["size"]:
                    raise ValueError(f"实测主轨 {actual} 与交付尺寸 {item['size']} 不符")
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            errors.append(f"{md.name} 画幅核验失败，{exc}")
        raw = md.read_bytes() if md.is_file() else None
        if not raw or hashlib.sha256(raw).hexdigest() != item["script_sha256"]:
            errors.append(f"{md.name} 稿件已变动或缺失，先重读手改稿并重新对齐")
        elif issue := compare_review(raw.decode("utf-8-sig"), item["clips"], item.get("opening")):
            errors.append(f"{md.name} {issue}")
        cursor = 0
        clips = item["clips"]
        for i, c in enumerate(clips):
            tag = f"{md.name} 第 {i+1} 段"
            try:
                span_cuts(c)
            except ValueError as exc:
                errors.append(f"{tag} {exc}")
            speed = c.get("speed", None if data.get("speed_mode") == "per_clip" else data["speed"])
            if type(speed) not in (float, int) or not math.isfinite(speed) or speed <= 0:
                errors.append(f"{tag} 分段速度缺失或无效")
            previous = 0
            for a, b in c.get("pause_cuts", []):
                if not (previous <= a < b and math.isfinite(b)):
                    errors.append(f"{tag} 气口区间无效、倒序或重叠")
                if data.get("pause_unit") == "source_ms" and not c["audio_start"] <= a < b <= c["audio_end"]:
                    errors.append(f"{tag} 气口越出原音频区间")
                previous = b
            if not (root / c["src"]).is_file():
                errors.append(f"{tag} 原片缺失 {c['src']}")
            if not (0 <= c["start"] < c["end"] and 0 <= c["audio_start"] < c["audio_end"]):
                errors.append(f"{tag} 原片音画边界无效")
            if c["frame"] != cursor or c["frames"] <= 0 or not 0 <= c["at"] < c["until"]:
                errors.append(f"{tag} 帧不连续或时长无效")
            cursor = c["frame"] + c["frames"]
            for key, frame in (("at", c["frame"]), ("until", cursor)):
                if abs(frame * 1000 / fps - c[key]) > 500 / fps + 1:
                    errors.append(f"{tag} {key} 时间与帧位置不符")
        if not clips or cursor != item["frames"]:
            errors.append(f"{md.name} 总帧数不符")
        print(f"{md.name} {len(clips)} 段，{cursor} 帧")
    return errors

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("."))
    parser.add_argument("--item", type=int, help="只核对指定条目，从 1 起")
    parser.add_argument("--verify-video", action="store_true", help="核对各条实际无字主轨的显示宽高")
    args = parser.parse_args()
    try:
        problems = check(args.root, args.item, verify_video=args.verify_video)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, OverflowError) as error:
        sys.exit(f"无法核验 {error}")
    if problems:
        sys.exit("\n".join(problems))
    print("结构核验通过，仍须看实际美颜和调色，回听气口、承接词与情绪节奏")
