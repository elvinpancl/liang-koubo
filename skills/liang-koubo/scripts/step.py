"""Claim one review stage per user request in a koubo project (macOS)."""
import argparse
import fcntl
import hashlib
import json
import os
import tempfile
from pathlib import Path
import sys

# Sample selection is conditional. Publication always requires a separate instruction.
ORDER = ("script", "cut", "captions", "overlay", "sound", "cutaways",
         "export", "titles", "cover")
STAGES = ORDER + ("sample", "publish")


def next_stage(previous):
    if previous == "sample":
        return "overlay"
    if previous in ("cover", "publish"):
        raise ValueError("制作已结束。投稿须有本批明确指令，不能自动推进。")
    return ORDER[ORDER.index(previous) + 1]


def claim(project, request, stage, *, verify=False):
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
                return
            if key in claims:
                raise ValueError(f"这是已处理的旧请求（{claims[key]}），不得覆盖当前步骤。")
        if verify:
            raise ValueError("当前步骤与本次请求不符，未写入。")
        claims[key] = stage
        state = {"request": key, "stage": stage, "claims": claims}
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
    args = parser.parse_args()
    try:
        stage = "script" if args.start else args.only or args.verify or next_stage(args.after)
        if sys.stdin.isatty():
            raise ValueError("请从标准输入传入用户消息标识。")
        claim(Path.cwd(), sys.stdin.read(), stage, verify=args.verify is not None)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(stage)


if __name__ == "__main__":
    main()
