# -*- coding: utf-8 -*-
"""一条命令跑完整条管线（买家视角）：
gen → verify → pytest → mutate → build_docs → make_zip → 解压到全新空目录 → 校验和 → 再跑一遍 gen。
任何一步非零即失败。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from kitlib import selfcheck  # noqa: E402

if __name__ == "__main__":
    sys.exit(selfcheck.run(ROOT, os.path.join(os.path.dirname(ROOT),
                                              os.path.basename(ROOT) + ".zip")))
