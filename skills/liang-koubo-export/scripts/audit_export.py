"""核验一条实际导出。读取已有轨道，不创建草稿、修改成片、补做其他步骤或登记签核。"""
import argparse
from fractions import Fraction
from html import escape
import json
import math
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT/"liang-koubo/scripts"
sys.path.insert(0,str(TOOLS))
from layers import FF, need, probe, read
from check_timeline import main_points, inserted_timeline
import canvas
import motion
import pauses


def privacy_runs(hits, times):
    """按整帧取样顺序分段。同一时刻能有多类，某类中断后重新报。"""
    times = sorted(set(times))
    previous = dict(zip(times[1:],times))
    runs, last = [], {}
    for ms,kind in sorted(hits):
        prev = last.get(kind)
        if prev and previous.get(ms) == prev[1]:
            prev[1] = ms
        else:
            last[kind] = [ms,ms,kind]
            runs.append(last[kind])
    return runs


def sample_size(size):
    w,h = size
    return round(w*72/min(w,h)),round(h*72/min(w,h))


def small_frames(path, shape):
    """完整解码，逐帧保留低分辨率亮度用于筛查。"""
    w,h = shape
    cmd = FF+["-i",str(path),"-map","0:v:0","-an","-vsync","0","-vf",f"scale={w}:{h}",
              "-pix_fmt","gray","-f","rawvideo","-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while block := proc.stdout.read(w*h):
                need(len(block)==w*h, "画面帧不完整")
                yield block
            need(proc.wait()==0, f"画面解码失败 {path.name}")
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()


def legacy_cutaways(project, timeline, item, fps):
    """旧工程的空镜按条目分组，帧号沿用剪辑时间线，不能直接当成成片帧号。"""
    file = project/"制作过程/解释性空镜/画面时间线.json"
    if not file.is_file():
        return None
    try:
        groups = read(file)
        if not isinstance(groups,list) or len(groups) != len(timeline["items"]):
            return None
        length = timeline["items"][item-1]["frames"]
        factor = fps/Fraction(str(timeline["fps"]))
        spans = []
        for shot in groups[item-1]:
            a,b = shot["a"],shot["b"]
            if type(a) is not int or type(b) is not int or not 0 <= a < b <= length:
                return None
            spans.append((round(a*factor), round(b*factor)))
        return spans or None
    except (OSError,ValueError,KeyError,TypeError,IndexError,ArithmeticError):
        return None


def report_cadence(runs, fps, cutaways, warn, summary):
    """从交替重复区间里扣掉实拍和动画。没有分轨依据就只列时间，不能凭一张人脸认主讲。"""
    notes = []
    for start,end in runs:
        cursor = start
        main = []
        for a,b in sorted(cutaways or []):
            if b <= cursor or a >= end:
                continue
            if a > cursor:
                main.append((cursor,a))
            cursor = min(end,b)
        if cursor < end:
            main.append((cursor,end))
        hits = [(a,b) for a,b in main if cutaways is not None and 59 <= fps <= 61 and b-a >= fps]
        for a,b in hits:
            warn(a, f"主讲轨连续交替重复帧至第 {b-1} 帧，持续 {float((b-a)/fps):.2f} 秒，核对是否降成 30 帧")
        cursor = start
        for a,b in hits+[(end,end)]:
            if cursor < a:
                notes.append(f"{float(cursor/fps):.2f} 至 {float(a/fps):.2f} 秒（{float((a-cursor)/fps):.2f} 秒）")
            cursor = b
    if notes:
        source = "缺分轨依据" if cutaways is None else "素材或短暂交替"
        summary.append(f"交替重复帧（{source}）" + "、".join(notes))


def picture(path, fps, compare, warn, peaks, summary, *, cutaways=None, band=None, shape=(72,128)):
    # 慢动作和停留只计数。卡顿要和同一张参考帧比较，不能靠相邻帧累积推断。
    before, count, same, alternating = None, 0, False, 0
    black, hold, freeze, anchor = None, None, None, None
    holds, runs = [], []
    lo,hi = band or (.70,.84)
    need(0<=lo<hi<=1,"字幕带范围无效")
    w,h = shape
    top,bottom = w*math.floor(h*lo),w*math.ceil(h*hi)
    strip_anchor = motion_start = last_change = None

    def cadence(end):
        # 相邻两段帧差才能判交替，第一组从两个比较之前算起。
        if alternating and alternating+2 >= fps:
            runs.append((end-alternating-2,end))

    def finish(at, end):
        if at is None or end-at < 2*fps:
            return
        levels = peaks[round(at*100/fps):round(end*100/fps)]
        if levels and sum(p >= 460 for p in levels) >= .2*len(levels):
            warn(at, f"疑似卡顿至第 {end-1} 帧，画面不动 {float((end-at)/fps):.2f} 秒，音轨仍活跃")

    def still(at, end):
        if at is not None and end-at >= Fraction(13,10)*fps:
            holds.append(end-at)

    for n, frame in enumerate(small_frames(path, shape)):
        count += 1
        dark = sum(frame)<len(frame)*9 and sum(x<16 for x in frame)>len(frame)*.95
        if dark and black is None:
            black = n
        if not dark and black is not None:
            warn(black, f"黑场至第 {n-1} 帧")
            black = None
        # 只在判卡顿时分开看字幕带。旧字消失再出新字可以连跳两帧。
        # 黑场、交替降帧和近静帧仍按整帧计算。
        view,strip = frame[:top]+frame[bottom:],frame[top:bottom]
        if dark or anchor is None or not frozen(anchor,view):
            finish(freeze,n)
            anchor,freeze = (None,None) if dark else (view,n)
            strip_anchor,motion_start,last_change = strip,None,None
        elif not frozen(strip_anchor,strip):
            # 与上一次显著变化比，慢手势的微小位移也能累积。一次换字不打断计时。
            if last_change is None or n-last_change > max(2,fps/5):
                motion_start = n
            elif n-motion_start >= max(2,fps/15):
                finish(freeze,motion_start)
                anchor,freeze = view,n
            strip_anchor,last_change = strip,n
        if before is not None:
            static = before == frame or sum(abs(x-y) for x,y in zip(frame[::8],before[::8])) < len(frame[::8])*.32
            if static and not dark:
                if hold is None:
                    hold = n-1
            else:
                still(hold,n)
                hold = None
            if n>1 and static!=same:
                alternating += 1
            else:
                cadence(n)
                alternating = 0
            same = static
        if n in compare:
            label, expected = compare[n]
            # 避开常见的顶部贴片与底部字幕区域，缩放和转场仍可能造成差异。
            middle = slice(w*round(h*.1875),w*round(h*(.6875 if w<h else .82)))
            diffs = [abs(x-y) for x,y in zip(frame[middle],expected[middle])]
            if sum(diffs)/len(diffs)>17 or sum(d>40 for d in diffs)>len(diffs)*.10:
                warn(n, f"{label} 与登记空镜中央画面差异大，检查是否缺段、错位或被遮挡")
        before = frame
    if black is not None:
        warn(black, f"黑场至第 {count-1} 帧")
    cadence(count)
    report_cadence(runs,fps,cutaways,warn,summary)
    still(hold,count)
    finish(freeze,count)
    if holds:
        summary.append(f"近静帧 {len(holds)} 处，最长 {float(max(holds)/fps):.2f} 秒")
    need(count and all(i<count for i in compare), "成片为空或空镜采样超出片尾")
    return count


def frozen(anchor, frame):
    """只容忍压缩抖动。局部字形或人物有实际变化时重新起算。"""
    if anchor == frame:
        return True
    # 两套编码器在定帧首尾都有一两级灰度抖动，更大的变化沿用原限值。
    delta, budget = 0, len(frame)*.16
    for a,b in zip(anchor,frame):
        diff = abs(a-b)
        delta += diff
        if diff>2:
            budget = len(frame)*.10
        if diff > 4 or delta > budget:
            return False
    return True


def job(tool, *args, diagnostics=False):
    result = subprocess.run([sys.executable,"-B",tool,*args], capture_output=True, text=True)
    if not diagnostics:
        if result.returncode:
            raise ValueError(result.stderr.strip() or result.stdout.strip() or f"{tool.name} 未完成")
        return result.stdout
    # 未捕获异常也会返回 1。只有能读回完整报告、且确有疑点时才认作检查完成。
    try:
        data = json.loads(result.stdout)
    except ValueError:
        raise ValueError(result.stderr.strip() or f"{tool.name} 没有返回有效报告") from None
    need(isinstance(data,dict) and isinstance(data.get("issues"),list), f"{tool.name} 报告不完整")
    if (data.get("errors") or result.returncode not in (0,1) or
            (result.returncode == 1 and not data["issues"])):
        raise ValueError(result.stderr.strip() or "，".join(data.get("errors",[])) or
                         f"{tool.name} 返回码与报告不符（{result.returncode}）")
    for point in data["issues"]:
        need(isinstance(point,dict) and isinstance(point.get("issue"),str) and
             type(point.get("at_ms")) in (int,float) and math.isfinite(point["at_ms"]) and
             point["at_ms"] >= 0, f"{tool.name} 疑点位置或说明无效")
    return data


def plans(paths, spec, fps, warn, report, overlay_cues=None):
    compare, spans, times = {}, {}, []
    for file in [*paths, *([overlay_cues] if overlay_cues else [])]:
        custom = file is overlay_cues
        file=file.resolve(strict=True)
        raw = file.read_bytes()
        plan = json.loads(raw)
        stage = plan["stage"]
        need(stage not in spans, f"{stage} 方案重复")
        need(Fraction(str(plan["fps"]))==fps and plan["size"]==spec["size"]
             and plan["frames"]==spec["frames"], "方案与成片画幅、总帧数或时基不符，先映射到交付时基")
        if custom:
            need(stage == "overlay" and plan["parts"] and not file.with_suffix(".stamps.json").exists(),
                 "自定义花字仅接受未登记的贴片时间表，已登记的方案请用 --plan 核验")
            report["unchecked"].append("自定义花字仅核对时序和同屏冲突，须对照实画与透明轨核查显示和引用")
        else:
            job(TOOLS/"layers.py",file,"verify")
        need(raw == file.read_bytes(), "核验期间方案已更新")
        words = motion.words_for(plan,file.parent)
        spans[stage] = plan["parts"]
        for p in plan["parts"]:
            key, a,b = p["id"],p["a"],p["b"]
            need(type(a) is type(b) is int and 0 <= a < b <= spec["frames"], f"{key} 片段越界")
            cues = motion.resolve(plan,p,words)
            samples = {(a+b-1)//2}
            if "dense" in p:
                need(type(p["dense"]) is int and a <= p["dense"] < b, f"{key} 最密帧越界")
                samples.add(p["dense"])
                times.append((p["dense"],f"{key} 最密帧"))
            times.append((a,f"{key} 入场 · {p['content']}"))
            times.append((b-1, f"{key} 退场"))
            for c in cues:
                samples.add(c["done"])
                times.append((c["show"],f"{key}「{c['quote']}」开始显示「{c['label']}」"))
                times.append((c["done"],f"{key}「{c['label']}」落定"))
            if stage=="cutaways":
                for n,frame in enumerate(small_frames(file.parent/p["asset"],sample_size(spec["size"])),a):
                    if n in samples:
                        compare[n] = (key,frame)
                need(samples <= compare.keys(),f"{key} 对照帧缺失")
    for top in spans.get("overlay", []):
        for shot in spans.get("cutaways", []):
            at = max(top["a"],shot["a"])
            if at < min(top["b"],shot["b"]):
                warn(at, f"{top['id']} 与 {shot['id']} 同屏，复看挡字、重复强调和剧透")
    for stage,desc in (("overlay","贴片"),("cutaways","实拍与动画")):
        if stage not in spans:
            report["unchecked"].append(f"未提供{desc}方案，不推断是否使用或已通过")
    report["points"]=[dict(frame=n,label=s) for n,s in sorted(times)]
    report["compared_frames"]=len(compare)
    shots = [(s["a"],s["b"]) for s in spans["cutaways"]] if "cutaways" in spans else None
    return compare, shots


def audit(a):
    path=a.movie.resolve(strict=True)
    streams=probe(path)
    video, = [s for s in streams if s["codec_type"]=="video"]
    audio, = [s for s in streams if s["codec_type"]=="audio"]
    fps=Fraction(video["avg_frame_rate"])
    need(0<fps<=240 and fps==Fraction(video["r_frame_rate"]), "需恒定帧率并核对实际时基")
    need(all(abs(float(s["start_time"]))<.001 for s in (video,audio)),"导出起点非零，先确认音画同步")
    need(not int(video.get("tags",{}).get("rotate",0))%360 and not any(
         int(s.get("rotation",0))%360 for s in video.get("side_data_list",[])), "导出含旋转标记，先核对实际方向")
    meta = dict(fps=str(fps),frames=int(video["nb_frames"]),size=[video["width"],video["height"]],
                video=video["codec_name"],audio=audio["codec_name"],channels=audio["channels"],
                sample_rate=int(audio["sample_rate"]),color=video.get("color_space","未标"))
    report=dict(movie=str(path),media=meta,issues=[],unchecked=[],errors=[],summary=[])
    def warn(frame,msg):
        report["issues"].append(dict(frame=frame,at_ms=round(frame*1000/fps),issue=msg))
    target = a.size
    shifts = []
    if video.get("sample_aspect_ratio") not in (None,"1:1","0:1","N/A"):
        warn(0,"成片像素非正方形，核对实际显示比例")
    if meta["channels"] < 2 or meta["sample_rate"] < 44100:
        warn(0,"导出为单声道或采样率低于 44.1 kHz")
    if (meta["video"],meta["audio"],meta["color"])!=("h264","aac","bt709"):
        warn(0,"检查编码与色彩标记是否符合本条要求")
    if a.project:
        timeline=read(a.project/"制作过程/当前剪辑时间线.json")
        need(1<=a.item<=len(timeline["items"]),"时间线编号越界")
        entry = timeline["items"][a.item-1]
        if canvas.item_aspect(entry):
            if target and target != entry["size"]:
                warn(0, f"指定尺寸 {target} 和本条时间线 {entry['size']} 不符")
            target = target or entry["size"]
        total = entry["frames"]
        if a.edit_map:
            total, shifts = inserted_timeline(a.edit_map, timeline, a.item)
            need(Fraction(str(timeline["fps"])) == fps and total == meta["frames"],
                 "插入段映射须与交付同帧率、同帧数")
            report["summary"].append(f"保留原主轨，另插 {len(shifts)} 段，共 {total-entry['frames']} 帧")
        expected = total / Fraction(str(timeline["fps"]))
        if abs(round(expected*fps)-meta["frames"])>0:
            warn(0,"总帧数与时间线折算结果不一致")
        if not a.fps and fps!=Fraction(str(timeline["fps"])):
            warn(0,"导出帧率与索引时基不同，需对照拍摄规格")
    elif not a.fps:
        report["unchecked"].append("没有提供拍摄帧率或时间线")
    if a.fps and fps!=a.fps:
        warn(0,"导出帧率与指定帧率不符")
    if not target:
        report["unchecked"].append("未提供交付宽高或带画幅的时间线，未核对目标尺寸")
    elif meta["size"] != target:
        warn(0,f"实际尺寸 {meta['size']} 和目标 {target} 不符")
    try:
        ratio = canvas.aspect_of(meta["size"])
    except ValueError as exc:
        warn(0,str(exc))
        ratio = None
    meta["aspect"] = ratio
    zone = a.zone or canvas.ZONES.get(ratio, (.60,.90))
    try:
        refs,shots=plans(a.plan,meta,fps,warn,report,a.overlay_cues)
        if a.main_only:
            need(not shots, "仅主讲与已登记空镜冲突")
            shots=[]
        elif shots is None and a.project and not shifts and round(expected*fps) == meta["frames"]:
            shots=legacy_cutaways(a.project,timeline,a.item,fps)
    except (OSError,ValueError,TypeError,KeyError,IndexError,ArithmeticError) as e:
        report["errors"].append(f"画面版本及跨轨检查未完成，{e}")
        refs,shots={},None
    # 单独核对主轨位置，某一层的记录有误时仍保留其他层的检查结果。
    if a.project and "main_points" in entry:
        if round(expected*fps) != meta["frames"]:
            report["unchecked"].append("时长与第 2 步不符，未沿用主轨定位点，请先核对版本")
        else:
            try:
                points = report.setdefault("points", [])
                factor = fps / Fraction(str(timeline["fps"]))
                for point in main_points(entry):
                    moved = point["frame"] + sum(n for at,n in shifts if at <= point["frame"])
                    frame = min(meta["frames"]-1, round(moved*factor))
                    points.append(dict(frame=frame, label=point["label"]))
                points.sort(key=lambda point: point["frame"])
            except ValueError as e:
                report["errors"].append(f"第 2 步主轨定位点核验失败，{e}")

    def collect(tool, params):
        data = job(TOOLS/tool, *params, diagnostics=True)
        for point in data["issues"]:
            warn(round(Fraction(str(point["at_ms"]))*fps/1000),point["issue"])
        return data

    visual = {}
    if a.srt:
        params=[a.srt,"--json","--zone",*map(str,zone),"--ocr" if a.ocr else "--video",a.ocr or path]
        if a.project:
            params.extend(["--project",a.project,"--item",str(a.item)])
            if a.edit_map:
                params.extend(["--edit-map",a.edit_map])
        for key in ("words","dry_words","exceptions"):
            if getattr(a,key):
                params.extend(["--"+key.replace("_","-"),getattr(a,key)])
        if a.listen:
            params.append("--listen")
        for term in a.term:
            params.extend(["--term",term])
        try:
            result=collect("check_srt.py",params)
            visual = result.get("visual") or {}
            report["captions"]="\n".join(result["summary"])
            report["summary"].extend(result["summary"])
            report["unchecked"].extend(result.get("unchecked",[]))
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as e:
            report["errors"].append(f"字幕检查未完成，{e}")
        if not (a.words or a.dry_words or a.listen):
            report["unchecked"].append("未启用听写对照，未查成片起止音")
        if not a.project:
            report["unchecked"].append("未提供审定时间线，无法核对保留字")
    else:
        report["unchecked"].append("未提供字幕，未查逐句实画和原声")
    if a.ocr and "private" not in visual:
        # 字幕格式错误会跳过逐句比对，但现成的整帧文字仍可独立查隐私。
        try:
            import sync_checks, voice
            samples = voice.read_frames(a.ocr)
            visual.update(private=sorted(sync_checks.privacy_hits(samples)),scanned_ms=[s["ms"] for s in samples])
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            if not a.srt or not report["errors"]:
                report["errors"].append("遮敏检查未完成，无法读取整帧识字结果")
    if "private" in visual:
        scanned=sorted(set(visual.get("scanned_ms",[])))
        runs=privacy_runs(visual["private"],scanned)
        for start,end,kind in runs:
            # 只抽帧识字。到前后各一个没识到的时刻为止都可能有，打码按这段盖全。
            cover=[max((t for t in scanned if t<start),default=0),
                   min((t for t in scanned if t>end),default=round(meta["frames"]*1000/fps))]
            span=f"{start/1000:.3f} 至 {end/1000:.3f} 秒" if start!=end else f"{start/1000:.3f} 秒"
            report["issues"].append(dict(frame=round(start*fps/1000),at_ms=start,end_ms=end,cover_ms=cover,
                                         issue=f"实画疑有{kind}，{span}识到，打码盖住 {cover[0]/1000:.3f} 至 "
                                               f"{cover[1]/1000:.3f} 秒，复查遮敏"))
        report["summary"].append(f"实画识字遮敏扫描 {len(runs)} 段")
    else:
        report["unchecked"].append("没有可用的整帧识字结果，未扫画面敏感信息")
    peaks=pauses.levels(path)
    band = visual.get("band") or a.zone or (zone if ratio in canvas.CAPTIONS else None)
    count=picture(path,fps,refs,warn,peaks,report["summary"],cutaways=shots,band=band,
                  shape=sample_size(meta["size"]))
    if count!=meta["frames"]:
        warn(0,"解码与登记帧数不一致")
    if abs(len(peaks)*10-count*1000/fps)>1000/fps+10:
        warn(count-1, "音画总时长偏差超过一帧和测量余量")
    for start,end in pauses.quiet_runs(peaks,-50):
        if end-start>=450:
            warn(math.floor(start*fps/1000),f"静音约 {end-start} 毫秒，核对气口和尾音")
    if a.events:
        params=[path,"--events",a.events]
        if a.assistant:
            params.append("--assistant")
        if a.estimated:
            params.append("--estimated")
        for key in ("voice","music","effects"):
            if getattr(a,key):
                params.extend(["--"+key,getattr(a,key)])
        try:
            result=collect("check_mix.py",params)
            report["unchecked"].extend(result["unchecked"])
            need(Fraction(result["fps"]) == fps and result.get("frames", meta["frames"]) == meta["frames"],
                 "声音事件表与导出帧率或总帧数不符")
            if a.estimated:
                report["estimated_alignment"]=result["estimated_alignment"]
            if "encoding_tail" in result:
                report["encoding_tail"]=result["encoding_tail"]
            report["sound"]=result["events"]
            report["music_segments"]=result["music_segments"]
            report["music"]=result["music"]
            report["levels"]={k:result[k] for k in ("integrated_lufs", "true_peak_dbtp",
                                                    "true_peak_at_ms", "assistant_mix")}
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as e:
            report["errors"].append(f"混音检查未完成，{e}")
    else:
        report["unchecked"].append("未提供声音事件表，不判定音效响次或配乐混入情况")
    report["issues"].sort(key=lambda x:x["frame"])
    report["unchecked"].append("对照第 2 步已审版复看人物美颜、调色和情绪节奏，核实动作、证据、引用与音画同步")
    return report


def preview(dest, report):
    fps=Fraction(report["media"]["fps"])
    need(dest.suffix.lower()==".html", "请指定新的 HTML 预览路径")
    points=[(t["frame"],t["issue"]) for t in report["issues"]]
    points.extend((t["frame"],t["label"]) for t in report.get("points",[]))
    with dest.open("x",encoding="utf8") as f:
        f.write("""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>成片联看</title><style>body{font:17px/1.5 system-ui;color:#173047;margin:2vw;background:#fbfaf6}
video{display:block;position:sticky;top:0;background:#182432;width:100%;height:52vh}
button{font:inherit;color:inherit;padding:.7em;border:none;border-bottom:1px solid #bee;background:white;display:block;text-align:left;width:100%}
button:focus{background:#ceede5}p{white-space:pre-wrap}</style>
<h2>成片联看</h2>""")
        f.write(f'<video id="movie" controls playsinline src="{escape(Path(report["movie"]).as_uri())}"></video>')
        f.write("""<p>点击从定位前一秒播放。帧号从 0 起，按原片时基复核。</p>""")
        for msg in report["errors"]+report["unchecked"]+report["summary"]:
            f.write(f"<p>{escape(msg)}</p>")
        for frame,msg in sorted(points):
            seconds=float(frame/fps)
            f.write(f'<button data-time="{max(0,seconds-1):.6f}">{seconds:.3f} 秒 · 第 {frame} 帧　{escape(msg)}</button>')
        f.write("""<script>const v=document.querySelector('video');for(const b of document.querySelectorAll('button'))
b.onclick=()=>{v.currentTime=Number(b.dataset.time);v.play()}</script></html>""")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("movie",type=Path)
    cli.add_argument("--plan",type=Path,action="append",default=[])
    cli.add_argument("--overlay-cues",type=Path,help="外部手写或双侧花字的时间表，仅查动作和同屏冲突")
    cli.add_argument("--edit-map",type=Path,help="保留完整主轨且另插片段时的审片时间线")
    cli.add_argument("--size",type=int,nargs=2,help="交付宽高，缺省时读取本条时间线")
    cli.add_argument("--fps",type=Fraction)
    cli.add_argument("--item",type=int)
    cli.add_argument("--main-only",action="store_true",help="确认整段只有真人主讲，没有空镜或动画")
    cli.add_argument("--zone",type=float,nargs=2,help="实际字幕带上下沿占画高的比例")
    cli.add_argument("--listen",action="store_true",help="按审定剪辑顺序复听原片转写")
    cli.add_argument("--term",action="append",default=[],help="人名或产品名，同音也提示")
    cli.add_argument("--dry-words",type=Path,help="同时间线未混音乐的词戳")
    cli.add_argument("--estimated",action="store_true",help="仅复盘手调成片的估算分轨，须有同轴人声和事件表")
    cli.add_argument("--assistant",action="store_true",help="助手新混音检查 −1 dBTP 上限，须配 --events。手调版不加")
    for key in ("project","srt","ocr","words","exceptions","events","voice","music","effects","html"):
        cli.add_argument("--"+key,type=Path)
    a=cli.parse_args()
    if a.edit_map and not a.project:
        cli.error("插入段映射需要原项目与条目")
    if a.estimated and (a.assistant or not a.events or not a.voice):
        cli.error("--estimated 只用于手调版估算参考，需要 --events 和 --voice")
    if a.assistant and not a.events:
        cli.error("助手混音核验须配 --events，没用音效时传含空事件列表的声音表")
    if (a.project is None)!=(a.item is None) or ((a.voice or a.music or a.effects) and not a.events) or (
            (a.words or a.exceptions or a.dry_words or a.listen or a.term) and not a.srt) or (a.exceptions and not a.project):
        cli.error("项目配条目，人声、配乐与音效参考轨配事件表，词戳配字幕，换写还需审定项目")
    try:
        report=audit(a)
        if a.html:
            preview(a.html,report)
        print(json.dumps(report,ensure_ascii=False))
        return 2 if report["errors"] else int(bool(report["issues"]))
    except (OSError,ValueError,TypeError,AttributeError,KeyError,IndexError,ArithmeticError,subprocess.SubprocessError) as e:
        cli.error(str(e))


if __name__=="__main__":
    sys.exit(main())
