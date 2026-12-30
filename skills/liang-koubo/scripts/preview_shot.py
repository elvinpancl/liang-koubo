"""只把已核分段和同版主轨在真实时码合成，保留切入和切出，供本步内部试看。"""
import argparse
from fractions import Fraction
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from layers import FF, need, probe, read, canvas_matches, save_new


def preview(plan_path,key,source,out,context):
    base = plan_path.resolve().parent
    plan = read(plan_path)
    need(out.suffix.lower()==".mp4" and not out.exists() and not out.is_symlink(),"请使用新 MP4 预览路径")
    need(0<=context<=10,"请用 0 至 10 秒上下文")
    source = source.resolve(strict=True)
    need(source in [(base/x).resolve() for x in plan["basis"]],"主轨未列入本步依据，不能混用版本")
    verify = [sys.executable,"-B",Path(__file__).with_name("layers.py"),plan_path,"verify","--id",key]
    subprocess.run(verify,check=True,stdout=subprocess.DEVNULL)
    part, = [p for p in plan["parts"] if p["id"]==key]
    asset=base / part["output" if plan["stage"]=="overlay" else "asset"]
    fps=Fraction(str(plan["fps"]))
    streams=probe(source)
    video, = [s for s in streams if s["codec_type"]=="video"]
    audio, = [s for s in streams if s["codec_type"]=="audio"]
    need(canvas_matches(video,plan["size"]) and int(video["nb_frames"])==plan["frames"]
         and Fraction(video["avg_frame_rate"])==Fraction(video["r_frame_rate"])==fps
         and all(abs(float(s["start_time"]))<.001 for s in (video,audio)),"需同版恒定帧率、同尺寸、已转正的方形像素、零起点音画")
    pad = math.ceil(fps*Fraction(str(context)))
    a,b=part["a"],part["b"]
    start,end=max(0,a-pad),min(plan["frames"],b+pad)
    lo,hi=float(start/fps),float(end/fps)
    # Old overlay filters count events on each input. Trim before composition so
    # the layer cannot reappear on a second clock, even at fractional frame rates.
    sections=[(x,y) for x,y in [(start,a),(a,b),(b,end)] if x<y]
    filters=[]
    for i,(x,y) in enumerate(sections):
        cut=f"[0:v]trim=start_frame={x}:end_frame={y},setpts=PTS-STARTPTS"
        if x==a:
            cut+="[base];[1:v]setpts=PTS-STARTPTS[layer];[base][layer]overlay=shortest=1"
        filters.append(cut+f"[part{i}]")
    filters.append("".join(f"[part{i}]" for i in range(len(sections)))+
                   f"concat=n={len(sections)}:v=1:a=0[v]")
    filters.append(f"[0:a]atrim=start={lo:.9f}:end={hi:.9f},asetpts=PTS-STARTPTS[s]")
    filters=";".join(filters)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        target=Path(temp)/"review.mp4"
        subprocess.run(FF+["-i",str(source),"-i",str(asset),"-filter_complex",filters,
                            "-map","[v]","-map","[s]","-r",str(fps),"-c:v","libx264","-crf","17","-pix_fmt","yuv420p",
                            "-video_track_timescale",str(fps.numerator),"-c:a","aac","-b:a","192k",
                            "-movflags","+faststart",str(target)],check=True)
        streams=probe(target)
        v,=[s for s in streams if s["codec_type"]=="video"]
        s,=[s for s in streams if s["codec_type"]=="audio"]
        need(canvas_matches(v,plan["size"]) and int(v["nb_frames"])==end-start and Fraction(v["avg_frame_rate"])==fps
             and abs(float(s["duration"])-(hi-lo))<.05, "试看音画长度异常")
        need(read(plan_path)==plan, "方案已变动")
        subprocess.run(verify,check=True,stdout=subprocess.DEVNULL)
        save_new(target,out)
    print(f"单镜模拟，主轨 [{start},{end})，本镜 [{a},{b})。全屏画面会覆盖主轨中已有的字，另查剪映实际层序。")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan",type=Path)
    cli.add_argument("--id",required=True)
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--context",type=float,default=1)
    a=cli.parse_args()
    try:
        preview(a.plan,a.id,a.source,a.out,a.context)
    except (OSError,KeyError,IndexError,TypeError,ValueError,ArithmeticError,subprocess.SubprocessError) as e:
        cli.error(str(e))
