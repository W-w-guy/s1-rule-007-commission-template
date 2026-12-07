# -*- coding: utf-8 -*-
"""规则说明 Markdown 渲染：12 字段定义 + 两种口径的计算示例（逐步展开）。"""
from decimal import Decimal

import engine as E
from kitlib import tables as T


def md_head():
    L = ["# 提成规则说明（模板 %s，全部虚构）" % E.RULE_ID, "",
         "> 本说明对应交付的 Excel 模板 `commission_rule.xlsx`。示例人员一律用代号，"
         "所有比例、上限与日期均为**虚构**，不涉及任何真实薪酬。", "",
         "## 一、模板的 12 个字段", ""]
    rows = [
        ["规则编号", E.RULE_ID, "模板唯一标识"],
        ["适用角色", " / ".join(E.ROLES), "一条规则只对一个角色生效"],
        ["业务类型", " / ".join(E.BIZ_TYPES), "新签 / 续约 / 扩租 / 转介绍"],
        ["提成基数口径", " / ".join(E.BASE_KINDS), "本模板取「首年租金实收」"],
        ["阶梯", " / ".join("%s → %.0f%%" % (n, r / 100.0) for n, _l, _h, r in E.TIERS),
         "按季度目标完成率，**区间左闭右开**"],
        ["续约系数", "%.0f%%" % (E.RENEW_FACTOR_BP / 100.0), "续约按新签比例的 50%（虚构）"],
        ["分摊规则", "按录入的分摊比例拆分，合计必须等于 100%", "合计≠100% 时模板校验报错"],
        ["发放节点", "回款到账后按实收比例计提", "未到账部分不计提"],
        ["扣回规则", " / ".join("%s → 扣回 %.0f%%" % (n, bp / 100.0)
                               for n, _lo, _hi, bp in E.CLAWBACK),
         "按入驻时长分两档（虚构）"],
        ["单笔上限", "%s 元" % E.yuan(E.CAP_FEN), "超过上限按上限计（虚构）"],
        ["生效日期", E.EFFECTIVE_FROM, ""],
        ["失效日期", E.EFFECTIVE_TO, ""],
    ]
    L += T.grid(["字段", "取值", "说明"], rows)
    L += ["", "## 二、阶梯与区间口径（左闭右开）", "",
          "完成率落在哪一档，由**区间左闭右开**决定：", ""]
    L += T.grid(["区间", "下限（含）", "上限（不含）", "提成比例"],
                [[n, "%d bp" % lo, "—" if hi is None else "%d bp" % hi, "%.0f%%" % (r / 100.0)]
                 for n, lo, hi, r in E.TIERS])
    L += ["", "边界自检（实测）：", ""]
    L += T.grid(["完成率", "落入档位", "比例"],
                [["%d bp（%.0f%%）" % (x, x / 100.0), E.tier_of(x)[0], "%.0f%%" % (E.tier_of(x)[1] / 100.0)]
                 for x in (0, 7999, 8000, 9999, 10000, 11999, 12000, 20000)])
    L += ["", "即 **80% 落在 80–100% 档**、100% 落在 100–120% 档、120% 落在「120% 以上」档。", "",
          "## 三、两种阶梯口径的计算示例", "",
          "模板选项 `TIER_MODE` 决定口径：`full` = 全额累进，`excess` = 超额累进。"
          "同一份输入下两者结果不同，因此必须显式选一种。", ""]
    cmp1 = E.compare_modes(E.EX_BASE_FEN, E.EX_TARGET_FEN)
    L += ["### 示例 A：全额累进", "",
          "- 输入：提成基数（首年租金实收）**%s 元**，季度目标 **%s 元** → 完成率 **%s**"
          % (E.yuan(E.EX_BASE_FEN), E.yuan(E.EX_TARGET_FEN), cmp1["rate_pct"]),
          "- 步骤 1：完成率 %s 落入「120%% 以上」档（区间左闭右开）" % cmp1["rate_pct"],
          "- 步骤 2：取该档比例 **5%%**，乘**整个**提成基数",
          "- 步骤 3：%s × 5%% = **%s 元** = **%d 分**"
          % (E.yuan(E.EX_BASE_FEN), E.yuan(cmp1["full_fen"]), cmp1["full_fen"]), "",
          "### 示例 B：超额累进", "",
          "- 输入：同上（基数 %s 元、目标 %s 元、完成率 %s）"
          % (E.yuan(E.EX_BASE_FEN), E.yuan(E.EX_TARGET_FEN), cmp1["rate_pct"]),
          "- 步骤 1：以目标为 1 单位切段，边界 0~0.8 / 0.8~1.0 / 1.0~1.2 / 1.2 以上",
          "- 步骤 2：逐段求「提成基数与该段的重叠金额」，各自乘本段比例", ""]
    seg_rows = []
    tgt = E.EX_TARGET_FEN
    for n, lo, hi, r in E.TIERS:
        lo_m = int(round(tgt * lo / 10000.0))
        hi_m = E.EX_BASE_FEN if hi is None else min(E.EX_BASE_FEN, int(round(tgt * hi / 10000.0)))
        seg = hi_m - lo_m
        seg_rows.append([n, E.yuan(lo_m), E.yuan(hi_m) if hi_m != E.EX_BASE_FEN or hi else "—",
                         E.yuan(seg) if seg > 0 else "0.00",
                         "%.0f%%" % (r / 100.0),
                         E.yuan(int(Decimal(seg) * r / Decimal(10000)) if seg > 0 else 0)])
    L += T.grid(["段", "段起点（元）", "段终点（元）", "重叠金额（元）", "本段比例", "本段提成（元）"], seg_rows)
    L += ["", "- 步骤 3：四段相加 = **%s 元** = **%d 分**"
          % (E.yuan(cmp1["excess_fen"]), cmp1["excess_fen"]), "",
          "**两种口径的结果差异**：全额累进 %s 元，超额累进 %s 元，相差 %s 元。"
          % (E.yuan(cmp1["full_fen"]), E.yuan(cmp1["excess_fen"]),
             E.yuan(abs(cmp1["delta"]))), "",
          "## 四、续约、上限与扣回", "",
          "- 续约系数：在上述结果上再乘 %.0f%%（虚构）。示例 A 续约 = %s 元；示例 B 续约 = %s 元。"
          % (E.RENEW_FACTOR_BP / 100.0,
             E.yuan(E.commission_full(E.EX_BASE_FEN, E.EX_TARGET_FEN, "续约")),
             E.yuan(E.commission_excess(E.EX_BASE_FEN, E.EX_TARGET_FEN, "续约"))),
          "- 单笔上限：%s 元，超过按上限计（示例 EX8 基数 500 万时被截到 %s 元）。"
          % (E.yuan(E.CAP_FEN), E.yuan(E.CAP_FEN)), "- 扣回（虚构）：", ""]
    L += T.grid(["入驻时长", "扣回比例", "举例：已发 10000.00 元", "扣回额（元）", "净额（元）"],
                [[n, "%.0f%%" % (bp / 100.0), "10000.00",
                  E.yuan(E.clawback_of(1000000, lo)[2]), E.yuan(E.clawback_of(1000000, lo)[3])]
                 for n, lo, _hi, bp in E.CLAWBACK]
                + [["超过 12 个月", "0%", "10000.00", "0.00", "10000.00"]])
    L += ["", "## 五、提成基数口径与折扣合同", "",
          "提成基数取「**首年租金实收**」。**%s**——折扣经审批后按实际到账金额入基数，"
          "不按合同原价，也不按折扣前金额。" % E.DISCOUNT_BASE_RULE, "",
          "## 六、金额精度与分摊校验", "",
          "- 提成金额一律以「分」为整数，按分四舍五入（整数 half-up，不用 Python `round()`）；",
          "- 分摊比例：多人协作时按录入比例拆分，**合计必须等于 100%**，不等则模板校验报错；",
          "- 分摊拆分同样按分 half-up 取整，拆分后各份之和可能差 1 分，差额并入最后一份（余数归末位），"
          "保证合计恒等于原金额。", ""]
    return L


def md_section(c):
    r = E.row_of(c)
    return ["## %s %s（%s / %s）" % (r["example_id"], r["mode"], r["biz"], r["rate_pct"]), "",
            "- 提成基数：**%s 元**　季度目标：**%s 元**　完成率：**%s**"
            % (r["base_yuan"], r["target_yuan"], r["rate_pct"]),
            "- 提成金额：**%s 元** = **%s 分**（整数分，%s）"
            % (r["expected_amount_yuan"], r["expected_amount_fen"],
               "是整数" if r["is_int_fen"] == "是" else "非整数，异常"),
            ""]
