"""只重认有疑点的字幕带。白字宽度来自原像素，不用识字器自己估计的框。"""
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile

import voice

WHITE = bytes(n >= 235 for n in range(256))


def white_span(pgm):
    header = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\n", pgm)
    if not header:
        raise ValueError("未读到字幕带灰度图")
    w,h = map(int,header.groups())
    pixels = pgm[header.end():].translate(WHITE)
    if len(pixels) != w*h:
        raise ValueError("字幕带像素不全")
    # 去掉零星高光。背景过亮、白块分散或明显偏心时，放弃字宽证据。
    counts = [sum(pixels[x::w]) for x in range(w)]
    ink = [x for x,n in enumerate(counts) if n >= max(2,round(h*.016))]
    if not ink or abs(ink[0]+ink[-1]+1-w) > .06*w:
        return None
    width = ink[-1]-ink[0]+1
    if (not .015 < sum(counts)/(width*h) < .38 or
            any(right-left > .35*h for left,right in zip(ink,ink[1:]))):
        return None
    return width


def crop(video, at, area, files=()):
    """同一帧解一次。测量留在原尺寸，两份识字图均用无损 PNG。"""
    # 上下各留约 2% 画高，按百分比取整，避免识字框的小幅摆动改变裁图。
    lo,hi = max(0,round(area[0]-.02,2)),min(1,round(area[1]+.02,2))
    band = f"crop=iw:ih*{hi-lo:.6f}:0:ih*{lo:.6f}"
    ff = os.getenv("LIANG_FFMPEG") or os.getenv("FFMPEG","ffmpeg")
    cmd = [ff,"-nostdin","-v","error","-xerror","-ss",f"{at/1000:.3f}","-i",str(video)]
    if files:
        scale = "scale=iw*2:ih*2:flags=lanczos"
        cmd += ["-filter_complex", f"[0:V:0]{band},split=3[raw][zoom][gray];"
                f"[zoom]{scale},format=rgb24[color];"
                f"[gray]{scale},format=gray,eq=contrast=1.6:brightness=-0.25[contrast]", "-map","[raw]"]
    else:
        cmd += ["-map","0:V:0","-vf",band]
    cmd += ["-frames:v","1","-c:v","pgm","-f","image2pipe","pipe:1"]
    for label,file in zip(("[color]","[contrast]"),files):
        cmd += ["-map",label,"-frames:v","1",str(file)]
    image = subprocess.run(cmd,capture_output=True,check=True).stdout
    return white_span(image)


def pitch(video, area, references):
    """取本片读对的纯汉字行，一条一票。字级、位置不稳定时不作判断。"""
    rows = [(t,len(s)) for t,s in sorted(references.items()) if re.fullmatch("[一-鿿]{5,}",s)]
    if len(rows) < 3:
        return None
    if len(rows) > 12:
        rows = [rows[round(i*(len(rows)-1)/11)] for i in range(12)]
    widths = [w/n for t,n in rows if (w := crop(video,t,area))]
    if len(widths) < 3:
        return None
    center = median(widths)
    stable = [v for v in widths if abs(v-center) <= .035*center]
    if len(stable) >= max(3,.7*len(rows)):
        return median(stable)


def reread(video, times, area, references, *, reader=None):
    """按毫秒返回两套识字框和白字跨度折算的全角字数。reader 与 Vision 接口一致。"""
    unit = pitch(video,area,references)
    results = {}
    for offset in range(0,len(times),10):
        batch = times[offset:offset+10]
        with tempfile.TemporaryDirectory(prefix="koubo-band-") as folder:
            files, widths = [], {}
            for at in batch:
                pair = [Path(folder)/f"{at}-{label}.png" for label in ("zoom","gray")]
                width = crop(video,at,area,pair)
                widths[at] = width/unit if width and unit else None
                files.extend(pair)
            items = list(voice.recognize(files,reader))
            for i,t in enumerate(batch):
                results[t] = (items[2*i:2*i+2], widths[t])
    return results
