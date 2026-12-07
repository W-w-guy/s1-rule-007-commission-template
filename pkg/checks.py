# -*- coding: utf-8 -*-
"""本单 16 条断言。断言名带 [ACn] 锚点，便于与工单原文逐条对齐。

所有断言读生成出来的产物（xlsx 单元格 / csv / html / png），不是内存对象。
金额与比例的期望值一律用**硬编码字面量**，不读 engine 常量——否则把 TIERS 比例
改坏时表内值与重算值会一起变，变异静默通过（#2716 实测踩过，此处预先规避）。
"""
import csv
import os
import re

import engine as E
from kitlib.checks import check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")

DOC_FIELDS = ["规则编号", "适用角色", "业务类型", "提成基数口径", "阶梯", "续约系数",
              "分摊规则", "发放节点", "扣回规则", "单笔上限", "生效日期", "失效日期"]


def xlsx_rows(sheet):
    from openpyxl import load_workbook
    wb = load_workbook(os.path.join(DOCS, "commission_rule.xlsx"), data_only=False)
    ws = wb[sheet]
    return [[c.value for c in r] for r in ws.iter_rows()]


def csv_rows():
    return list(csv.DictReader(open(os.path.join(DOCS, "commission_examples.csv"),
                                    encoding="utf-8")))


def md():
    return open(os.path.join(DOCS, "commission_rule.md"), encoding="utf-8").read()


def main():
    rows = xlsx_rows("规则主表")
    fields = [r[0] for r in rows[1:] if r and r[0]]
    # ---------- AC1 模板包含本单列出的 12 个字段 ----------
    check("[AC1] V01 xlsx 规则主表恰含 12 个字段（实测 %d 个）" % len(fields),
          len(fields) == 12, "实测 %d 个" % len(fields))
    check("[AC1] V02 12 个字段名与工单原文逐字相等且顺序一致",
          fields == DOC_FIELDS,
          "实测 %s" % fields)
    md_has = [f for f in DOC_FIELDS if f in md()]
    check("[AC1] V03 说明文档同样列出全部 12 个字段名（命中 %d/12）" % len(md_has),
          len(md_has) == 12, "缺失 %s" % ([f for f in DOC_FIELDS if f not in md()] or "无"))

    # ---------- AC2 说明文档分别给出全额累进与超额累进的计算示例，结果以分为整数 ----------
    # 硬编码期望：基数 1500000.00 / 目标 1000000.00 / 完成率 150%
    LIT = {"EX1": ("全额累进", "7500000"), "EX2": ("超额累进", "4500000"),
           "EX3": ("全额累进·续约", "3750000"), "EX4": ("超额累进·续约", "2250000"),
           "EX5": ("全额累进·80% 边界", "2400000"), "EX6": ("全额累进·100% 边界", "4000000"),
           "EX7": ("全额累进·120% 边界", "6000000"), "EX8": ("触单笔上限", "8000000")}
    R = {r["example_id"]: r for r in csv_rows()}
    bad = {k: (v[1], R.get(k, {}).get("expected_amount_fen")) for k, v in LIT.items()
           if R.get(k, {}).get("expected_amount_fen") != v[1]}
    check("[AC2] V04 8 个计算示例的提成金额（分）与硬编码字面量逐条相同",
          not bad, "不一致 %s" % (bad or "无（EX1 7500000 / EX2 4500000 / EX8 8000000）"))

    fen_ok = [r["example_id"] for r in csv_rows()
              if not re.match(r"^\d+$", str(r["expected_amount_fen"]))]
    check("[AC2] V05 提成金额全部为整数分（无小数点、无科学计数法）",
          not fen_ok, "非整数字段 %s" % (fen_ok or "无（8 个示例全为纯数字串）"))

    t = md()
    has_full = "全额累进" in t and "示例 A" in t and "75000.00" in t
    has_excess = "超额累进" in t and "示例 B" in t and "45000.00" in t
    check("[AC2] V06 说明文档分别给出全额累进（示例 A）与超额累进（示例 B）的完整计算过程",
          has_full and has_excess,
          "全额示例命中 %s / 超额示例命中 %s（7500000 分与 4500000 分均出现=%s）"
          % (has_full, has_excess, ("75000.00" in t and "45000.00" in t)))

    cmp1 = E.compare_modes(E.EX_BASE_FEN, E.EX_TARGET_FEN)
    check("[AC2] V07 反向证据：同一输入下两种口径结果必须不同（否则等于只实现一种）",
          cmp1["full_fen"] != cmp1["excess_fen"],
          "全额 %d 分 / 超额 %d 分 / 相差 %d 分"
          % (cmp1["full_fen"], cmp1["excess_fen"], abs(cmp1["delta"])))

    # ---------- AC3 分摊比例合计不等于 100% 时，模板校验显示错误提示（截图） ----------
    ok_bad, tot_bad, msg_bad = E.split_check([6000, 3000, 0])
    ok_ok, tot_ok, msg_ok = E.split_check([6000, 3000, 1000])
    check("[AC3] V08 合计 90.00% 必须报错、合计 100.00% 必须通过",
          (not ok_bad) and tot_bad == 9000 and ok_ok and tot_ok == 10000,
          "错误例：%s｜正确例：%s" % (msg_bad, msg_ok))

    ws3 = xlsx_rows("空白模板")
    ws4 = xlsx_rows("虚构示例")
    f3 = [str(r[3]) for r in ws3[1:] if len(r) > 3 and r[3]]
    f4 = [str(r[3]) for r in ws4 if len(r) > 3 and r[3]]
    check("[AC3] V09 xlsx 两处（空白模板 / 虚构示例）都带分摊合计校验公式",
          any("SUM(" in x and "100%" in x for x in f3)
          and any("SUM(" in x and "100%" in x for x in f4),
          "空白模板公式 %d 条 / 虚构示例公式 %d 条" % (len(f3), len(f4)))

    shotdir = os.path.join(DOCS, "shots")
    pngs = sorted(f for f in os.listdir(shotdir) if f.endswith(".png")) if os.path.isdir(shotdir) else []
    html_err = open(os.path.join(DOCS, "split_check_error.html"), encoding="utf-8").read()
    check("[AC3] V10 错误提示已截图为证据，且页面内确实渲染出错误文案",
          "01_split_check_error.png" in pngs and "data-check=\"split-error\"" in html_err
          and "必须等于 100" in html_err,
          "截图 %s / 错误文案命中「必须等于 100」=%s"
          % (pngs, "必须等于 100" in html_err))

    # ---------- AC4 扣回规则按入驻时长分两档写明，示例值均标注为虚构 ----------
    LIT_CB = [(0, "10000", "0"), (5, "10000", "0"), (6, "5000", "500000"),
              (11, "5000", "500000"), (12, "0", "1000000"), (24, "0", "1000000")]
    cbm = []
    for months, want_bp, want_net in LIT_CB:
        _n, bp, _back, net = E.clawback_of(1000000, months)
        if str(bp) != want_bp or str(net) != want_net:
            cbm.append((months, bp, net, want_bp, want_net))
    check("[AC4] V11 扣回两档按入驻时长逐点核对（0/5 月扣 100%、6/11 月扣 50%、12/24 月不扣）",
          not cbm, "不一致 %s" % (cbm or "无（6 个时点全部符合）"))

    cb_txt = md()
    has_two = ("入驻 6 个月内退租" in cb_txt and "入驻 6–12 个月退租" in cb_txt)
    has_fict = all(k in cb_txt for k in ("虚构", "不涉及任何真实薪酬"))
    check("[AC4] V12 说明文档写明两档扣回，且标注为虚构、不涉及真实薪酬",
          has_two and has_fict, "两档命中 %s / 虚构声明命中 %s" % (has_two, has_fict))

    # ---------- 结构类 ----------
    b80 = [E.tier_of(x)[0] for x in (7999, 8000, 10000, 12000)]
    check("[结构] V13 阶梯四档左闭右开：7999→0–80%、8000→80–100%、10000→100–120%、12000→120% 以上",
          b80 == ["0–80%", "80–100%", "100–120%", "120% 以上"], "实测 %s" % b80)

    ren = E.commission_full(E.EX_BASE_FEN, E.EX_TARGET_FEN, "续约")
    full = E.commission_full(E.EX_BASE_FEN, E.EX_TARGET_FEN, "新签")
    check("[结构] V14 续约系数 50%：续约结果恰为新签的一半",
          ren == full // 2, "续约 %d 分 / 新签 %d 分 / 比值 %.4f" % (ren, full, ren / full))

    capd = E.commission_full(500000000, E.EX_TARGET_FEN)
    check("[结构] V15 单笔上限截断生效（超上限被截到 8000000 分 = 80000.00 元）",
          capd == 8000000, "实测 %d 分" % capd)

    amt = 1000001                      # 刻意的非整除额，制造余数
    parts = E.split_amount(amt, [3333, 3333, 3334])
    check("[结构] V16 分摊拆分余数归末位：各份之和恒等于原额（%d 分拆 3 份）" % amt,
          sum(parts) == amt and len(parts) == 3,
          "拆分 %s 分，合计 %d 分" % (parts, sum(parts)))

    ext = 0
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", "report")]
        for f in files:
            if f.endswith((".html", ".csv", ".md", ".json")):
                t2 = open(os.path.join(root, f), encoding="utf-8", errors="replace").read()
                ext += len(re.findall(r'(?:src|href)="https?://', t2))
    check("[结构] V17 交付树内无外链、无境外 SDK", ext == 0, "外链命中 %d 处" % ext)


    # ---------- 自洽类：两份清单必须同源，锚点必须还活着 ----------
    # 为什么需要：变异/注入清单存在两处（spec.json 与 pkg/matrix.py），
    # 改一份不改另一份时，运行时读的是另一份，于是「改坏后测试不变红」会被
    # 误读成「判据太弱」。#2580 实测踩过，此处用断言锁死。
    import matrix as MX
    import json as _json
    _spec = _json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
    same = [tuple(x) for x in _spec["mutations"]] == [tuple(x) for x in MX.MUT]
    check("[结构] V18 spec.json 的 mutations 与 pkg/matrix.py 的 MUT 逐条相同",
          same, "spec %d 条 / matrix %d 条 / 逐条相同=%s"
          % (len(_spec["mutations"]), len(MX.MUT), same))

    # 锚点必须仍是源文件里的**整行**，否则注入/变异会报 INVALID，
    # 那种「抓不到」是注入本身失效，不是判据失效——必须提前发现。
    dead = []
    # MUT 是 4 元组 (名称, 相对路径, 原文, 改坏)，INJECT 是 6 元组
    # (编号, AC, 描述, 相对路径, 原文, 改坏)；统一取末尾三项，别写死下标。
    for _grp in (MX.INJECT, MX.MUT):
        for item in _grp:
            rel, old = item[-3], item[-2]
            fp = os.path.join(ROOT, rel.replace("/", os.sep))
            src = open(fp, encoding="utf-8").read() if os.path.exists(fp) else ""
            if old not in src:
                dead.append("%s:%s" % (item[0], rel))
    check("[结构] V19 变异与注入的锚点全部仍在源文件里（否则报 INVALID 而非 MISSED）",
          not dead, "失效锚点 %s" % (dead or "无（%d 条锚点全部命中）" % (len(MX.INJECT) + len(MX.MUT))))


    # ---------- 范围类：工单【本单范围】点名过、但不属于 4 条 AC 的口径 ----------
    # 为什么单独查：工单的【本单范围】与【交付物】是两套判据，只满足 AC 会漏掉
    # 一半交付要求（#2079 实测缺三样仍 AC 全过）。这里把点名的口径逐条落成断言。
    _md = md()
    from openpyxl import load_workbook as _lw
    _wb = _lw(os.path.join(DOCS, "commission_rule.xlsx"), data_only=False)
    _ws = _wb["规则主表"]
    _kv = {r[0].value: (r[1].value if len(r) > 1 else "") for r in _ws.iter_rows() if r and r[0].value}
    _note = {r[0].value: (r[2].value if len(r) > 2 else "") for r in _ws.iter_rows() if r and r[0].value}
    _hit_md = ("实收金额" in _md) and ("折扣" in _md)
    _hit_x = ("实收金额" in str(_note.get("提成基数口径", ""))) and ("折扣" in str(_note.get("提成基数口径", "")))
    check("[范围] V20 工单点名的「超权限折扣合同按实收金额计基数」已落在 xlsx 与说明文档两处",
          _hit_md and _hit_x,
          "说明文档命中=%s / xlsx 说明列命中=%s（口径原文：%s）" % (_hit_md, _hit_x, E.DISCOUNT_BASE_RULE))

    _roles = str(_kv.get("适用角色", ""))
    _biz = str(_kv.get("业务类型", ""))
    check("[范围] V21 适用角色三类、业务类型四类与工单原文逐字一致",
          all(x in _roles for x in ("业务员", "资深业务员", "招商主管"))
          and all(x in _biz for x in ("新签", "续约", "扩租", "转介绍")),
          "适用角色=%s / 业务类型=%s" % (_roles, _biz))

    _bk = str(_kv.get("提成基数口径", ""))
    check("[范围] V22 提成基数口径三种备选都列在模板里（首年租金实收 / 合同总额 / 首期款）",
          all(x in _bk for x in ("首年租金实收", "合同总额", "首期款")), "实测=%s" % _bk)

    # 交付物完整性：工单【交付物】点名两样，逐样断言存在且非空（空壳等于没交）
    _files = {"docs/commission_rule.xlsx": 20000, "docs/commission_rule.md": 4000}
    _thin = []
    for _rel, _min in _files.items():
        _p = os.path.join(ROOT, _rel.replace("/", os.sep))
        _sz = os.path.getsize(_p) if os.path.exists(_p) else 0
        if _sz < _min:
            _thin.append("%s(%d B)" % (_rel, _sz))
    check("[范围] V23 工单【交付物】点名的两样（Excel 模板 / 说明文档）都在包内且非空壳",
          not _thin, "过小或缺失 %s" % (_thin or "无（xlsx %d B / md %d B）"
                                        % (os.path.getsize(os.path.join(DOCS, "commission_rule.xlsx")),
                                           os.path.getsize(os.path.join(DOCS, "commission_rule.md")))))


    # ---------- 跨平台：被校验和覆盖的文本文件必须纯 LF ----------
    # 为什么必须硬查：csv 模块默认 lineterminator="\r\n"，open(newline="")
    # 只阻止 open 再翻译一次，不改变 csv 自己写什么。后果是 zip 内 CRLF、
    # git 树 LF，买家 clone 后 sha256sum -c 立刻 FAILED（#2584 实测 5 条）。
    # 本机自检发现不了——因为本机 zip 里就是 CRLF，自己跟自己一致。
    _sums = os.path.join(ROOT, "SHA256SUMS.txt")
    _cr = []
    if os.path.exists(_sums):
        for _ln in open(_sums, encoding="utf-8"):
            _ln = _ln.strip()
            if not _ln or _ln.startswith("#"):
                continue
            _rel = _ln.partition("  ")[2]
            _fp = os.path.join(ROOT, _rel.replace("/", os.sep))
            if os.path.exists(_fp) and open(_fp, "rb").read().count(b"\r\n"):
                _cr.append(_rel)
    check("[结构] V24 被校验和覆盖的文本文件全部为纯 LF（无 CRLF，跨平台可直接校验）",
          not _cr, "含 CRLF 的文件 %s" % (_cr or "无（%d 条全部纯 LF）" %
                                          len([l for l in open(_sums, encoding="utf-8")
                                               if l.strip() and not l.startswith("#")])
                                          if os.path.exists(_sums) else "无清单"))
