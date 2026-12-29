"""素材索引和成片共用。只返回风险类别，不把识出的值带入报告。"""
from datetime import date
import re
import unicodedata


# Vision 会把 h 读成 A/n、o 读成 0，或把下划线拆成两个框。只在前缀后允许跨框或换行。
TOKEN = r"[a-z0-9_./+=~-]"
PREFIX = (r"(?:sk[ \t]*-(?:[ \t]*pro[ij][ \t]*-)?|ak[ \t]*_|x[o0]x[bpa][ \t]*-"
          r"|g[han][op][ \t]*_|gh[op](?=[ \t])|bearer(?=\s))")
API_KEY = re.compile(
    rf"""(?<![a-z])(?:
        AKIA(?:[ \t]?[a-z0-9]){{12,16}}[a-z0-9]*
      | {PREFIX}[ \t]*(?:(?:\||\r?\n)[ \t]*)?
        (?=[_-]?[a-z0-9][a-z0-9_-]{{2}})
        (?={TOKEN}{{8}}|{TOKEN}{{3,7}}[ \t]+{TOKEN}{{4}})
        {TOKEN}+(?:[\]］]?[ \t]+(?!{PREFIX}|AKIA|{TOKEN}+@){TOKEN}{{4,}}){{0,2}}
    )""", re.I | re.ASCII | re.X)

PATTERNS = {
    "API 密钥": API_KEY,
    "邮箱": re.compile(r"[\w.+%-]+@\s*[\w.-]+\.[a-zA-Z]{2,}"),
    "身份证号": re.compile(r"(?<![a-zA-Z0-9])\d{6} ?\d{8} ?\d{3}[\dXx](?![a-zA-Z0-9])"),
    "手机号": re.compile(r"(?<![a-zA-Z0-9])(?:\+?86[ -]?)?1[3-9]\d[ -]?(?:\d{4}|\*{4})[ -]?\d{4}(?![a-zA-Z0-9])"),
    "本机用户路径": re.compile(r"(?i)(?:/(?:Users|home)/|[a-z]:\\Users\\|Users\s*[>》＞]\s*)[^/\\\s|>》＞]+"),
}


def redact(text):
    # 索引保守遮除。OCR 读错一位校验码也不能把其余号码存下来。
    text = unicodedata.normalize("NFKC", text)
    for name, pattern in PATTERNS.items():
        text = pattern.sub(f"〔{name}需遮敏〕", text)
    return text


def identity(value):
    digits = value.replace(" ", "").upper()
    if digits[:2] not in "11 12 13 14 15 21 22 23 31 32 33 34 35 36 37 41 42 43 44 45 46 50 51 52 53 54 61 62 63 64 65 71 81 82".split():
        return False
    try:
        birth = date(int(digits[6:10]), int(digits[10:12]), int(digits[12:14]))
    except ValueError:
        return False
    weights = (7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2)
    check = sum(int(n)*w for n,w in zip(digits, weights)) % 11
    return 1800 <= birth.year and birth <= date.today() and digits[-1] == "10X98765432"[check]


def categories(text):
    text = unicodedata.normalize("NFKC", text)
    for name,pattern in PATTERNS.items():
        for hit in pattern.finditer(text):
            if name == "身份证号" and not identity(hit[0]):
                continue
            if name == "手机号" and ("*" in hit[0] or
                    re.search(r"(?:[¥$￥]|\d[.,]|(?:订单|流水|交易)(?:编号|号)\s*[:#]?)\s*$",text[:hit.start()]) or
                    re.match(r"(?:[.,]\d|元|万元|亿元|%|次播放)",text[hit.end():])):
                continue
            yield name
            break


def scan(items):
    """逐块及同一行相邻碎片都看。相距很远的两列数字不能拼成一个号码。"""
    found = set()
    for item in items:
        found.update(categories(item["t"]))
    run, previous = "", None
    for box in sorted(items, key=lambda b:b["x"]):
        gap = box["x"]-previous["x"]-previous["w"] if previous else 1
        if -.01 <= gap <= .035:
            run += (" " if run.lower().endswith("bearer") else "") + box["t"]
            found.update(categories(run))
        else:
            run = box["t"]
        previous = box
    return found
