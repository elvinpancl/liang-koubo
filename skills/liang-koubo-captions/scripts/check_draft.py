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

PANEL_43 = {
    "font_name": "所选字体", "font_size": "字号 9", "alignment": "水平居中",
    "letter_spacing": "字距 0", "text_color": "白字", "has_shadow": "开启阴影",
    "shadow_color": "黑影", "shadow_alpha": "阴影不透明度 90%", "shadow_smoothing": "模糊 19%",
    "shadow_distance": "阴影距离 5", "shadow_angle": "阴影角度 −45°",
    "x": "X 0", "y": "Y −900", "scale_x": "横向缩放 100%", "scale_y": "纵向缩放 100%",
}


def check_fonts(content, fallback, primary, size):
    """Check the chosen file or establish one consistent base font across cues."""
    styles = content.get("styles") or []
    if not styles or any(style.get("size") != size for style in styles):
        return False, primary
    text = content["text"]
    cursor = 0
    for st in styles:
        name = Path((st.get("font") or {}).get("path") or "").name
        span = st.get("range")
        if span is None and len(styles) == 1:
            span = (0,len(text))
        if not name or not span or len(span)!=2:
            return False, primary
        start,end = span
        if start != cursor or not start < end <= len(text):
            return False, primary
        for ch in text[start:end]:
            if ch not in fallback and primary is None:
                primary = name
            if fallback.get(ch, primary) != name:
                return False, primary
        cursor = end
    return cursor == len(text), primary


def compare(draft, source, panel_y=None, fallback=None, *, aspect=None, center_y=None, font_size=None,
            font_name=None, font_file=None):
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
    if font_name is not None and not font_name.strip():
        raise ValueError("--font-name 需填写所选面板字体名称")
    if font_file is not None and (not font_file.strip() or Path(font_file).name != font_file):
        raise ValueError("--font-file 需填写所选字体文件名")
    # Use the panel example only for a new 1440 x 1080 canvas.
    reference = (aspect=="4:3" and size==[1440,1080] and center_y is None and font_size is None)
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
    verify_fonts = reference or not landscape or font_name is not None or font_file is not None or fallback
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
        wrong = []
        if verify_fonts:
            if font_name is None:
                font_name = mat.get("font_name")
            if not font_name or mat.get("font_name") != font_name:
                wrong.append("font_name")
            expected_size = (9 if reference else 14) if (reference or not landscape) else (
                font_size or mat.get("font_size"))
            valid, font_file = check_fonts(content, fallback or {}, font_file, expected_size)
            if not valid:
                wrong.append("富文本字体或字号")
        if landscape and not reference:
            if wrong:
                issues.append(f"第 {n} 条所选字体与工程不符，核对{'、'.join(wrong)}")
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
        panel_size = 9 if reference else 14
        expected = dict(font_size=panel_size, alignment=1, letter_spacing=0,
                        has_shadow=True, shadow_alpha=0.9, shadow_angle=-45, shadow_distance=5,
                        shadow_smoothing=0.19)
        for key, value in expected.items():
            actual = mat.get(key)
            if reference and isinstance(value, float) and isinstance(actual, (int,float)):
                if math.isclose(actual,value,abs_tol=1e-6):
                    continue
            if actual != value:
                wrong.append(key)
        for key, color in (("text_color", "#ffffff"), ("shadow_color", "#000000")):
            if (mat.get(key) or "").lower() != color:
                wrong.append(key)
        for axis, pos in (("x", 0), ("y", target_y)):
            if not math.isclose(seg["clip"]["transform"][axis], pos, abs_tol=1e-6):
                wrong.append(axis)
            scale = seg["clip"]["scale"][axis]
            if not (math.isclose(scale,1,abs_tol=1e-6) if reference else scale==1):
                wrong.append("scale_" + axis)
        if wrong:
            if reference:
                values = "、".join(f"{PANEL_43[k]}（{k}）" if k in PANEL_43 else k for k in wrong)
                issues.append(f"第 {n} 条与 4∶3 新片参考不符，请核对{values}。已有手调以手调为准。")
            else:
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
    parser.add_argument("--font-name", help="本片选定的面板字体名称")
    parser.add_argument("--font-file", help="富文本主字体文件名，含扩展名")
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
                         center_y=args.center_y, font_size=args.font_size,
                         font_name=args.font_name, font_file=args.font_file)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"无法核验，请检查是否加密、轨名或结构不同。{error}")
    if issues:
        sys.exit("\n".join(issues[:10]) + f"\n共 {len(issues)} 项")
    if not (args.font_name and args.font_file):
        print("未同时指定字体名称与文件名，不能证明用了指定字体。")
    print("已查的明文轨、SRT 和布局项未发现异常。仍需在最新工程和实画核对可见字高、字体与手调。")
