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
import canvas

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


def compare(draft, source, panel_y=None, fallback=None, *, aspect=None, center_y=None, font_size=None):
    size = canvas.draft_size(draft)
    if size:
        actual = canvas.aspect_of(size)
        if aspect and actual != aspect:
            raise ValueError(f"工程画幅 {actual} 与指定 {aspect} 不符")
        aspect = actual
    if not aspect:
        raise ValueError("缺工程画幅，请按已核实画布传 --aspect")
    landscape = aspect in canvas.CAPTIONS
    if center_y is not None and not 0 < center_y < 1:
        raise ValueError("字幕中心按画高比例填写")
    if font_size is not None and (not landscape or not math.isfinite(font_size) or font_size<=0):
        raise ValueError("--font-size 用于核实横屏实测正数字号")
    if panel_y is not None and (landscape or center_y is not None):
        raise ValueError("--panel-y 仅适用于已核对的竖屏坐标，横屏请用 --center-y")
    if landscape and center_y is None:
        center_y = canvas.CAPTIONS[aspect][0]/1080
    target_y = 1-2*center_y if center_y is not None else (-800 if panel_y is None else panel_y)/1920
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
        if landscape:
            # 横屏只有成片可见字高，不能据此猜字体面板数值，按已核实的项目样式查。
            clip = seg["clip"]
            tr, scale = clip["transform"], clip["scale"]
            if abs(tr["x"]) > .03 or not math.isclose(tr["y"], target_y, abs_tol=.03):
                issues.append(f"第 {n} 条字幕中心与横屏参考偏差超过画幅的 1.5%，复核实画和手调")
            if not (scale["x"] > 0 and math.isclose(scale["x"],scale["y"],abs_tol=1e-6)):
                issues.append(f"第 {n} 条横屏字幕非等比缩放")
            styles = content.get("styles") or []
            sizes = {s["size"] for s in styles}
            if (len(sizes)!=1 or not all(math.isfinite(v) and v>0 for v in sizes) or
                    (font_size is not None and (sizes!={font_size} or mat.get("font_size",font_size)!=font_size))):
                issues.append(f"第 {n} 条横屏富文本字号不一致或与指定值不符")
            continue
        expected = dict(font_name="仓耳宜宋", font_size=14, alignment=1, letter_spacing=0,
                        has_shadow=True, shadow_alpha=0.9, shadow_angle=-45, shadow_distance=5,
                        shadow_smoothing=0.19)
        wrong = [key for key, value in expected.items() if mat.get(key) != value]
        for key, color in (("text_color", "#ffffff"), ("shadow_color", "#000000")):
            if mat.get(key, "").lower() != color:
                wrong.append(key)
        if not valid_fonts(content, fallback or {}):
            wrong.append("富文本字体或字号")
        for axis, pos in (("x", 0), ("y", target_y)):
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
    parser.add_argument("--aspect", choices=canvas.SIZES, help="已确认画幅，与工程交叉检查")
    parser.add_argument("--panel-y", type=int, help="已核对的竖屏面板 Y 坐标")
    parser.add_argument("--center-y", type=float, help="实测字幕中心距顶占画高的比例")
    parser.add_argument("--font-size", type=float, help="已核实的横屏面板字号")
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
        issues = compare(data, source, args.panel_y, fallback, aspect=args.aspect,
                         center_y=args.center_y, font_size=args.font_size)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"无法核验，请检查是否加密、轨名或结构不同。{error}")
    if issues:
        sys.exit("\n".join(issues[:10]) + f"\n共 {len(issues)} 项")
    print("已查的明文轨、SRT 和布局项未发现异常。仍需在最新工程和实画核对可见字高、字体与手调。")
