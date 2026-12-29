"""原声词戳、重说定位和同帧专名联查。只在明确给出 --out 时新建一份词戳。"""
import argparse
import difflib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True


def stamped_terms(text, count):
    """词级、数位级或单字级。保留数字符号，不给无声标点另分时间戳。"""
    latin = r"[A-Za-z]+(?:['’][A-Za-z]+)*"
    number = r"\d+(?:[.．:/：／]\d+)*"
    char = r"[^\W_]"
    units = list(text)
    marks = (r"(?P<prefix>(?:[+＋−－¥￥$＄€£-][ 　]*)+(?:[.．][ 　]*)?|(?<![\d.．])[.．][ 　]*)(?=\d)"
             r"|(?<=\d)[ 　]*(?:[.．:/：／][ 　]*(?=\d)|[%％‰‱℃℉°])")
    for m in re.finditer(marks, text):
        sign = m.group().strip().replace(" ", "").replace("　", "")
        if m["prefix"]:
            units[m.end()] = sign + units[m.end()]
        else:
            units[m.start()-1] += sign
    choices = set()
    for pattern in (latin+"|"+number, latin+r"|\d+", latin, r"[a-zA-Z0-9]+",
                    number, r"\d+", char):
        spans = [m.span() for m in re.finditer(pattern+"|"+char, text)]
        if len(spans) == count:
            choices.add(tuple("".join(units[i] for i in range(a,b)
                                      if text[i].isalnum() or text[i] in "'’") for a,b in spans))
    if not count or len(choices) != 1:
        raise ValueError(f"未核，词元和 {count} 个时间戳无法唯一配对，请核对中英混排和数字")
    return choices.pop()


def tokens(part):
    """只接收能一一对应的词元。禁止给一句带句级时码的长句均摊时间。"""
    text = part["text"]
    stamp = part.get("timestamp", part.get("ts"))
    if stamp is None:
        yield dict(text=text, start=part["start"], end=part["end"])
        return
    if not isinstance(stamp, list):
        raise ValueError("需给出毫秒起止对列表")
    terms = stamped_terms(text, len(stamp))
    for word, (a, b) in zip(terms, stamp):
        yield dict(text=word, start=a, end=b)


def canonical(records):
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list):
        raise ValueError("词戳需为 JSON 数组或 FunASR 输出")
    words = []
    for record in records:
        parts = record.get("parts") or record.get("sentence_info") or [record]
        for part in parts:
            if "sentence_info" in record and part.get("timestamp") is None and not part.get("ts"):
                raise ValueError("仅有句级起止，需重新取得词级时间戳")
            for w in tokens(part):
                a, b, text = w["start"], w["end"], w["text"]
                if (not isinstance(text, str) or not text.strip() or
                        type(a) is not int or type(b) is not int or
                        a < (words[-1]["end"] if words else 0) or b <= a):
                    raise ValueError(f"第 {len(words)+1} 个词为空、毫秒时间无效或重叠，请核对分窗和偏移")
                words.append(w)
    if not words:
        raise ValueError("没有带时间的词")
    return words


def read_words(file):
    raw = file.read_text(encoding="utf-8-sig")
    try:
        records = json.loads(raw)
    except json.JSONDecodeError:
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    return canonical(records)


def temporary(root):
    folder = Path(root) / "制作过程/临时"
    folder.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix="voice-", dir=folder)


def transcribe(video, root, models):
    paths = [sorted(models.glob(pattern)) for pattern in
             ("speech_seaco_paraformer*", "speech_fsmn_vad*", "punc_ct-transformer*")]
    if any(len(p) != 1 or not (p[0]/"model.pt").is_file() for p in paths):
        raise ValueError("本地模型缺失或不唯一，传 --models 指向已有模型目录，或传 --words")
    os.environ.update(HF_HUB_OFFLINE="1", MODELSCOPE_OFFLINE="1")
    from funasr import AutoModel
    with temporary(root) as d:
        audio = str(Path(d)/"voice.wav")
        subprocess.run([os.environ.get("LIANG_FFMPEG", "ffmpeg"), "-nostdin", "-v", "error",
                        "-i", str(video.resolve(strict=True)), "-map", "0:a:0", "-ac", "1",
                        "-ar", "16000", "-c:a", "pcm_s16le", audio], check=True)
        model = AutoModel(model=str(paths[0][0].resolve()), vad_model=str(paths[1][0].resolve()),
                          punc_model=str(paths[2][0].resolve()), disable_update=True,
                          disable_pbar=True, device="cpu", ncpu=3)
        return canonical(model.generate(input=audio, batch_size_s=80, sentence_timestamp=True,
                                        disable_pbar=True))


def recognize(files, reader=None):
    """整帧和两种裁图共用一个识字接口，离线回放也要逐张返回结果。"""
    if reader is None:
        from frame_scan import vision
        reader = vision
    rows = reader(files, "captions")
    if not isinstance(rows, list) or len(rows) != len(files):
        raise ValueError("实画识字返回张数不符")
    for file,row in zip(files,rows):
        if not isinstance(row.get("items"),list) or row.get("error"):
            raise ValueError(f"{file.name} 识字失败，{row.get('error', '未返回结果')}，可传 --ocr")
        yield row["items"]


def frames(video, times, root=None, *, reader=None):
    """读取整幅画面。临时帧留在系统临时目录，项目和素材盘只读。"""
    if reader is None and sys.platform != "darwin":
        raise ValueError("本地画面识别需 macOS Vision，也可传已有 --ocr 数据")
    path = str(video.resolve(strict=True))
    ff = os.getenv("LIANG_FFMPEG") or os.getenv("FFMPEG", "ffmpeg")
    for offset in range(0, len(times), 20):
        batch = times[offset:offset+20]
        with tempfile.TemporaryDirectory(prefix="koubo-ocr-") as folder:
            files = [Path(folder)/f"{at}.jpg" for at in batch]
            for at, file in zip(batch, files):
                if at < 0:
                    raise ValueError("取图时间不能为负")
                subprocess.run([ff, "-nostdin", "-v", "error", "-xerror", "-ss", f"{at/1000:.3f}",
                                "-i", path, "-map", "0:V:0", "-frames:v", "1", "-q:v", "2", str(file)],
                               check=True, stderr=subprocess.PIPE)
                if not file.is_file() or not file.stat().st_size:
                    raise ValueError(f"{at} 毫秒无法取图")
            for at,items in zip(batch,recognize(files,reader)):
                yield {"ms": at, "items": items}


def read_frames(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list) or not data:
        raise ValueError("画面识字需为非空数组")
    for f in data:
        if type(f["ms"]) is not int or f["ms"] < 0 or not isinstance(f["items"], list):
            raise ValueError("识字采样毫秒或文字块无效")
        for it in f["items"]:
            if not isinstance(it["t"], str) or not all(type(it[k]) in (int, float)
                    and math.isfinite(it[k]) and 0 <= it[k] <= 1 for k in ("x","y","w","h")):
                raise ValueError("文字或归一化文字坐标无效")
    return sorted(data, key=lambda f: f["ms"])


def retakes(words):
    """重复七字以上的原声可连前后比较。略去重叠的重复窗口和纯填充词。"""
    text, positions = [], []
    for i, w in enumerate(words):
        for ch in w["text"].lower():
            if ch.isalnum():
                text.append(ch)
                positions.append(i)
    joined = "".join(text)
    seen, skip = {}, 0
    for i in range(len(joined)-6):
        key = joined[i:i+7]
        j = seen.get(key)
        seen[key] = i
        if j is None or i < skip or i-j < 7 or len(set(key)) < 3:
            continue
        size = 7
        while i+size < len(joined) and j+size < i and joined[i+size] == joined[j+size]:
            size += 1
        skip = i+size
        yield (words[positions[j]]["start"], words[positions[i]]["start"], joined[i:skip][:35])


def compare_terms(words, samples, terms):
    """只提示同一时间附近的差异。标题或页面出现的词不一定是讲者所说。"""
    sampled = False
    for f in samples:
        sampled = True
        t = f["ms"]
        around = [w["text"] for w in words if w["start"] < t+1300 and w["end"] > t-1300]
        screen = " ".join(it["t"] for it in f["items"])
        if not screen.strip():
            yield f"{t} 毫秒未识出画面文字，术语未核"
            continue
        visible = terms or sorted(set(re.findall(r"[A-Za-z][a-zA-Z0-9_-]{2,}", screen)))
        for term in visible:
            found = re.search(r"(?<![A-Za-z0-9])"+re.escape(term)+r"(?![A-Za-z0-9])", screen, re.I)
            if not found:
                yield f"{t} 毫秒画面未找到「{term}」，未核"
                continue
            if found.group() != term:
                yield f"{t} 毫秒，指定「{term}」，画面「{found.group()}」，大小写未核"
                continue
            norm = lambda s: "".join(c for c in s.lower() if c.isalnum())
            candidates = [" ".join(around[i:i+n]) for i in range(len(around)) for n in (1,2,3)]
            heard = max(candidates, key=lambda s: difflib.SequenceMatcher(None, norm(term), norm(s)).ratio(), default="")
            if heard != term:
                yield f"{t} 毫秒，画面「{term}」，附近识别候选「{heard}」，需回听"
    if not sampled:
        yield "缺识字样本，术语未核"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--words", type=Path, help="已有原片或成片词戳")
    p.add_argument("--media", type=Path, help="本地音视频，未提供词戳时由本地 FunASR 转写第一音轨")
    p.add_argument("--models", type=Path, default=Path.home()/".cache/modelscope/hub/models/iic")
    p.add_argument("--project", type=Path, default=Path("."))
    p.add_argument("--out", type=Path, help="新建标准词戳文件，不覆盖已有文件")
    p.add_argument("--term", action="append", default=[], help="只联查指定术语，可重复")
    scan = p.add_mutually_exclusive_group()
    scan.add_argument("--ocr", type=Path)
    scan.add_argument("--scan-ms", type=int, nargs="+", help="原片疑点毫秒，用于抽帧识字")
    args = p.parse_args()
    if not args.words and not args.media or args.scan_ms and not args.media:
        p.error("需要 --words 或 --media，抽帧时必须指定 --media")
    if args.term and not (args.ocr or args.scan_ms):
        p.error("术语联查同时传 --ocr 或 --scan-ms")
    if not args.words and not args.out:
        p.error("转写需指定新的 --out")
    words = read_words(args.words) if args.words else transcribe(args.media, args.project, args.models)
    print(f"共 {len(words)} 词，末词结束于 {words[-1]['end']} 毫秒")
    for a, b, fragment in retakes(words):
        print(f"重说候选，{a} 与 {b} 毫秒共同出现「{fragment}」，连两端语境比对")
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(words, f, ensure_ascii=False)
    if args.ocr or args.scan_ms:
        samples = read_frames(args.ocr) if args.ocr else frames(args.media, sorted(set(args.scan_ms)), args.project)
        for issue in compare_terms(words, samples, args.term):
            print(issue)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError,
            RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit(f"未完成原声核对，{e}")
