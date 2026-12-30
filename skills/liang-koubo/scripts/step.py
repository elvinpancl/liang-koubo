"""Claim one review stage per user request in a koubo project (macOS)."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
import sys

# Step numbers identify responsibilities. The two visual layers can be reviewed in either order.
ORDER = ("script", "cut", "captions", "overlay", "cutaways", "sound", "export")
SAMPLES = {"overlay": "sample", "cutaways": "cutaway-sample"}
STAGES = ORDER + tuple(SAMPLES.values())


def visual_stage(stage, style=None, *, from_sample=False):
    """Keep style choices scoped to one layer. Missing evidence never means production."""
    if stage not in SAMPLES:
        if style is not None:
            raise ValueError("--style 只用于本轮要做的花字或解释画面。")
        return stage
    label = "花字" if stage == "overlay" else "解释画面"
    if style is None:
        if from_sample:
            raise ValueError(f"请先让用户选定{label}风格。只说「继续」不能选款，沿用当前样片，不重做。")
        return SAMPLES[stage]
    layer, _, value = style.partition(":")
    if layer != stage or not (re.fullmatch(r"[A-Z](?:[+][A-Z])*|指定|沿用|授权", value)
                              or (not from_sample and value == "局部")
                              or (not from_sample and stage == "overlay" and value == "进度条")):
        raise ValueError(f"需要本批{label}的选择依据，例如 --style {stage}:B。两层不能代选。")
    return stage


def next_stage(previous, *, cutaways_first=False, style=None):
    for layer, sample in SAMPLES.items():
        if previous == sample:
            return visual_stage(layer, style, from_sample=True)
    if previous == "export":
        raise ValueError("成片导出是第 7 步，流程已经结束。")
    if cutaways_first and previous in ("captions", "cutaways", "overlay"):
        stage = {"captions": "cutaways", "cutaways": "overlay", "overlay": "sound"}[previous]
    else:
        stage = ORDER[ORDER.index(previous) + 1]
    return visual_stage(stage, style)


def claim(project, request, stage, *, verify=False, style=None, after=None):
    if not request.strip() or stage not in STAGES:
        raise ValueError("需要稳定的用户消息标识和一个有效步骤。")
    key = hashlib.sha256(request.strip().encode()).hexdigest()
    folder = project / "制作过程"
    if not verify:
        folder.mkdir(exist_ok=True)
    path = folder / ".koubo-step.json"
    # Lock the persistent directory, not the JSON inode replaced below.
    # A killed writer can leave an orphan temp file, never an empty ledger.
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        claims = {}
        if path.is_symlink():
            raise ValueError("步骤记录不能是链接，请核对项目目录。")
        if path.exists():
            last = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(last, dict) or last.get("stage") not in STAGES
                    or not isinstance(last.get("request"), str) or not last["request"]):
                raise ValueError("本轮记录格式异常，请核对交接。")
            # Old files cover only the most recent user request.
            claims = last.get("claims", {last["request"]: last["stage"]})
            if (not isinstance(claims, dict) or claims.get(last["request"]) != last["stage"]
                    or any(value not in STAGES for value in claims.values())):
                raise ValueError("步骤记录不一致，请核对交接。")
            if last["request"] == key:
                if last["stage"] != stage:
                    raise ValueError(f"本轮已锁定 {last['stage']}，禁止再做 {stage}。交付后结束本轮。")
                if not verify and last.get("style") != style:
                    raise ValueError("本轮的选款依据已变化，请核对用户原话与当前版本。")
                return
            if key in claims:
                raise ValueError(f"这是已处理的旧请求（{claims[key]}），不得覆盖当前步骤。")
            if after in SAMPLES and last["stage"] == SAMPLES[after]:
                raise ValueError(f"上一轮只领了选样，不能当作 {after} 正式版通过。请核对交接和选款。")
        if verify:
            raise ValueError("当前步骤与本次请求不符，未写入。")
        claims[key] = stage
        state = {"request": key, "stage": stage, "claims": claims}
        if style is not None:
            state["style"] = style
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder,
                                         prefix=".koubo-step.", delete=False) as stream:
            try:
                json.dump(state, stream)
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(stream.name, path)
            finally:
                Path(stream.name).unlink(missing_ok=True)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description="从批次根目录运行，从标准输入读本轮用户消息标识。")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--start", action="store_true", help="新批次")
    choice.add_argument("--after", choices=STAGES, help="用户已审并要求推进的上一项")
    choice.add_argument("--only", choices=STAGES, help="有依据的单项、选样或返修")
    choice.add_argument("--verify", choices=STAGES, help="只核对当前请求与步骤，不领取、不写入")
    parser.add_argument("--style", metavar="图层:选款",
                        help="仅按用户本条或本批选择填写，如 overlay:B、cutaways:A。未定先出同段选样。")
    parser.add_argument("--cutaways-first", action="store_true",
                        help="配合 --after，按交接中先审空镜、再补花字的次序推进")
    args = parser.parse_args()
    if args.cutaways_first and not args.after:
        parser.error("--cutaways-first 仅与 --after 一起使用")
    try:
        if args.verify:
            if args.style is not None:
                raise ValueError("--verify 只核对已领取的标识，无需 --style。")
            stage = args.verify
        elif args.after:
            stage = next_stage(args.after, cutaways_first=args.cutaways_first, style=args.style)
        else:
            stage = visual_stage(args.only or "script", args.style)
        if sys.stdin.isatty():
            raise ValueError("请从标准输入传入用户消息标识。")
        claim(Path.cwd(), sys.stdin.read(), stage, verify=args.verify is not None, style=args.style, after=args.after)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(stage)


if __name__ == "__main__":
    main()
