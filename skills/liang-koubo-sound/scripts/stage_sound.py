"""Generate a new, unregistered sound draft from explicitly supplied local media. No editor access."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "liang-koubo" / "scripts"))
from layers import check_movie, need, probe


def uid():
    return str(uuid.uuid4()).upper()


def empty_project(schema, name, fps, duration, size):
    """Use only version and empty schema sections, never the old tracks, IDs, paths or device info."""
    src = json.loads(schema.read_text(encoding="utf-8-sig"))
    materials, keys = src["materials"], src["keyframes"]
    need({"videos","audios","speeds"} <= set(materials) and
         isinstance(keys, dict) and {"videos","audios"} <= set(keys)
         and type(src["version"]) is int and re.fullmatch(r"[0-9.]+", src["new_version"]),
         "需兼容的明文草稿结构，请核实模板版本")
    def empty(fields):
        return {k: [] for k in fields if re.fullmatch(r"[a-z_]+", k)}
    return dict(id=uid(), name=name, version=src["version"], new_version=src["new_version"],
                fps=float(fps), duration=duration, canvas_config=dict(width=size[0],height=size[1],ratio="original"),
                color_space=0, config=dict(attachment_info=[], maintrack_adsorb=True, video_mute=False),
                cover=None, source="default", platform={}, last_modified_platform={},
                tracks=[], materials=empty(materials), keyframes=empty(keys), relationships=[],
                keyframe_graph_list=[], free_render_index_mode_on=False, render_index_track_mode_on=False)


def track(project, label, video=False):
    rows = project["tracks"]
    rows.append(dict(id=uid(), type="video" if video else "audio", attribute=0, flag=0,
                     is_default_name=False, name=f"{len(rows)+1:02d} {label}", segments=[]))
    return rows[-1]["segments"]


def add(project, lane, path, label, start, end, gain_db=0, *, picture=False):
    need(type(gain_db) in (float,int) and math.isfinite(gain_db) and -100 <= gain_db <= 20,
         f"{label} 需核实分贝增益")
    gain = 0.0 if picture else 10**(gain_db/20)
    length = end-start
    key, speed = uid(), uid()
    item = dict(id=key, path=str(path), local_material_id=uid(), category_id="", category_name="local")
    clip = None
    if picture:
        canvas = project["canvas_config"]
        crop = dict(upper_left_x=0., upper_left_y=0., upper_right_x=1., upper_right_y=0.,
                    lower_left_x=0., lower_left_y=1., lower_right_x=1., lower_right_y=1.)
        item.update(type="video", material_id=key, material_name=label, duration=length, check_flag=63487,
                    has_audio=False, width=canvas["width"], height=canvas["height"], crop=crop,
                    crop_ratio="free", crop_scale=1., audio_fade=None, media_path="", is_unified_beauty_mode=False)
        clip = dict(alpha=1., flip=dict(horizontal=False,vertical=False), rotation=0.,
                    scale=dict(x=1.,y=1.), transform=dict(x=0.,y=0.))
    else:
        streams = probe(path)
        need(len(streams)==1 and streams[0]["codec_type"]=="audio", f"{label} 需要单条独立音频")
        s = streams[0]
        need(int(s["sample_rate"])==48000 and s["channels"]==2 and s["codec_name"].startswith("pcm_"),
             f"{label} 需已对时的 48 kHz 双声道 PCM 片段")
        actual = round(int(s["duration_ts"])*Fraction(s["time_base"])*1_000_000)
        need(abs(actual-length)<=50, f"{label} 与帧段长度不符，请按帧段补齐前后静音，不叠底音")
        length = min(length, actual)
        item.update(type="extract_music", music_id=key, name=label, duration=actual, check_flag=3,
                    app_id=0, source_platform=0, copyright_limit_type="none", wave_points=[])
    m = project["materials"]
    m["videos" if picture else "audios"].append(item)
    m["speeds"].append(dict(id=speed, type="speed", mode=0, speed=1., curve_speed=None))
    part = dict(id=uid(), material_id=key, target_timerange=dict(start=start,duration=length),
                source_timerange=dict(start=0,duration=length), speed=1., volume=gain, last_nonzero_volume=gain or 1.,
                extra_material_refs=[speed], reverse=False, visible=True, track_attribute=0, track_render_index=0,
                clip=clip, is_tone_modify=False, render_index=0 if picture else 1,
                keyframe_refs=[], common_keyframes=[], hdr_settings=None, enable_adjust=not picture)
    if picture:
        part["uniform_scale"] = dict(on=True,value=1.)
    lane.append(part)


def assemble(a):
    spec = json.loads(a.plan.read_text(encoding="utf-8-sig"))
    fps, count, size = Fraction(str(spec["fps"])), spec["frames"], spec["size"]
    need(fps>0 and type(count) is int and count>0 and len(size)==2, "核对帧率、帧数和画幅")
    def us(frame):
        return round(frame*1_000_000/fps)
    effects, music = spec["events"], spec.get("music_segments", [])
    need(isinstance(effects,list) and isinstance(music,list), "音效和配乐段须分别列出")
    need(spec.get("music") is bool(music), "有配乐需逐段登记，未选曲时 music 为 false 且不带配乐段")
    need(not music or a.music_choice.strip(), "加曲须按用户本条选定依据传 --music-choice")
    picture, voice = a.picture.resolve(strict=True), a.voice.resolve(strict=True)
    check_movie(picture, size, fps, count, False)
    result = empty_project(a.schema, a.staging.name, fps, us(count), size)
    add(result, track(result,"已审画面",True), picture, "已审画面",0,us(count),picture=True)
    add(result, track(result,"原录人声"), voice, "原录人声",0,us(count),spec.get("voice_gain_db",0))
    lanes, seen = {}, set()
    files = [p for p in a.parts.iterdir() if p.is_file() and p.suffix.lower()==".wav"] if a.parts else []
    for is_music, rows in ((False,effects),(True,music)):
        for row in sorted(rows, key=lambda r:r["a"]):
            key, start, end = row["id"], row["a"], row["b"]
            need(isinstance(key,str) and key.strip() and key not in seen
                 and type(start) is type(end) is int and 0<=start<end<=count,
                 f"检查编号和帧段 {key}")
            seen.add(key)
            if "file" in row:
                path = (a.plan.parent/row["file"]).resolve(strict=True)
            else:
                matches = [f for f in files if f.stem==key or f.stem.startswith(key+" ")]
                need(len(matches)==1, f"{key} 缺唯一独立音频，请在事件内写 file 或传 --parts")
                path = matches[0].resolve(strict=True)
            need(path!=voice, f"{key} 不能重复引用全长人声")
            group = "配乐" if is_music else "音效 · "+row.get("track","动作")
            if group not in lanes:
                lanes[group] = track(result,group)
            lane = lanes[group]
            if lane:
                prev = lane[-1]["target_timerange"]
                need(prev["start"]+prev["duration"]<=us(start), f"{key} 轨内重叠，需分轨")
            add(result,lane,path,f"{key} {row.get('label',group)}",us(start),us(end),row.get("gain_db",0))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="同版事件表，音效和音乐须各自单段可调")
    parser.add_argument("--schema", type=Path, required=True, help="兼容明文 draft_info.json，只读版本与栏目")
    parser.add_argument("--picture", type=Path, required=True, help="同版无声画面")
    parser.add_argument("--voice", type=Path, required=True, help="同起点的完整人声")
    parser.add_argument("--parts", type=Path, help="可选，单段 WAV 文件名以编号和空格开头")
    parser.add_argument("--music-choice", default="", help="用户本条明确选定的版本与依据，不能代替授权")
    parser.add_argument("--staging", type=Path, required=True, help="新建 staging/草稿名，不写草稿库")
    parser.add_argument("--check", action="store_true", help="只核对方案和素材，不写暂存目录")
    a = parser.parse_args()
    dst = a.staging
    need(dst.parent.name=="staging" and dst.name not in ("",".","..") and dst.name.strip()
         and not dst.exists() and not dst.is_symlink() and not dst.parent.is_symlink(),
         "只写 staging 下尚不存在的新草稿名，拒绝覆盖或写入链接")
    content = assemble(a)
    if not a.check:
        meta = dict(draft_id=content["id"], draft_name=dst.name, draft_cover="draft_cover.jpg",
                    draft_materials=[dict(type=0,value=[])], tm_duration=content["duration"])
        dst.mkdir(parents=True,exist_ok=False)
        for file, obj in (("draft_content.json",content),("draft_meta_info.json",meta)):
            with (dst/file).open("x",encoding="utf-8") as f:
                json.dump(obj,f,ensure_ascii=False,allow_nan=False)
            need(json.loads((dst/file).read_text(encoding="utf-8"))==obj,"暂存草稿回读不符")
    print(json.dumps(dict(staged=not a.check, installed=False, frames=round(content["duration"]*content["fps"]/1e6),
                          tracks={tr["name"]:len(tr["segments"]) for tr in content["tracks"]}),ensure_ascii=False))


if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, subprocess.SubprocessError) as exc:
        sys.exit(f"未建成声音草稿，请检查明文结构、素材和轨段。{exc}")
