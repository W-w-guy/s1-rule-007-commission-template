# -*- coding: utf-8 -*-
"""本单特有产物：
  1) commission_rule.xlsx —— 空白模板（含 Excel 数据校验与分摊合计错误公式）+ 虚构示例
  2) split_check.html + 截图 —— 分摊合计≠100% 时的校验错误提示（AC3 的截图证据）
  3) 两种口径的计算示例 CSV
"""
import os

import engine as E
from kitlib import tables as T

SUMMARY_COLS = ["分摊对象代号", "分摊比例(%)", "按比例拆分金额(元)", "校验"]


def _xlsx(path, sheets):
    """写 xlsx 后调 kitlib.xlsx.normalize（固定时间戳/create_system/STORED）。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    from kitlib import xlsx as XN

    wb = Workbook()
    wb.remove(wb.active)
    head_fill = PatternFill("solid", fgColor="E8F3FF")
    err_fill = PatternFill("solid", fgColor="FDECEC")
    bold = Font(bold=True)
    thin = Side(style="thin", color="D8DDE5")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)

    # --- sheet 1：规则主表（12 字段）---
    ws = wb.create_sheet("规则主表")
    ws.append(["字段", "取值", "说明"])
    for c in ws[1]:
        c.font, c.fill, c.border = bold, head_fill, box
    # 字段名一律取自 engine.FIELD_NAMES，不在本文件另写一份——
    # 否则改引擎里的字段表不会影响 xlsx，那条「少写一个字段」的变异就抓不到（M1 实测漏抓）。
    VALUES = {
        "规则编号": (E.RULE_ID, "模板唯一标识"),
        "适用角色": (" / ".join(E.ROLES), "一条规则只对一个角色生效"),
        "业务类型": (" / ".join(E.BIZ_TYPES), "新签 / 续约 / 扩租 / 转介绍"),
        "提成基数口径": (" / ".join(E.BASE_KINDS),
                     "本模板取「首年租金实收」；%s" % E.DISCOUNT_BASE_RULE),
        "阶梯": (" / ".join("%s → %.0f%%" % (n, r / 100.0) for n, _l, _h, r in E.TIERS),
                 "按季度目标完成率，区间左闭右开"),
        "续约系数": ("%.0f%%" % (E.RENEW_FACTOR_BP / 100.0), "续约按新签比例的 50%（虚构）"),
        "分摊规则": ("按录入的分摊比例拆分，合计必须等于 100%", "合计≠100% 时校验列报错"),
        "发放节点": ("回款到账后按实收比例计提", "未到账部分不计提"),
        "扣回规则": (" / ".join("%s → 扣回 %.0f%%" % (n, bp / 100.0)
                              for n, _lo, _hi, bp in E.CLAWBACK), "按入驻时长分两档（虚构）"),
        "单笔上限": (E.yuan(E.CAP_FEN) + " 元", "超过按上限计（虚构）"),
        "生效日期": (E.EFFECTIVE_FROM, ""),
        "失效日期": (E.EFFECTIVE_TO, ""),
    }
    for f in E.FIELD_NAMES:
        v, note = VALUES[f]
        ws.append([f, v, note])
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for c in row:
            c.border = box
            c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 62
    ws.column_dimensions["C"].width = 34

    # --- sheet 2：阶梯与边界（左闭右开自检）---
    ws2 = wb.create_sheet("阶梯与边界")
    ws2.append(["区间", "下限bp(含)", "上限bp(不含)", "提成比例", "边界自检：完成率bp → 落入档位"])
    for c in ws2[1]:
        c.font, c.fill, c.border = bold, head_fill, box
    for n, lo, hi, r in E.TIERS:
        ws2.append([n, lo, "" if hi is None else hi, r / 10000.0, ""])
    r0 = ws2.max_row + 1
    ws2.cell(r0, 1, "边界自检")
    for k, x in enumerate((0, 7999, 8000, 9999, 10000, 11999, 12000, 20000)):
        ws2.cell(r0 + 1 + k, 1, x)
        ws2.cell(r0 + 1 + k, 2, E.tier_of(x)[0])
        ws2.cell(r0 + 1 + k, 3, E.tier_of(x)[1] / 10000.0)
    for w, col in ((22, "A"), (34, "B"), (16, "C"), (12, "D"), (34, "E")):
        ws2.column_dimensions[col].width = w

    # --- sheet 3：空白模板（带 Excel 数据校验）---
    ws3 = wb.create_sheet("空白模板")
    ws3.append(SUMMARY_COLS)
    for c in ws3[1]:
        c.font, c.fill, c.border = bold, head_fill, box
    for i in range(2, 8):
        ws3.cell(i, 1, "S%02d" % (i - 1))
        ws3.cell(i, 2, None)
        ws3.cell(i, 3, None)
        ws3.cell(i, 4, "=IF(SUM($B$2:$B$7)=100%,\"通过\",\"错误：分摊合计=\"&TEXT(SUM($B$2:$B$7),\"0.00\")&\"%，必须等于 100%\")"
                  if i == 2 else "")
    dv = DataValidation(type="decimal", operator="between", formula1="0", formula2="100",
                        allow_blank=True, showErrorMessage=True,
                        errorTitle="分摊比例", error="请输入 0~100 之间的数值（单位：%）")
    dv.add("B2:B7")
    ws3.add_data_validation(dv)
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 16
    ws3.column_dimensions["C"].width = 22
    ws3.column_dimensions["D"].width = 56

    # --- sheet 4：虚构示例（故意给一个合计 90% 的错误例，演示校验）---
    ws4 = wb.create_sheet("虚构示例")
    ws4.append(SUMMARY_COLS)
    for c in ws4[1]:
        c.font, c.fill, c.border = bold, head_fill, box
    bad = [(1, "S01", 60.0), (2, "S02", 30.0), (3, "S03", 0.0)]
    for i, code, pct in bad:
        ws4.cell(1 + i, 1, code)
        ws4.cell(1 + i, 2, pct)
        ws4.cell(1 + i, 3, round(E.share_fen(4500000, int(pct * 100)) / 100.0, 2))
    ok, total, msg = E.split_check([6000, 3000, 0])
    ws4.cell(5, 1, "合计")
    ws4.cell(5, 2, "=SUM($B$2:$B$4)")
    ws4.cell(5, 4, "=IF(SUM($B$2:$B$4)=100%,\"通过\",\"错误：分摊合计=\"&TEXT(SUM($B$2:$B$4),\"0.00\")&\"%，必须等于 100%\")")
    for c in ws4[5]:
        c.font, c.border = bold, box
    ws4.cell(5, 4).fill = err_fill
    ws4.cell(6, 1, "★ 上面这份示例故意把合计写成 90.00%，用于演示校验列会报错；")
    ws4.cell(7, 1, "★ 正确填法：三份比例合计必须恰为 100.00%（如 60 / 30 / 10）。")
    ws4.cell(8, 1, "★ 全部人员代号、比例与金额均为虚构。")
    for w, col in ((16, "A"), (16, "B"), (22, "C"), (56, "D")):
        ws4.column_dimensions[col].width = w

    # --- sheet 5：两种口径的计算示例 ---
    ws5 = wb.create_sheet("计算示例")
    ws5.append(["示例", "口径", "业务类型", "提成基数(元)", "季度目标(元)", "完成率",
                "提成金额(元)", "提成金额(分)"])
    for c in ws5[1]:
        c.font, c.fill, c.border = bold, head_fill, box
    for c in E.CASES:
        r = E.row_of(c)
        ws5.append([r["example_id"], r["mode"], r["biz"], float(r["base_yuan"]),
                    float(r["target_yuan"]), r["rate_pct"],
                    float(r["expected_amount_yuan"]), int(r["expected_amount_fen"])])
    for w, col in ((10, "A"), (22, "B"), (12, "C"), (18, "D"), (18, "E"),
                   (12, "F"), (18, "G"), (18, "H")):
        ws5.column_dimensions[col].width = w

    wb.save(path)
    XN.normalize(path)
    return path


HTML_CSS = """
*{box-sizing:border-box}body{margin:0;font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
background:#f5f6f8;color:#1f2329;padding:22px}
.panel{background:#fff;border:1px solid #e5e6eb;border-radius:6px;padding:16px 18px;margin-bottom:14px;max-width:860px}
h3{margin:0 0 12px;font-size:16px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid #e5e6eb;padding:8px 10px;text-align:left}
th{background:#f7f8fa;font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr.bad td{background:#fff7e8}
.err{background:#fdecec;border:1px solid #d54941;color:#a3121a;border-radius:4px;
padding:9px 12px;margin:12px 0;font-weight:600}
.ok{background:#e8f7ee;border:1px solid #2e9e5b;color:#1b6b3d;border-radius:4px;
padding:9px 12px;margin:12px 0;font-weight:600}
.hint{color:#8a8f99;font-size:12px;margin-top:8px}
.tag{display:inline-block;background:#e8f3ff;color:#0052d9;border:1px solid #0052d9;
border-radius:10px;padding:1px 9px;font-size:12px;margin-left:6px}
"""


def _split_html(shares, amount_fen=4500000):
    """分摊校验的页面化呈现：与 Excel 的「校验」列同一判据（合计≠100% 即报错）。"""
    ok, total, msg = E.split_check([s[1] for s in shares])
    rows = []
    for code, bp in shares:
        got = E.share_fen(amount_fen, bp)
        rows.append('<tr class="bad"><td>%s</td><td class="num">%.2f</td>'
                    '<td class="num">%s</td><td>—</td></tr>'
                    % (code, bp / 100.0, E.yuan(got)))
    banner = ('<div class="err" data-check="split-error">✕ %s</div>' % msg if not ok
              else '<div class="ok" data-check="split-ok">✓ %s</div>' % msg)
    body = ('<div class="panel"><h3>提成分摊校验 <span class="tag">与 Excel「校验」列同一判据</span></h3>'
            '<table data-split="1"><thead><tr><th>分摊对象代号</th><th class="num">分摊比例(%)</th>'
            '<th class="num">按比例拆分金额(元)</th><th>校验</th></tr></thead><tbody>'
            + "".join(rows)
            + '<tr><td><b>合计</b></td><td class="num"><b>%.2f</b></td><td class="num">—</td>'
              '<td>—</td></tr>' % (total / 100.0)
            + '</tbody></table>' + banner
            + '<div class="hint">Excel 的「校验」列公式：'
              'IF(SUM(B2:B7)=100%,"通过","错误：分摊合计="&amp;TEXT(SUM(B2:B7),"0.00")&amp;"%，必须等于 100%")。'
              '本页为同一判据的可视化呈现（Excel 无法在无头环境截图，故以此页作为截图证据）。</div></div>')
    return ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<title>分摊校验</title><style>%s</style></head><body>%s</body></html>'
            % (HTML_CSS, body))


def write_extras(docs):
    out = []
    p1 = _xlsx(os.path.join(docs, "commission_rule.xlsx"), None)
    out.append(p1)

    # 分摊校验页（错误示例：60 / 30 / 0 合计 90%）+ 正确对照页
    bad = [("S01", 6000), ("S02", 3000), ("S03", 0)]
    good = [("S01", 6000), ("S02", 3000), ("S03", 1000)]
    pb = os.path.join(docs, "split_check_error.html")
    open(pb, "w", encoding="utf-8", newline="\n").write(_split_html(bad))
    pg = os.path.join(docs, "split_check_ok.html")
    open(pg, "w", encoding="utf-8", newline="\n").write(_split_html(good))
    out += [pb, pg]

    shotdir = os.path.join(docs, "shots")
    os.makedirs(shotdir, exist_ok=True)
    if os.environ.get("AGENT_SKIP_SHOTS") == "1":
        print("SHOTS skipped by AGENT_SKIP_SHOTS=1")
    else:
        from kitlib import shot as S_
        res = S_.shoot_many([(pb, "01_split_check_error.png", 1000, 560),
                             (pg, "02_split_check_ok.png", 1000, 560)], shotdir)
        print("SHOTS %d/%d 成功" % (sum(1 for _, ok, _ in res if ok), len(res)))

    # 计算示例 CSV
    rows = [E.row_of(c) for c in E.CASES]
    p3 = T.write_csv(os.path.join(docs, "commission_examples.csv"), E.COLS, rows)
    out.append(p3)
    return out
