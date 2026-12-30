"""Local, frame-indexed visual segments. Never write into a draft or overwrite an asset."""
import argparse
import errno
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import motion

FF = [os.getenv("FFMPEG", "ffmpeg"), "-nostdin", "-v", "error", "-xerror"]
PROBE = os.getenv("FFPROBE") or shutil.which("ffprobe")
if not PROBE:
    bundled = Path("/Applications/VideoFusion-macOS.app/Contents/Resources/ffprobe")
    if bundled.is_file():
        PROBE = str(bundled)


def need(test, message):
    if not test:
        raise ValueError(message)


def save_new(source, destination):
    """Keep exclusive creation on removable media that do not implement hard links."""
    try:
        os.link(source, destination)
        return
    except OSError as exc:
        if exc.errno not in {errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOSYS}:
            raise
    target = Path(destination)
    with Path(source).open("rb") as src, target.open("xb") as dst:
        created = os.fstat(dst.fileno())
        try:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
            need(dst.tell() == os.fstat(src.fileno()).st_size, "输出文件未写完")
        except BaseException:
            if target.exists() and os.path.samestat(created, target.lstat()):
                target.unlink()
            raise


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def probe(path):
    need(PROBE, "请指定可用 FFPROBE")
    return json.loads(subprocess.check_output([PROBE, "-v", "error", "-show_streams",
                                               "-of", "json", str(path)]))["streams"]


def check_movie(path, size, fps, frames, alpha):
    streams = probe(path)
    tracks = [s for s in streams if s["codec_type"] == "video"]
    need(len(tracks) == 1 and not any(s["codec_type"] == "audio" for s in streams),
         f"{path} 需要单画面无音轨")
    s = tracks[0]
    need(canvas_matches(s, size) and int(s.get("nb_frames", -1)) == frames
         and Fraction(s["avg_frame_rate"]) == fps and Fraction(s["r_frame_rate"]) == fps
         and abs(float(s.get("start_time", 0))) < 0.001,
         f"{path} 画幅、帧数、帧率或起点不符")
    if alpha:
        need(s["pix_fmt"].startswith("yuva") and s["codec_name"] == "prores", f"{path} 透明格式不符")


def canvas_matches(stream, size):
    """合成输入应已转正为目标像素画布，避免 FFmpeg 自动旋转后切错边。"""
    rotation = next((s["rotation"] for s in stream.get("side_data_list", []) if "rotation" in s),
                    stream.get("tags", {}).get("rotate", 0))
    return ([stream["width"], stream["height"]] == size and float(rotation)%360 == 0 and
            stream.get("sample_aspect_ratio") in (None, "N/A", "0:1", "1:1"))


def interval(v, total):
    a, b = v["a"], v["b"]
    need(type(a) is int and type(b) is int and 0 <= a < b <= total, f"帧区间越界 {a}:{b}")
    return a, b


def layout(part, width, height, plan):
    a, b, name = part["a"], part["b"], part["id"]
    required = {a, (a+b-1)//2, b-1}
    horizontal = ()
    if "safe" in part:
        # 人物侧方可用空间。各帧先扣掉头发、动作和控件，再求交集。
        need(isinstance(part["safe"],dict), f"{name} 请按帧号填写安全框")
        boxes = {int(k): v for k,v in part["safe"].items()}
        need("heads" not in part and required <= boxes.keys() and all(a <= k < b for k in boxes),
             f"{name} 请单独提供首中末帧安全框，人物移动时补极值")
        left, top, right, bottom = 0, 0, width, height
        for x,y,w,h in boxes.values():
            need(0 <= x < x+w <= 1 and 0 <= y < y+h <= 1, f"{name} 安全框须为左上角归一化 x,y,w,h")
            # 归一化后再还原时，消除整像素边缘的浮点尾差。
            left,top = max(left, math.ceil(x*width-1e-8)), max(top, math.ceil(y*height-1e-8))
            right,bottom = min(right, math.floor((x+w)*width+1e-8)), min(bottom, math.floor((y+h)*height+1e-8))
        need(left < right, f"{name} 无共同安全宽度")
        horizontal = (left,right)
    else:
        top, margin = plan["top"], plan["margin"]
        heads = {int(k): y for k, y in part["heads"].items()}
        need(required <= heads.keys() and
             all(a <= k < b and type(y) is int and 0 < y <= height for k, y in heads.items()),
             f"{name} 需首中末帧发顶实测，人物移动时补极值")
        need(type(top) is int and type(margin) is int and margin >= 0, f"{name} 顶边或余量无效")
        bottom = min(heads.values())-margin
    if "zone" in plan:
        bottom = min(bottom, math.floor(plan["zone"][0]*height+1e-8))
    need(0 <= top < bottom <= height, f"{name} 无安全高度")
    rows = part["rows"]
    need(type(rows) is int and 1 <= rows <= 3, f"{name} 须拆页")
    ink = part["ink"]
    need(type(ink) is int and ink > 0, "字高无效")
    bar = part.get("bar", 0)
    need(type(bar) is int and bar >= 0 and (not bar or part["kind"] == "nav"), "进度条高度无效")
    gap = max(1, round(ink * .25))
    capacity = min(3, (bottom-top-bar+gap)//(ink+gap))
    px = ink*360/min(width,height)
    side = f"横坐标 [{left},{right})，" if horizontal else ""
    print(f"{name} 可用{side}纵坐标 [{top},{bottom})，建议最多 {capacity} 行，手机全屏字高 {px:.1f}")
    need(rows <= capacity, f"{name} 空间不足，请拆页或省略")
    if px < 16:
        print(f"复看 {name} 手机字高偏小")
    if bar:
        lo, hi = part["coverage"]
        need(type(lo) is int and type(hi) is int and 0 <= lo <= a < b <= hi <= plan["frames"],
             "导航覆盖范围无效")
    return (top, bottom, *horizontal)


def validate(plan, base=Path(".")):
    if "aspect" in plan:
        from canvas import item_aspect
        item_aspect(plan)
    words = motion.words_for(plan, base)
    w, h = plan["size"]
    total = plan["frames"]
    fps = Fraction(str(plan["fps"]))
    need(all(type(v) is int and v > 0 for v in (w, h, total)) and 0 < fps <= 240, "画布或时基无效")
    if "zone" in plan:
        y0,y1 = plan["zone"]
        need(0 <= y0 < y1 <= 1, "请按画高比例填写字幕带上下沿 zone")
    need(isinstance(plan["basis"], list) and all(isinstance(x,str) and x.strip() for x in plan["basis"]),
         "主轨依据需为文件列表")
    need(plan["stage"] in ("overlay", "cutaways") and plan["parts"] and plan["basis"],
         "请提供阶段、主轨依据和本步片段")
    end, parts, zones = 0, {}, {}
    for p in plan["parts"]:
        key = p["id"]
        need(re.fullmatch(r"[A-Za-z0-9_-]+", key) and key not in parts, "编号重复或无效")
        a, b = interval(p, total)
        need(a >= end, f"{key} 倒序或同轨重叠")
        end = b
        need(p["kind"] in (("card", "nav") if plan["stage"] == "overlay" else ("shot",)),
             f"{key} 不属于当前步骤")
        need(p["role"] in ("强调","解释","补充","举证","导航") and p["content"].strip(), f"{key} 缺用途或内容")
        need((p["role"] == "导航") == (p["kind"] == "nav"), f"{key} 导航用途与类别不一致")
        if p["role"] in ("补充", "举证"):
            need(p.get("evidence", "").strip() and p.get("status") == "已核实", f"{key} 新增事实缺依据")
        if p["kind"] != "shot":
            zones[key] = layout(p, w, h, plan)
        motion.resolve(plan, p, words)
        if "reveal" in p:
            need(type(p["reveal"]) is int and a >= p["reveal"], f"{key} 早于口述揭示帧")
        for other in plan.get("events", []):
            x, y = interval(other, total)
            if a < y and x < b:
                print(f"联看 {key} 与 {other['label']} 帧 [{max(a,x)},{min(b,y)})")
                need(not other.get("block"), f"{key} 与禁放区间冲突")
        parts[key] = p
    return parts, zones


# 软件 ProRes 往返。旧解码器把 8 位样本放在高字节，新版按全范围扩展。
# 先还原原来的量级再取 8 位，关掉会让相邻像素相差 1 的抖动。仍按字节比对。
ALPHA8 = ("alphaextract,format=gray16le,lut=y='if(eq(mod(val,256),0),val,round(val/257)*256)',"
          "scale=sws_dither=none,format=gray")


def decoded(path, size, count):
    w, h = size
    select = ["-map","0:v:0"]
    if Path(path).suffix.lower()==".mov" and os.getenv("LIANG_KOUBO_ALPHA")=="ffmpeg":
        graph = f"[0:v:0]split[video][mask];[mask]{ALPHA8}[a];[video]format=argb[v];[v][a]alphamerge[out]"
        select = ["-filter_complex",graph,"-map","[out]"]
    with subprocess.Popen(FF + ["-i", str(path), *select, "-vsync", "0",
                                "-pix_fmt", "argb", "-f", "rawvideo", "-"], stdout=subprocess.PIPE) as proc:
        try:
            for _ in range(count):
                data = proc.stdout.read(w*h*4)
                need(len(data) == w*h*4, f"{path} 解码帧不足")
                yield data
            need(not proc.stdout.read(1) and not proc.wait(), f"{path} 多余帧或解码失败")
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()


def encode(path, plan, source, count):
    w, h = plan["size"]
    need(path.suffix.lower() == ".mov" and not path.exists(), "请使用不存在的 MOV 路径")
    fps = Fraction(str(plan["fps"]))
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        movie = Path(tmp)/"layer.mov"
        # 系统编码器不可用时可显式选软件编码。两条路径都逐字节回读透明度。
        backend = os.getenv("LIANG_KOUBO_ALPHA", "native")
        need(backend in {"native", "ffmpeg"}, "透明编码仅支持 native 或 ffmpeg")
        if backend == "ffmpeg":
            args = FF + ["-f","rawvideo","-pix_fmt","argb","-s",f"{w}x{h}","-r",str(fps),
                         "-i","-","-c:v","prores_ks","-profile:v","4","-pix_fmt","yuva444p10le",
                         "-alpha_bits","16",str(movie)]
            readback = FF + ["-i",str(movie),"-vf",ALPHA8,"-pix_fmt","gray","-f","rawvideo","-"]
        else:
            tool = Path(tmp)/"alpha"
            subprocess.run(["clang", "-O2", "-fobjc-arc", "-Wno-deprecated-declarations",
                            "-framework", "Foundation", "-framework", "AVFoundation",
                            "-framework", "CoreMedia", "-framework", "CoreVideo",
                            str(Path(__file__).with_name("alpha.m")), "-o", str(tool)], check=True)
            args = [str(tool), str(movie), str(w), str(h), str(fps.numerator), str(fps.denominator)]
            readback = [str(tool), str(movie)]
        expected = hashlib.sha256()
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            try:
                for frame in source:
                    expected.update(frame[::4])
                    proc.stdin.write(frame)
            finally:
                proc.stdin.close()
        need(proc.returncode == 0, f"{backend} 透明轨写入失败")
        check_movie(movie, plan["size"], fps, count, True)
        actual = hashlib.sha256()
        with subprocess.Popen(readback, stdout=subprocess.PIPE) as proc:
            for block in iter(lambda: proc.stdout.read(1024*1024), b""):
                actual.update(block)
            need(proc.wait() == 0, f"{backend} 透明轨解码失败")
        need(expected.digest() == actual.digest(), "全片透明度回读不一致")
        save_new(movie, path)


def segment(plan, part, zone, asset):
    w, h = plan["size"]
    top, bottom = zone[:2]
    x0, x1 = zone[2:] or (0,w)
    bar = part.get("bar", 0)
    count = part["b"]-part["a"]
    still = asset.suffix.lower() == ".png"
    if still:
        s = probe(asset)[0]
        need([s["width"], s["height"]] == [w,h], "PNG 尺寸须等于最终画布")
    else:
        check_movie(asset, [w,h], Fraction(str(plan["fps"])), count, False)
    visible = False
    for raw in decoded(asset, [w,h], 1 if still else count):
        alpha = raw[::4]
        need(not alpha[:top*w].strip(b"\0") and not alpha[(bottom-bar)*w:].strip(b"\0"),
             f"{part['id']} 透明像素越出安全区或占用了进度条")
        if x0 or x1 != w:
            need(not any(alpha[y*w:y*w+x0].strip(b"\0") or alpha[y*w+x1:(y+1)*w].strip(b"\0")
                         for y in range(top,bottom-bar)), f"{part['id']} 贴片越出安全框左右边缘")
        visible |= bool(alpha.strip(b"\0"))
        if not still:
            need(not bar, "动态导航条使用透明 PNG 章节文字")
            yield raw
    need(visible, "空白贴片")
    if still:
        for n in range(part["a"], part["b"]):
            if not bar:
                yield raw
                continue
            lo, hi = part["coverage"]
            inset = (x1-x0)//16
            left = x0+inset
            width = x1-x0-2*inset
            filled = width*(n+1-lo)//(hi-lo)
            row = (bytes(4*left) + bytes.fromhex("ffffcd45")*filled +
                   bytes.fromhex("a0353535")*(width-filled) + bytes(4*(w-left-width)))
            yield raw[:(bottom-bar)*w*4] + row*bar + raw[bottom*w*4:]


def assembled(plan, outputs):
    blank = bytes(plan["size"][0]*plan["size"][1]*4)
    cursor = 0
    for p in plan["parts"]:
        for _ in range(cursor, p["a"]):
            yield blank
        yield from decoded(outputs[p["id"]], plan["size"], p["b"]-p["a"])
        cursor = p["b"]
    for _ in range(cursor, plan["frames"]):
        yield blank


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("action", choices=("check", "build", "verify", "join"))
    parser.add_argument("--id")
    args = parser.parse_args()
    path = args.plan.resolve()
    base = path.parent
    plan = read(path)
    parts, zones = validate(plan, base)
    if args.action == "check":
        print("已检查区间、依据字段、空间及声明的词戳，仍需复核真实来源与画面")
        return
    overlay = plan["stage"] == "overlay"
    need((not args.id or args.action in ("build","verify")) and (args.action!="build" or args.id),
         "build 需要 --id，verify 可用 --id 只核单段")
    need(not args.id or args.id in parts, "未知片段")
    need(args.action != "join" or overlay, "实拍和全屏动画保持独立")
    stamp = path.with_suffix(".stamps.json")
    protected = list(plan["basis"]) + ([plan["track"]] if plan.get("track") else [])
    for p in parts.values():
        protected.extend([p[k] for k in ("output","asset") if k in p])
        protected.extend(p.get("deps", []) + motion.inputs(plan,p))
    need(stamp != path and not stamp.is_symlink() and
         all((base/x).resolve() != stamp for x in protected), "检查记录路径冲突")
    prior = digest(stamp) if stamp.exists() else None
    book = read(stamp) if prior else {"format":"liang-layers-1", "parts":{}}
    need(book["format"] == "liang-layers-1", "检查记录格式不匹配")
    receipts = book["parts"]
    basis = {k: plan[k] for k in ("stage","size","frames","fps")}
    if "zone" in plan:
        basis["zone"] = plan["zone"]
    basis["inputs"] = [(x, digest(base/x)) for x in plan["basis"]]
    paths, signatures = {}, {}
    for key, p in parts.items():
        if args.id and key != args.id:
            continue
        generated = "recipe" in p
        asset = None if generated else base/p["asset"]
        out = base/(p["output"] if overlay else p["asset"])
        need(out.resolve() not in paths.values(), f"{key} 分段文件路径重复")
        paths[key] = out.resolve()
        asset_hash = digest(asset) if asset else None
        names = p.get("deps", []) + motion.inputs(plan,p)
        files = [[x, digest(base/x)] for x in names]
        old = receipts.get(key, {})
        local = not generated and not overlay and "cues" in p
        # 外部单镜只依赖命中的原话、动作和片内帧。完整源文件仍用于防止制作期间被改写。
        # 旧记录第一次复用时按原口径核对，不默许旧源被换掉。
        cues = motion.timing(plan,p,base)["cues"] if local or (args.action=="build" and "cues" in p) else None
        canonical = [{k:v for k,v in c.items() if k!="word"} for c in cues] if local else cues
        scoped = not local or old.get("local_words")
        def stamp_data(use_local):
            if use_local and local:
                explicit = len(p.get("deps", []))
                entries = files[:explicit]+[[plan["words"], fingerprint(canonical)]]
                part = dict(p,cues=canonical)
            else:
                entries,part = files,p
            return entries, fingerprint([basis, part, zones.get(key), asset_hash, entries])
        checked, signature = stamp_data(scoped)
        signatures[key] = signature
        if args.action=="build":
            action_hash = fingerprint(canonical) if cues else None
            if old and not generated and old["asset"] == asset_hash:
                expected = action_hash if scoped else fingerprint(cues)
                need(old.get("actions")==expected, f"{key} 片内动作已变，须先更新画面素材")
                need(old["content"] == p["content"] and old["deps"] == checked,
                     f"{key} 文案或制作源已改，须先更新画面素材")
            count = p["b"]-p["a"]
            if generated:
                cues = motion.resolve(plan,p,motion.words_for(plan,base))
                motion.render(plan,p,zones.get(key),base,cues,out,sys.modules[__name__])
            elif overlay:
                encode(out, plan, segment(plan, p, zones[key], asset), count)
            else:
                check_movie(asset, plan["size"], Fraction(str(plan["fps"])), count, False)
                subprocess.run(FF + ["-i", str(asset), "-map", "0:v:0", "-f", "null", "-"], check=True)
            need((not asset or digest(asset) == asset_hash) and
                 all(digest(base/x) == expected for x,expected in files + basis["inputs"]),
                 "源素材制作期间发生变化")
            deps,signature = stamp_data(True)
            receipts[key] = dict(signature=signature, output=digest(out), asset=asset_hash,local_words=local,
                                 content=p["content"], deps=deps, actions=action_hash)
            print("已核验单段", key, out)
        else:
            need(old.get("signature") == signature and out.is_file() and old["output"] == digest(out),
                 f"{key} 尚未制作、输入已改或输出已过期，禁止复用")
    if plan.get("track") and not args.id and args.action in ("join", "verify"):
        need(overlay, "仅贴片可合成透明轨")
        target = base/plan["track"]
        track_spec = fingerprint([list(signatures.items()), plan["track"]])
        if args.action == "join":
            encode(target, plan, assembled(plan, paths), plan["frames"])
            book["track"] = dict(signature=track_spec, output=digest(target))
            print("已回读全长透明轨", target)
        else:
            old = book.get("track", {})
            need(old.get("signature") == track_spec and target.is_file() and old["output"] == digest(target),
                 "整轨缺失或过期，须重新拼接")
    elif args.action == "join":
        raise ValueError("请指定 track 新路径")
    if args.action == "verify":
        print(f"只核了片段 {args.id}，未核整轨" if args.id else "本步片段及已声明的整轨与记录一致，仍须核对剪映实际引用与合成画面")
        return
    book["parts"] = {k: v for k, v in receipts.items() if k in parts}
    if not plan.get("track"):
        book.pop("track", None)
    need(read(path) == plan and (digest(stamp) if stamp.exists() else None) == prior,
         "方案或检查记录已被改动，本次结果未登记")
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        draft = Path(tmp)/"stamps.json"
        draft.write_text(json.dumps(book, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(draft, stamp)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, subprocess.CalledProcessError) as e:
        sys.exit(f"未通过：{e}")
