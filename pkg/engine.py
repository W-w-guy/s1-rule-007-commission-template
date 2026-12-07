# -*- coding: utf-8 -*-
"""提成规则模板引擎（全部虚构，仅用于本单交付）。

口径（工单原文逐条落地）：
  · 12 个字段：规则编号 / 适用角色 / 业务类型 / 提成基数口径 / 阶梯 / 续约系数 /
    分摊规则 / 发放节点 / 扣回规则 / 单笔上限 / 生效日期 / 失效日期
  · 阶梯按季度目标完成率：0–80% → 2%、80–100% → 3%、100–120% → 4%、120% 以上 → 5%（比例虚构）
  · 区间统一**左闭右开**：80% 落在 80–100% 档，100% 落在 100–120% 档，120% 落在 120% 以上档
  · 阶梯口径由模板选项决定：full（全额累进）/ excess（超额累进），两者各给 1 个计算示例
  · 续约按新签比例的 50%（虚构）
  · 分摊：多人协作按录入的分摊比例，合计必须等于 100%（不等即报错）
  · 发放节点：回款到账后按实收比例计提
  · 扣回：入驻 6 个月内退租扣回 100%，6–12 个月扣回 50%（虚构）
  · 金额一律以「分」为整数，按分四舍五入（整数 half-up，不用 round()）
"""
from decimal import Decimal, ROUND_HALF_UP

# ---- 12 个字段（名称须与工单原文逐字一致）----
FIELD_NAMES = [
    "规则编号", "适用角色", "业务类型", "提成基数口径", "阶梯", "续约系数",
    "分摊规则", "发放节点", "扣回规则", "单笔上限", "生效日期", "失效日期",
]

ROLES = ["业务员", "资深业务员", "招商主管"]
BIZ_TYPES = ["新签", "续约", "扩租", "转介绍"]
BASE_KINDS = ["首年租金实收", "合同总额", "首期款"]

# 阶梯：左闭右开，单位 basis point（1% = 100bp）。rate_bp 为提成比例。
TIERS = [
    ("0–80%", 0, 8000, 200),
    ("80–100%", 8000, 10000, 300),
    ("100–120%", 10000, 12000, 400),
    ("120% 以上", 12000, None, 500),
]
TIER_MODE = "full"          # full=全额累进；excess=超额累进
RENEW_FACTOR_BP = 5000      # 续约系数：新签比例的 50%（虚构）
CAP_FEN = 8000000           # 单笔上限 80,000.00 元（虚构）
# 工单【本单范围】点名的口径：经审批的超权限折扣合同，按**实收金额**计算基数
# （即扣掉折扣后的实收，不按合同原价）。做成常量以便交付物与断言同源引用。
DISCOUNT_BASE_RULE = "经审批的超权限折扣合同按实收金额计算基数（不按合同原价）"
EFFECTIVE_FROM = "2026-01-01"
EFFECTIVE_TO = "2026-12-31"

# 扣回：分两档
CLAWBACK = [
    ("入驻 6 个月内退租", 0, 6, 10000),      # [0,6) 月 → 扣回 100%
    ("入驻 6–12 个月退租", 6, 12, 5000),     # [6,12) 月 → 扣回 50%
]


def _hu(v):
    """整数 half-up 取整，不用 round()（银行家舍入会让 .5 落到偶数侧）。"""
    return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def tier_of(rate_bp):
    """按完成率（bp）取所属档：左闭右开。返回 (档名, 比例bp, 下限, 上限)。"""
    for name, lo, hi, r in TIERS:
        if rate_bp >= lo and (hi is None or rate_bp < hi):
            return name, r, lo, hi
    return TIERS[0][0], TIERS[0][3], TIERS[0][1], TIERS[0][2]


def _clamp(bp, lo, hi):
    if bp < lo:
        return lo
    if hi is not None and bp > hi:
        return hi
    return bp


def commission_full(base_fen, target_fen, biz="新签", cap=True):
    """全额累进：完成率决定一个比例，**整个提成基数**乘该比例。

    完成率 = 提成基数 / 季度目标。区间左闭右开，80% 落在 80–100% 档。
    """
    base_fen, target_fen = int(base_fen), int(target_fen)
    if base_fen <= 0 or target_fen <= 0:
        return 0
    rate_bp = _hu(base_fen * 10000.0 / target_fen)
    _n, r, _lo, _hi = tier_of(rate_bp)
    amt = _hu(base_fen * r / 10000.0)
    if biz == "续约":
        amt = _hu(amt * RENEW_FACTOR_BP / 10000.0)
    return min(amt, CAP_FEN) if cap else amt


def commission_excess(base_fen, target_fen, biz="新签", cap=True):
    """超额累进：把**提成基数**按目标的比例切段，逐段用各自比例累加。

    切段边界（以目标为 1 单位）：0~0.8 / 0.8~1.0 / 1.0~1.2 / 1.2 以上。
    段内金额 = 基数与该段区间的重叠部分。边界一律左闭右开，与档位口径一致。

    例：基数 150 万、目标 100 万 → 完成率 150%
        段1 = 80 万 × 2% = 1.6 万；段2 = 20 万 × 3% = 0.6 万
        段3 = 20 万 × 4% = 0.8 万；段4 = 30 万 × 5% = 1.5 万  合计 4.5 万
      同一输入走全额累进 = 150 万 × 5% = 7.5 万 —— 两者必然不同。
    """
    base_fen, target_fen = int(base_fen), int(target_fen)
    if base_fen <= 0 or target_fen <= 0:
        return 0
    acc = 0
    for _name, lo, hi, r in TIERS:
        lo_m = _hu(target_fen * lo / 10000.0)
        hi_m = base_fen if hi is None else min(base_fen, _hu(target_fen * hi / 10000.0))
        seg = hi_m - lo_m
        if seg <= 0:
            continue
        acc += _hu(seg * r / 10000.0)
    if biz == "续约":
        acc = _hu(acc * RENEW_FACTOR_BP / 10000.0)
    return min(acc, CAP_FEN) if cap else acc


def compare_modes(base_fen, target_fen):
    """同一输入下两种口径的结果（AC2 的核心证据：两者必须不同）。"""
    f = commission_full(base_fen, target_fen)
    e = commission_excess(base_fen, target_fen)
    return dict(full_fen=f, excess_fen=e, differ=f != e, delta=e - f,
                rate_pct="%.2f%%" % (base_fen * 100.0 / target_fen))


def split_check(shares):
    """分摊比例校验：合计必须等于 100%。shares 为 bp 列表。

    返回 (ok, total_bp, msg)。不依赖浮点，全整数比较。
    """
    total = sum(int(x) for x in shares)
    if total == 10000:
        return True, total, "合计 100.00%，通过"
    return False, total, "分摊比例合计为 %.2f%%，必须等于 100.00%%" % (total / 100.0)


def share_fen(amount_fen, share_bp):
    """按分摊比例拆一笔金额（整数分 half-up）。调用前必须先过 split_check。"""
    return _hu(int(amount_fen) * int(share_bp) / 10000.0)


def clawback_of(amount_fen, months):
    """扣回：按入驻月数落在哪一档，返回 (档名, 扣回比例bp, 扣回金额分, 净额分)。

    months 落在档外（>=12）则不扣回。
    """
    for name, lo, hi, bp in CLAWBACK:
        if lo <= months < hi:
            back = _hu(int(amount_fen) * bp / 10000.0)
            return name, bp, back, int(amount_fen) - back
    return "超过 12 个月，不扣回", 0, 0, int(amount_fen)


# ---- 规则模板实例（虚构示例）----
RULE_ID = "CB-2026-SALES-01"

# 计算示例：基数 150 万、季度目标 100 万 → 完成率 150%
EX_BASE_FEN = 150000000
EX_TARGET_FEN = 100000000
EXAMPLES = [
    ("EX1", "全额累进", EX_BASE_FEN, EX_TARGET_FEN, "新签"),
    ("EX2", "超额累进", EX_BASE_FEN, EX_TARGET_FEN, "新签"),
    ("EX3", "全额累进·续约", EX_BASE_FEN, EX_TARGET_FEN, "续约"),
    ("EX4", "超额累进·续约", EX_BASE_FEN, EX_TARGET_FEN, "续约"),
    ("EX5", "全额累进·80% 边界", 80000000, EX_TARGET_FEN, "新签"),
    ("EX6", "全额累进·100% 边界", 100000000, EX_TARGET_FEN, "新签"),
    ("EX7", "全额累进·120% 边界", 120000000, EX_TARGET_FEN, "新签"),
    ("EX8", "触单笔上限", 500000000, EX_TARGET_FEN, "新签"),
]

COLS = ["example_id", "mode", "biz", "base_yuan", "target_yuan", "rate_pct",
        "expected_amount_yuan", "expected_amount_fen", "is_int_fen", "note"]

CASES = []
for eid, mode, base, tgt, biz in EXAMPLES:
    if mode.startswith("全额"):
        amt = commission_full(base, tgt, biz)
    else:
        amt = commission_excess(base, tgt, biz)
    CASES.append(dict(eid=eid, mode=mode, biz=biz, base=base, tgt=tgt, amt=amt))


def case_id(c):
    return c["eid"]


CATS = [("K1", "全额累进口径"), ("K2", "超额累进口径"), ("K3", "续约系数"), ("K4", "区间边界"), ("K5", "单笔上限")]


def cats_of(c):
    out = ["K1"] if "全额" in c["mode"] else ["K2"]
    if c["biz"] == "续约":
        out.append("K3")
    if "边界" in c["mode"]:
        out.append("K4")
    if "上限" in c["mode"]:
        out.append("K5")
    return out


def yuan(fen):
    d = (Decimal(int(fen)) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return str(d)


def row_of(c):
    return dict(example_id=c["eid"], mode=c["mode"], biz=c["biz"],
                base_yuan=yuan(c["base"]), target_yuan=yuan(c["tgt"]),
                rate_pct="%.2f%%" % (c["base"] * 100.0 / c["tgt"]),
                expected_amount_yuan=yuan(c["amt"]),
                expected_amount_fen=str(int(c["amt"])),
                is_int_fen="是" if isinstance(c["amt"], int) else "否",
                note=c["mode"])


def split_amount(amount_fen, shares):
    """按分摊比例拆分一笔金额，**余数归末位**，保证各份之和恒等于原额。

    调用前必须先过 split_check（合计必须为 100%）。全整数运算。
    """
    ok, _t, _m = split_check(shares)
    if not ok:
        raise ValueError("分摊比例合计不是 100%，不能拆分")
    amount_fen = int(amount_fen)
    out, acc = [], 0
    for i, bp in enumerate(shares):
        if i == len(shares) - 1:
            out.append(amount_fen - acc)          # 末位补余数
        else:
            got = _hu(amount_fen * int(bp) / 10000.0)
            out.append(got)
            acc += got
    return out
