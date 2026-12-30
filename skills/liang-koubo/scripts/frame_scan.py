"""本地识字、人脸框和裁切检查。只读源片，失败的帧不能算通过。"""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from layers import FF, PROBE, need

VISION = Path(__file__).with_name('vision.js')


def info(src):
    need(src.is_file() and PROBE, '请提供本地视频及可用的 FFPROBE')
    raw = json.loads(subprocess.check_output([PROBE, '-v', 'error', '-select_streams', 'V:0',
        '-show_streams', '-show_format', '-of', 'json', str(src)]))
    need(raw['streams'], f'{src.name} 无视频流')
    v = raw['streams'][0]
    w, h = v['width'], v['height']
    rotation = next((s['rotation'] for s in v.get('side_data_list', []) if 'rotation' in s),
                    v.get('tags', {}).get('rotate', 0))
    aspect = v.get('sample_aspect_ratio') or '1:1'
    if aspect not in ('N/A', '0:1'):
        w = round(w*float(Fraction(aspect.replace(':', '/'))))
    rotation = float(rotation)
    need(math.isfinite(rotation) and rotation % 90 == 0, '旋转角不是 90° 的整数倍，请核对实际显示画幅')
    if rotation % 180:
        w, h = h, w
    duration = float(v.get('duration') or raw['format']['duration'])
    need(math.isfinite(duration) and duration > 0 and min(w, h) > 0, '画幅或时长无效')
    return duration, w, h


def rect(values):
    x, y, w, h = values
    need(0 <= x < x+w <= 1.000001 and 0 <= y < y+h <= 1.000001, '期望左上角归一化 x,y,w,h')
    return list(values)


def intersects(a, b):
    x, y, w, h = a
    i, j, u, v = b
    return min(x+w, i+u) > max(i, x) and min(y+h, j+v) > max(y, j)


def risks(box, crop, avoid=(), label='脸'):
    x, y, w, h = box
    i, j, u, v = crop
    flags = []
    if min(x-i, y-j, i+u-x-w, j+v-y-h) < -0.0001:
        flags.append(('切' if intersects(box, crop) else '裁掉') + label)
    if min(x, y, 1-x-w, 1-y-h) < 0.012:
        flags.append(label + '贴源片边缘')
    if any(intersects(box, block) for block in avoid):
        flags.append(label + '与避让区重叠')
    return flags


def vision(paths, mode):
    try:
        raw = subprocess.check_output(['osascript', '-l', 'JavaScript', str(VISION), mode, *paths],
                                      stderr=subprocess.PIPE, timeout=120)
        rows = json.loads(raw)
        need(len(rows) == len(paths) and all(isinstance(d, dict) for d in rows), 'Vision 数据不全')
        return rows
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        return [{'error': f'Vision 不可用（{type(error).__name__}）'} for p in paths]


def samples(src, times, mode):
    """按需分小批读图，保持原始样点，不用另一帧冒充缺帧。"""
    base = Path.cwd()
    process = next((p for p in (base, *base.parents) if p.name == '制作过程'), base / '制作过程')
    tmp = base if process / '临时' in base.parents else process / '临时'
    tmp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='footage-', dir=tmp) as folder:
        for idx in range(0, len(times), 16):
            batch = times[idx:idx+16]
            paths, records = [], {}
            for n, t in enumerate(batch):
                file = Path(folder) / f'{n}.jpg'
                job = subprocess.run([*FF, '-ss', f'{t:.6f}', '-i', str(src), '-map', '0:V:0',
                                      '-frames:v', '1', '-vf', 'scale=min(1280\\,iw):-2',
                                      '-q:v', '3', '-y', str(file)], stderr=subprocess.PIPE)
                if not job.returncode and file.exists() and file.stat().st_size:
                    paths.append(file)
                else:
                    records[n] = {'error': '抽帧失败'}
            if paths:
                for file, row in zip(paths, vision(paths, mode)):
                    records[int(file.stem)] = row
                    file.unlink()
            for n, t in enumerate(batch):
                yield dict(records[n], t=round(t, 6))


def faces(args):
    src = args.video.resolve()
    duration, _, _ = info(src)
    a, b = args.start, duration if args.end is None else args.end
    rate = float(Fraction(args.fps))
    need(0 <= a < b <= duration and 0 < rate <= 240, '起止秒数或采样帧率越界')
    times = [a+n/rate for n in range(math.ceil((b-a)*rate-1e-9))]
    need(times, '区间内没有采样点')
    rows = list(samples(src, times, 'faces'))
    missing = False
    issues = []
    for row in rows:
        row['risks'] = sorted({r for box in row.get('faces', []) for r in risks(box, args.crop, args.avoid)})
        if not row.setdefault('faces', []):
            missing = True
            row['error'] = row.get('error') or row.get('faces_error') or '未检出脸，人工复看'
        for msg in row['risks'] + ([row['error']] if row.get('error') else []):
            issues.append(f"{row['t']:.3f}s {msg}")
    return dict(status='unknown' if missing else 'risk' if issues else 'sampled',
                samples=rows, issues=issues, crop=args.crop)


def face_options(f):
    f.add_argument('video', type=Path)
    f.add_argument('--start', type=float, default=0)
    f.add_argument('--end', type=float)
    f.add_argument('--fps', default='2')
    f.add_argument('--crop', default='0,0,1,1')
    f.add_argument('--avoid', action='append', default=[])


def check_faces(args):
    try:
        args.crop = rect(list(map(float, args.crop.split(','))))
        args.avoid = [rect(list(map(float, s.split(',')))) for s in args.avoid]
        result = faces(args)
    except (OSError, KeyError, ValueError, ArithmeticError, TypeError, AttributeError,
            subprocess.SubprocessError) as error:
        result = dict(status='unknown', samples=[], issues=[str(error)], crop=None)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return {'sampled': 0, 'risk': 1, 'unknown': 2}[result['status']]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    face_options(parser)
    sys.exit(check_faces(parser.parse_args()))
