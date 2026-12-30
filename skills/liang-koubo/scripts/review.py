"""生成本机审核工作台，核对导出的批注并按当前审片源还原圈注。"""
import argparse
import bisect
from collections import defaultdict
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote

sys.dont_write_bytecode = True
from layers import FF, PROBE, digest, fingerprint, need
from frame_scan import info

ASSETS = Path(__file__).resolve().parents[1] / "assets/review"
STAGES = {"cut": "02  无字粗剪", "captions": "03  口播字幕", "sample": "04  贴片选样",
          "overlay": "04  贴片与动效", "cutaways": "05  空镜与解释动画",
          "sound": "06  声音设计与混音", "export": "07  成片核对"}
CATEGORIES = ["画面", "剪点", "字幕", "贴片", "空镜", "人声", "音乐", "音效", "其他"]
COLORS = ["#ff604a", "#ffda45", "#38e6c1", "#ffffff"]
VERSION = "koubo-review/1"
MAX_NOTES_BYTES = 12 * 1024 * 1024
MANIFEST = '<script type="application/json" id="review-data">'


def micros(value):
    return round(Fraction(value) * 1000000)


def timing(path):
    """Use presentation order, not decode order or the rounded playback rate."""
    need(PROBE, "请指定 FFPROBE")
    cmd = [PROBE, "-v", "error", "-select_streams", "V:0", "-show_packets",
           "-show_entries", "stream=codec_name,avg_frame_rate,nb_frames,duration,start_time:packet=pts_time,flags,duration_time:format=duration",
           "-of", "json", str(path)]
    data = json.loads(subprocess.check_output(cmd))
    need(data.get("streams"), f"{path.name} 没有画面")
    v = data["streams"][0]
    need(v["codec_name"] in {"h264", "hevc", "vp9", "av1"},
         "请先制作等帧、同轴、可在本机浏览器播放的审片视频，优先 H.264 MP4")
    pts = sorted(micros(row["pts_time"]) for row in data["packets"] if "D" not in row.get("flags", ""))
    need(pts and len(set(pts)) == len(pts) and abs(pts[0]) <= 1,
         f"{path.name} 画面起点非零或显示时间戳重复，请先核对同轴审片版")
    need(int(v.get("nb_frames", len(pts))) == len(pts), "视频样本与帧数不符，请先核对画面时间线")
    pts[0] = 0
    duration, width, height = info(path)
    end = micros(v["duration"]) if "duration" in v else round(duration * 1000000)
    container = data.get("format",{}).get("duration")
    if not v.get("duration"):
        final = max((row for row in data["packets"] if "D" not in row.get("flags","")),
                    key=lambda row:micros(row["pts_time"]))
        if final.get("duration_time"):
            end = pts[-1]+micros(final["duration_time"])
    need(end > pts[-1], "末帧显示区间异常")
    if container and container!="N/A":
        gap = micros(container)-end
        need(abs(gap) < 250000,
             f"{path.name} 画面 {end/1e6:.3f} 秒，文件 {float(container):.3f} 秒，相差 {abs(gap)/1e6:.3f} 秒。"
             "请检查尾部人声和音乐，保留原件，另出与画面同长、从零开始的审片副本。"
             "仅多余静音可截去，有有效声音请补足对应画面，再生成工作台。")
    fps = Fraction(v["avg_frame_rate"])
    need(0 < fps <= 240, "视频帧率异常")
    variable = any(abs(t - round(i * 1000000 * fps.denominator / fps.numerator)) > 2
                   for i, t in enumerate(pts))
    return dict(fps=str(fps), size=[width, height], pts=pts+[end], variable=variable)


def frame_at(t, us):
    return max(0, min(len(t)-2, bisect.bisect_right(t, us)-1))


def timecode(clip, n):
    """Match the workbench's non-drop display without changing media timestamps."""
    if clip["variable"]:
        seconds = clip["pts"][n] // 1000000
        frame = n - bisect.bisect_left(clip["pts"], seconds * 1000000)
    else:
        base = max(1, math.floor(Fraction(clip["fps"]) + Fraction(1, 2)))
        seconds, frame = divmod(n, base)
    return f"{seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d}:{frame:02d}"


def subtitles(src, times):
    """Optional, read-only cues. Never convert machine diagnostics to user requests."""
    if not src:
        return []
    result = []
    text = src.read_text(encoding="utf-8-sig")
    from check_srt import millis
    stamp = r"(\d{2,}:[0-5]\d:[0-5]\d[,\.]\d{3})"
    for block in re.split(r"\n[ \t]*\n+", text.strip()):
        rows = block.splitlines()
        m = re.fullmatch(stamp+r"\s+-->\s+"+stamp, rows[1].strip()) if len(rows) >= 3 else None
        need(m and rows[0].strip().isdigit(), "请提供本片带序号和起止时间的 SRT")
        a, b = [millis(x.replace(".", ","))*1000 for x in m.groups()]
        need(0 <= a < b and a < times[-1] and b <= times[-1]+50000, "字幕超出审片版时长")
        # SRT is quantized to milliseconds. Choose the first presentation timestamp
        # inside the cue, allowing half a millisecond of rounding at its boundaries.
        first = bisect.bisect_left(times, a-500)
        need(first < len(times)-1 and times[first] < b-500, f"字幕 {rows[0]} 未覆盖完整采样点")
        result.append(dict(frame=first, start=a, end=b,
                           label=" ".join(rows[2:]).strip(), type="字幕"))
    return result


def marks(src, path, meta):
    """Read existing cut/overlay/shot/mix/export positions without importing instructions."""
    report = json.loads(src.read_text(encoding="utf-8-sig"))
    times = meta["pts"]
    need(isinstance(report, dict) and any(k in report for k in
         ("issues","points","parts","events","candidates","listen","remaining_ms")),
         "复看报告需含 issues、points、parts、events 或气口位置")
    media = report.get("media", report)
    source = report.get("movie") or report.get("inputs",{}).get("mix")
    if isinstance(media,str):
        source,media=media,report
    if source:
        need(path in (Path(source).resolve(),(src.parent/source).resolve()), "复看报告来自另一条视频")
    need(media.get("frames", len(times)-1)==len(times)-1 and
         Fraction(str(media.get("fps",meta["fps"])))==Fraction(meta["fps"]), "复看报告时基或帧数不符")
    result = []
    def pause(span, label, frames=None):
        a,b=(round(float(m)*1000) for m in span)
        need(0<=a<b<=times[-1]+max(50000,times[-1]-times[-2]) and a<times[-1], "气口时间越界")
        if frames is not None and not meta["variable"]:
            start,end=frames
            need(type(start) is type(end) is int and 0<=start<end<len(times),"气口帧号越界")
            need(abs(times[start]-a)<=2 and abs(times[end]-b)<=2,"气口时间与帧号不符")
        else:
            start,end=frame_at(times,a),min(bisect.bisect_left(times,b),len(times)-1)
        need(type(start) is type(end) is int and 0<=start<end<len(times),"气口帧号越界")
        result.append(dict(frame=start,label=label,type="气口",start=times[start],end=times[end]))
    for row in report.get("candidates",[]):
        why="、".join(row.get("listen_only",[]))
        if row.get("frames") and not why:
            pause(row["pause_ms"],"建议收短 · 复听前后两端",row["frames"])
        else:
            pause(row["quiet_ms"],"仅复听"+(" · "+why if why else ""))
    for pair in report.get("remaining_ms",[]):
        pause(pair,"剪后停顿 · 复听是否自然")
    for key, label in (("issues","复看"),("points","定位"),("parts","画面"),("events","音效"),("listen","气口")):
        for row in report.get(key, []):
            frame = row.get("frame",row.get("a"))
            if frame is None:
                us = round(float(row["at_ms"])*1000)
                need(0 <= us < times[-1], "复看时间越界")
                frame = frame_at(times, us+50)
            end = row.get("b",frame+1)
            need(type(frame) is int and type(end) is int and 0 <= frame < end < len(times), "复看帧号越界")
            value = row.get("issue") or row.get("label") or row.get("content") or row.get("kind") or row.get("id")
            need(isinstance(value, str) and value.strip(), "缺少复看位置说明")
            if key=="listen" and row.get("flags"):
                value+=" · "+"、".join(row["flags"])
            result.append(dict(frame=frame, label=value, type=label, start=times[frame], end=times[end]))
    return result


def strip(path, video):
    """Small, seeked thumbnails embedded only in the local page, never sent in feedback."""
    import base64
    times = video["pts"]
    w = 54 if video["size"][0] < video["size"][1] else 96
    count = min(16 if w == 54 else 10, len(times)-1)
    frames = []
    for i in range(count):
        us = times[frame_at(times, ((i+.5) * times[-1] / count))]
        vf = f"scale={w*2}:112:force_original_aspect_ratio=increase,crop={w*2}:112,setsar=1"
        try:
            data = subprocess.check_output([*FF, "-ss", f"{us/1e6:.6f}", "-i", str(path),
                                            "-map", "0:V:0", "-an", "-frames:v", "1", "-vf", vf,
                                            "-c:v", "mjpeg", "-q:v", "6", "-f", "image2pipe", "-"])
        except (OSError, subprocess.CalledProcessError):
            data = b""
        if not data:
            print("缩略条不可用，保留时间刻度", file=sys.stderr)
            return []
        frames.append(base64.b64encode(data).decode("ascii"))
    return frames


def indexed(args, count, label):
    out = {}
    for arg in args:
        n, _, value = arg.partition("=")
        need(n.isdigit() and 1 <= int(n) <= count and int(n) not in out and value,
             f"{label} 用不重复的审片序号=值，序号从 1 开始")
        out[int(n)] = value
    return out


def render_page(data):
    """Render the interface independently of the saved review and its revision history."""
    root = (ASSETS/"workbench.html.in").read_text(encoding="utf8")
    for slot in ("/* REVIEW_CSS */", "/* REVIEW_JS */", "<!-- REVIEW_DATA -->"):
        need(root.count(slot) == 1, "工作台模板缺少样式、脚本或视频数据入口，已停止生成")
    # Insert user-controlled values last. No filename, cue or label becomes HTML or executable JS.
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return (root.replace("/* REVIEW_CSS */", (ASSETS/"review.css").read_text(encoding="utf8"))
                .replace("/* REVIEW_JS */", (ASSETS/"review.js").read_text(encoding="utf8"))
                .replace("<!-- REVIEW_DATA -->", MANIFEST+payload+"</script>"))


def build(a):
    dest = a.out.expanduser().absolute()
    need(dest.suffix.lower() == ".html" and not dest.is_symlink(), "指定本地 .html 审阅入口，不能是链接")
    previous = None
    if dest.exists():
        need(a.replace, "入口已存在，核对旧批注后再用 --replace 刷新")
        previous = load_page(dest)
    total = len(a.movies)
    names = indexed(a.name, total, "--name")
    subs = indexed(a.srt, total, "--srt")
    reports = [indexed([one], total, "--report") for one in a.report]
    offsets = indexed(a.offset, total, "--offset")
    clips = []
    for i, movie in enumerate(a.movies, 1):
        path = movie.expanduser().resolve(strict=True)
        need(path.is_file() and path.suffix.lower() in (".mov", ".mp4", ".m4v", ".webm"), "仅接受本地审片视频")
        stat = path.stat()
        meta = timing(path)
        t = meta["pts"]
        cues = subtitles(Path(subs[i]), t) if i in subs else []
        for group in reports:
            if i in group:
                cues.extend(marks(Path(group[i]), path, meta))
        if i in offsets:
            need(offsets[i].isdigit() and not meta["variable"], "片段映射需同轴恒定帧率及非负整数起帧")
            meta["offset"] = int(offsets[i])
        cues.sort(key=lambda c: c["frame"])
        label = names.get(i, path.stem).strip()
        need(label, "条目名不能为空")
        clips.append(dict(meta, id=i, name=label, src=quote(os.path.relpath(path, dest.parent)),
                          sha256=digest(path), cues=cues, strip=strip(path, meta) if not a.no_strip else []))
        now = path.stat()
        need((stat.st_ino, stat.st_size, stat.st_mtime_ns) == (now.st_ino, now.st_size, now.st_mtime_ns),
             "审片文件在读取期间发生变化，请等写入完成")
    data = dict(schema=VERSION, scope=previous["scope"] if previous else fingerprint(str(dest.resolve()))[:24],
                title=a.title, stage=a.stage, stageName=STAGES[a.stage],
                colors=COLORS, categories=CATEGORIES, clips=clips)
    data["id"] = identity(data)
    data.update(revision=1,history=[])
    if previous:
        data["revision"]=previous.get("revision",1)
        data["history"]=previous.get("history",[])
        if data["id"]!=previous["id"]:
            # 只保留原版核对帧时刻、片源和原话所需的索引。批注仍由浏览器自己保存。
            old={k:previous[k] for k in ("schema","scope","stage","title","id")}
            old["revision"]=data["revision"]
            old["clips"]=[{k:v for k,v in c.items() if k!="strip"} for c in previous["clips"]]
            data["history"]=[old]+[h for h in data["history"] if h["id"]!=data["id"]]
            data["revision"]+=1
    page = render_page(data)
    need(dest.parent.is_dir(), "请指定已存在的项目目录")
    if not a.replace:
        with dest.open("x", encoding="utf-8") as fp:
            fp.write(page)
    else:
        fp = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=dest.parent, delete=False)
        tmp = Path(fp.name)
        try:
            with fp:
                fp.write(page)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    return dict(page=str(dest), review=data["id"], revision=data["revision"], stage=a.stage, clips=[
        dict(name=c["name"], size=c["size"], fps=c["fps"], frames=len(c["pts"])-1,
             cues=len(c["cues"])) for c in clips])


def identity(data):
    core = {k:data[k] for k in ("schema","scope","stage","title")}
    core["clips"] = [{k:v for k,v in clip.items() if k not in ("strip","src")} for clip in data["clips"]]
    return fingerprint(core)[:24]


def load_page(page):
    raw = page.read_text(encoding="utf-8")
    _, match, tail = raw.partition(MANIFEST)
    need(match, "此文件不是工作台生成的审阅入口")
    data = json.loads(tail.split("</script>", 1)[0])
    need(data["schema"] == VERSION and data["id"] == identity(data), "工作台版本不符，不能读取")
    seen={data["id"]}
    for old in data.get("history",[]):
        need(old["schema"]==VERSION and old["scope"]==data["scope"] and old["id"] not in seen and old["id"]==identity(old),
             "旧版工作台索引不符，请保留原批注核对")
        seen.add(old["id"])
    return data


def feedback_path(page, board, explicit):
    if explicit:
        return explicit.expanduser().resolve(strict=True)
    # Only IDs actually recorded by this page, including exports recovered after --replace.
    ids={v["id"] for v in [board,*board.get("history",[])]}
    pattern=re.compile(r"口播批注-([0-9a-f]{24})-(\d{13})(?: \(\d+\))?\.json")
    found = []
    for folder in {page.parent, Path.home()/"Downloads"}:
        if folder.is_dir():
            for p in folder.glob("口播批注-*.json"):
                m=pattern.fullmatch(p.name)
                if m and m[1] in ids and not p.is_symlink() and p.is_file():
                    found.append((int(m[2]),p))
    need(found, "尚未找到本版或关联旧版的批注。请在工作台导出给 AI，或用 --notes 指定文件")
    found.sort(key=lambda pair:pair[0],reverse=True)
    stamp,first=found[0]
    for t,other in found[1:]:
        if stamp!=t:
            break
        need(max(first.stat().st_size, other.stat().st_size) <= MAX_NOTES_BYTES and
             digest(first) == digest(other), "同次导出存在不同副本，请明确 --notes")
    return first


def validate_note(row, clip):
    need(re.fullmatch(r"N[0-9]{3,9}", row["id"]) and type(row["clip"]) is int,
         "批注标识无效")
    need(row["status"] in ("open", "resolved") and row["kind"] in CATEGORIES,
         "批注类型或状态无效")
    a, b, f = row["a"], row["b"], row["frame"]
    need(all(type(v) is int for v in (a,b,f)) and 0 <= a <= f < b < len(clip["pts"]),
         "批注帧号或区间越界")
    text, shapes = row["text"], row["shapes"]
    need(isinstance(text, str) and len(text) <= 4000 and isinstance(shapes,list)
         and len(shapes) <= 100 and (text.strip() or shapes), "批注内容为空或过长")
    for s in shapes:
        pts = s["points"]
        need(s["type"] in ("ellipse","rect","arrow","pen") and s["color"] in COLORS
             and isinstance(pts, list) and 2 <= len(pts) <= (2048 if s["type"]=="pen" else 2),
             "圈注类型、颜色或点数无效")
        for p in pts:
            need(isinstance(p, list) and len(p)==2 and all(type(x) in (float,int) and 0 <= x <= 1 for x in p),
                 "圈注坐标超出画面")
    times = clip["pts"]
    need(all(type(row[k]) is int for k in ("startUs","endUs","atUs")) and
         [row["startUs"], row["endUs"], row["atUs"]] == [times[a], times[b], times[f]],
         "批注时间与帧号不一致")


def pixel_shapes(row, size):
    w,h = size
    result = []
    for s in row["shapes"]:
        xy = [[round(x*(w-1)), round(y*(h-1))] for x,y in s["points"]]
        x,y = zip(*xy)
        result.append(dict(type=s["type"], color=s["color"], pixels=xy, bounds=[min(x),min(y),max(x),max(y)]))
    return result


def snapshots(path, size, requested):
    """One forward pass per clip. Decode each frame only once, even for overlapping notes."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise ValueError("还原圈注图需要已有 Pillow 的 Python，或省略 --frames 只读坐标")
    w,h = size
    selected = sorted(requested)
    expr = "+".join(f"eq(n\\,{f})" for f in selected)
    cmd = [*FF, "-i", str(path), "-map", "0:V:0", "-an", "-vf",
           f"select={expr},scale={w}:{h},setsar=1", "-frames:v", str(len(selected)), "-vsync", "0",
           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        for frame in selected:
            raw = proc.stdout.read(w*h*3)
            need(len(raw)==w*h*3, f"无法还原第 {frame} 帧")
            for item in requested[frame]:
                image = Image.frombytes("RGB",(w,h),raw)
                annotate(ImageDraw.Draw(image),item["shapes"],w,h)
                with Path(item["image"]).open("xb") as file:
                    image.save(file,format="PNG")
        need(proc.wait()==0, "未完整读取批注帧")


def annotate(draw, shapes, w, h):
    r = max(2, round(max(w,h) / 270))
    for s in shapes:
        pts = list(map(tuple, s["pixels"]))
        for color, width in (("#17212a", r+2), (s["color"], r)):
            if s["type"] in ("ellipse","rect"):
                fn = draw.ellipse if s["type"]=="ellipse" else draw.rectangle
                fn(s["bounds"], outline=color, width=width)
            else:
                draw.line(pts, fill=color, width=width, joint="curve")
                if s["type"] == "arrow":
                    (x1,y1),(x,y)=pts
                    angle = math.atan2(y-y1, x-x1)
                    length = min(5*r, math.hypot(x-x1,y-y1)*.48)
                    tips = [(x-length*math.cos(angle+d),y-length*math.sin(angle+d)) for d in (-.52,.52)]
                    draw.line([tips[0],(x,y),tips[1]],fill=color,width=width,joint="curve")


def read_feedback(a):
    page = a.page.resolve(strict=True)
    current = load_page(page)
    src = feedback_path(page, current, a.notes)
    need(src.stat().st_size <= MAX_NOTES_BYTES, "批注包过大")
    doc = json.loads(src.read_text(encoding="utf-8-sig"))
    board=next((v for v in [current,*current.get("history",[])] if v["id"]==doc["review"]),None)
    need(board and doc["schema"] == VERSION and doc["stage"] == board["stage"],
         "批注属于其他阶段或视频版本，禁止套用")
    historical = board is not current
    clips = {c["id"]:c for c in board["clips"]}
    need(doc["media"] == [c["sha256"] for c in clips.values()], "批注视频标识不一致")
    rows = doc["notes"]
    need(isinstance(rows, list) and len(rows)<=3000, "批注数量无效")
    jobs, visited, ids = [], {}, set()
    for row in rows:
        i = row["clip"]
        need(type(i) is int and i in clips, "批注对应视频不存在")
        clip = clips[i]
        validate_note(row, clip)
        need(row["id"] not in ids, "批注编号重复")
        ids.add(row["id"])
        if i not in visited:
            media = (page.parent / unquote(clip["src"])).resolve()
            verified=media.is_file() and digest(media) == clip["sha256"]
            need(verified or historical, f"第 {i} 条视频版本已变，先比对原审片版与新时间线，不能套用批注")
            visited[i] = media if verified else None
        if a.all or row["status"] == "open":
            jobs.append((row, clip, visited[i]))
    jobs.sort(key=lambda j:(j[0]["clip"],j[0]["a"],j[0]["frame"]))
    result = dict(review=board["id"], stage=board["stage"], source=str(src),
                  revision=board.get("revision",1),current_review=current["id"],
                  current_revision=current.get("revision",1),historical=historical,
                  requires_relocation=historical,
                  total=len(rows), unresolved=sum(r["status"]=="open" for r in rows), notes=[])
    if historical:
        result["warning"]=(f'这是旧版 V{result["revision"]}「{board["title"]}」的批注。'
                           '以下均为旧版帧号和圈注，须按原话和画面在新版重新定位，禁止直接套用。')
    renders = defaultdict(lambda: defaultdict(list))
    if a.frames and any(path for _,_,path in jobs):
        need(not a.frames.exists() or a.frames.is_dir() and not any(a.frames.iterdir()),
             "圈注输出请用新的空目录，不能覆盖已有文件")
        a.frames.mkdir(parents=True, exist_ok=True)
    for number,(row, clip, path) in enumerate(jobs,1):
        item = {k:row[k] for k in ("id","clip","kind","text","status","frame","a","b","atUs","startUs","endUs")}
        seconds, ms = divmod(round(row["atUs"]/1000), 1000)
        item.update(name=clip["name"],video=str(path) if path else None,fps=clip["fps"],size=clip["size"],
                    time=f"{seconds//60:02d}:{seconds%60:02d}.{ms:03d}",timecode=timecode(clip,row["frame"]),
                    shapes=pixel_shapes(row, clip["size"]),
                    cues=[c["label"] for c in clip["cues"] if c["frame"] <= row["frame"] and
                          row["atUs"] < c["end"] - (500 if c["type"]=="字幕" else 0)])
        if "offset" in clip:
            item["timeline"] = {k:clip["offset"]+row[k] for k in ("frame","a","b")}
        if row.get("draft") is True:
            item["draft"]=True
        if not path:
            item["warning"]="旧片已移走或被替换，保留原始文字与坐标，未从新版取图。"
        if a.frames and path:
            dest = a.frames / f'{number:03d}-clip{row["clip"]}-f{row["frame"]}.png'
            item["image"] = str(dest.resolve())
            renders[row["clip"]][row["frame"]].append(item)
        result["notes"].append(item)
    for i, requested in renders.items():
        snapshots(visited[i], clips[i]["size"], requested)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    gen=sub.add_parser("build",help="为当前一步的同批视频生成一个离线网页")
    gen.add_argument("movies",type=Path,nargs="+")
    gen.add_argument("--out",type=Path,default=Path("审核工作台.html"))
    gen.add_argument("--stage",required=True,choices=STAGES)
    gen.add_argument("--title",default="口播剪辑")
    gen.add_argument("--name",action="append",default=[],metavar="序号=标题")
    gen.add_argument("--srt",action="append",default=[],metavar="序号=同版字幕路径")
    gen.add_argument("--report",action="append",default=[],metavar="序号=复看报告路径")
    gen.add_argument("--offset",action="append",default=[],metavar="序号=片段首帧在主轨的帧号")
    gen.add_argument("--no-strip",action="store_true",help="不生成缩略条")
    gen.add_argument("--replace",action="store_true",help="刷新同一工作台，保留旧版定位索引")
    view=sub.add_parser("read",help="核对当前工作台的批注，旧版须重新定位")
    view.add_argument("page",type=Path)
    view.add_argument("--notes",type=Path,help="指定批注 JSON。默认找本工作台及其旧版的最新导出")
    view.add_argument("--frames",type=Path,help="按需还原带圈注的画面到空目录")
    view.add_argument("--all",action="store_true",help="包括已解决的批注")
    a=parser.parse_args()
    result=build(a) if a.action=="build" else read_feedback(a)
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError,
            subprocess.SubprocessError) as e:
        sys.exit(f"审核工作台未完成，{e}")
