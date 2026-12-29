"""听写只提供复听线索。原片按保留词序拼接，不把原片时间戳冒充成片时间。"""
from collections import Counter
import difflib
from fractions import Fraction
from itertools import groupby
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

import check_timeline as timeline
import voice


def original(project, item):
    """兼容逐段转写、按源片分组的 JSONL 和单机位保留词闭区间。"""
    folder = project / "制作过程"
    data = json.loads((folder/"当前剪辑时间线.json").read_bytes())
    clips = data["items"][item-1]["clips"]
    fps = Fraction(str(data["fps"]))
    files = [folder/"原片转写.jsonl", folder/"原片转写.json"]
    texts = [clip.get("asr_text") for clip in clips]
    if not all(texts):
        src = next((p for p in files if p.is_file()), None)
        if src is None or not all("words" in c or "word_indices" in c for c in clips):
            return None
        records = {}
        sources = {(project / c["src"]).resolve() for c in clips}
        if src.suffix == ".jsonl":
            for line in src.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("src"):
                    key = (project / row["src"]).resolve()
                    if key not in sources:
                        continue
                else:
                    matches = [p for p in sources if p.name == row["file"]]
                    if not matches:
                        continue
                    if len(matches) != 1:
                        raise ValueError(f'无法区分同名原片 {row["file"]}')
                    key = matches[0]
                if key in records:
                    raise ValueError(f"原片转写重复，无法确定 {key.name}")
                records[key] = row
        else:
            if len(sources) != 1:
                raise ValueError("单份原片转写无法匹配多个来源")
            records[sources.pop()] = json.loads(src.read_bytes())
        cache = {}
        for n, clip in enumerate(clips):
            name = (project / clip["src"]).resolve()
            if name not in cache:
                if name not in records:
                    raise ValueError(f"{name} 缺原片转写")
                cache[name] = voice.canonical(records[name])
            words = cache[name]
            ids = clip.get("words")
            if ids is None:
                a, b = clip["word_indices"]
                ids = range(a, b+1)
            if not ids or any(type(k) is not int or not 0 <= k < len(words) for k in ids):
                raise ValueError(f"{name} 保留词序号无效")
            texts[n] = "".join(words[k]["text"] for k in ids)
    return [dict(text=text, start=round(c["frame"]*1000/fps),
                 end=round((c["frame"]+c["frames"])*1000/fps)) for c,text in zip(clips,texts)]


def select(project, item, dry_words, words):
    if dry_words:
        return voice.read_words(dry_words), "干声", True
    if project:
        segments = original(project, item)
        if segments:
            return segments, "原片", False
    if words:
        return voice.read_words(words), "成片", True
    raise ValueError("未找到能按保留词序还原的原片转写，请提供同时间线 --dry-words")


# 先保护会改变结论的词，再消除常见同音误听。专名可由项目明确给出。
IMPORTANT = re.compile(r"[A-Za-z0-9零〇一二两三四五六七八九十百千万亿兆点半%％不没未无非别勿莫否禁拒甭错]|不能|无需")
SURNAME = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦许何吕张孔曹金魏陶姜谢邹苏潘范彭马方黄萧林徐唐罗梁宋段袁邓刘郭胡高丁顾董叶钟陆冉曾蔡肖孟严程白戴廖翟邱"
NAMES = re.compile(fr"(?<=姓)[{SURNAME}]|[老小][{SURNAME}]|"
                   fr"[{SURNAME}][一-鿿]{{1,2}}(?=说|老师|总|先生|女士|认为|表示|告诉|$)|"
                   r"[一-鿿]{2,4}(?=公司|集团|科技|软件|手机|品牌|模型|APP)|"
                   r"微信|支付宝|抖音|豆包|小米|华为|腾讯|飞书|剪映|小红书|"
                   r"openai|chatgpt|gpt|claude|codex|gemini|iphone|deepseek|[a-z]+(?=[-\d])", re.I)
PARTICLES = set("的啊呀呢吧嘛啦哇呗哦哈呃嗯哎哟诶噢唉吗么")
COMMON = ("拍排", "板版", "性形", "他她它", "的得地", "再在", "做作", "账帐", "像象", "带戴", "是事式市", "需须", "刻客", "域育")
SOUNDS = {ch: group[0] for group in COMMON for ch in group}


def pronunciation(strings):
    """本机系统注音。其他环境只合并确定的常见同音字，不下载词典。"""
    if not strings or sys.platform != "darwin":
        return {}
    js = """ObjC.import('Foundation');
function run(argv) {
    return JSON.stringify(argv.map(s =>
      $(s).stringByApplyingTransformReverse($.NSStringTransformMandarinToLatin, false).js));
}"""
    try:
        result = subprocess.run(["osascript", "-l", "JavaScript", "-e", js, "--", *strings],
                                text=True, capture_output=True, timeout=12, check=True)
        sounds = json.loads(result.stdout)
        if isinstance(sounds, list) and len(strings) == len(sounds):
            return dict(zip(strings, sounds))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return {}


def protected(tokens, terms, *, listening=False):
    text = "".join(tokens)
    # 一个数字词元可能连着正负号、小数点或百分号。把文字范围映回词元。
    guard = set()
    for m in NAMES.finditer(text):
        end = m.end()
        # 句末的「比较高的」「老张啊」容易被姓氏规则多圈一个虚字。指定专名始终整词保护。
        if listening and end == len(text) and m[0][0] in SURNAME and m[0][-1] in PARTICLES:
            end -= 1
        guard.update(range(m.start(),end))
    for term in terms:
        name = "".join(s for _,s in timeline.marked(term))
        if name:
            for m in re.finditer(re.escape(name), text, re.I):
                guard.update(range(m.start(),m.end()))
    slots, pos = set(), 0
    for i, token in enumerate(tokens):
        if (IMPORTANT.search(token) and (not listening or not re.fullmatch("[a-z]+",token))) or any(
                index in guard for index in range(pos,pos+len(token))):
            slots.add(i)
        pos += len(token)
    return slots


def split_run(run, phrases):
    """只拆定稿相邻的英文词。允许其中一词少听或多听一个字母，绝不改听写原字。"""
    word = run.casefold()
    for phrase in phrases:
        if word == "".join(phrase):
            return phrase
    for phrase in phrases:
        if abs(len(word)-sum(map(len,phrase))) > 1:
            continue
        for i in range(len(phrase)):
            left, right = "".join(phrase[:i]), "".join(phrase[i+1:])
            middle = word[len(left):len(word)-len(right)]
            if middle and word.startswith(left) and word.endswith(right):
                return [*phrase[:i],middle,*phrase[i+1:]]
    return [word]


def flatten(texts, reference=None):
    """保留英文整词、数字符号及每词首尾的时间索引，支持相邻英文被听写成一串。"""
    chunks = list(texts)
    owners = [i for i,text in enumerate(chunks) for _ in timeline.words(text)]
    marks = [s for _,s in timeline.marked("".join(chunks))]
    raw, phrases = " ".join(chunks), []
    if reference is not None:
        raw = re.sub(r"(?i)(?<=[a-z])\s+(?=[a-z])", "", "".join(chunks))
        for latin,group in groupby(reference,lambda s: bool(re.fullmatch("[a-z]+",s))):
            phrase = list(group)
            if latin and len(phrase)>1:
                phrases.append(phrase)
    tokens, slots, at = [], [], 0
    for run in re.findall(r"[A-Za-z]+|[^\W_]", raw):
        for part in split_run(run,phrases) if len(run)>1 else [run]:
            end = at+len(part)
            tokens.append("".join(marks[at:end]))
            slots.append((owners[at], owners[end-1]))
            at = end
    return tokens, slots


def misheard(word, heard, counts):
    """仅归并高频普通词的漏字母、重读。整词消失或换成另一词仍报。"""
    if (counts[word] < 2 or counts[heard] or not re.fullmatch("[a-z]{2,}", word)
            or not re.fullmatch("[a-z]+", heard)):
        return False
    if len(word) == len(heard):
        return len(set(heard)) == 1 and heard[0] in word
    longer, shorter = sorted((word, heard), key=len, reverse=True)
    return any(longer[:j]+longer[j+1:] == shorter for j in range(len(longer)))


def toneless(value):
    # 只去四声，保留 ü 的两点。lü 和 lu 仍是两种音。
    return unicodedata.normalize("NFD",value).translate(dict.fromkeys(map(ord,"\u0304\u0301\u030c\u0300")))


def align(words, cues, spoken, slack, *, terms=(), source="成片", timed=True):
    if type(slack) is not int or slack < 0:
        raise ValueError("起音复听阈值须为非负整数毫秒")
    subs, owner = flatten(spoken)
    expected = [s.casefold() for s in subs]
    heard, at = flatten((w["text"] for w in words), expected)
    actual = [s.casefold() for s in heard]
    counts = Counter(w for w in expected if re.fullmatch("[a-z]{2,}",w))
    if not expected or not actual:
        return ["缺少可对齐的口播或字幕文字"]
    # 产品、人名和指定词连同数字、否定先锁住。画面核对仍保护每个英文字母。
    proper = [word for word in subs if re.fullmatch("[a-zA-Z]+",word) and not word.islower() and not word.isupper()]
    names = (*terms, *proper)
    before_guard, after_guard = (protected(ts, names, listening=True) for ts in (expected,actual))
    issues, matches, changes = [], {}, []
    for tag,i,j,k,l in difflib.SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes():
        if tag == "equal":
            matches.update(zip(range(i,j), range(k,l)))
            continue
        blocks = [(i,j,k,l)]
        if tag == "replace" and j-i == l-k and any(re.fullmatch("[a-z]+",t) for t in expected[i:j]+actual[k:l]):
            blocks = [(a,a+1,b,b+1) for a,b in zip(range(i,j),range(k,l))]
        for a,b,c,d in blocks:
            x, y = "".join(expected[a:b]), "".join(actual[c:d])
            soft = not before_guard.intersection(range(a,b)) and not after_guard.intersection(range(c,d))
            changes.append((a,b,c,d,x,y,soft))
    sounds = pronunciation(sorted({w for *_,x,y,soft in changes if soft and len(x)==len(y)
                                    for w in (x,y) if re.fullmatch("[一-鿿]+", w)}))
    ignored, by_cue = Counter(), {}
    for i,j,k,l,before,after,soft in changes:
        reason = None
        if soft and set(before+after) <= PARTICLES:
            reason = "语气词和「的」"
        elif soft and j-i == l-k == 1 and misheard(before,after,counts):
            reason = "重复英文误听"
        elif soft and j-i == l-k and not set(before+after).intersection("买卖哪那") and (
                all(SOUNDS.get(x,x) == SOUNDS.get(y,y) for x,y in zip(expected[i:j], actual[k:l])) or
                (sounds.get(before) and toneless(sounds[before]) == toneless(sounds.get(after,"")))):
            reason = "同音"
        if reason:
            if j-i == l-k:
                matches.update(zip(range(i,j), range(k,l)))
            ignored[reason] += 1
            continue
        left = words[at[min(k,len(at)-1)][0]]["start"]
        right = words[at[max(l-1,k) if k<len(at) else -1][1]]["end"]
        n = owner[min(i,len(owner)-1)][0]
        detail = f"字幕原话「{''.join(subs[i:j])[:40]}」，{source}识别「{''.join(heard[k:l])[:40]}」"
        by_cue.setdefault(n, []).append((left, right, detail))
    for n, differences in by_cue.items():
        left = max(0, min(a for a,_,_ in differences)-800)
        right = max(b for _,b,_ in differences)+800
        details = "，".join(msg for _,_,msg in differences)
        issues.append(f"第 {n+1} 条，{details}，复听 {left} 至 {right} 毫秒")
    skipped = "，".join(f"{key} {value} 处" for key,value in ignored.items())
    note = f"，略过{skipped}" if skipped else ""
    print(f"听写取自{source}{note}，文字差异 {len(changes)-sum(ignored.values())} 处，待听 {len(issues)} 条")
    if not timed:
        return issues
    for i, (n,_) in enumerate(owner):
        if i not in matches:
            continue
        a, b, _ = cues[n]
        k = matches[i]
        if i == 0 or n != owner[i-1][0]:
            start = words[at[k][0]]["start"]
            if k and at[k-1][1] == at[k][0]:
                issues.append(f"第 {n+1} 条在词内换屏，{a} 毫秒待核")
            elif abs(start-a) > slack:
                issues.append(f"第 {n+1} 条起音 {start} 毫秒，字幕 {a} 毫秒，偏差 {a-start:+d} 毫秒")
        if i == len(owner)-1 or n != owner[i+1][0]:
            end = words[at[k][1]]["end"]
            if end-b > slack or b-end > max(450,slack):
                issues.append(f"第 {n+1} 条尾音 {end} 毫秒，字幕结束 {b} 毫秒待核")
    return issues
