"""Compare two renders on the same timebase, without saving decoded frames."""
import argparse
from fractions import Fraction
import hashlib
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
from layers import FF, probe, need


def hashes(path):
    streams = probe(path)
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    need(len(video) == 1 and len(audio) <= 1, "只比对一个画面及至多一条混音")
    v = video[0]
    spec = [v.get(k) for k in ("width","height","pix_fmt","start_time","color_space","color_transfer","color_primaries")]
    spec.append(Fraction(v["avg_frame_rate"]))
    if audio:
        spec.extend(audio[0].get(k) for k in ("channels","channel_layout","sample_rate","start_time"))
    pcm = hashlib.sha256()
    if audio:
        with subprocess.Popen(FF + ["-i", str(path), "-map","0:a:0","-f","f32le","-"],
                              stdout=subprocess.PIPE) as proc:
            for block in iter(lambda: proc.stdout.read(1024*1024), b""):
                pcm.update(block)
            need(proc.wait() == 0, "音频解码失败")
    frames = []
    with subprocess.Popen(FF + ["-i", str(path), "-map","0:v:0","-vsync","0","-f","framehash","-"],
                          stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            if line.startswith("#tb "):
                spec.append(line.strip())
            if not line.startswith("#") and line.strip():
                frames.append(line.strip())
        need(proc.wait() == 0 and frames, "画面解码失败")
    return spec, pcm.digest(), frames


def compare(before, after, ranges):
    spec, sound, old = hashes(before)
    other, audio, new = hashes(after)
    need(spec == other and len(old) == len(new), "画布、格式、时基、帧数或音轨规格有变")
    need(sound == audio, "解码后音频有变")
    need(all(0 <= a < b <= len(old) for a,b in ranges), "返修区间越界")
    edits = 0
    for i,(x,y) in enumerate(zip(old,new)):
        if x != y:
            need(x.rsplit(",",1)[0] == y.rsplit(",",1)[0], f"第 {i} 帧时间或大小有变")
            need(any(a <= i < b for a,b in ranges), f"第 {i} 帧在返修范围外有变化")
            edits += 1
    print(f"共 {len(old)} 帧，指定范围内变化 {edits} 帧，范围外解码画面相同，音轨状态及解码样本一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--allow", type=int, nargs=2, action="append", default=[])
    args = parser.parse_args()
    try:
        compare(args.before, args.after, args.allow)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, subprocess.CalledProcessError) as exc:
        sys.exit(f"未通过：{exc}")
