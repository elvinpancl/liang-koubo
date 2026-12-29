"""兼容旧路径。实现随口播总控维护。"""
from pathlib import Path
import runpy
import sys

shared = Path(__file__).resolve().parents[2] / "liang-koubo/scripts"
sys.path.insert(0, str(shared))
if __name__ == "__main__":
    runpy.run_path(str(shared / Path(__file__).name), run_name="__main__")
else:
    globals().update({k: v for k, v in runpy.run_path(str(shared / Path(__file__).name)).items()
                      if not k.startswith("__")})
