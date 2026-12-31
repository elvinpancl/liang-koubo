"""只对齐有明确恒帧率依据的剪映原生导出。原文件只读，全部核对后才交新 MP4。"""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from layers import need, save_new
from media_tools import ffprobe, timestamp_tool


def read_media(path, *, packet_positions=False):
    fields = ("stream=index,codec_type,codec_name,time_base,duration_ts,nb_frames,start_pts,avg_frame_rate,"
              "sample_rate,channels,width,height,sample_aspect_ratio,color_space,color_transfer,color_primaries:"
              "stream_side_data=rotation:packet=stream_index,pts,dts,duration,flags,size,data_hash:packet_side_data")
    if packet_positions:
        fields = fields.replace(",data_hash:", ",data_hash,pos:")
    # Inspect the container clock. A codec parser may substitute an H.264 tick for packet duration.
    data = json.loads(subprocess.check_output([ffprobe(), "-v", "error", "-fflags", "+noparse", "-show_packets", "-show_streams",
        "-show_entries", fields, "-show_data_hash", "sha256", "-of", "json", path]))
    streams = data["streams"]
    need(len(streams)==2 and {x["codec_type"] for x in streams}=={"video","audio"},
         "仅支持单画面和单音轨，请先核实音轨和附加流")
    v, a = sorted(streams, key=lambda x:x["codec_type"]!="video")
    need(v["codec_name"] in ("h264","hevc") and a["codec_name"]=="aac", "请核实原生 H.264/HEVC 和 AAC 导出")
    need(v["start_pts"] == a["start_pts"] == 0, "非零起点，请核对剪映和目标时间线")
    vp, ap = [], []
    for packet in data["packets"]:
        idx = packet.pop("stream_index")
        need(idx in (v["index"],a["index"]) and packet.get("data_hash"), "无法核对逐包数据")
        (vp if idx == v["index"] else ap).append(packet)
    need(len(vp)==int(v["nb_frames"]) and len(ap)==int(a["nb_frames"]) and vp and ap, "实际音画包数与登记不符")
    need(Fraction(a["time_base"]) == Fraction(1,int(a["sample_rate"])) and ap[-1]["duration"]>0,
         "音频时基或尾包不明，先核对编码和填充")
    return v, a, vp, ap


def grid(packets, time_base, fps):
    """Accept rounding in source ticks only. Preserve the display index of each decoded packet."""
    unit = Fraction(time_base)
    step = 1 / (unit * fps)
    need(step >= 1 and packets, "目标帧率超过源时间精度，无法校验")
    order, worst = [], Fraction(0)
    first = packets[0]["dts"]
    half = Fraction(1,2)
    offset = -round(first / step)
    need(offset >= 0 and abs(first+offset*step)<=half, "解码起点无法对应整帧")
    # A muxer may round the starting DTS first, then count from that stored tick.
    # Require one consistent clock for the entire track. A full tick of jitter on
    # an integral frame grid is never a rounding error.
    origins = {-offset * step, Fraction(first)}
    durations = {math.floor(step), math.ceil(step)}
    for i, packet in enumerate(packets):
        n = round(packet["pts"] / step)
        error = abs(packet["pts"] - n*step)
        need(error<=half, f"视频包 {i} 显示时间超出半个源刻度，核对目标帧率或变帧率")
        origin = packet["dts"] - i*step
        origins = {start for start in origins if abs(origin-start) <= half}
        need(origins and
             (not i or packet["dts"]>packets[i-1]["dts"]) and n >= i-offset,
             f"视频包 {i} 解码顺序或重排间隔异常")
        need("D" not in packet["flags"] and packet["duration"] in durations,
             f"视频包 {i} 标记丢弃或时长异常")
        order.append(n)
        worst=max(worst,error)
    need(sorted(order)==list(range(len(order))), "显示序号有空缺或重复，不能靠改时间戳补帧")
    return order, offset, float(worst*unit*1000)


def validate(before, after, fps, order, delay):
    v, a, pictures, audio = before
    out, snd, new, packets = after
    need(len(new)==len(pictures) and Fraction(out["avg_frame_rate"])==fps and
         out["duration_ts"]*Fraction(out["time_base"])==len(new)/fps, "新文件帧数、帧率或总时长不符")
    for key in ("codec_name","width","height","sample_aspect_ratio","color_space","color_transfer",
                "color_primaries","side_data_list"):
        need(v.get(key)==out.get(key), f"视频属性变动 {key}")
    # Physical byte offsets change when the container is rebuilt.
    def audio_data(p):
        return {k: v for k, v in p.items() if k != "pos"}
    need(all(a.get(k)==snd.get(k) for k in ("time_base","duration_ts","sample_rate","channels"))
         and len(audio)==len(packets) and all(audio_data(x)==audio_data(y) for x,y in zip(audio,packets)), "音频包、时间或首尾裁切变化，保留原件")
    tick=Fraction(out["time_base"])
    for i,(src,dst) in enumerate(zip(pictures,new)):
        need(dst["pts"]*tick==order[i]/fps and dst["dts"]*tick==(i-delay)/fps and
             dst["duration"]*tick==1/fps, f"视频包 {i} 时间或显示顺序变化")
        need(all(src[k]==dst[k] for k in ("data_hash","size","flags")), f"视频包 {i} 内容变化")


def packet_hashes(path, media):
    """Hash the original packet bytes per stream on builds without streamhash."""
    result=[]
    file_size=path.stat().st_size
    with path.open("rb") as f:
        for packets in media[2:]:
            digest=hashlib.sha256()
            for p in packets:
                offset, size=int(p["pos"]), int(p["size"])
                need(offset>=0 and 0<size<=file_size-offset, "音画包字节范围无效")
                f.seek(offset)
                block=f.read(size)
                need(len(block)==size and p["data_hash"].lower()=="sha256:"+hashlib.sha256(block).hexdigest(),
                     "逐包字节与探测结果不一致")
                digest.update(block)
            result.append(digest.digest())
    return tuple(result)


def decoded_hash(tool,path):
    """Stream deterministic PCM in a WAV pipe. No full-track audio in memory."""
    cmd=[tool,"-nostdin","-v","error","-xerror","-i",path,"-map","0:a:0","-map_metadata","-1",
         "-c:a","pcm_s32le","-fflags","+bitexact","-flags:a","+bitexact","-f","wav","-"]
    digest=hashlib.sha256()
    size=0
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        for block in iter(lambda: proc.stdout.read(1 << 20),b""):
            size+=len(block)
            digest.update(block)
        need(proc.wait()==0 and size>44, "未取得解码音频校验值")
    return digest.digest()


def hashes(tool,path,media=None):
    if media is not None:
        return packet_hashes(path,media), decoded_hash(tool,path)
    base=[tool,"-nostdin","-v","error","-xerror","-i",path]
    end=["-f","streamhash","-hash","sha256","-"]
    raw=subprocess.check_output([*base,"-map","0:v:0","-map","0:a:0","-c","copy",*end])
    sound=subprocess.check_output([*base,"-map","0:a:0","-c:a","pcm_s32le",*end])
    need(len(raw.splitlines())==2 and sound.strip(), "未取得完整的逐流及音频解码校验值")
    return raw,sound


def rewrap(source, dest, fps, frames=None):
    fps=Fraction(fps)
    source=source.resolve(strict=True)
    need(source.is_file() and dest.parent.is_dir() and dest.suffix.lower()==".mp4"
         and not dest.exists() and not dest.is_symlink(), "需要本机源文件及现有目录中的全新 MP4 路径，不能覆盖")
    need(0<fps<=240, "须按已审时间线给出准确分数帧率")
    tool,prescale,streamhash=timestamp_tool()
    before=read_media(source,packet_positions=not streamhash)
    v, a, pictures, audio=before
    need(frames is None or len(pictures)==frames, "原生帧数与时间线不符")
    order,delay,error=grid(pictures,v["time_base"],fps)
    need(abs(v["duration_ts"]-len(pictures)/(fps*Fraction(v["time_base"])))<=1,
         "原生视频轨尾时刻不符，请先核实帧率")
    num,den=fps.numerator,fps.denominator
    scale=math.lcm(num,int(a["sample_rate"]))
    need(scale<2**31, "电影时基过大，核对原始帧率和采样率")
    # Older setts reads input ticks. With prescale enabled PTS is already in output ticks.
    factor=Fraction(v["time_base"])*fps
    stamp=(f"prescale=1:pts=round(PTS/{den})" if prescale else
           f"pts=round(PTS*{factor.numerator}/{factor.denominator})")
    bsf=(f"setts={stamp}*{den}:dts=(N-{delay})*{den}:"
         f"duration={den}:time_base=1/{num}")
    # Some muxers expand the final, partially used AAC packet to a full frame.
    tail=f"setts=duration=if(eq(N\\,{len(audio)-1})\\,{audio[-1]['duration']}\\,DURATION)"
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".rewrap-") as temp:
        tmp=Path(temp)/"copy.mp4"
        subprocess.run([tool,"-nostdin","-n","-v","error","-xerror","-i",source,"-map","0:v:0","-map","0:a:0",
                        "-c","copy","-bsf:v",bsf,"-bsf:a",tail,"-video_track_timescale",str(num),
                        "-movie_timescale",str(scale),"-movflags","+faststart",tmp],check=True)
        after=read_media(tmp,packet_positions=not streamhash)
        validate(before,after,fps,order,delay)
        need(hashes(tool,source,None if streamhash else before)==hashes(tool,tmp,None if streamhash else after),
             "音画逐流校验或解码音频不一致")
        save_new(tmp,dest)
    return dict(output=str(dest),fps=str(fps),frames=len(pictures),decode_offset_frames=delay,
                max_rounding_ms=round(error,6),audio_packets=len(audio), audio_tail_samples=audio[-1]["duration"],
                verified=["逐包内容与显示顺序","逐流数据","音频时间与首尾裁切","解码音频"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--fps",type=Fraction,required=True,help="同版时间线的实际帧率，例如 60000/1001")
    parser.add_argument("--frames",type=int,help="同版时间线总帧数，含插入段")
    args=parser.parse_args()
    try:
        print(json.dumps(rewrap(args.source,args.output,args.fps,args.frames),ensure_ascii=False))
    except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError) as exc:
        parser.error(f"未交新文件，{exc}")


if __name__=="__main__":
    main()
