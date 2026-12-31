"""Read-only filmstrips around joins, word timing and waveform, plus color continuity hints."""
import argparse
import base64
from fractions import Fraction
from html import escape
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import zlib

sys.dont_write_bytecode = True
from layers import FF, need, probe, read
from check_timeline import main_points
import pauses


def dimensions(path, fps):
    streams = probe(path.resolve())
    videos = [s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    need(len(videos) == len(audio) == 1, f"{path} 须单画面单音轨")
    v = videos[0]
    need(Fraction(v["avg_frame_rate"]) == Fraction(v["r_frame_rate"]) == fps
         and all(abs(float(s.get("start_time", 0))) < 0.001 for s in (v, audio[0])),
         f"{path} 先核实恒定帧率、零起点与传入帧率")
    w, h = v["width"], v["height"]
    rotation = next((s["rotation"] for s in v.get("side_data_list", []) if "rotation" in s),
                    v.get("tags", {}).get("rotate", 0))
    if int(rotation) % 180:
        w, h = h, w
    return w, h


def png_url(rgb, w, h):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\0" + rgb[k:k+3*w] for k in range(0, len(rgb), 3*w))
    img = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows, 2)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(img).decode()


def scan(path, dims, fps, anchors, html, roi):
    # Downsize for comparison, keeping full-frame thumbnails even when measuring one region.
    w, h = [max(2, round(x*160/max(dims))) for x in dims]
    x, y, width, height = roi
    left, top, right, bottom = round(x*w), round(y*h), round((x+width)*w), round((y+height)*h)
    need(0 <= left < right <= w and 0 <= top < bottom <= h and min(right-left, bottom-top) >= 4,
         "测量框越界或缩略后过小")
    points = set(anchors)
    thumbs = {n+d for n in points for d in range(-4, 4)} if html else set()
    frames, issues, seen, image = [], [], {}, {}
    prev = None
    cmd = [*FF, "-i", str(path.resolve()), "-map", "0:V:0", "-an", "-vsync", "0",
           "-vf", f"scale={w}:{h}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while rgb := proc.stdout.read(3*w*h):
            need(len(rgb) == 3*w*h, "不完整的视频帧")
            i = len(frames)
            if i in thumbs:
                image[i] = png_url(rgb, w, h)
            # Sample the ROI on a regular grid. A one-frame excursion is a hint, not a diagnosis.
            region = b"".join(rgb[3*(j*w+left):3*(j*w+right)] for j in range(top, bottom, 4))
            channels = [region[k::12] for k in range(3)]
            sample = b"".join(channels)
            r, g, b = [sum(c)/len(c) for c in channels]
            current = (.213*r + .715*g + .072*b, r-g, b-g)
            flags = []
            if current[0] < 20 or current[0] > 235:
                flags.append("暗部或亮部集中，查曝光和细节")
            if prev:
                delta = [abs(a-b) for a, b in zip(current, frames[-1])]
                if delta[0] > 18:
                    flags.append("亮度跳变，核对曝光")
                if max(delta[1:]) > 15:
                    flags.append("色差跳变，核对白平衡")
                if i in points and sum(abs(a-b) for a, b in zip(sample, prev))/len(sample) > 20:
                    flags.append("接点画面跳变，查口型、动作与构图")
                if i >= 2 and delta[0] > 15 and abs(current[0]-frames[-2][0]) < 6:
                    flags.append("前一帧疑似闪变")
            for flag in flags:
                # Collapse sustained exposure or motion warnings, never collapse distinct cut points.
                if flag not in seen or i in points or i - seen[flag]["end_frame"] > 1:
                    seen[flag] = dict(frame=i, at_ms=round(float(i*1000/fps), 1), issue=flag)
                    issues.append(seen[flag])
                seen[flag]["end_frame"] = i
            frames.append(current)
            prev = sample
        need(proc.wait() == 0 and frames, f"{path} 视频无法完整解码")
    return frames, image, issues


def cut_points(data, item, peaks):
    points = pauses.joins(data, item, peaks, -38)
    clips = data["items"][item-1]["clips"]
    sources = []
    for i, clip in enumerate(clips):
        if i:
            prev = clips[i-1]
            sources.append(f'{prev["src"]} 声止 {prev["audio_end"]} 画止 {prev["end"]} → '
                           f'{clip["src"]} 声起 {clip["audio_start"]} 画起 {clip["start"]}')
        for a, b in clip.get("pause_cuts", []):
            sources.append(f'{clip["src"]} 收掉 {a} 至 {b}')
    for point, source in zip(points, sources):
        point["source_ms"] = source
    return points


def panel(point, peaks, words, movie, images, compare):
    ms, i = point["at_ms"], point["frame"]
    a, b = max(0, round(ms/10)-65), min(len(peaks), round(ms/10)+65)
    t = (ms/10-a)/(b-a)*100
    out = [f'<section><h2>{escape(movie.name)}　{ms/1000:.3f} 秒 · 第 {i} 帧 · {escape(point.get("label") or point["kind"])}</h2>',
           f'<p>{escape(point.get("source_ms", ""))}　{escape("，".join(point["flags"]))}</p>']
    for path, strips in [(movie, images), compare] if compare else [(movie, images)]:
        url = escape(path.resolve().as_uri()) + f"#t={a/100:.2f},{b/100:.2f}"
        out.append(f'<a href="{url}">打开 {escape(path.name)}</a> '
                   f'<audio controls preload="none" src="{url}"></audio><div class="strip">')
        for j in range(i-4, i+4):
            if j in strips:
                css = ' class="mark"' if i == j else ""
                out.append(f'<div{css}><img src="{strips[j]}" alt="第 {j} 帧">{j}</div>')
        out.append("</div>")
    out.append('<svg viewBox="0 0 1000 80" aria-label="每十毫秒双声道峰值">')
    for k, v in enumerate(peaks[a:b]):
        x, amplitude = (k+.5)*1000/(b-a), 39*v/32768
        out.append(f'<path d="M{x:.1f} {40-amplitude:.1f}v{2*amplitude:.1f}" stroke="#137779" stroke-width="5"/>')
    out.append(f'<path d="M{t*10:.1f} 0v80" stroke="#bc3104" stroke-width="3"/></svg><p>')
    for n, word in enumerate(words):
        if word["start"] < b*10 and word["end"] > a*10:
            text = f'{n} · {escape(word["text"])} <small>{word["start"]}–{word["end"]} ms</small>'
            out.append(f"<mark>{text}</mark>" if word["start"] < ms < word["end"] else text)
    if not words:
        out.append("未提供对应词戳")
    out.append("</p></section>")
    return " ".join(out)


def inspect(path, fps, explicit, words_file, html, *, data=None, item=None, compare=None, roi=(0, 0, 1, 1)):
    need(0 < fps <= 240, "帧率不符")
    dims = dimensions(path, fps)
    peaks = pauses.levels(path.resolve())
    points = cut_points(data, item, peaks) if data else []
    points.extend(dict(at_ms=t, kind="手选", flags=[]) for t in explicit)
    words = read(words_file) if words_file else []
    if words_file:
        need(isinstance(words, list) and words, "词戳为空或格式不符")
    last = 0
    for w in words:
        need(isinstance(w["text"], str) and w["text"].strip()
             and type(w["start"]) is int and type(w["end"]) is int
             and last <= w["start"] < w["end"] <= len(peaks)*10 + 1000/fps,
             "词戳须为不重叠的整数毫秒，不能越界")
        last = w["end"]
    for p in points:
        t = p["at_ms"]
        need(0 <= t < len(peaks)*10, "定位时间越界")
        if "frame" not in p:
            p["frame"] = round(t*fps/1000) if p["kind"] != "手选" else int(t*fps/1000)
        if any(w["start"] < t < w["end"] for w in words):
            p["flags"].append("切点落在识别词内，回听确认")
    if data and "main_points" in data["items"][item-1]:
        # 复看某个重音或表情可以落在词内，不当作剪点，不从毫秒反算帧号。
        for p in main_points(data["items"][item-1]):
            points.append(dict(p, at_ms=round(float(p["frame"]*1000/fps), 3), kind="主轨复看", flags=[]))
        points.sort(key=lambda point: point["frame"])
    if not points and html:
        # A continuous take has no joins, but it can still be inspected.
        points.append(dict(at_ms=0, kind="片头", flags=[], frame=0))
    anchors = [p["frame"] for p in points]
    frames, images, issues = scan(path, dims, fps, anchors, html, roi)
    need(abs(len(peaks)*10-len(frames)*1000/fps) <= 10+1000/fps, "主轨音画时长不符")
    if data:
        need(len(frames) == data["items"][item-1]["frames"], "视频与当前时间线总帧数不符")
    need(all(0 <= n < len(frames) for n in anchors), "接点帧越界")
    comparison = None
    if compare:
        need(compare.resolve() != path.resolve() and dimensions(compare, fps) == dims, "请选择同尺寸的另一个版本")
        other, other_images, _ = scan(compare, dims, fps, anchors, html, roi)
        need(len(other) == len(frames), "对照版本总帧数不符")
        comparison = (compare, other_images)
    panels = []
    for p in points:
        n = p["frame"]
        p["levels"] = [[round(v, 1) for v in f] for f in frames[max(0,n-1):n+1]]
        if compare:
            p["reference"] = [round(v, 1) for v in other[n]]
            delta = [round(v-r, 1) for v,r in zip(frames[n], other[n])]
            p["difference"] = delta
            if abs(delta[0]) > 18 or max(abs(x) for x in delta[1:]) > 15:
                p["flags"].append("同帧差异较大，先核对画面内容、亮度与白平衡")
        if p["flags"]:
            issues.append(dict(frame=n, at_ms=p["at_ms"], issue="，".join(p["flags"])))
        if html:
            panels.append(panel(p, peaks, words, path, images, comparison))
    unchecked = ["对照原片和当前工程复看美颜、调色、口型与表情，连听气口和情绪节奏"]
    if not words_file:
        unchecked.append("未提供词戳")
    return dict(movie=str(path), fps=str(fps), frames=len(frames), roi=roi, points=points,
                issues=issues, unchecked=unchecked), panels


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("movie", type=Path)
    ap.add_argument("--post", type=Path)
    ap.add_argument("--item", type=int)
    ap.add_argument("--fps", type=Fraction)
    ap.add_argument("--at", type=int, action="append", default=[], help="本文件毫秒，可重复")
    ap.add_argument("--words", type=Path)
    ap.add_argument("--compare", type=Path)
    ap.add_argument("--take", nargs=4, action="append", default=[], metavar=("FILE", "FPS", "MS", "WORDS"))
    ap.add_argument("--roi", type=float, nargs=4, default=[0,0,1,1], help="测量区 x y 宽 高，按画幅比例")
    ap.add_argument("--html", type=Path, help="仅新建本地预览")
    a = ap.parse_args()
    need(all(math.isfinite(v) and 0 <= v <= 1 for v in a.roi)
         and a.roi[0]+a.roi[2] <= 1 and a.roi[1]+a.roi[3] <= 1, "测量框须在画面内")
    if a.post:
        need(a.item and not a.fps, "使用 --post 时指定 --item，帧率按时间线读取")
        data = read(a.post)
        fps = Fraction(str(data["fps"]))
    else:
        need(a.fps and a.item is None and a.at, "独立定位须指定 --fps 和 --at 毫秒")
        data, fps = None, a.fps
    report, panels = inspect(a.movie, fps, a.at, a.words, a.html, data=data, item=a.item, compare=a.compare, roi=a.roi)
    if a.take:
        report["takes"] = []
    for path, rate, ms, tokens in a.take:
        other, extra = inspect(Path(path), Fraction(rate), [int(ms)], None if tokens == "-" else Path(tokens),
                               a.html, roi=a.roi)
        report["takes"].append(other)
        panels.extend(extra)
    if a.html:
        need(a.html.suffix.lower() == ".html" and panels, "仅可新建 HTML")
        with a.html.open("x", encoding="utf8") as f:
            f.write("""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>接点联看</title><style>body{font:18px/1.55 system-ui;max-width:1120px;margin:auto;padding:1rem;background:#f6f5f0;color:#14252c}
section{background:white;border-radius:12px;padding:16px;margin:22px 0;overflow-wrap:anywhere}h2{font-size:1.15em}a{color:#076561}
.strip{display:flex;overflow:auto;gap:3px;text-align:center}.strip div{flex:1;min-width:92px}img{width:100%;display:block}
.mark,mark{background:#ffddac;color:#7c2800}svg{width:100%;margin-top:1rem}small{color:#49606c}</style>
<h1>接点联看</h1>以首帧为 0。橙色标出定位帧与横跨该处的词，红线标记声音位置。点击文件名回看原视频。""")
            f.write("".join(panels))
            f.write("</html>")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
