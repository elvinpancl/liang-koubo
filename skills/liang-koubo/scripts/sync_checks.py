"""只读联查保留字、成片词戳和实际画面。识别结果仅用于发现疑点。"""
from bisect import bisect_right
from collections import Counter
import difflib
import json
import re
import sys
from fractions import Fraction

from statistics import median

sys.dont_write_bytecode = True
import check_timeline as timeline
import screen_privacy
import speech_check
import voice


def spoken_cues(cues, exceptions):
    mapped = [text for a,b,text in cues]
    if exceptions is None:
        return mapped
    data = json.loads(exceptions.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("换写记录需为数组")
    used = set()
    for edit in data:
        n, src = edit["cue"], edit["source"]
        if (type(n) is not int or not 1 <= n <= len(mapped) or n in used or
                not isinstance(src, str) or not timeline.words(src) or
                edit["subtitle"] != mapped[n-1] or not isinstance(edit["reason"], str)
                or not edit["reason"].strip()):
            raise ValueError(f"换写记录第 {n} 条缺依据、重复或与当前字幕不符")
        print(f"第 {n} 条按既有换写复核「{src}」→「{mapped[n-1]}」，{edit['reason']}")
        mapped[n-1] = src
        used.add(n)
    return mapped


def compare_text(root, item, cues, spoken, edit_map=None):
    if type(item) is not int or item < 1:
        raise ValueError("项目联查需指定条目序号，从 1 起")
    file = root/"制作过程/当前剪辑时间线.json"
    raw = file.read_bytes()
    issues = timeline.check(root, item)
    if issues:
        return issues
    if raw != file.read_bytes():
        return ["时间线已更新，请按当前版本重新核对"]
    data = json.loads(raw)
    entry = data["items"][item-1]
    frames = timeline.inserted_timeline(edit_map, data, item)[0] if edit_map else entry["frames"]
    duration = round(1000 * frames / Fraction(str(data["fps"])))
    if cues[-1][1] > duration:
        issues.append(f"第 {len(cues)} 条字幕结束 {cues[-1][1]} 毫秒，超过片尾 {duration} 毫秒")
    # The cut verifier already mapped moved openings and approved deletions.
    source = "".join(c["text"] for c in entry["clips"])
    actual = "".join(spoken)
    if timeline.quantities(source) != timeline.quantities(actual):
        issues.append("字幕与保留字的数字或单位不符，请核对口语换写")
    expected, received = ([s for _,s in timeline.marked(t)] for t in (source, actual))
    # ASR 的字母大小写不能证明漏字。指定专名原样核对，保留数字和单位检查。
    def letters(tokens):
        return [c.lower() if c.isascii() and c.isalpha() else c for c in tokens]
    left, right = letters(expected), letters(received)
    if left != right:
        owners = [i for i, line in enumerate(spoken) for s in timeline.marked(line)]
        for tag, a, b, c, d in difflib.SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            i = owners[min(c,len(owners)-1)] if owners else 0
            x, y = "".join(expected[a:b]), "".join(received[c:d])
            alert = "否定或条件" if re.search(r"不|未|没|无|非|只|除|才|若|须|别|勿", x+y) else "保留字"
            issues.append(f"第 {i+1} 条附近 {cues[i][0]} 毫秒，{alert}差异，"
                          f"时间线「{x[:45]}」，字幕「{y[:45]}」")
    return issues


def visible(text):
    return "".join(s for _,s in timeline.marked(text))


def rows_of(items):
    """按高度分行，再从左往右拼被识字器拆开的词。坐标原点在左上。"""
    def center(b):
        return b["y"]+b["h"]/2
    rows = []
    for box in sorted(items, key=center):
        if not box["t"].strip():
            continue
        if not rows or abs(center(box)-center(rows[-1][0])) > max(.012, box["h"]*.55):
            rows.append([])
        rows[-1].append(box)
    for row in rows:
        text = visible("".join(b["t"] for b in sorted(row, key=lambda b:b["x"])))
        yield (median(map(center,row)), median(b["h"] for b in row), text, row)


def scene_words(samples, cues, terms):
    """靠同屏字幕证明是另一个物件的字。不能单凭出现次数删掉反复烧错的字。"""
    script = "\n".join(visible(t).casefold() for t in [*(s for _,_,s in cues),*terms])
    starts = [a for a,_,_ in cues]
    seen, apart = {}, set()
    for sample in samples:
        ms,items = sample["ms"],sample["items"]
        i = bisect_right(starts,ms)-1
        if i < 0 or ms >= cues[i][1] or len(items) < 2:
            continue
        for box in items:
            word = visible(box["t"]).casefold()
            if (len(word)<2 or word in script or
                    re.search(r"[\d零〇一二两三四五六七八九十百千万亿不没未无非别勿否甭]",word)):
                continue
            seen.setdefault(word,set()).add(i)
            if word in apart:
                continue
            # 至少有一次能独立读对正片字幕，且旁边这个框和字幕有间距。
            for y,h,text,row in rows_of(b for b in items if b is not box):
                if text != visible(cues[i][2]):
                    continue
                if (abs(box["y"]+box["h"]/2-y)>.6*h or
                        min(b["x"] for b in row)-box["x"]-box["w"]>.03 or
                        box["x"]-max(b["x"]+b["w"] for b in row)>.03):
                    apart.add(word)
    return {word for word in apart if len(seen[word]) >= 5}


def privacy_hits(samples):
    """先扫整幅原始识字框，不能先裁字幕带或去掉场景里的常驻文字。"""
    hits=set()
    for sample in samples:
        previous = None
        for y,h,_,items in rows_of(sample["items"]):
            hits.update((sample["ms"],kind) for kind in screen_privacy.scan(items))
            # 只给密钥前缀续接相邻行，避免把不同行的普通数字拼成证件或电话。
            if previous and y - previous[0] <= 2 * max(previous[1], h):
                text = previous[2] + "\n" + min(items, key=lambda b:b["x"])["t"]
                if screen_privacy.API_KEY.search(text):
                    hits.add((sample["ms"], "API 密钥"))
            previous = y, h, max(items, key=lambda b:b["x"])["t"]
    return hits


def group_samples(samples, cues):
    starts = [a for a,_,_ in cues]
    groups = [dict() for _ in cues]
    for sample in samples:
        t = sample["ms"]
        i = bisect_right(starts, t)-1
        if i >= 0 and t < cues[i][1]:
            groups[i][t] = list(rows_of(sample["items"]))
    return groups


def band(groups, cues, fallback):
    """仅用与当句全文一致的行投票。每条字幕最多一票，不用动画标题凑样本。"""
    if not 0 <= fallback[0] < fallback[1] <= 1:
        raise ValueError("字幕带坐标需在 0 到 1 内且自上而下")
    votes = []
    for group, (_,_,text) in zip(groups,cues):
        want = visible(text)
        if len(want) < 2:
            continue
        hits = [(y,h) for rows in group.values() for y,h,s,_ in rows if s == want and h > 0]
        if hits and max(y for y,_ in hits)-min(y for y,_ in hits) <= .03:
            votes.append((median(y for y,_ in hits), median(h for _,h in hits)))
    if len(votes) >= 3:
        middle = median(y for y,_ in votes)
        stable = [(y,h) for y,h in votes if abs(y-middle) <= .025]
        if len(stable) >= max(3, len(votes)*.65, len(cues)*.20):
            y, h = (median(seq) for seq in zip(*stable))
            half = max(.025, .88*h, max(abs(c-y) for c,_ in stable)+.6*h)
            return (max(0,y-half), min(1,y+half)), len(stable)
    return fallback, 0


PARTICLES = set("的地得了着过吗啊呀呢吧嘛啦哇")
SIMILAR = ("己已巳", "未末", "土士", "人入", "日目", "口囗", "干千", "木术", "侯候", "问间",
           "晴睛", "辨辩", "狠很", "休体", "吧把", "令今", "戊戌", "牛午", "哨稍")


def minor(want, seen, terms, confirmed):
    if not want or not seen:
        return False
    changes = [(tag,i,j,k,l) for tag,i,j,k,l in
               difflib.SequenceMatcher(None,want,seen,autojunk=False).get_opcodes() if tag!="equal"]
    if len(changes) != 1:
        return False
    _,i,j,k,l = changes[0]
    if max(j-i,l-k) != 1:
        return False
    if (speech_check.protected(want,terms).intersection(range(i,j)) or
            speech_check.protected(seen,terms).intersection(range(k,l))):
        return False
    # 有另一帧读对全句时，可排除单个普通字的漏识。整句、专名、数字和否定始终核查。
    if confirmed and k == l and len(want) >= 4:
        return True
    pair = want[i:j]+seen[k:l]
    return set(pair) <= PARTICLES or (len(pair) == 2 and any(set(pair) <= set(g) for g in SIMILAR))


def clipped(boxes, zone):
    lo,hi = zone
    return any(b["x"]<=.01 or b["x"]+b["w"]>=.99 or b["y"]<lo or b["y"]+b["h"]>hi
               for b in boxes)


def frame_result(rows, expected, zone, terms, confirmed=False):
    lo, hi = zone
    chosen = [row for row in rows if lo <= row[0] <= hi]
    if not chosen:
        return "risk", "字幕带未识出文字，查漏句或遮挡"
    if len(chosen)>1:
        return "risk", f"检出 {len(chosen)} 行，查掉行、重叠或画面文字"
    _,_,seen,boxes = chosen[0]
    if clipped(boxes, zone):
        return "risk", "文字贴边或越出字幕带，查遮挡"
    if seen == expected:
        return "ok", ""
    if minor(expected, seen, terms, confirmed):
        return "minor", ""
    # 只有一帧明确读出不同的数、额外的否定，也留下该帧。空白和普通漏识仍看补帧结果。
    digits = r"[0-9零〇一二两三四五六七八九十百千万亿兆]"
    changed_number = (bool(re.search(digits,seen)) and
                      (re.findall(digits,seen) != re.findall(digits,expected)
                       or timeline.quantities(seen) != timeline.quantities(expected)))
    added_negative = any(seen.count(c) > expected.count(c) for c in "不没无未非别勿否甭")
    level = "critical" if changed_number or added_negative else "risk"
    if screen_privacy.scan(boxes) or any(screen_privacy.categories(expected)):
        return level,"实画与字幕不符，含需遮敏的文字，查错字、缺字或遮挡"
    return level, f"实画「{seen[:45]}」与字幕「{expected[:45]}」不符，查错字、缺字或遮挡"


def width_check(text, readings, units, terms):
    """仅辅助区分虚字漏识和叠字误识，不能据此排除普通等长错字。"""
    want = visible(text)
    guesses = [s for s in readings if s]
    if not want or not guesses:
        return None
    # 内部全角标点占一格。英文、数字、边缘标点宽度不定，不按等宽估。
    fixed = re.fullmatch(r"[一-鿿](?:[一-鿿，、。！？；：]*[一-鿿])?",text)
    delta = units-len(text) if units and fixed else None
    for i,ch in enumerate(want):
        if ch not in PARTICLES:
            continue
        omitted = want[:i]+want[i+1:]
        if omitted not in guesses:
            continue
        if delta is not None and delta <= -.58:
            return "critical", f"实画白字比字幕「{text}」短约 {-delta:.1f} 字，查是否漏了「{ch}」"
        if delta is None:
            if len(guesses) >= 2 and set(guesses) == {omitted}:
                return "risk", f"多次未读出「{ch}」，字宽无可靠参照，查字幕「{text}」"
            continue
        if any(m.start() <= i < m.end() for term in terms for m in re.finditer(re.escape(visible(term)),want)):
            continue
        # 有的读法吞字，有的在同一处乱猜。稳定读成另一个字就保留疑点。
        if (abs(delta) <= .40 and all(s == omitted or (len(s) == len(want)
                and s[:i]+s[i+1:] == omitted and not speech_check.IMPORTANT.search(s[i])) for s in guesses)
                and all(s == omitted or guesses.count(s) == 1 for s in guesses)):
            return "minor",""
    # 生僻字可能用较宽的备用字体。仅在叠字以外全文相同、各次读法不稳定时降级。
    if delta is not None and -.40 <= delta <= .90 and len(set(guesses)) >= 2:
        for match in re.finditer(r"([一-鿿])\1{2,}", want):
            a,b = match.span()
            if (len(want)-(b-a) >= 3 and not speech_check.protected(want,terms).intersection(range(a,b))
                    and all(len(s) == len(want) and s[:a] == want[:a] and s[b:] == want[b:]
                            and not speech_check.IMPORTANT.search(s[a:b]) for s in guesses)):
                return "minor",""
    return None


def rescan(groups, cues, area, terms, recheck):
    """同一帧的两次重认不算两票。仍保留其他时刻的数字、否定和版面问题。"""
    todo, refs = {}, {}
    for group,(_,_,text) in zip(groups,cues):
        want = visible(text)
        levels = {t:frame_result(rows,want,area,terms)[0] for t,rows in group.items()}
        ok = [t for t,level in levels.items() if level == "ok"]
        if ok:
            refs[ok[0]] = text
        if len(ok) > len(group)/2 and "critical" not in levels.values():
            continue
        for t,rows in group.items():
            inside = [r for r in rows if area[0] <= r[0] <= area[1]]
            if levels[t] != "ok" and (not inside or (len(inside)==1 and not clipped(inside[0][3],area))):
                todo[t] = (text,inside[0][2] if inside else "")
    if not todo:
        return {}
    evidence = recheck(sorted(todo),area,refs)
    decisions = {}
    for t,(text,full) in todo.items():
        variants,units = evidence[t]
        guesses = [full]
        for boxes in variants:
            rows = list(rows_of(boxes))
            if frame_result(rows,visible(text),(0,1),terms)[0] == "ok":
                decisions[t] = ("ok","")
                break
            if len(rows) == 1:
                guesses.append(rows[0][2])
        else:
            result = width_check(text,guesses,units,terms)
            if result:
                decisions[t] = result
            elif len(guesses)==3 and guesses[1] and guesses[1] == guesses[2] != full:
                # 两种放大均读出同一个错字，不能被全图偶然的虚字漏识盖住。
                level,msg = frame_result(rows,visible(text),(0,1),terms)
                if level in ("critical","risk"):
                    decisions[t] = level,msg
    recovered = sum(level == "ok" for level,_ in decisions.values())
    print(f"字幕带两种放大复认 {len(todo)} 帧，读对 {recovered} 帧")
    return decisions


def inspect_frames(samples, cues, zone, *, terms=(), retry=None, recheck=None, visual=None):
    samples = list(samples)
    props = scene_words(samples,cues,terms)
    private, scanned = set(), set()
    def clean(ms,items):
        if visual is not None:
            scanned.add(ms)
            private.update(privacy_hits([dict(ms=ms,items=items)]))
        if len(items)<2 or not props:
            return items
        return [b for b in items if visible(b["t"]).casefold() not in props]
    def prepare(rows):
        return (dict(ms=s["ms"],items=clean(s["ms"],s["items"])) for s in rows)
    groups = group_samples(prepare(samples), cues)
    area, votes = band(groups, cues, zone)
    wanted = [visible(text) for _,_,text in cues]
    if retry:
        # 原生视频先扫中间帧，只对不一致的字幕补取两个不同时刻。
        extra = set()
        for i,group in enumerate(groups):
            if not group or all(frame_result(rows,wanted[i],area,terms)[0] != "ok"
                                for rows in group.values()):
                a,b,_ = cues[i]
                extra.update(t for t in (a+(b-a)//4, a+3*(b-a)//4) if t not in group)
        if extra:
            for group,more in zip(groups,group_samples(prepare(retry(sorted(extra))), cues)):
                group.update(more)
            area,votes = band(groups,cues,zone)
    how = f"自动定位，{votes} 条一致" if votes else "样本不足或分散，采用备用范围"
    seen = sum(bool(g) for g in groups)
    print(f"实画取样覆盖 {seen}/{len(cues)} 条，字幕带 {area[0]:.3f} 至 {area[1]:.3f}（{how}）")
    if props:
        print(f"独立画面文字 {len(props)} 种，跨至少 5 条字幕，仅在字幕对照时略过")
    def again(*args):
        return {ms:([clean(ms,v) for v in variants],units)
                for ms,(variants,units) in recheck(*args).items()}
    decisions = rescan(groups,cues,area,terms,again) if recheck else {}
    if visual is not None:
        visual.update(band=area if votes else None, private=sorted(private))
        if private:
            visual["scanned_ms"] = sorted(scanned)
    issues, slight, retried = [], [], []
    for i,group in enumerate(groups):
        if not group:
            issues.append(f"第 {i+1} 条 {cues[i][0]} 毫秒缺实画样本")
            continue
        def results_for(confirmed):
            return [(t,*(decisions.get(t) or frame_result(rows,wanted[i],area,terms,confirmed)))
                    for t,rows in group.items()]
        results = results_for(False)
        if any(r[1]=="ok" for r in results) and any(r[1]=="risk" for r in results):
            results = results_for(True)
        counts = Counter(status for _,status,_ in results)
        if counts["critical"] or counts["risk"] > len(results)/2 or (not counts["ok"] and counts["risk"] >= counts["minor"]):
            level = "critical" if counts["critical"] else "risk"
            messages = Counter(msg for _,status,msg in results if status == level)
            message = messages.most_common(1)[0][0]
            at = next(t for t,_,msg in results if msg == message)
            issues.append(f"第 {i+1} 条 {at} 毫秒 {message}")
        elif not counts["ok"]:
            slight.append(i+1)
        elif len(counts)>1:
            retried.append(i+1)
    if slight or retried:
        def which(ids):
            return "第 "+"、".join(map(str,ids))+" 条" if ids else "无"
        print(f"识字轻微差异 {len(slight)} 条（虚字、形近字或叠字，{which(slight)}），"
              f"另有 {len(retried)} 条其他时刻能读对（{which(retried)}）")
    return issues


def inspect_video(video, cues, zone, *, project=None, terms=(), reader=None, visual=None):
    """可注入 reader(paths, "captions")，逐图返回含 items 的字典。文件名为毫秒值及可选的 -zoom/-gray。"""
    import caption_pixels
    def grab(times):
        options = {"reader":reader} if reader is not None else {}
        return voice.frames(video,times,project,**options)
    def recheck(times,area,refs):
        return caption_pixels.reread(video,times,area,refs,reader=reader)
    samples = grab([(a+b)//2 for a,b,_ in cues])
    return inspect_frames(samples,cues,zone,terms=terms,retry=grab,recheck=recheck,visual=visual)


def audit(cues, project=None, item=None, *, words=None, dry_words=None, listen=False, terms=(), unchecked=None,
          video=None, ocr=None, zone=(.60,.90), exceptions=None, slack=100, visual=None, edit_map=None):
    if exceptions and not project:
        raise ValueError("换写须对照当前项目和条目")
    if video and ocr:
        raise ValueError("原生视频与已提取的识字结果只能选一种")
    spoken = spoken_cues(cues, exceptions)
    issues = compare_text(project,item,cues,spoken,edit_map) if project is not None else []
    if words or dry_words or listen:
        data,source,timed = speech_check.select(project,item,dry_words,words)
        if not timed:
            note = "原片按段定位，未核成片起止音。精确对时请传同时间线干声词戳"
            if unchecked is None:
                print(note)
            else:
                unchecked.append(note)
        issues.extend(speech_check.align(data,cues,spoken,slack,terms=terms,source=source,timed=timed))
    if video:
        issues.extend(inspect_video(video,cues,zone,project=project,terms=terms,visual=visual))
    elif ocr:
        issues.extend(inspect_frames(voice.read_frames(ocr),cues,zone,terms=terms,visual=visual))
    return issues
