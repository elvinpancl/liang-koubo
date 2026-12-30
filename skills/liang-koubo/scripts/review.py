"""保留已有项目的命令与导入路径。工作台只有一份实现。"""
from pathlib import Path
import runpy
import sys

entry = Path(__file__).resolve().parents[2] / "liang-koubo-review/scripts/review.py"
if not entry.is_file():
    sys.exit("请将同包的 liang-koubo-review 审核工作台放在总入口旁。")
if __name__ == "__main__":
    runpy.run_path(str(entry), run_name="__main__")
else:
    globals().update({k: v for k, v in runpy.run_path(str(entry)).items() if not k.startswith("__")})
