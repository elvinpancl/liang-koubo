"""只看空镜里连续出现的脸。识别失败须重查，没检出脸不证明画面无人。"""
import json
import math
from fractions import Fraction
from operator import mul
from pathlib import Path
from statistics import median
import subprocess
import tempfile

from media_tools import ffmpeg, ffprobe
from frame_scan import vision

# Normalised face width, measured over the entire 8-sample window.
THUMBNAIL_WIDTH = .09


def check_video(path, fps, total):
    probe = subprocess.check_output([
        ffprobe(), "-v", "error", "-select_streams", "V:0", "-show_entries",
        "stream=time_base:packet=pts", "-of", "json", str(path)])
    data = json.loads(probe)
    pts = sorted(int(p["pts"]) for p in data["packets"])
    tick = Fraction(data["streams"][0]["time_base"])
    if (len(pts) != total or any(abs((t - pts[0])*tick - i/fps) > tick for i, t in enumerate(pts))):
        raise ValueError("审片视频帧数或时基与本版不符，请核对插入段、帧率和版本")


def similarity(left, right):
    """Zero-mean normalized correlation with a small search for detector jitter."""
    u = left.crop((2, 2, 46, 46)).tobytes()
    n, s = len(u), sum(u)
    var = sum(map(mul, u, u))*n - s*s
    best = 0.
    if var:
        for x in range(5):
            for y in range(5):
                v = right.crop((x, y, x+44, y+44)).tobytes()
                t = sum(v)
                den = var * (sum(map(mul, v, v))*n - t*t)
                if den:
                    best = max(best, (sum(map(mul, u, v))*n - s*t) / math.sqrt(den))
    return best


def match(previous, current):
    """One-to-one matching. Never mix the most static face of each sample."""
    choices = []
    for j, (old, _, _, _) in enumerate(previous):
        for i, box in enumerate(current):
            ratio = box[2] / old[2]
            dist = math.hypot((old[0]-box[0])/old[2], (old[1]-box[1])/old[3])
            if 0.62 < ratio < 1.62 and dist < 0.85:
                choices.append((dist + abs(math.log(ratio)), j, i))
    paired = {}
    for _, j, i in sorted(choices):
        if i not in paired and j not in paired.values():
            paired[i] = j
    return paired


def frozen_ranges(samples, stride, end):
    # A 1.4 s window tolerates a brief miss in correlation, never in face tracking.
    previous = []
    # A film strip and a talking head can coexist. Merge overlapping windows
    # only within each size class so a still thumbnail cannot hide a larger face.
    thumbnails, portraits = [], []
    for frame, faces in samples:
        paired = match(previous, faces)
        current = []
        for i, (box, patch) in enumerate(faces.items()):
            scores, widths = [], [box[2]]
            if i in paired:
                _, old, recent, history = previous[paired[i]]
                scores = recent[-6:] + [similarity(old, patch)]
                widths = history[-7:] + widths
                if len(scores) == 7 and median(scores) >= .94 and sum(s >= .90 for s in scores) >= 5:
                    width = median(widths)
                    intervals = thumbnails if width < THUMBNAIL_WIDTH else portraits
                    a, b = frame-7*stride, min(frame+stride, end)
                    candidate = (median(scores), box, width)
                    if intervals and a <= intervals[-1][1]:
                        a, _, *best = intervals.pop()
                        if best[0] > candidate[0]:
                            candidate = best
                    intervals.append((a, b, *candidate))
            current.append((box, patch, scores, widths))
        previous = current
    return sorted(portraits + thumbnails)


def scan(movie, spans, shots, fps, total):
    from PIL import Image
    movie = movie.resolve(strict=True)
    check_video(movie, fps, total)
    stride = max(1, round(fps/5))
    selected = {}
    for a, b, i in sorted(spans):
        selected[i] = range(math.ceil(a / stride)*stride, math.ceil(b), stride)
    issues = []
    stats = dict(stride=stride, samples=0, with_faces=0, no_face_detected=[], too_short=[],
                 explained=[], unchecked=[], thumbnails=[], thumbnail_width=THUMBNAIL_WIDTH)
    if not spans:
        return stats, issues
    # Decode once in presentation order. Extract only frames over the selected shots.
    with tempfile.TemporaryDirectory(prefix="cutaway-faces-") as work:
        tmp = Path(work)
        numbers = [n for frames in selected.values() for n in frames]
        segments = "+".join(f"between(n\\,{frames[0]}\\,{frames[-1]})"
                            for frames in selected.values() if frames)
        if not numbers:
            stats["too_short"] = list(selected)
            return stats, issues
        select = f"select=not(mod(n\\,{stride}))*({segments})"
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-i", str(movie), "-map", "0:V:0",
                        "-vf", f"{select},scale=960:960:force_original_aspect_ratio=decrease",
                        "-vsync", "0", "-q:v", "2", "-start_number", "0", str(tmp/"%06d.jpg")], check=True)
        files = sorted(tmp.glob("*.jpg"))
        if len(files) != len(numbers):
            raise ValueError("实画抽帧数量不符，不能把漏帧当作正常画面")
        tasks = list(zip(numbers, files))
        rows = {}
        for start in range(0, len(tasks), 64):
            batch = tasks[start:start+64]
            result = vision([str(file) for _, file in batch], "faces")
            for (n, file), row in zip(batch, result):
                if "faces" not in row or row.get("error") or row.get("faces_error"):
                    stats["unchecked"].append(n)
                    rows[n] = {}
                    continue
                stats["samples"] += 1
                patches = {}
                if row["faces"]:
                    stats["with_faces"] += 1
                    with Image.open(file) as src:
                        im = src.convert("L")
                    w, h = im.size
                    for x, y, width, height in row["faces"]:
                        crop = (max(x,0)*w, max(y,0)*h, min(x+width,1)*w, min(y+height,1)*h)
                        if crop[0] < crop[2] and crop[1] < crop[3]:
                            patches[(x,y,width,height)] = im.resize((48,48), box=crop)
                rows[n] = patches
        for a, b, i in sorted(spans):
            frames = selected[i]
            if len(frames) < 8:
                stats["too_short"].append(i)
            if not any(rows[n] for n in frames):
                stats["no_face_detected"].append(i)
            samples = ((n, rows[n]) for n in frames)
            for start, end, score, box, width in frozen_ranges(samples, stride, math.ceil(b)):
                finding = dict(frame=start, b=end, shot=i, score=round(score,3), box=box, width_ratio=width)
                if width < THUMBNAIL_WIDTH:
                    stats["thumbnails"].append(finding)
                    continue
                finding.update(kind="frozen_face",
                               issue=f"空镜 {i} 疑似人脸定格，复看第 {start} 至 {end-1} 帧（脸宽 {width:.1%}，相似度 {score:.3f}）")
                reason = shots[i-1].get("freeze_reason")
                if reason is not None:
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError(f"空镜 {i} 的 freeze_reason 须写明哪处演示为何暂停")
                    stats["explained"].append(dict(finding, reason=reason.strip()))
                else:
                    issues.append(finding)
    if stats["unchecked"]:
        issues.append(dict(frame=stats["unchecked"][0], kind="unchecked",
                           issue=f"Vision 未完成 {len(stats['unchecked'])} 个采样点，请重查人脸"))
    return stats, issues
