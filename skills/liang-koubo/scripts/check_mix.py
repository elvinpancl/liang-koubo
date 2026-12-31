"""Check an aligned mix against cue frames and optional voice, music and effects stems."""
import argparse
from array import array
from contextlib import ExitStack
from fractions import Fraction
import json
import math
from pathlib import Path
import re
from statistics import median
from media_tools import ffmpeg, ffprobe
import subprocess
import sys

HZ, MS = 48000, 20
BLOCK = HZ * MS // 1000 * 2   # samples, stereo
SPEECH_FLOOR = 10**(-32/20)  # RMS, not an instantaneous sample
MASK_MS, MUSIC_MASK_MS = 160, 260
LOW_PEAK = -18.0
LOSSY_RATIO = 10**(-12/20)
LOSSY_NOTE_MS, LOSSY_WARN_MS = 60, 160


def db(rms):
    return round(20*math.log10(max(1e-6, rms)), 1)


def power(samples):
    return math.sqrt(sum(x*x for x in samples)/len(samples))


def master_levels(path, native_samples=None):
    """Integrated loudness at the native rate, then 10 ms peaks at 192 kHz."""
    tool = ffmpeg(filters=("ebur128", "aresample", "asetnsamples", "astats", "ametadata"))
    chain = ("ebur128=framelog=verbose,aresample=192000:first_pts=0:osf=flt,"
             "asetnsamples=n=1920:p=0,astats=metadata=1:reset=1,"
             "ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-")
    if native_samples:
        chain = f"atrim=end_sample={native_samples}," + chain
    run = subprocess.run([tool, "-hide_banner", "-nostdin", "-nostats", "-v", "info", "-xerror",
                          "-i", str(path.resolve()), "-map", "0:a:0", "-af", chain, "-f", "null", "-"],
                         capture_output=True, text=True, errors="replace")
    loudness = re.search(r"^\s*I:\s*([\d.+-]+) LUFS", run.stderr, re.M)
    # Each block is 10 ms. Older ametadata builds print an invalid pts_time for frame zero.
    values = ((float(m[2]), -int(m[1]) / 100) for m in re.finditer(
        r"frame:\s*(\d+)[^\n]*\s+lavfi\.astats\.Overall\.Peak_level=(\S+)", run.stdout))
    peak, inverse_time = max(values, default=(None, None))
    if run.returncode or not loudness or peak is None or not (math.isfinite(peak) or peak == -math.inf):
        raise ValueError("未量到综合响度或真峰值，请查音轨和 FFmpeg 的 ebur128、astats、ametadata 支持")
    if peak == -math.inf:
        return None, None, None
    return float(loudness[1]), peak, round(-inverse_time * 1000)


def amplitude(samples):
    return max(max(samples), -min(samples)) if samples else 0.0


def lossy_audio(path):
    # The same container can carry AAC, PCM or ALAC. Only relax known lossy codecs.
    cmd = [ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_entries",
           "stream=codec_name", "-of", "default=nw=1:nk=1", str(path.resolve())]
    codec = subprocess.check_output(cmd, text=True).strip()
    return codec in {"aac", "aac_latm", "mp1", "mp2", "mp3", "opus", "vorbis", "ac3", "eac3",
                     "wmav1", "wmav2", "wmapro", "amr_nb", "amr_wb", "speex", "ac4"}


def aac_timing(path, manifest):
    """Only a shortened final AAC packet can explain extra decoded samples."""
    if path.suffix.lower() not in {".mp4", ".mov", ".m4a", ".m4v"}:
        return None
    cmd = [ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_packets",
           "-show_entries", "stream=codec_name,sample_rate,start_pts,duration_ts,time_base:"
           "packet=pts,duration:packet_side_data=skip_samples", "-of", "json", str(path.resolve())]
    probe = json.loads(subprocess.check_output(cmd))
    streams, packets = probe.get("streams", []), probe.get("packets", [])
    if not streams or streams[0]["codec_name"] != "aac" or not packets:
        return None
    stream, first, last = streams[0], packets[0], packets[-1]
    rate = int(stream["sample_rate"])
    unit = Fraction(stream["time_base"]) * rate
    skip = sum(s.get("skip_samples", 0) for s in first.get("side_data_list", []))
    if stream.get("start_pts") != 0 or first.get("pts", 0)*unit + skip != 0:
        raise ValueError("AAC 音轨起点错位，请核对首包时间与编码延迟")
    if "duration_ts" not in stream or any("pts" not in p or "duration" not in p for p in packets):
        return None
    if any(p["pts"]+p["duration"] != q["pts"] for p,q in zip(packets, packets[1:])):
        raise ValueError("AAC 音轨中途有时间戳缺口或重叠")
    end = (last["pts"]+last["duration"])*unit
    if end != stream["duration_ts"]*unit or end.denominator != 1:
        raise ValueError("AAC 末包与登记时长不一致")
    # Require a regular packet size observed in this stream. Do not allow a flat
    # tolerance of one video frame, or pad short references to match the mix.
    sizes = {p["duration"]*unit for p in packets[:-1]}
    if len(sizes) != 1 or not sizes.issubset({960, 1024}):
        return None
    pad = sizes.pop()-last["duration"]*unit
    if not 0 <= pad < 1024:
        return None
    target = round(end * HZ / rate)
    if manifest.get("frames") and abs(target-round(manifest["frames"]*HZ/Fraction(str(manifest["fps"])))) > 1:
        raise ValueError("AAC 音轨长度不一致，末包有效时长与画面帧数不符")
    return dict(sample_rate=HZ, target_samples=target, native_rate=rate, native_samples=int(end),
                padded_samples=round((end+pad)*HZ/rate)-target)


def check_head(reference, decoded):
    """Reject a clear waveform offset even if an edit reset both timestamps to zero."""
    # Compare the first active stretch, well inside the overlap. Never shift audio
    # or infer a delay from silence, a weak match or an ambiguous periodic tone.
    radius = min(HZ//20, len(reference)//4)
    if radius < 120:
        return
    positions = range(radius, len(reference)-radius, 37)
    points = [(i, reference[i]) for i in positions]
    energy = sum(x*x for _,x in points)
    if energy < len(points)*1e-5:
        return

    def correlation(offset):
        values = [decoded[i+offset] for i,_ in points]
        return sum(x*y for (_,x),y in zip(points,values)) / max(
            1e-12, math.sqrt(energy * sum(y*y for y in values)))

    base = correlation(0)
    if base < .93:
        peak, lag = max((correlation(j), j) for j in range(-radius, radius+1))
        if peak > .93 and peak-base > .06:
            raise ValueError(f"试听开头与分轨波形错位约 {lag:+d} 个采样，请重新核对起点")


def measure(paths, manifest, alignment=None, encoded=None):
    # Stream stereo. Keep full samples only in blocks straddling an event edge.
    fps = Fraction(str(manifest["fps"]))
    if not 0 < fps <= 240:
        raise ValueError("帧率无效")
    edges = {int(e[k]*1000/fps//MS) for e in manifest["events"] for k in ("a","b")}
    lengths = dict.fromkeys(paths, 0)
    target = None
    if alignment is not None:
        if type(manifest.get("frames")) != int or manifest["frames"] <= 0:
            raise ValueError("估算分轨须提供同版总帧数和实际帧率")
        target = round(manifest["frames"] * HZ / fps)
    head, rendered = [], []
    blocks = []
    with ExitStack() as stack:
        jobs = {}
        for role, path in paths.items():
            cmd = [ffmpeg(), "-v", "error", "-nostdin", "-xerror",
                   "-i", str(path.resolve()), "-map", "0:a:0", "-af", "aresample=48000:first_pts=0",
                   "-ac", "2", "-f", "f32le", "-"]
            job = stack.enter_context(subprocess.Popen(cmd, stdout=subprocess.PIPE))
            stack.callback(job.kill)
            jobs[role] = job
        count = 0
        while True:
            chunks = {k: array("f", p.stdout.read(BLOCK*4)) for k, p in jobs.items()}
            if sys.byteorder == "big":
                for c in chunks.values():
                    c.byteswap()
            if not any(chunks.values()):
                break
            if encoded:
                lengths["mix"] += len(chunks["mix"])//2
                remaining = max(0, 2*encoded["target_samples"]-count)
                del chunks["mix"][remaining:]
                if not any(chunks.values()):
                    continue
            if target is None:
                if len({len(c) for c in chunks.values()}) != 1:
                    raise ValueError("音轨长度不一致，先核对起点、编码尾部和版本")
            else:
                # Only an explicit post-hoc estimate may trim/pad a sub-frame AAC tail.
                # Always decode through EOF, count each stem and reject larger differences.
                wanted = max(0, min(BLOCK, 2*target-count))
                for role, c in chunks.items():
                    lengths[role] += len(c)//2
                    if lengths[role] > target + HZ/fps:
                        raise ValueError("音轨长度不一致，估算分轨尾差超过一帧")
                    del c[wanted:]
                    if len(c)<wanted:
                        c.extend([0.]*(wanted-len(c)))
                if not wanted:
                    continue
            mix = chunks["mix"]
            count += len(mix)
            row = {"peak": amplitude(mix), "mix": power(mix)}
            if "voice" in chunks:
                voice = chunks["voice"]
                diff = [m-v for m, v in zip(mix, voice)]
                if "music" in chunks:
                    music = chunks["music"]
                    # Estimate music independently before subtracting its approved envelope.
                    bed = ([d-f for d, f in zip(diff, chunks["effects"])]
                           if "effects" in chunks else diff)
                    row["bed"] = power(bed)
                    row["bed_dot"] = sum(x*y for x, y in zip(bed, music))/len(music)
                    diff = [d-b for d, b in zip(diff, music)]
                row.update(voice=power(voice), diff=power(diff))
                if encoded and len(head) < HZ//4 and (head or row["voice"] >= SPEECH_FLOOR):
                    # Use the stronger channel so antiphase stereo cannot cancel.
                    if not head:
                        channel = int(amplitude(voice[1::2]) > amplitude(voice[::2]))
                    refs = [v[channel::2] for k,v in chunks.items() if k != "mix"]
                    head.extend(map(sum, zip(*refs)))
                    rendered.extend(mix[channel::2])
            if "music" in chunks:
                row["music"] = power(chunks["music"])
            if "effects" in chunks:
                fx = chunks["effects"]
                row["effects"] = power(fx)
                if "voice" in chunks:
                    row["dot"] = sum(x*y for x, y in zip(diff, fx))/len(fx)
            isolated = ("voice" in chunks and
                        (not (manifest.get("music") or manifest.get("music_segments")) or "music" in chunks))
            sample = diff if isolated else chunks.get("effects")
            if sample is not None:
                row["fx_peak"] = amplitude(sample)
            if not all(math.isfinite(v) for v in row.values()):
                raise ValueError("音轨含无效采样值")
            if sample is not None and len(blocks) in edges:
                row["edge_samples"] = sample
            blocks.append(row)
        if not blocks or any(p.wait() for p in jobs.values()):
            raise ValueError("音轨为空或未能完整解码")
    if encoded:
        extra = lengths["mix"] - encoded["target_samples"]
        # At a non-native rate the resampler may round the last sample up.
        rounding = int(encoded["native_rate"] != HZ)
        if extra < 0 or min(extra, abs(extra-encoded["padded_samples"])) > rounding:
            raise ValueError("音轨长度不一致，多出的采样与 AAC 末包补齐量不符")
        encoded["trimmed_samples"] = extra
        check_head(head, rendered)
    if target is not None:
        if any(not n or abs(n-target) > HZ/fps for n in lengths.values()):
            raise ValueError("音轨长度不一致，估算分轨尾差超过一帧")
        alignment.update(sample_rate=HZ, target_samples=target,
                         trim_samples={k:n-target for k,n in lengths.items()})
    return blocks, count*500/HZ


def event_peak(rows, lo, start, end):
    # End-exclusive sample boundaries prevent a loud neighbouring hit in the same
    # 20 ms meter block from disguising a quiet effect.
    low, high = (2*round(x*HZ/1000) for x in (start,end))
    peak = 0.
    for index, row in enumerate(rows, lo):
        if "edge_samples" in row:
            base = index * BLOCK
            value = amplitude(row["edge_samples"][max(0,low-base):max(0,high-base)])
        else:
            value = row["fx_peak"]
        peak = max(peak, value)
    return 20*math.log10(max(peak,1e-6))


def runs(blocks, key, ratio=1., skip=None):
    """Consecutive speech windows only. A pause or a quiet block breaks the run."""
    start = None
    for j, row in enumerate(blocks):
        if (not skip or not skip(j)) and row["voice"] >= SPEECH_FLOOR and row[key] > row["voice"]*ratio:
            if start is None:
                start = j
        elif start is not None:
            yield start*MS, j*MS
            start = None
    if start is not None:
        yield start*MS, len(blocks)*MS


def check_music(blocks, covered, stem, report, warn, unchecked, estimated=False):
    """Compare the rendered music envelope, excluding unresolved FX windows."""
    if max(r["music"] for r in blocks) < .001:
        warn(0, "配乐参考轨近静音，核对导出、静音及增益")
        return
    if "bed" not in blocks[0]:
        unchecked.append("无同增益人声，未核配乐是否按计划混入")
        return
    if not stem and any(covered):
        unchecked.append("缺少独立音效轨，音效覆盖处未单独核配乐")
    # A brief dip in speech is not a reason to keep ducking the music. For a
    # reconstructed reference only its envelope is usable, never sample cancellation.
    for a,b in runs(blocks, "music" if estimated else "bed", 10**(-1/20),
                    None if estimated or stem else lambda j:any(covered[max(0,j-1):j+2])):
        if b-a >= MUSIC_MASK_MS:
            warn(a, f"配乐持续接近或盖过人声 {b-a} 毫秒，复听是否抢字")
    if estimated:
        unchecked.append("配乐为估算分轨，未按波形判定漏混、重复或面板增益")
        return
    energy = observed = dot = 0
    pending = set()
    # Pool 200 ms at a time so a brief breath or one transient is not a level decision.
    window = 200 // MS
    for start in range(0, len(blocks), window):
        rows = [r for j, r in enumerate(blocks[start:start+window], start)
                if stem or not any(covered[max(0, j-1):j+2])]
        current = set()
        expected = sum(r["music"]**2 for r in rows)
        if rows and expected >= len(rows)*1e-6:
            actual = sum(r["bed"]**2 for r in rows)
            cross = sum(r["bed_dot"] for r in rows)
            energy += expected
            observed += actual
            dot += cross
            if actual < .04*expected:
                current.add("配乐疑似漏混或衰减过多")
            elif cross < .72*math.sqrt(expected*actual):
                current.add("配乐波形不符，复核进退、对齐和其他轨")
            elif cross >= 1.65*expected:
                current.add("配乐增益偏高，疑似重复混入")
            elif cross < .7*expected:
                current.add("配乐增益偏低，复核淡化与手调")
        for issue in sorted(current - pending):
            warn(start*MS, issue)
        pending = current
    if energy:
        report.update(gain=round(dot/energy, 3),
                      correlation=round(dot/math.sqrt(energy*observed), 3) if observed else 0)
    else:
        unchecked.append("无可分离的有效配乐区间，未核配乐增益")


def inspect(manifest, blocks, duration, paths, *, estimated=False, assistant=False, lossy=False):
    fps = Fraction(str(manifest["fps"]))
    if not 0 < fps <= 240 or not isinstance(manifest["events"], list):
        raise ValueError("需提供正确的帧率与音效事件数组")
    frames = manifest.get("frames")
    if frames is not None and (type(frames) != int or frames < 1 or abs(frames*1000/fps-duration) > 1000/fps):
        raise ValueError("事件表与混音总长无效或差异超过一帧")
    issues, events, ids = [], [], set()
    covered = bytearray(len(blocks))
    unchecked = ["音色、听感、素材来源及剪映引用需另核。"]
    music = "music" in paths
    planned = manifest.get("music", True if music else None)
    if "music" in manifest and type(planned) is not bool:
        raise ValueError("事件表 music 必须为 true 或 false")
    if music and planned is False:
        raise ValueError("事件表标记无配乐，不能同时传配乐参考轨")
    segments = manifest.get("music_segments", [])
    if not isinstance(segments, list) or (segments and planned is False):
        raise ValueError("配乐段需为数组，无配乐时不得登记配乐段")
    music_points = []
    for j, seg in enumerate(segments, 1):
        a,b = seg["a"], seg["b"]
        if (type(a) is not int or type(b) is not int or not 0 <= a < b
                or b*1000/fps > duration+0.5 or (frames is not None and b > frames)):
            raise ValueError(f"第 {j} 个配乐段越出成片或帧号无效")
        music_points.append(dict(a=a, b=b, label=seg.get("label") or f"配乐段 {j}"))
    if music_points:
        planned = True
    music_report = dict(planned=planned, reference=music)
    dry, stem = "voice" in paths and (not planned or music), "effects" in paths
    if planned and not music:
        unchecked.append("有配乐但缺少配乐参考轨，不用混音减人声判断音效或计划外声音，未核配乐")
    if "voice" not in paths:
        unchecked.append("无同增益人声对照，不能分离混音中的音效或判断抢字")
    if estimated:
        unchecked.append("估算参考仅作复听定位，峰值和时长为估计。不能从相减残差判计划外声音或精确起音。")
    if not stem and manifest["events"]:
        unchecked.append("无独立音效轨，不能确认漏混、重复增益或音色")

    def warn(ms, issue, event=None):
        issues.append(dict(at_ms=round(float(ms), 1), issue=issue, id=event))

    # An explicitly declared soundtrack cue is already present in the picture.
    # It may explain a mix residual, never an extra hit on the supplied FX stem.
    original = bytearray(len(blocks))
    for cue in manifest.get("embedded", []):
        if cue.get("origin") != "embedded" or cue.get("in_effects_stem") is not False:
            continue
        a, b = cue["a"], cue["b"]
        if (type(a) != int or type(b) != int or not 0 <= a < b or b*1000/fps > duration+.5
                or (frames is not None and b > frames)):
            raise ValueError("画面自带声音的帧段越界")
        lo, hi = int(a*1000/fps//MS), math.ceil(b*1000/fps/MS)
        original[lo:hi] = bytes([1])*len(original[lo:hi])
        if max(r["mix"] for r in blocks[lo:hi]) < .001:
            warn(a*1000/fps, "画面自带声音处近静音，查漏混", cue.get("id"))
        unchecked.append(f'第 {a} 至 {b-1} 帧为已登记的画面原声，需另对听原片确认内容和响次')

    for ev in manifest["events"]:
        uid, a, b = ev["id"], ev["a"], ev["b"]
        action = ev.get("action")
        if not isinstance(uid, str) or not uid.strip() or uid in ids:
            raise ValueError("音效编号为空或重复")
        ids.add(uid)
        if (type(a) != int or type(b) != int or not 0 <= a < b
                or (action is not None and (type(action) != int or not 0 <= action*1000/fps < duration
                                            or (frames is not None and action >= frames)))):
            raise ValueError(f"{uid} 音效帧段或动作帧无效")
        start, end = a*1000/fps, b*1000/fps
        if start >= duration or end > duration+0.5 or (frames is not None and b > frames):
            raise ValueError(f"{uid} 音效越出成片")
        lo, hi = int(start//MS), math.ceil(end/MS)
        rows = blocks[lo:hi]
        if any(covered[lo:hi]):
            warn(start, "与其他音效同窗，核对是否双响或计划叠加", uid)
        covered[lo:hi] = bytes([1]) * len(covered[lo:hi])
        report = dict(id=uid, label=ev.get("label") or uid, a=a, b=b, at_ms=round(float(start), 1))
        if action is not None:
            report["action"] = action
        events.append(report)
        track = "effects" if stem else "diff" if dry else "mix"
        report["track"] = track
        loudest = max(r[track] for r in rows)
        report["max_rms_dbfs"] = db(loudest)
        if dry or stem:
            peak = event_peak(rows, lo, start, end)
            report.update(peak_dbfs=round(peak,2), peak_source="mix_residual" if dry else "effects")
        if db(loudest) < -60:
            warn(start, "事件窗口近静音，查漏响、禁用或错位", uid)
            continue
        if stem and db(max(r["mix"] for r in rows)) < -60:
            warn(start, "参考音效有声但混音静音或接近静音，查漏混或禁用", uid)
            continue
        if not (dry or stem):
            continue
        active = [j for j, r in enumerate(rows) if r[track] >= loudest*.1]
        onset = (lo+active[0])*MS
        report["onset_ms"] = onset
        if action is not None and (stem or not estimated) and abs(onset - action*1000/fps) > MS+1000/fps:
            warn(onset, "起响与动作不同步，复看动作帧和素材前导静音", uid)
        if dry and stem and not estimated:
            # Compare mix minus voice and any approved music with the expected FX.
            energy = sum(r["effects"]**2 for r in rows)
            residual = sum(r["diff"]**2 for r in rows)
            dot = sum(r["dot"] for r in rows)
            gain = dot/energy
            corr = dot/math.sqrt(energy*residual) if residual else 0
            report.update(gain=round(gain, 3), correlation=round(corr, 3))
            if residual < .04*energy:
                warn(onset, "混音中音效疑似漏混或衰减过多", uid)
                if peak <= -60:
                    continue
            elif corr < .72:
                warn(onset, "波形不符，核对延迟、增益、限幅或其他轨，暂不判响次", uid)
            elif gain >= 1.65:
                warn(onset, "同相增益偏高，疑似重复混入", uid)
            elif gain < .7:
                warn(onset, "混入增益偏低，核对手调与参考轨", uid)
        if peak < LOW_PEAK:
            origin = "混音差值" if dry else "独立轨"
            warn(onset, f"音效偏轻，{origin}采样峰值 {peak:.2f} dBFS，复听实际用途", uid)
        if dry:
            # Compare what made it into the mix, rather than the expected stem alone.
            observed = max(r["diff"] for r in rows)
            audible = [j for j, r in enumerate(rows) if r["diff"] >= observed*.1]
            actual = (lo+audible[0])*MS
            report["observed_onset_ms"] = actual
            if stem and not estimated and abs(actual-onset) > MS+1000/fps:
                warn(actual, "混音差值与独立音效轨起响错位，检查延迟", uid)
            # Round only the final ratio. Subtracting rounded levels can skew the median.
            gaps = [20*math.log10(max(1e-6,rows[j]["diff"])/rows[j]["voice"])
                    for j in audible if rows[j]["voice"] >= .01]
            if gaps:
                report["relative_db"] = [round(min(gaps), 1), round(max(gaps), 1)]
            # A loud transient is expected. Use the longest uninterrupted overlap,
            # not the sum of disjoint hits or a single relative dB reading.
            intervals = [(max(float(start),lo*MS+a), min(float(end),lo*MS+b))
                         for a,b in runs(rows,"diff")]
            a,b = max(intervals,key=lambda t:t[1]-t[0],default=(0,0))
            report["mask_ms"] = round(b-a, 2)
            if b>a:
                report["mask_at_ms"] = round(a, 2)
            if b-a >= MASK_MS:
                warn(a, f"音效连续高于人声 {b-a:.0f} 毫秒，复听是否抢字，先挪几帧或换短声", uid)

    if assistant:
        peaks = [event["peak_dbfs"] for event in events if "peak_dbfs" in event]
        if len(peaks) >= 8 and (level := median(peaks)) < -8:
            warn(0, f"音效整体偏轻，单处采样峰值中位数 {level:.2f} dBFS，普通动作从 −4 至 −5 dBFS 起听")
    if music:
        check_music(blocks, covered, stem, music_report, warn, unchecked, estimated)
    # Classify complete runs so a long mismatch never also gets a short-residue note.
    short = []
    filtered = False

    def report_residual(end, count):
        nonlocal filtered
        start_ms, span = (end-count)*MS, count*MS
        if not lossy or span >= LOSSY_WARN_MS:
            warn(start_ms, "混音在音效计划外与参考不符，查多响、漏混、其他轨或增益")
        elif span >= LOSSY_NOTE_MS:
            minutes, ms = divmod(start_ms, 60000)
            stamp = f"{minutes//60:02d}:{minutes%60:02d}:{ms//1000:02d}.{ms%1000:03d}"
            short.append(f"{stamp}（{span} 毫秒）")
        else:
            filtered = True

    pending = set()
    streak = 0
    for j, row in enumerate(blocks):
        current = set()
        if row["peak"] >= .99995:
            current.add("采样峰值触顶，查削波")
        outside = not any(covered[max(0, j-1):j+2])
        if outside and stem and db(row["effects"]) > -55:
            current.add("独立音效轨在计划外有声，查多响或尾音")
        mismatch = outside and dry and not estimated and not original[j] and db(row["diff"]) > -42
        # Only full windows within 12 dB of the mix count towards a lossy run.
        if mismatch and lossy and ((j+1)*MS > duration or row["diff"] < row["mix"]*LOSSY_RATIO):
            filtered = True
            mismatch = False
        if mismatch:
            streak += 1
        elif streak:
            report_residual(j, streak)
            streak = 0
        for issue in sorted(current - pending):
            warn(j*MS, issue)
        pending = current
    if streak:
        report_residual(len(blocks), streak)
    if short:
        unchecked.append("有损编码的短时差异可能来自压缩，起点和时长为 " + "、".join(short)
                         + "。编码前的无损混音已通过就不用处理。细查请传该无损混音。")
    elif filtered:
        unchecked.append("有损编码的短时或较弱残差可能来自压缩，未逐处判响次。细查请传编码前的无损混音。")
    return dict(inputs={k: str(v) for k, v in paths.items()}, duration_ms=duration,
                fps=str(fps), music_segments=music_points, **({"frames":frames} if frames else {}),
                peak_dbfs=db(max(r["peak"] for r in blocks)), events=events, music=music_report,
                issues=sorted(issues, key=lambda x: x["at_ms"]), unchecked=unchecked)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mix", type=Path)
    ap.add_argument("--voice", type=Path, help="同时间线、不含音乐和音效的独立人声")
    ap.add_argument("--music", type=Path, help="含已审增益、淡化和压低，以静音补齐的独立配乐轨")
    ap.add_argument("--effects", type=Path, help="含预定增益、以静音补齐的独立音效轨")
    ap.add_argument("--events", type=Path, required=True)
    ap.add_argument("--assistant", action="store_true", help="检查助手混音的整体音效电平和 −1 dBTP 上限。用户手调不加此项")
    ap.add_argument("--estimated", action="store_true", help="仅复盘手调版估算参考，允许尾差一帧内，保留未核项")
    a = ap.parse_args()
    if a.estimated and (a.assistant or not a.voice):
        ap.error("--estimated 只用于带人声估算参考的手调版，不能用于助手混音")
    paths = {k: p for k, p in vars(a).items() if k in ("mix","voice","music","effects") and p}
    if len({p.resolve() for p in paths.values()}) != len(paths):
        raise ValueError("混音、人声、配乐与音效轨不能引用同一文件")
    manifest = json.loads(a.events.read_bytes())
    alignment = {} if a.estimated else None
    encoded = aac_timing(a.mix, manifest) if a.assistant and len(paths) > 1 else None
    lossy = bool(encoded) or bool(a.voice and not a.estimated and lossy_audio(a.mix))
    blocks, duration = measure(paths, manifest, alignment, encoded)
    result = inspect(manifest, blocks, duration, paths, estimated=a.estimated, assistant=a.assistant, lossy=lossy)
    if a.estimated:
        result["estimated_alignment"] = alignment
    if encoded:
        result["encoding_tail"] = encoded
    loudness, peak, at = master_levels(a.mix, encoded["native_samples"] if encoded else None)
    result.update(integrated_lufs=loudness, true_peak_dbtp=round(peak, 3) if peak is not None else None,
                  true_peak_at_ms=at, assistant_mix=a.assistant)
    if peak is not None and peak > (-1.0 if a.assistant else 0.0):
        reason = ("助手混音超过 −1 dBTP，先错开几帧，仍超则试听总线轻限幅后重测，勿逐条压音效" if a.assistant
                  else "有失真风险，手调版只提示，保留原音量")
        result["issues"].append(dict(at_ms=at, issue=f"真峰值 {peak:+.2f} dBTP，{reason}", id=None))
        result["issues"].sort(key=lambda issue: issue["at_ms"])
    print(json.dumps(result, ensure_ascii=False))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, AttributeError,
            subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
