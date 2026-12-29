"""Compare readable Jianying subtitle data with the paired SRT. Never writes a draft."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"liang-koubo/scripts"))
from check_srt import check, millis

def valid_fonts(content, fallback):
    styles = content["styles"]
    if not styles or any(style["size"] != 14 for style in styles):
        return False
    fonts = [Path(st["font"]["path"]).name for st in styles]
    if all(name == "宜宋.ttf" for name in fonts):
        return not any(ch in fallback for ch in content["text"])
    cursor = 0
    for style, name in zip(styles, fonts):
        start, end = style["range"]
        if start != cursor or not start < end <= len(content["text"]):
            return False
        if any(fallback.get(ch, "宜宋.ttf") != name for ch in content["text"][start:end]):
            return False
        cursor = end
    return cursor == len(content["text"])


def compare(draft, source, panel_y=-800, fallback=None):
    track, = [t for t in draft["tracks"] if t.get("name") == "口播字幕" and t["type"] == "text"]
    segments = sorted(track["segments"], key=lambda s: s["target_timerange"]["start"])
    texts = {m["id"]: m for m in draft["materials"]["texts"]}
    issues = check(source, "SRT")
    if issues:
        return issues
    cues = re.split(r"\n[ \t]*\n+", source.strip("\r\n"))
    if len(cues) != len(segments):
        issues.append(f"段数不同 {len(cues)} 与 {len(segments)}")
    if len({s["material_id"] for s in segments}) != len(segments):
        issues.append("多段引用同一文字素材，核查是否能独立编辑")
    for n, (block, seg) in enumerate(zip(cues, segments), 1):
        _, times, line = block.splitlines()
        a, b = map(millis, re.split(r"\s+-->\s+", times.strip()))
        time = seg["target_timerange"]
        start = time["start"] / 1000
        end = start + time["duration"] / 1000
        if max(abs(a-start), abs(b-end)) > 1:
            issues.append(f"第 {n} 条时码不符")
        mat = texts[seg["material_id"]]
        content = json.loads(mat["content"])
        if content["text"] != line:
            issues.append(f"第 {n} 条文案不符")
        expected = dict(font_name="仓耳宜宋", font_size=14, alignment=1, letter_spacing=0,
                        has_shadow=True, shadow_alpha=0.9, shadow_angle=-45, shadow_distance=5,
                        shadow_smoothing=0.19)
        wrong = [key for key, value in expected.items() if mat.get(key) != value]
        for key, color in (("text_color", "#ffffff"), ("shadow_color", "#000000")):
            if mat.get(key, "").lower() != color:
                wrong.append(key)
        if not valid_fonts(content, fallback or {}):
            wrong.append("富文本字体或字号")
        for axis, pos in (("x", 0), ("y", panel_y/1920)):
            if not math.isclose(seg["clip"]["transform"][axis], pos, abs_tol=1e-6):
                wrong.append(axis)
            if seg["clip"]["scale"][axis] != 1:
                wrong.append("scale_" + axis)
        if wrong:
            issues.append(f"第 {n} 条样式异常 {','.join(wrong)}")
    return issues

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("srt", type=Path)
    parser.add_argument("--panel-y", type=int, default=-800, help="已核对的面板 Y 坐标")
    parser.add_argument("--fallback", action="append", default=[], help="缺字=字体文件名，可重复")
    args = parser.parse_args()
    fallback = {}
    for pair in args.fallback:
        glyph, _, name = pair.partition("=")
        if len(glyph) != 1 or glyph in fallback or not name or Path(name).name != name:
            parser.error("每个例外只指定一个缺字及其字体文件名")
        fallback[glyph] = name
    try:
        data = json.loads(args.draft.read_bytes())
        source = args.srt.read_text(encoding="utf-8-sig")
        issues = compare(data, source, args.panel_y, fallback)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"无法核验，请检查是否加密、轨名或结构不同。{error}")
    if issues:
        sys.exit("\n".join(issues[:10]) + f"\n共 {len(issues)} 项")
    print("提供的明文口播轨与 SRT 和系列样式相符。仍需检查剪映最新保存状态和实际画面。")
