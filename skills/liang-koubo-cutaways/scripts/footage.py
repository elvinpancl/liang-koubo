"""本地镜头检索及动态人脸避让。只写指定索引和可选预览，不改媒体。"""
import argparse
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from html import escape
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve()
SKILLS = HERE.parents[2]
sys.path.insert(0, str(SKILLS / 'liang-koubo/scripts'))
from layers import digest, read, need, FF
from screen_privacy import redact
from frame_scan import VISION, info, rect, risks, samples, face_options, check_faces

VEXT = {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi'}
FORMAT = 'koubo-footage-1'
INDEX_VERSION = 'shots-1'  # 只在切镜、采样或索引字段的含义改变时递增。
ALIASES = HERE.parents[1] / 'references/标签对照.json'


def segments(src, duration):
    # 镜头切点、亮度、对比度和帧间变化共用一次低分辨率解码。
    raw = subprocess.check_output([*FF, '-i', str(src), '-map', '0:V:0', '-an', '-vf',
        "fps=8,scale=160:-2,signalstats,select='gte(scene,0)',metadata=print:file=-",
        '-f', 'null', '-'], text=True)
    spans, buf, start = [], [], 0.
    for block in raw.split('frame:')[1:]:
        data = dict(re.findall(r'(pts_time|YAVG|YLOW|YHIGH|YDIF|scene_score)[:=]([0-9.eE+-]+)', block))
        t = float(data['pts_time'])
        if float(data['scene_score']) >= .22 and start+.25 <= t <= duration-.25:
            spans.append((start, t, buf))
            start, buf = t, []
        buf.append([float(data[k]) for k in ('YAVG', 'YLOW', 'YHIGH', 'YDIF')])
    spans.append((start, duration, buf))
    for a, b, frames in spans:
        flags = []
        if not frames:
            flags.append('画质未查')
        else:
            y, low, high, _ = [sum(seq)/len(seq) for seq in zip(*frames)]
            delta = sum(f[3] for f in frames[1:])/max(1, len(frames)-1)
            if y < 35: flags.append('整体偏暗')
            if y > 220: flags.append('整体偏亮')
            if high-low < 18: flags.append('低对比或缺细节')
            if delta > 22: flags.append('运动剧烈，复查晃动')
        yield dict(start=a, end=b, quality=flags)


def analyze(src, key, local):
    duration, w, h = info(src)
    cw, ch = min(1, h*9/(w*16)), min(1, w*16/(h*9))
    crop = [(1-cw)/2, (1-ch)/2, cw, ch]
    shots = list(segments(src, duration))
    points = []
    for shot in shots:
        a, b = shot['start'], shot['end']
        count = max(1, math.ceil((b-a)/4))
        points += [(shot, a+(n+.5)*(b-a)/count) for n in range(count)]
        shot['samples'] = []
    if local:
        for (shot, t), row in zip(points, samples(src, [t for s,t in points], 'index')):
            row['ocr'] = redact(' '.join(row.get('ocr', [])))
            shot['samples'].append(row)
    need(digest(src) == key, f'{src.name} 分析时原片已变化')
    return dict(path=str(src), sha256=key, duration=duration, size=[w,h], crop=crop, shots=shots)


def notes_for(notes_path, clips):
    if not notes_path: return {}
    by_file = {c['path']: c for c in clips}
    notes = {}
    for note in read(notes_path):
        path = str((notes_path.parent / note['path']).resolve())
        need(path in by_file and path not in notes, f'标注未匹配或文件重复，{path}')
        clip = by_file[path]
        need(note['sha256'] == clip['sha256'], f'{path} 已换源，请重核素材标注和权限')
        last = 0
        for part in note['shots']:
            a, b = part['start'], part['end']
            need(last <= a < b <= clip['duration'], f'{path} 标注倒序、重叠或越界')
            last = b
            need(part.get('role') in (None, '演示', '举证'), '用途须为演示或举证')
            if 'box' in part: rect(part['box'])
            need(isinstance(part.get('keywords', []), list) and
                 all(isinstance(k, str) for k in part.get('keywords', [])), 'keywords 须为词组数组')
        notes[path] = note
    return notes


def load(index):
    data = read(index)
    need(data.get('format') == FORMAT, '非本工具索引，请另选文件名')
    # 96d6fdb、ddb04d9 的切镜和采样相同。只接这两版，识图依赖仍须逐一匹配。
    version, *deps = data['method'].split(':')
    if version == 'dd203d498881bb8296794f3f6515ec7dbf691360ce35bd2e1e66d0fd44f19cde' and len(deps)==2:
        for clip in data['clips']:
            for shot in clip['shots']:
                for row in shot['samples']:
                    row['ocr'] = redact(row.get('ocr',''))
        deps.insert(0, digest(VISION.with_name('screen_privacy.py')))
        version = 'shots-1'
    if version == 'db59d75a871c75a31428c0fb7f43af481e427c8f13b8e74c543ef0f36efeaa5c':
        version = 'shots-1'
    data['method'] = ':'.join([version, *deps])
    return data


def method(disabled):
    return ':'.join([INDEX_VERSION, digest(VISION.with_name('screen_privacy.py')),
                     digest(VISION.with_name('frame_scan.py')), 'off' if disabled else digest(VISION)])


def source_stat(src):
    s = src.stat()
    return [s.st_size, s.st_mtime_ns]


def build(args):
    idx = args.index.resolve()
    need(idx.suffix.lower() == '.json' and not args.index.is_symlink(), '索引请用独立 JSON 路径')
    paths = set()
    for src in args.inputs:
        need(src.is_dir() or src.is_file(), f'{src} 路径无效')
        paths.update(p.resolve() for p in ([src] if src.is_file() else src.rglob('*'))
                     if not p.name.startswith('._') and p.is_file() and p.suffix.lower() in VEXT)
    need(paths, '没有可用视频')
    version = method(args.no_vision)
    prev = load(idx) if idx.exists() else {}
    cache = {c['path']: c for c in prev.get('clips', [])} if prev.get('method') == version else {}
    clips = []
    for src in sorted(paths):
        stamp, c = source_stat(src), cache.get(str(src))
        if args.refresh or not c or c.get('stat') != stamp:
            key = digest(src)
            if args.refresh or not c or c['sha256'] != key:
                c = analyze(src, key, not args.no_vision)
            need(source_stat(src) == stamp, f'{src.name} 建索引时原片已变化')
            c['stat'] = stamp
        clips.append(c)
    notes = args.notes.resolve() if args.notes else None
    need(notes != idx, '不能覆盖标注')
    note_hash = digest(notes) if notes else None
    notes_for(notes, clips)
    obj = dict(format=FORMAT, method=version, clips=clips, notes=str(notes) if notes else None,
               notes_hash=note_hash)
    idx.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=idx.parent, delete=False) as f:
        try:
            json.dump(obj, f, ensure_ascii=False, allow_nan=False)
            f.close()
            os.replace(f.name, idx)
        finally:
            Path(f.name).unlink(missing_ok=True)
    return [{'path': c['path'], 'sha256': c['sha256'], 'shots': len(c['shots'])} for c in clips]


def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\s_-]+", " ", text).strip()


@lru_cache(maxsize=1)
def dictionary():
    return read(ALIASES)


@lru_cache(maxsize=1)
def vocabulary():
    data = dictionary()
    labels = {tag: [*words, tag] for tag,words in data['labels'].items()}
    children = data['children']
    groups = {}

    def add(names, variants):
        words = [normalized(w) for w in variants]
        for name in names:
            groups.setdefault(normalized(name), {}).update(dict.fromkeys(words))

    for name, variants in data['aliases'].items():
        add([name, *variants], [name, *variants])
    for tag, names in labels.items():
        add(names, names)
    # 只向下找。搜「动物」包含猫狗，搜「猫」不扩到狗；同一个中文词可对应多个标签。
    for tag in children:
        pending, seen = [tag], {tag}
        while pending:
            for child in children.get(pending.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    pending.append(child)
                    add(labels[tag], labels[child])
    return {k: tuple(words) for k,words in groups.items()}


@lru_cache(maxsize=512)
def alternatives(term):
    forms = dict.fromkeys((term, *vocabulary().get(term, ())))
    data = dictionary()
    blocked = {tag for key,tags in data['exclude_parts'].items() if key in forms for tag in tags}
    # 在原始中文标签里查包含，不能把命中的单个词再扩成整个家族。
    if re.fullmatch(r'[一-鿿]{2,}',term):
        for tag, words in data['labels'].items():
            if tag not in blocked and any(term in w for w in words):
                forms[normalized(tag)] = None
    # 英文整词匹配，避免 box 命中 boxing。一条查询只编译一次，不逐镜轮询上百个下位词。
    choices = sorted((w for w in forms if w), key=len, reverse=True)
    def word(w):
        if w.isascii(): return r"(?<![a-z])"+re.escape(w)+r"(?![a-z])"
        if len(w)==1: return r"(?<![一-鿿])"+re.escape(w)+r"(?![一-鿿])"
        return re.escape(w)
    pattern = '|'.join(map(word,choices))
    # 文件名、目录和识字里也可能出现「成年猫」「汽车座椅」。只略过这段，保留其余命中。
    skip = {normalized(w) for tag in blocked for w in [tag,*data['labels'][tag]]}
    ignore = re.compile('|'.join(map(word,sorted(skip,key=len,reverse=True)))) if skip else None
    return frozenset(choices)-skip, re.compile(pattern or r'(?!)'), ignore


def match(terms, path, text, labels, ocr):
    fields = [('文件夹', p, 10) for p in reversed(path.parent.parts) if p != path.anchor]
    fields.extend([('文件名', path.stem, 6), ('人工标注', text, 5),
                   *[('系统标签', w, 4) for w in labels], ('识字', ocr, 3)])
    fields = [(kind, normalized(value), weight) for kind, value, weight in fields if value]
    score, reasons, folder = 0, [], False
    for term in terms:
        forms, pattern, ignore = alternatives(normalized(term))
        for kind, value, weight in fields:
            if kind == '系统标签' and value in vocabulary():
                # 系统标签是完整类别。adult_cat 不是成年人，car_seat 不是一辆车。
                if value not in forms:
                    continue
                word = value
            else:
                hit = pattern.search(ignore.sub(' ',value) if ignore else value)
                if not hit:
                    continue
                word = hit.group()
            broad = word in {'sky', 'screen', 'box', 'package'} and word != term
            specific = term == '玩手机' and word in {'texting', 'using a phone', '刷手机', '发消息'}
            score += weight + (2 if word == term or specific else 0) - int(broad)
            folder |= kind == '文件夹'
            clue = value if kind in ('文件夹', '文件名', '系统标签') else word
            reasons.append(f'{term} 命中{kind}「{clue}」' + ('，范围较宽' if broad else ''))
            break
    return score, reasons, folder


def closest(terms, labels):
    def rank(label):
        key = normalized(label)
        near = max((SequenceMatcher(None, t, w).ratio() for t in terms
                    for w in vocabulary().get(key, (key,))), default=0)
        return -near, -labels[label], key
    choices = []
    for label in sorted(labels, key=rank):
        group = vocabulary().get(normalized(label))
        choices.append(f"{group[0]}（{label}）" if group and label != group[0] else label)
    return '、'.join(choices[:4])


def candidate(clip, shot, note, part, terms, role):
    a = max(shot['start'], part.get('start', 0))
    b = min(shot['end'], part.get('end', shot['end']))
    if a >= b: return
    actual = part.get('role')
    source, rights = (note.get(k, '').strip() for k in ('source', 'rights'))
    proof = part.get('proof', '').strip()
    verified = (part.get('verified') is True and actual and source and rights and
                (actual != '举证' or proof))
    if role and (not verified or role != actual): return
    rows = [s for s in shot['samples'] if a <= s['t'] < b]
    boxes = [box for s in rows for box in s.get('faces', [])]
    issues = shot['quality'][:]
    if not verified: issues.append('来源、用途或权限未核')
    if not rows: issues.append('区间未做图像识别')
    if not boxes: issues.append('未检出人脸，复看边缘')
    for s in rows:
        issues += [f"{s['t']:.2f}s {v}" for k, v in s.items() if k.endswith('error')]
        for box in s.get('faces', []):
            issues += [f"{s['t']:.2f}s {v}" for v in risks(box, clip['crop'])]
    if 'box' in part:
        issues += risks(part['box'], clip['crop'], label='主体')
    size = max((box[3] for box in boxes), default=0)
    scale = part.get('scale') or ('近景候选' if size > .35 else '中远景候选' if size else '未定')
    words = list(dict.fromkeys(w for s in rows for w in s.get('labels', [])))
    ocr = ' '.join(dict.fromkeys(s.get('ocr', '') for s in rows))
    text = ' '.join([part.get('scene', ''), part.get('subject', ''), part.get('action', ''),
                     *part.get('keywords', []), scale, proof]).strip()
    score, reasons, folder = match(terms, Path(clip['path']), text, words, ocr)
    if terms and not score: return
    return dict(path=clip['path'], sha256=clip['sha256'], start=a, end=b, source=source or '待核',
                rights=rights or '待核', role=actual or '待核', description=text, labels=words,
                ocr=ocr, score=score, reasons=reasons, folder_match=folder,
                crop=clip['crop'], issues=list(dict.fromkeys(issues)))


def preview(path, hits, message='未匹配到镜头', aspect='9:16'):
    need(path.suffix == '.html' and not path.is_symlink(), '预览请另存为独立 HTML')
    marker = '<!doctype html><!-- koubo-footage -->'
    if path.exists():
        with path.open(encoding='utf-8') as f:
            need(f.read(len(marker)) == marker, '不能覆盖已有文件')
    cards = []
    for row in hits:
        src = Path(row['path'])
        a, b = row['start'], row['end']
        desc = ' · '.join([row['role'], row['source'], row['rights'], row['description'], *row['labels']])
        cards.append(f'<section><h2>{escape(src.name)}　{a:.2f} 至 {b:.2f} 秒</h2>'
                     f'<video controls muted preload="metadata" src="{src.as_uri()}#t={a},{b}"></video>'
                     f'<p>{escape("，".join(row["reasons"]))}</p><p>{escape(desc)}</p><p>{escape(row["ocr"])}</p>'
                     f'<strong>{escape("，".join(row["issues"]))}</strong></section>')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(marker + '<meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>镜头候选</title><style>body{max-width:760px;margin:2em auto;padding:1em;'
        'font:17px/1.6 sans-serif;overflow-wrap:anywhere}video{width:100%;max-height:65vh;background:#222}'
        'strong{color:#973500}section{padding-bottom:1.4em;border-bottom:1px solid #ccc}</style>'
        f'<h1>镜头候选</h1>原片静音预览。对照起止时间复看，标签与 {escape(aspect)} 居中裁切提示不代表授权和成片验收。'
        + (''.join(cards) or f'<p>{escape(message)}</p>'), encoding='utf-8')


def search(args):
    data = load(args.index)
    # 索引保留旧版 crop 供旧工具读取。复用同一批切镜、识字和脸框，按本次画幅重算裁框。
    aspect = getattr(args, 'aspect', '9:16')
    tw, th = map(int, aspect.split(':'))
    need(args.limit >= 1, '候选数须为正')
    need(data['method'] == method(data['method'].endswith(':off')), '索引工具已变，请重新索引')
    notes = Path(data['notes']) if data['notes'] else None
    if notes: need(digest(notes) == data['notes_hash'], '标注有变，请带 --notes 重新索引')
    bound = notes_for(notes, data['clips'])
    terms = list(dict.fromkeys(' '.join(args.query).casefold().split()))
    hits, labels = [], Counter()
    for clip in data['clips']:
        if 'size' in clip:
            w, h = clip['size']
            cw, ch = min(1, h*tw/(w*th)), min(1, w*th/(h*tw))
            clip['crop'] = [(1-cw)/2, (1-ch)/2, cw, ch]
        else:
            need(aspect == '9:16', '旧索引缺原素材尺寸，请先用 index --refresh 更新')
        path = Path(clip['path'])
        need(path.is_absolute() and path.suffix.lower() in VEXT and path.is_file() and
             (clip.get('stat') == source_stat(path) or digest(path) == clip['sha256']),
             f'{path.name} 已换源，请重新索引')
        note = bound.get(str(path), {})
        if path.parent.name:
            labels[path.parent.name] += 1
        for part in note.get('shots', []):
            labels.update(part.get('keywords', []))
        for shot in clip['shots']:
            for sample in shot['samples']:
                labels.update(sample.get('labels', []))
            for part in note.get('shots', [{}]):
                hit = candidate(clip, shot, note, part, terms, args.role)
                if hit: hits.append(dict(hit, aspect=aspect))
    hits.sort(key=lambda h: (not h['folder_match'], -h['score'], len(h['issues']), h['path'], h['start']))
    hits = hits[:args.limit]
    message = ''
    if not hits:
        choices = closest(terms, labels)
        message = '未匹配到镜头。' + (f'可试库中相近标签 {choices}' if choices else '暂无标签，请用文件名或补标注')
        if args.role:
            message += f'。仍须核实「{args.role}」用途和授权'
        print(message, file=sys.stderr)  # 标准输出继续返回 JSON 数组。
    if args.preview: preview(args.preview, hits, message, aspect)
    return hits


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('index', help='更新所列素材的镜头索引')
    b.add_argument('index', type=Path)
    b.add_argument('inputs', type=Path, nargs='+')
    b.add_argument('--notes', type=Path)
    b.add_argument('--no-vision', action='store_true')
    b.add_argument('--refresh', action='store_true')
    q = sub.add_parser('search', help='关键词匹配已标注或识别出的镜头')
    q.add_argument('index', type=Path)
    q.add_argument('query', nargs='*')
    q.add_argument('--role', choices=['演示','举证'])
    q.add_argument('--limit', type=int, default=10)
    q.add_argument('--aspect', choices=['9:16','16:9','4:3'], default='9:16', help='目标成片画幅，按比例居中裁切检查脸和主体')
    q.add_argument('--preview', type=Path)
    f = sub.add_parser('faces', help='扫描动态人脸和裁切、遮挡风险')
    face_options(f)
    args = p.parse_args()
    if args.cmd == 'faces':
        return check_faces(args)
    try:
        result = build(args) if args.cmd == 'index' else search(args)
    except (OSError, KeyError, ValueError, ArithmeticError, TypeError, AttributeError,
            subprocess.SubprocessError) as error:
        p.error(str(error))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    sys.exit(main())
