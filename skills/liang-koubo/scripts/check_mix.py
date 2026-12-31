"""Check an aligned mix against cue frames and optional voice, music and effects stems."""
import argparse
from array import array
from contextlib import ExitStack
from fractions import Fraction
import json
import math
from pathlib import Path
import re
from media_tools import ffmpeg
import subprocess
import sys

HZ, MS = 48000, 20
BLOCK = HZ * MS // 1000 * 2   # samples, stereo


def db(rms):
    return round(20*math.log10(max(1e-6, rms)), 1)


def power(samples):
    return math.sqrt(sum(x*x for x in samples)/len(samples))


def master_levels(path):
    """Integrated loudness at the native rate, then 10 ms peaks at 192 kHz."""
    tool = ffmpeg(filters=("ebur128", "aresample", "asetnsamples", "astats", "ametadata"))
    chain = ("ebur128=framelog=verbose,aresample=192000:first_pts=0:osf=flt,"
             "asetnsamples=n=1920:p=0,astats=metadata=1:reset=1,"
             "ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-")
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


def measure(paths):
    # Decode sequentially without holding a whole programme in memory. Keep L/R separate.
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
            if len({len(c) for c in chunks.values()}) != 1:
                raise ValueError("音轨长度不一致，先核对起点、编码尾部和版本")
            mix = chunks["mix"]
            if not mix:
                break
            count += len(mix)
            row = {"peak": max(max(mix), -min(mix)), "mix": power(mix)}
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
            if "music" in chunks:
                row["music"] = power(chunks["music"])
            if "effects" in chunks:
                fx = chunks["effects"]
                row["effects"] = power(fx)
                if "voice" in chunks:
                    row["dot"] = sum(x*y for x, y in zip(diff, fx))/len(fx)
            if not all(math.isfinite(v) for v in row.values()):
                raise ValueError("音轨含无效采样值")
            blocks.append(row)
        if not blocks or any(p.wait() for p in jobs.values()):
            raise ValueError("音轨为空或未能完整解码")
    return blocks, count*500/HZ


def check_music(blocks, covered, stem, report, warn, unchecked):
    """Compare the rendered music envelope, excluding unresolved FX windows."""
    if max(r["music"] for r in blocks) < .001:
        warn(0, "配乐参考轨近静音，核对导出、静音及增益")
        return
    if "bed" not in blocks[0]:
        unchecked.append("无同增益人声，未核配乐是否按计划混入")
        return
    if not stem and any(covered):
        unchecked.append("缺少独立音效轨，音效覆盖处未单独核配乐")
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
            speech = [r for r in rows if r["voice"] >= .01]
            if len(speech) >= window//2 and sum(r["bed"]**2 for r in speech) > .25*sum(
                    r["voice"]**2 for r in speech):
                current.add("配乐接近或盖过人声，复听是否抢字")
        for issue in sorted(current - pending):
            warn(start*MS, issue)
        pending = current
    if energy:
        report.update(gain=round(dot/energy, 3),
                      correlation=round(dot/math.sqrt(energy*observed), 3) if observed else 0)
    else:
        unchecked.append("无可分离的有效配乐区间，未核配乐增益")


def inspect(manifest, blocks, duration, paths):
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
    if not stem and manifest["events"]:
        unchecked.append("无独立音效轨，不能确认漏混、重复增益或音色")

    def warn(ms, issue, event=None):
        issues.append(dict(at_ms=round(float(ms), 1), issue=issue, id=event))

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
        if action is not None and abs(onset - action*1000/fps) > MS+1000/fps:
            warn(onset, "起响与动作不同步，复看动作帧和素材前导静音", uid)
        if dry and stem:
            # Compare mix minus voice and any approved music with the expected FX.
            energy = sum(r["effects"]**2 for r in rows)
            residual = sum(r["diff"]**2 for r in rows)
            dot = sum(r["dot"] for r in rows)
            gain = dot/energy
            corr = dot/math.sqrt(energy*residual) if residual else 0
            report.update(gain=round(gain, 3), correlation=round(corr, 3))
            if residual < .04*energy:
                warn(onset, "混音中音效疑似漏混或衰减过多", uid)
                continue
            elif corr < .72:
                warn(onset, "波形不符，核对延迟、增益、限幅或其他轨，暂不判响次", uid)
            elif gain >= 1.65:
                warn(onset, "同相增益偏高，疑似重复混入", uid)
            elif gain < .7:
                warn(onset, "混入增益偏低，核对手调与参考轨", uid)
        if dry:
            # Compare what made it into the mix, rather than the expected stem alone.
            observed = max(r["diff"] for r in rows)
            audible = [j for j, r in enumerate(rows) if r["diff"] >= observed*.1]
            actual = (lo+audible[0])*MS
            report["observed_onset_ms"] = actual
            if stem and abs(actual-onset) > MS+1000/fps:
                warn(actual, "混音差值与独立音效轨起响错位，检查延迟", uid)
            gaps = [db(rows[j]["diff"])-db(rows[j]["voice"]) for j in audible if db(rows[j]["voice"]) >= -40]
            if gaps:
                report["relative_db"] = [round(min(gaps), 1), round(max(gaps), 1)]
                if max(gaps) > -3:
                    warn(actual, "音效接近或盖过人声，复听是否抢字", uid)
                if max(gaps) < -27:
                    warn(actual, "音效相对人声偏低，复听能否听见", uid)

    if music:
        check_music(blocks, covered, stem, music_report, warn, unchecked)
    # Report the first block of each continuous anomaly, allowing a block of codec smearing.
    pending = set()
    for j, row in enumerate(blocks):
        current = set()
        if row["peak"] >= .99995:
            current.add("采样峰值触顶，查削波")
        if not any(covered[max(0, j-1):j+2]):
            if stem and db(row["effects"]) > -55:
                current.add("独立音效轨在计划外有声，查多响或尾音")
            if dry and db(row["diff"]) > -42:
                current.add("混音在音效计划外与参考不符，查多响、漏混、其他轨或增益")
        for issue in sorted(current - pending):
            warn(j*MS, issue)
        pending = current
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
    ap.add_argument("--assistant", action="store_true", help="检查助手新混音的 −1 dBTP 上限。用户手调不加此项")
    a = ap.parse_args()
    paths = {k: p for k, p in vars(a).items() if k in ("mix","voice","music","effects") and p}
    if len({p.resolve() for p in paths.values()}) != len(paths):
        raise ValueError("混音、人声、配乐与音效轨不能引用同一文件")
    manifest = json.loads(a.events.read_bytes())
    blocks, duration = measure(paths)
    result = inspect(manifest, blocks, duration, paths)
    loudness, peak, at = master_levels(a.mix)
    result.update(integrated_lufs=loudness, true_peak_dbtp=round(peak, 3) if peak is not None else None,
                  true_peak_at_ms=at, assistant_mix=a.assistant)
    if peak is not None and peak > (-1.0 if a.assistant else 0.0):
        reason = ("助手混音超过 −1 dBTP，调整叠加后重测" if a.assistant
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
