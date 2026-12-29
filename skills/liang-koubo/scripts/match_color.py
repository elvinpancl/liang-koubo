"""同人主镜头比色，实拍空镜只看两格原画。选区按左上角 x y 宽 高比例填写。"""
import argparse
from array import array
import json
import math
from pathlib import Path
import re
from statistics import fmean, median
import subprocess as sp
import tempfile

from frame_scan import rect, vision
from layers import FF, PROBE, need

LUMA = (.2126, .7152, .0722)
SIZE = 192
MAIN = (1, 0, 1, 1)  # 矩阵、范围、色域、传递函数。BT.709 有限范围。
LINEAR = (0, 1, 1, 8)

def profile(s, tags, name=""):
    meta = json.dumps([name, tags, s.get("tags"), s.get("side_data_list")], ensure_ascii=False)
    trc, fmt = s.get("color_transfer"), s["pix_fmt"]
    curves = r"(?i)dolby ?vision|dovi|mastering display|(?<![a-z])(?:hdr|hlg|pq|(?:apple|canon|[scvdfn])?[-_ ]?logc?)(?![a-z])"
    need(trc not in ("smpte2084","arib-std-b67","log","log_sqrt","log100","log316") and not re.search(curves,meta),
         "HDR 或 Log 需先按相机曲线还原成 SDR 副本，不能直接匹配")
    space, prim, rng = s.get("color_space"), s.get("color_primaries"), s.get("color_range")
    note = ""
    if not all((trc, space, prim, rng)):
        need(re.fullmatch(r"yuvj?4[024][024]p", fmt), "高位深或非 YUV 的色彩标记不全，先确认 HDR / Log")
        note = "标记不全，缺项按 8 位 SDR BT.709、常规 YUV 范围估计，请先排除未标记 Log"
    ids = {None:1, "bt709":1, "smpte170m":6, "bt470bg":5}
    p = (ids.get(space), {"tv":0,"pc":1,None:int(fmt.startswith("yuvj"))}.get(rng),
         ids.get(prim), {**ids,"iec61966-2-1":13}.get(trc))
    need(None not in p and fmt.startswith("yuv"), "仅支持 SDR 709、601 或 sRGB 的 YUV 视频，先转换宽色域、HDR 或 Log")
    return p, note

def convert(a, b):
    return "zscale=min=%d:rin=%d:pin=%d:tin=%d:m=%d:r=%d:p=%d:t=%d" % (*a, *b)

def curve(encode=False):
    # BT.709 / SMPTE 170M 相机曲线。zscale 直接转线性会按显示光解码，放大暗部差距。
    expr = ("if(lt(val/65535,.018),4.5*val,65535*(1.099*pow(val/65535,.45)-.099))" if encode else
            "if(lt(val/65535,.081),val/4.5,65535*pow((val/65535+.099)/1.099,1/.45))")
    return "format=gbrp16le,lutrgb="+":".join(c+"="+expr.replace(",",r"\,") for c in "rgb")+",format=gbrp16le"

def scene(p, size=""):
    if p[3] not in (1,6):
        return convert(p,LINEAR)+size+",format=gbrp16le"
    vf = convert(p,(0,1,p[2],p[3]))+size+","+curve()
    return vf if p[2]==1 else vf+","+convert((0,1,p[2],8),LINEAR)+",format=gbrp16le"

def faces(path, times):
    with tempfile.TemporaryDirectory(prefix="match-") as d:
        paths = [Path(d)/f"{i}.jpg" for i in range(len(times))]
        for f, t in zip(paths, times):
            sp.run(FF+["-ss",str(t),"-i",path,"-frames:v","1","-vf","scale=540:-2",f],check=True)
        rows = vision(paths, "faces")
    found = []
    for t, row in zip(times, rows):
        if not row.get("faces"): continue
        x,y,w,h = max(row["faces"], key=lambda b:b[2]*b[3])
        found.append((t, rect([x+.2*w, y+.17*h, .6*w, .66*h])))
    if found: return found, "主脸内侧"
    note = "人脸检测不可用" if any(r.get("error") or r.get("faces_error") for r in rows) else "没检出脸"
    return [(t,[0,0,1,1]) for t in times], note+"，暂测全画，有人脸请手选"

def sample(path, t, box, p):
    vf = scene(p,f":w={SIZE}:h={SIZE}")
    raw = sp.check_output(FF+["-ss",str(t),"-i",path,"-map","0:V:0","-frames:v","1","-vf",vf,"-f","rawvideo","-"])
    n = SIZE*SIZE
    need(len(raw)==6*n, "抽帧失败，请把测量段放在镜头内")
    v = array("H",raw)
    x,y,w,h = box
    indices = (i*SIZE+j for i in range(round(y*SIZE),round((y+h)*SIZE))
               for j in range(round(x*SIZE),round((x+w)*SIZE)))
    pixels = [(v[2*n+k]/65535,v[k]/65535,v[n+k]/65535) for k in indices]
    need(len(pixels)>=16, "测量区太小")
    pixels.sort(key=luma)
    edge = len(pixels)//12
    return pixels[edge:-edge]

def luma(c):
    return .2126*c[0]+.7152*c[1]+.0722*c[2]

def measure(path, span, box, compare=True):
    need(path.is_file() and PROBE, "请提供本地视频、可用的 ffmpeg 和 ffprobe")
    data = json.loads(sp.check_output([PROBE,"-v","error","-select_streams","V:0","-show_streams","-show_format","-of","json",path]))
    need(data["streams"], "没有视频轨")
    s = data["streams"][0]
    p,note = profile(s,data["format"].get("tags"),path.name)
    duration = float(s.get("duration") or data["format"]["duration"])
    a,b = span or (0,duration)
    need(0<=a<b<=duration+.0001, "起止秒超出镜头")
    if not compare:
        return dict(path=path,time=(a+b)/2,profile=p,note=note,region="原画")
    times = [a+q*(b-a) for q in (.2,.5,.8)]
    boxes,region = ([(t,rect(box)) for t in times],"手选区域") if box else faces(path,times)
    frames = [sample(path,t,r,p) for t,r in boxes]
    means = [tuple(map(fmean,zip(*f))) for f in frames]
    rgb = tuple(map(median,zip(*means)))
    need(.001<luma(rgb)<.985, "几乎全黑或全白，请重选区域或在剪映里手调")
    return dict(path=path,time=boxes[len(boxes)//2][0],profile=p,fmt=s["pix_fmt"].replace("yuvj","yuv"),note=note,region=region,frames=frames,rgb=rgb)

def chroma(clip, gains=(1,1,1)):
    # 在线性光中以亮度归一化的色差幅度。暗部给分母设下限，避免把噪声当颜色。
    def strength(rgb):
        r,g,b = (x*k for x,k in zip(rgb,gains))
        return (max(r,g,b)-min(r,g,b))/max(.002,luma((r,g,b)))
    return median(fmean(map(strength,f)) for f in clip["frames"])

def close_enough(ev, br, sat):
    return all(abs(x)<=limit+1e-12 for x,limit in zip((ev,br,sat),(.42,.085,.125)))

def suggest(ref, clip):
    a,b = ref["rgb"],clip["rgb"]
    ev = math.log2(luma(b)/luma(a))
    def blue(c): return max(c[2],.001)/max(c[0],.001)
    ratio = blue(b)/blue(a)
    cast = math.log2(ratio)
    clamp = lambda v,limit:max(-limit,min(limit,v))
    k = 2**(clamp(cast,.30)/2) if abs(ratio-1)>.085 else 1
    tint = (k,1,1/k)
    # 报告两段原样的差。冷暖修正也会改变饱和度，滤镜只补修过冷暖后还差的部分。
    u,v = chroma(ref),chroma(clip,tint)
    sat = (chroma(clip)-u)/max(u,.06)
    remaining = (v-u)/max(u,.06)
    bad = abs(ev)>.75 or abs(cast)>.40 or abs(remaining)>.42
    stops = "半档" if abs(abs(ev)-.5)<.025 else f" {abs(ev):.2f} 档"
    phrase = "这段比主镜头"+("亮" if ev>0 else "暗")+stops if abs(ev)>.06 else "这段和主镜头明暗接近"
    if k!=1: phrase += "，偏蓝" if cast>0 else "，偏暖"
    if abs(sat)>.125: phrase += "，颜色偏浓" if sat>0 else "，颜色偏淡"
    vf = "null"
    if close_enough(ev,ratio-1,sat):
        phrase = "两段接近，不用调"
    elif bad:
        phrase += "，差得多，建议在剪映里手调"
    else:
        # 在同一线性 RGB 空间限幅。色温修正保持亮度，饱和度沿灰轴等比伸缩。
        gain = 2**(-clamp(ev,.60))*luma(b)/luma(tuple(x*y for x,y in zip(b,tint)))
        s = 1+clamp((u-v)/max(v,.06),.16)
        gain = min(gain,1.999/(max(s,1)*max(tint)))  # 兼容旧版 colorchannelmixer 的系数范围
        coeff = [f"{r}{c}={(s*(i==j)+(1-s)*LUMA[j])*gain*tint[j]:.7f}"
                 for i,r in enumerate("rgb") for j,c in enumerate("rgb")]
        vf = ",".join([scene(clip["profile"]),"colorchannelmixer="+":".join(coeff),
                       curve(True),convert((0,1,1,1),MAIN),"format="+clip["fmt"]])
    tags = "-color_range tv -colorspace bt709 -color_trc bt709 -color_primaries bt709"
    return dict(summary=phrase,ev=round(ev,4),blue_red_pct=round(100*(ratio-1),2),color_args=tags.split() if vf!="null" else [],
                saturation_pct=round(sat*100,2),replace=False,manual=bad,filter=vf)

def preview(ref, clip, result, out):
    # 原样和建议在同一路解码后分流，右图实际应用所报滤镜。统一到 sRGB 预览。
    vf = result.get("filter")
    def pane(p,name):
        return (convert(p,(0,1,1,13))+",format=gbrp16le,scale=540:960:force_original_aspect_ratio=decrease,"
                "format=rgb24,setsar=1,pad=540:1024:(ow-iw)/2:(oh-ih+64)/2:color=0x123439,"
                f"drawtext=fontfile=/System/Library/Fonts/STHeiti Medium.ttc:text={name}:fontcolor=white:fontsize=30:x=(w-tw)/2:y=17")
    graph = f"[0:V:0]{pane(ref['profile'],'主镜头')}[a];[1:V:0]"
    if vf is None:
        graph += pane(clip["profile"],"空镜原样")+"[b];[a][b]hstack=2,format=yuvj444p"
    else:
        after = "请在剪映里手调" if result["manual"] else ("不用调" if vf=="null" else "调后试看")
        graph += (f"split[x][y];[x]{pane(clip['profile'],'原样')}[b];[y]{vf},{pane(clip['profile'] if vf=='null' else MAIN,after)}[c];"
                  "[a][b][c]hstack=3,format=yuvj444p")
    inputs = [word for s in (ref,clip) for word in ("-ss",str(s["time"]),"-i",s["path"])]
    img = sp.check_output(FF+inputs+["-filter_complex",graph,"-frames:v","1","-an","-q:v","2","-c:v","mjpeg","-f","image2pipe","-"])
    need(img.startswith(b"\xff\xd8") and img.endswith(b"\xff\xd9"), "同帧对照生成失败")
    with out.open("xb") as f:
        f.write(img)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__,epilog="排除未标记的 Log，漏检时手选脸部。只预览，不写回素材。")
    cli.add_argument("--mode",choices=("main","cutaway"),default="main",help="main 比同人主镜头，cutaway 只并排看空镜")
    for name,label in (("main","主镜头"),("target","待比较镜头")):
        cli.add_argument(name,type=Path,help=label)
    for name,roi,label in (("--ref","--ref-roi","主镜头"),("--clip","--roi","待比较镜头")):
        cli.add_argument(name,nargs=2,type=float,metavar=("起秒","止秒"),help=label)
        cli.add_argument(roi,nargs=4,type=float,help=label+"测量区")
    cli.add_argument("--out",type=Path,required=True,help="新建对照图.jpg")
    cli.add_argument("--json",action="store_true")
    args=cli.parse_args()
    try:
        need(args.out.suffix.lower() in (".jpg",".jpeg") and not args.out.exists() and not args.out.is_symlink(),"请指定新的 JPG 路径")
        compare=args.mode=="main"
        ref=measure(args.main.resolve(),args.ref,args.ref_roi,compare)
        clip=measure(args.target.resolve(),args.clip,args.roi,compare)
        result=suggest(ref,clip) if compare else {}
        if compare and any("人脸检测不可用" in s["region"] for s in (ref,clip)):
            result["summary"]="含全画估计，有人脸先圈脸复测。"+result["summary"]
        preview(ref,clip,result,args.out)
        result.update(mode=args.mode,out=str(args.out))
        result["regions"]=[f'{s["region"]} {s["time"]:.3f} 秒' for s in (ref,clip)]
        result["notes"]=list(dict.fromkeys(s["note"] for s in (ref,clip) if s["note"]))
        if args.json: print(json.dumps(result,ensure_ascii=False))
        else:
            if compare:
                print(result["summary"]+"。",f"亮度 {result['ev']:+.2f} 档，蓝红比 {result['blue_red_pct']:+.1f}%，相对饱和度 {result['saturation_pct']:+.1f}%。")
                if result["filter"]!="null": print("仅供副本试看 -vf '"+result["filter"]+"'",*result["color_args"])
            print(*result["regions"],*result["notes"],args.out)
    except (ValueError,KeyError,OSError,sp.SubprocessError) as e:
        cli.error(str(e))
