"""Check an aligned mix against approved cue frames, dry voice and/or an effects-only stem."""
import argparse
from array import array
from contextlib import ExitStack
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
import sys

HZ, MS = 48000, 20
BLOCK = HZ * MS // 1000 * 2   # samples, stereo


def db(rms):
    return round(20*math.log10(max(1e-6, rms)), 1)


def power(samples):
    return math.sqrt(sum(x*x for x in samples)/len(samples))


def measure(paths):
    # Decode sequentially without holding a whole programme in memory. Keep L/R separate.
    blocks = []
    with ExitStack() as stack:
        jobs = {}
        for role, path in paths.items():
            cmd = [os.getenv("FFMPEG", "ffmpeg"), "-v", "error", "-nostdin", "-xerror",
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
                row.update(voice=power(voice), diff=power(diff))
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


def inspect(manifest, blocks, duration, paths):
    fps = Fraction(str(manifest["fps"]))
    if not 0 < fps <= 240 or not isinstance(manifest["events"], list):
        raise ValueError("需提供正确的帧率与音效事件数组")
    frames = manifest.get("frames")
    if frames is not None and (type(frames) != int or frames < 1 or abs(frames*1000/fps-duration) > 1000/fps):
        raise ValueError("事件表与混音总长无效或差异超过一帧")
    issues, events, ids = [], [], set()
    covered = bytearray(len(blocks))
    unchecked = ["仅测采样峰值、短时电平和声轨差异。真峰值、音色、听感、收藏归属及剪映引用需另核。"]
    dry, stem = "voice" in paths, "effects" in paths
    if not dry:
        unchecked.append("无同增益人声对照，不能分离混音中的音效或判断抢字")
    if not stem:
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
        report = dict(id=uid, label=ev.get("label", ""), at_ms=round(float(start), 1))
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
            # Least-squares gain and coherence for the residual (mix - dry) versus the expected stem.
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
                current.add("混音在计划外与人声不同，查多响、其他轨或人声增益")
        for issue in sorted(current - pending):
            warn(j*MS, issue)
        pending = current
    return dict(inputs={k: str(v) for k, v in paths.items()}, duration_ms=duration,
                peak_dbfs=db(max(r["peak"] for r in blocks)), events=events,
                issues=sorted(issues, key=lambda x: x["at_ms"]), unchecked=unchecked)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mix", type=Path)
    ap.add_argument("--voice", type=Path, help="同时间线无音效人声")
    ap.add_argument("--effects", type=Path, help="含预定增益、以静音补齐的独立音效轨")
    ap.add_argument("--events", type=Path, required=True)
    a = ap.parse_args()
    paths = {k: p for k, p in vars(a).items() if p and k != "events"}
    if len({p.resolve() for p in paths.values()}) != len(paths):
        raise ValueError("混音、人声与独立音效轨不能引用同一文件")
    manifest = json.loads(a.events.read_bytes())
    blocks, duration = measure(paths)
    result = inspect(manifest, blocks, duration, paths)
    print(json.dumps(result, ensure_ascii=False))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, AttributeError,
            subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
