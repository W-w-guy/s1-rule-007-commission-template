# -*- coding: utf-8 -*-
"""故障注入器 —— 反向判据：证明「正向判据真的有判别力」。

为什么需要它：verify 全绿只说明「我的断言都过了」，不说明「这些断言能抓到错」。
一个恒真的断言（比如把 8 写进比较式两边）永远 PASS，也永远抓不到任何缺陷。
所以本工具往交付件里**刻意注入 14 处缺陷**，每一处都必须让 verify 变红。
清单在 pkg/matrix.py 的 INJECT（与 MUT 分开存：MUT 改规则，INJECT 改产物与文案）。

三条铁律（都踩过）：
  1) 注入后必须先断言「文件内容真的变了」—— 锚点没命中要报 INVALID，
     不能当成「抓到了」，也不能当成「没抓到」；
  2) 注入只在临时副本里做，交付树只读；跑完比对交付树 sha256 前后一致；
  3) 任一注入只要让 verify 非零退出即算「抓到」，并打印变红的那一行作为证据。

用法：
    python tools/inject.py            # 跑全部 14 处
    python tools/inject.py --only AC3 # 只跑某条 AC 的注入
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import matrix as MX  # noqa: E402

ENV = dict(os.environ, PYTHONIOENCODING="utf-8", AGENT_SKIP_SHOTS="1",
           CLAWHUNT_SKIP_BROWSER="1")
ENV.pop("CLAWHUNT_REQUIRE_BROWSER", None)

# ★ 不能忽略 docs/：verify 要读 docs/index.html（页面产物）。首次跑时我忽略了
#   docs/，结果「原件必须全绿」这一步直接 FileNotFoundError，看起来像代码坏了，
#   实际是复制副本时少带了一个目录 —— 与「副本里少没少目录」是同一类坑。
IGNORE = shutil.ignore_patterns("__pycache__", "*.zip", "report", ".pytest_cache", ".git")


def tree_hash(root):
    h = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ("__pycache__", ".pytest_cache", "report", ".git")]
        for fn in fns:
            fp = os.path.join(dp, fn)
            rel = os.path.relpath(fp, root).replace(os.sep, "/")
            h[rel] = hashlib.sha256(open(fp, "rb").read()).hexdigest()
    return h


def run_verify(root):
    """改坏后**先重跑 gen 再断言** —— 与 mutate.py 同一条铁律。

    为什么必须先 gen：docs/ 下的 INTERACTION.md、VERIFICATION_MATRIX.md、
    approval_matrix.md 都是 gen.py 从引擎生成的产物。只改引擎不重新生成，
    断言读到的仍是**旧产物**，于是「文档与页面不一致」这类变异会安静通过。
    本次 I11（把 changed_fields() 改成返回 []）就是这样 MISSED 的：
    页面表格自己比 f[3]!=f[4] 不受影响，而 INTERACTION.md 没重生成、仍写着 5 个，
    V33 两边一比相等 → 全绿。补上 gen 之后立刻抓到。
    """
    env = dict(ENV)
    gen = os.path.join("tools", "gen.py")
    if os.path.exists(os.path.join(root, gen)):
        g = subprocess.run([sys.executable, gen], cwd=root, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        # ★ gen 失败必须当场报出来：注入若把源码改成语法错，gen 会静默失败，
        #   随后 verify 读到的仍是**上一轮的旧产物** → 全绿 → 被记成 MISSED，
        #   看起来像「判据太弱」，实际是注入本身没生效（I14 首轮就是这样）。
        if g.returncode != 0:
            return -99, "gen 失败 rc=%d：%s" % (
                g.returncode, ((g.stderr or g.stdout or "").strip().splitlines() or [""])[-1]), []
    r = subprocess.run([sys.executable, os.path.join("tools", "verify.py")],
                       cwd=root, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    last = (r.stdout or "").strip().splitlines()
    fails = [l for l in last if l.startswith("[FAIL]")]
    return r.returncode, (last[-1] if last else ""), fails[:2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    a = ap.parse_args()

    before = tree_hash(ROOT)
    tmp = tempfile.mkdtemp(prefix="inj_")
    base = os.path.join(tmp, "base")
    shutil.copytree(ROOT, base, ignore=IGNORE)

    rc, tail, _ = run_verify(base)
    print("[%s] 原件必须全绿 rc=%d %s" % (" OK " if rc == 0 else "FAIL", rc, tail))
    if rc != 0:
        print("INJECT FAIL：原件本身不绿，反向判据无从建立")
        return 1

    todo = [x for x in MX.INJECT if not a.only or x[1] == a.only]
    caught = missed = invalid = 0
    for iid, ac, desc, rel, old, new in todo:
        d2 = tempfile.mkdtemp(prefix="inj1_")
        cand = os.path.join(d2, "c")
        shutil.copytree(ROOT, cand, ignore=IGNORE)
        fp = os.path.join(cand, rel.replace("/", os.sep))
        src = open(fp, encoding="utf-8").read()
        if old not in src:
            print("[INVALID] %s [%s] %s -> 锚点没命中，注入本身失效（不是判据失效）"
                  % (iid, ac, desc))
            invalid += 1
            continue
        patched = src.replace(old, new, 1)
        if patched == src:
            print("[INVALID] %s [%s] %s -> 替换后内容未变，注入无效" % (iid, ac, desc))
            invalid += 1
            continue
        open(fp, "w", encoding="utf-8", newline="\n").write(patched)
        rc2, tail2, fails = run_verify(cand)
        if rc2 == -99:
            # 注入让生成器直接崩了：产物没重生成，这一轮不能算「抓到」也不能算
            # 「没抓到」，只能算注入无效 —— 否则会污染 MISSED 计数。
            print("[INVALID] %s [%s] %s -> %s" % (iid, ac, desc, tail2))
            invalid += 1
            continue
        if rc2 == 0:
            print("[MISSED] %s [%s] %s -> verify 仍然全绿，该判据对这类缺陷无判别力"
                  % (iid, ac, desc))
            missed += 1
        else:
            print("[CAUGHT] %s [%s] %s -> 测试正确地变红了 %s" % (iid, ac, desc, tail2))
            caught += 1

    after = tree_hash(ROOT)
    drift = sorted(set(k for k in set(before) | set(after)
                       if before.get(k) != after.get(k)))
    print("交付树只读校验：%s" % ("OK 未改动" if not drift else "FAIL 被改动 %s" % drift))
    ok = (missed == 0 and invalid == 0 and not drift)
    print("INJECT %s（抓到 %d/%d，未抓 %d，注入失效 %d）"
          % ("PASS" if ok else "FAIL", caught, len(todo), missed, invalid))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
