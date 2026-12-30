"""离屏渲染可选的硬件分层镜头，保持现有片段起止帧和口播锚点。"""
import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "liang-koubo/scripts"))
import layers
import motion


def load_timing(args):
    if args.plan:
        plan = json.loads(args.plan.read_bytes())
        part, = [p for p in plan["parts"] if p["id"] == args.id]
        layers.need(plan["stage"] == "cutaways" and part["kind"] == "shot" and "recipe" not in part,
                    "仅适用外部全屏镜头，不叠加分层配方")
        layers.interval(part, plan["frames"])
        data = motion.timing(plan, part, args.plan.resolve().parent)
    else:
        data = json.load(sys.stdin) if args.timing == "-" else json.loads(Path(args.timing).read_bytes())
    w, h = data["size"]
    start, length = data["start"], data["length"]
    fps, cues = Fraction(str(data["fps"])), data["cues"]
    layers.need(all(type(v) is int and 32 <= v <= 8192 and v%2 == 0 for v in (w,h))
                and 0 < fps <= 240 and type(start) is int and start >= 0 and type(length) is int and length > 0,
                "检查偶数宽高、帧率和镜头区间")
    layers.need(isinstance(cues,list) and len(cues) in (3,4), "按基板、芯片模组、散热器排序，合拢可选")
    last = -1
    for cue in cues:
        a, b = cue["show"], cue["done"]
        layers.need(type(a) is int and type(b) is int and last < a <= b < length
                    and isinstance(cue["label"],str) and cue["label"].strip(), "镜内动作重叠、越界或缺名称")
        last = b
    return w, h, fps, start, length, cues


def progress(frame, cue):
    return min(1, max(0, (frame-cue["show"]+1)/(cue["done"]-cue["show"]+1)))


def render(args):
    w, h, fps, start, length, cues = load_timing(args)
    out, single = args.out, args.frame is not None
    layers.need(out.suffix.lower() == (".png" if single else ".mp4"), "单帧用 PNG，整镜用 MP4")
    layers.need(out.parent.is_dir() and not out.exists() and not out.is_symlink(), "请提供已有目录下的新文件名")
    if args.width is not None:
        layers.need(single and 32 <= args.width <= w, "仅单帧检查可缩小宽度")
        w, h = args.width, round(h*args.width/w)
        layers.need(h>=16, "单帧高度过小")
    if single:
        layers.need(start <= args.frame < start+length, "预览帧须为本镜头内的全片绝对帧")
    args.work.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.work) as tmp:
        exe = Path(tmp).resolve()/"trace"
        subprocess.run([os.getenv("CXX","clang++"), "-std=c++17", "-O3", "-pthread",
                        str(HERE/"module.cpp"), "-o", str(exe)], check=True)
        file = exe.parent/("frame.png" if single else "shot.mp4")
        cmd = layers.FF + ["-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-framerate",str(fps),"-i","-","-an"]
        if single:
            cmd += ["-frames:v","1"]
        else:
            cmd += ["-vf","scale=out_color_matrix=bt709", "-c:v","libx264","-crf","14","-pix_fmt","yuv420p",
                    "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
                    "-video_track_timescale",str(fps.numerator)]
        with subprocess.Popen(cmd+[str(file)], stdin=subprocess.PIPE) as enc:
            try:
                for i in [args.frame-start] if single else range(length):
                    first, die, sink, close = ([progress(i,c) for c in cues]+[0])[:4]
                    params = [w,h,args.samples,die,sink,close,i/max(1,length-1),first]
                    subprocess.run([str(exe), *map(str,params)], stdout=enc.stdin, check=True)
                    if not single and (i+1)%max(1,math.ceil(fps)) == 0:
                        print(f"已渲染 {i+1}/{length} 帧", file=sys.stderr)
            finally:
                enc.stdin.close()
        layers.need(not enc.returncode and file.is_file(), "编码失败")
        if not single:
            layers.check_movie(file,[w,h],fps,length,False)
            subprocess.run(layers.FF+["-i",str(file),"-f","null","-"], check=True)
        # Same-volume hard link publishes only a completed asset, without clobbering old drafts.
        layers.save_new(file,out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", type=Path)
    source.add_argument("--timing", help="motion.py 输出文件，或 - 从标准输入读取")
    ap.add_argument("--id", help="方案内镜头编号")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--work", type=Path, default=Path("制作过程/临时"))
    ap.add_argument("--frame", type=int, help="单帧预览，全片零起始绝对帧")
    ap.add_argument("--width", type=int, help="仅用于单帧预览")
    ap.add_argument("--samples", type=int, choices=[1,4,9,16,25,36,49,64], default=16)
    args = ap.parse_args()
    if bool(args.plan) != bool(args.id):
        ap.error("仅 --plan 需要同时指定 --id")
    try:
        render(args)
    except (ValueError, KeyError, OSError, TypeError, ArithmeticError, subprocess.SubprocessError) as e:
        ap.error(str(e))
