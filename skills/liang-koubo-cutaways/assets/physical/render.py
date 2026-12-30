"""单镜渲染。仅编译自己核实的本地场景源码，所有交付路径均须未占用。"""
import argparse
from collections import Counter,defaultdict
import contextlib
from fractions import Fraction
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

sys.dont_write_bytecode=True
from plan import HOME, FF, compile_plan, need, probe, raise_plaques, safe_break
from layers import check_movie, save_new


def compiler(header, folder):
    (folder/"play.hpp").write_text(f'#include "{header}"\n',encoding="utf8")
    exe=folder/"render"
    native=sp.run(["/usr/bin/arch","-arm64","/usr/bin/true"],capture_output=True).returncode==0
    cmd=["clang++","-std=c++17","-O3","-fobjc-arc","-I",str(folder)]
    if native:
        cmd+=["-arch","arm64"]
    for name in ("Foundation","Metal","CoreText","CoreGraphics"):
        cmd+=["-framework",name]
    sp.run(cmd+[HOME/"renderer.mm","-o",exe],check=True)
    return exe


@contextlib.contextmanager
def sources(items,root,rate,total,check):
    pipes=[]
    try:
        for m in items:
            file=(root/m["file"]).resolve(strict=True)
            need(m.get("redacted") is True,"先在原件副本上完成整段遮敏并核对授权")
            track=next(t for t in probe(file) if t["codec_type"]=="video")
            w,h=track["width"],track["height"]
            if any(abs(t.get("rotation",0))%180 for t in track.get("side_data_list",[])):
                w,h=h,w
            scale=min(1,2048/max(w,h))
            w,h=round(w*scale),round(h*scale)
            a,b=m.get("in",0),m.get("out",total)
            need(type(a) is type(b) is int and 0<=a<b<=total and min(w,h)>1,"贴图区间或大小无效")
            video=m["kind"]=="video"
            need(video or m["kind"]=="image","素材种类只能是 image 或 video")
            need(video or track.get("nb_frames","1")=="1","录屏不能借用首帧当图片")
            seek=m.get("start_ms",0)
            need(seek>=0 and (video or seek==0),"素材起点无效")
            m.update(w=w,h=h,fd=-1,video=video)
            m.update({"in":a,"out":b})
            if check:
                continue
            vf=(f"fps={rate}," if video else "")+f"scale={w}:{h}:flags=lanczos"
            cmd=FF+(["-ss",str(seek/1000)] if seek else [])+["-i",file,"-map","0:v:0","-an","-vf",vf,
                  "-frames:v",str(b-a if video else 1),"-f","rawvideo","-pix_fmt","rgba","-"]
            p=sp.Popen(cmd,stdout=sp.PIPE)
            pipes.append(p)
            m["fd"]=p.stdout.fileno()
        yield [p.stdout.fileno() for p in pipes]
        for p in pipes:
            p.stdout.close()
            need(p.wait()==0,"贴图解码失败")
    finally:
        for p in pipes:
            p.stdout.close()
            if p.poll() is None:
                p.terminate()
                p.wait()


def fit_chain(shot,settings,work,exe):
    """按实际机位逐帧试排。每次只改一块放不下又有安全断点的字牌。"""
    labels=settings["labels"]
    slots=shot["slots"]
    words=shot["links"]
    lower=shot.get("lowerSlots",[-1]*len(words))
    config=work/"试排.json"
    for attempt in range(len(words)+1):
        record=work/f"试排{attempt}.tsv"
        config.write_text(json.dumps(dict(settings,shot=shot,check=True,metal=False),allow_nan=False),encoding="utf8")
        result=sp.run([exe,config,record],stdout=sp.DEVNULL,stderr=sp.PIPE,text=True)
        need(result.returncode in (0,1),f'{shot["id"]} 字牌试排失败，{result.stderr.strip()}')
        small={int(field.split(",",1)[0]) for row in record.read_text().splitlines()
               for field in row.split("\t")[4:] if field.split(",")[4]=="small"}
        if not small:
            return result,record
        affected=[i for i,idx in enumerate(slots) if idx in small or lower[i] in small]
        single=[i for i in affected if lower[i]<0]
        choices={i:pair for i in single if (pair:=safe_break(words[i]))}
        if not choices:
            # 共用台宽时，长行会连带压小相邻短句。只用行长排序提示，能否放下看实测字高。
            long_rows=[i for i in affected if any(j>=0 and len(labels[j]["text"])>4
                                                  for j in (slots[i],lower[i]))]
            shared="lowerSlots" in shot or (shot.get("fitChain") and len(words)>=4)
            blocked=(long_rows or single or affected) if shared else affected
            names="、".join(f'第 {i+1} 环「{"／".join(words[i].splitlines())}」' for i in blocked)
            tip="按意思用换行标断点或改短" if any(i in single for i in blocked) else "调整断点或改短，每块最多两行"
            raise ValueError(f'{shot["id"]} 字牌放不下，请优先检查{names}。请{tip}，'
                             r'例如 "需求\n没讲清"。一镜最多 5 环，仍放不下请拆成两镜')
        i=max(choices,key=lambda j:len(words[j])-max(map(len,choices[j])))
        head,tail=choices[i]
        if "lowerSlots" not in shot:
            shot["lowerSlots"]=lower
            raise_plaques(shot)
        idx=slots[i]
        need(len(labels)<(32 if settings["metal"] else 96),"字形贴图数量超限，请按镜头分开渲染")
        labels[idx]=dict(labels[idx],text=head)
        lower[i]=len(labels)
        labels.append(dict(labels[idx],text=tail))


def report(file,shot,settings,stream):
    low, high, band, frames = 1.e6,0,[],0
    required, box = [],None
    counts=Counter()
    trouble=defaultdict(list)
    for row in file.read_text(encoding="utf8").splitlines():
        tick,bottom,bad,*parts=row.split("\t")
        if parts and parts[0].startswith("box:"):
            left,top,right,edge=map(float,parts.pop(0)[4:].split(","))
            if int(tick)==shot["settle"]:
                box=(left,top,right,float(bottom),edge)
        frames+=1
        if int(bad):
            band.append(int(tick))
        if stream:
            annotated=[]
            for item in parts:
                text=settings["labels"][int(item.split(",",1)[0])]["text"]
                annotated.append(item+","+json.dumps(text,ensure_ascii=False))
            stream.write("\t".join([shot["id"],tick,bottom,bad,*annotated])+"\n")
        for p in parts:
            i,px,y0,y1,why,show,side=p.split(",")
            if settings["labels"][int(i)].get("required"):
                required.append(float(px))
            counts[why]+=1
            if why!="ok":
                trouble[(i,why,side)].append((int(tick),float(px)))
            if show=="1":
                low=min(low,float(px))
                high=max(high,float(px))
    text=f"{low:.2f} 至 {high:.2f} px" if high else "无显示的字面"
    if shot.get("media"):
        print("源图与录屏仅核对在 read 中声明的字面，其余请在手机拼图检查")
    print(f'{shot["id"]} 共 {frames} 帧，手机短边 360 字高 {text}，主体压字幕 {len(band)} 帧，字面统计 {dict(counts)}')
    if band:
        print("主体进入字幕带的帧",ranges(band))
    for (i,reason,side),items in trouble.items():
        label=settings["labels"][int(i)]
        state="原样保留" if settings["original"] else "必读，需重排" if label.get("required") else "已略去"
        if reason=="hidden" and not label.get("required"):
            state="随实物遮挡"
        pos=("右" if side=="1" else "左") if "compare" in shot else ""
        print(f'{pos}{state}「{label["text"]}」{reason} 最小 {min(px for _,px in items):.2f} px，帧 {ranges(set(t for t,_ in items))}')
    need(box is not None,"缺少落定帧的构图测量，请核对帧号和渲染器")
    left,top,right,bottom,edge=box
    height=max(0,bottom-max(0,top))/settings["zone"][0]
    ink=f"{min(required):.2f} px" if required else "未声明"
    print(f'{shot["id"]} 落定帧 {shot["settle"]}，主体占字幕带以上 {height:.1%}，'
          f'左留 {left:.2%}、右留 {1-right:.2%}，上下 {top:.1%}～{bottom:.1%}，必读字最小 {ink}')
    issues=[]
    cropped=edge<0 or top<0 or bottom>1
    margin=shot.get("minMargin",0)
    if cropped or edge<margin:
        reason=shot.get("edge_reason","").strip()
        problem="落定时有实物出画" if cropped else f"落定时左右留边不足 {margin:.0%}"
        print(problem+"，"+(reason or "请重排实物或调整机位。特写须写明 edge_reason"))
        if not reason:
            issues.append(problem+"，特写须写明 edge_reason")
    if settings["size"][0]>settings["size"][1] and height<.6:
        reason=shot.get("space_reason","").strip()
        print("提示，落定时主体太小，"+("保留留白，"+reason if reason else "请拉近取景或写明 space_reason"))
        if not reason and "board" not in shot:
            issues.append("主体太小")
    # --original 只供两条固定旧片对照，原字形与字幕位置一并保留。
    if band and not settings["original"]:
        issues.append("主体进入字幕带")
    if not settings["original"] and any(settings["labels"][int(i)].get("required") for i,_,_ in trouble):
        issues.append("必读字过小、遮挡或出画")
    if issues:
        if shot["scene"]=="连锁":
            issues.append("一镜最多 5 环，长句请改短或拆成两镜")
        elif shot["scene"]=="拆层":
            issues.append("一镜最多 4 层，请精简层名或拆成两镜")
        elif shot["scene"]=="翻牌":
            issues.append("请将长算式与结果分镜展示，保留原数值和单位")
        elif "compare" in shot:
            issues.append("请收拢物件或拆成两组，同一组左右保持同一机位")
    return "，".join(issues)


def ranges(indices):
    blocks=[]
    for n in sorted(indices):
        if not blocks or blocks[-1][1]+1<n:
            blocks.append([n,n])
        else:
            blocks[-1][1]=n
    return ",".join(str(a) if a==b else f"{a}–{b}" for a,b in blocks)


def listen(movie,dest,root,info,rate,start,count):
    path=(root/info["file"]).resolve(strict=True)
    need(any(s["codec_type"]=="audio" for s in probe(path)),"指定素材没有原声")
    offset=info.get("start_ms",0)
    duration=float(count/rate)
    gain=info.get("gain",0)
    need(isinstance(gain,(float,int)) and -40<=gain<=12,"音量参数无效")
    cuts=info.get("cuts")
    if cuts:
        need(not offset and all(0<=a<b for a,b in cuts),"音频切点须为原声毫秒，不能重复偏移")
        pos=min(a for a,b in cuts)
        audio=[]
        for i,(a,b) in enumerate(cuts):
            length=(b-a)/1000
            need(length>=.012,"音频段过短")
            audio.append(f"[1:a:0]atrim=start={(a-pos)/1000}:end={(b-pos)/1000},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:d=0.003,afade=t=out:st={length-.003:.6f}:d=0.003[a{i}]")
        audio.append("".join(f"[a{i}]" for i in range(len(cuts)))+f"concat=n={len(cuts)}:v=0:a=1")
        source=";".join(audio)+","
    else:
        pos=offset
        source="[1:a:0]"
    begin=float(start/rate)
    need(pos>=0 and begin>=0,"音频起点不能为负")
    filters=source+f"atrim=start={begin}:duration={duration},asetpts=PTS-STARTPTS,volume={gain}dB," \
                   f"afade=t=in:d=0.005,afade=t=out:st={max(0,duration-.02)}:d=0.02[sound]"
    sp.run(FF+["-i",movie,"-ss",str(pos/1000),"-i",path,"-filter_complex",filters,"-map","0:v:0",
               "-map","[sound]","-c:v","copy","-c:a","aac","-ar","48000","-b:a","192k",
               "-movflags","+faststart",dest],check=True)
    streams=probe(dest)
    voice,=[s for s in streams if s["codec_type"]=="audio"]
    need(abs(float(voice["duration"])-duration)<.025 and abs(float(voice["start_time"]))<.001,
         "原声不足或起点错位，拒绝补静音")


def render(args):
    root,rate,cfg,settings,shots=compile_plan(args)
    board=getattr(args,"board",False)
    silent=getattr(args,"silent",False)
    need(not (silent and args.audio),"静音试镜不读原声，请去掉 --audio")
    if board:
        need(args.backend=="cpu" and not args.original,"分镜抽看请用默认 CPU 和正式版式")
        w,h=cfg["size"]
        settings.update(size=[2*round(270*n/min(w,h)) for n in (w,h)],samples=1)
        need(max(settings["size"])<=8192,"分镜长宽比异常")
    if args.audio:
        cfg.setdefault("audio",{})["file"]=str(args.audio.resolve(strict=True))
    outputs={}
    if not args.check:
        names=cfg["outputs"]
        location=args.out_dir or root
        for key in (("sheet",) if board else ("silent","sheet") if silent else ("silent","preview","sheet")):
            dest=location/names[key]
            need(dest.suffix.lower()==(".jpg" if key=="sheet" else ".mp4"),"输出格式需为 MP4、MP4、JPG")
            outputs[key]=dest
        need(len(set(p.resolve() for p in outputs.values()))==len(outputs),"输出文件不能重名")
        need(len(set(p.parent.resolve() for p in outputs.values()))==1,"请让输出物在同一个交付目录")
    if args.report:
        need(args.report.resolve() not in {v.resolve() for v in outputs.values()}, "报告不能与交付物重名")
    for path in [*outputs.values(),args.report]:
        if path:
            need(not path.exists() and not path.is_symlink(),f"已有文件受保护，请换路径 {path}")
    if "preview" in outputs:
        need(cfg.get("audio",{}).get("file"),"请提供获准的原声。仅试镜可用 --silent")
        (root/cfg["audio"]["file"]).resolve(strict=True)
    w,h=settings["size"]
    total=sum(s["length"] for s in shots)
    picks=[];offset=0
    for s in shots:
        chosen=s.get("stills",[s["length"]//2])
        if args.plan or args.timing:
            chosen=[c["done"] for c in s["cues"]] or [s["length"]//2]
        need(chosen and all(type(f) is int and 0<=f<s["length"] for f in chosen),"拼图帧越界")
        if board:
            chosen=s["board"]=sorted(set(chosen+[s["settle"]]))
        picks.extend(f+offset for f in chosen)
        offset+=s["length"]
    picks=sorted(set(picks))
    folder=None
    if outputs:
        folder=outputs["sheet"].parent
        folder.mkdir(parents=True,exist_ok=True)
    with contextlib.ExitStack() as stack:
        tmp=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix=".scene-",dir=folder)))
        targets={k:tmp/("staged-"+k+v.suffix) for k,v in outputs.items()}
        builds=[]; binaries={}
        for n,s in enumerate(shots):
            work=tmp/str(n);work.mkdir()
            header=s["header"]
            if header not in binaries:
                binaries[header]=compiler(header,work)
            exe=binaries[header]
            measured=None
            if s["scene"]=="连锁" and "source" not in s and not s.get("media"):
                measured=fit_chain(s,settings,work,exe)
            builds.append((s,work,exe,measured))
        log=stack.enter_context(args.report.open("x",encoding="utf8")) if args.report else None
        encoder=None
        if outputs:
            cmd=FF+["-f","rawvideo","-pix_fmt","rgba","-s",f"{w}x{h}","-framerate",str(rate),"-i","-","-an"]
            short_edge="-2:360" if w>h else "360:-2"
            tile=f"scale={short_edge}:flags=lanczos,tile=1x{len(picks)}"
            if board:
                cmd+=["-vf",tile,"-frames:v","1","-q:v","2",targets["sheet"]]
            else:
                cmd+=["-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                      "-c:v","libx264","-preset","veryfast","-crf","15","-threads","5","-colorspace","bt709",
                      "-color_primaries","bt709","-color_trc","bt709","-video_track_timescale",str(rate.numerator),
                      "-movflags","+faststart",targets["silent"]]
            encoder=sp.Popen(cmd,stdin=sp.PIPE)
        start=time.monotonic()
        try:
            failures=[]
            for s,work,exe,measured in builds:
                config=work/"run.json"; record=work/"frames.tsv"
                with sources(s.get("media",[]),root,rate,s["length"],args.check) as fds:
                    opts=dict(settings,shot=s)
                    if "portrait_camera" in s and s["media"][0]["h"]>s["media"][0]["w"]:
                        opts["shot"]=dict(s,camera=s["portrait_camera"])
                    if board:
                        opts["pick"]=s["board"]
                    if args.check and measured:
                        result,record=measured
                    else:
                        config.write_text(json.dumps(opts,allow_nan=False),encoding="utf8")
                        result=sp.run([exe,config,record],pass_fds=fds,stdout=encoder.stdin if encoder else sp.DEVNULL)
                need(result.returncode in (0,1), f'{s["id"]} 渲染器出错，退出码 {result.returncode}')
                problem=report(record,s,settings,log)
                if result.returncode or problem:
                    failures.append(s["id"]+" "+problem)
            need(not failures,f"需重排的镜头 {failures}")
        finally:
            if encoder:
                encoder.stdin.close()
                encoder.wait()
        if not encoder:
            return
        need(encoder.returncode==0,"视频编码失败")
        if board:
            save_new(targets["sheet"],outputs["sheet"])
            print("仅抽看分镜，正式渲染还需全帧核对",outputs["sheet"])
            return
        elapsed=time.monotonic()-start
        print(f"渲染和编码 {total} 帧用时 {elapsed:.2f} 秒，每秒画面 {elapsed/float(total/rate):.2f} 秒")
        movie=targets["silent"]
        check_movie(movie,cfg["size"],rate,total,False)
        if "preview" in targets:
            listen(movie,targets["preview"],root,cfg["audio"],rate,shots[0]["start"],total)
        sel="+".join(f"eq(n,{f})" for f in picks)
        filt=f"select='{sel}',{tile}"
        sp.run(FF+["-i",movie,"-vf",filt,"-frames:v","1","-q:v","2",targets["sheet"]],check=True)
        for k,target in targets.items():
            save_new(target,outputs[k])
            print(outputs[k])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    p.add_argument("--id")
    p.add_argument("--aspect",choices=("9:16","4:3","16:9"),help="按已确认的画幅试排内置镜头")
    sync=p.add_mutually_exclusive_group()
    sync.add_argument("--plan",type=Path,help="第 5 步总方案，按镜头编号读取")
    sync.add_argument("--timing",type=Path,help="motion.py 输出的镜内帧表，可用 - 读标准输入")
    p.add_argument("--audio",type=Path)
    p.add_argument("--out-dir",type=Path)
    how=p.add_mutually_exclusive_group()
    how.add_argument("--silent",action="store_true",help="无原声试镜，只出静音片和拼图")
    how.add_argument("--board",action="store_true",help="只抽选帧生成低精度分镜，不读原声")
    how.add_argument("--check",action="store_true",help="核对每帧构图、字幕带和字高，不出片")
    p.add_argument("--report",type=Path,help="另存一份逐帧文字测量表")
    p.add_argument("--original",action="store_true",help="按原机位和旧字形复现，只用来对照")
    p.add_argument("--backend",choices=("cpu","metal"),default="cpu")
    try:
        render(p.parse_args())
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError,OSError,StopIteration,sp.SubprocessError) as error:
        p.error(str(error))
