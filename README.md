# 提成规则模板：阶梯比例、续约系数与分摊扣回（全部虚构）

本包为「提成规则模板」交付物：Excel 模板 `commission_rule.xlsx`（5 个 sheet：规则主表 12 字段 / 阶梯与边界自检 / 空白模板含数据校验 / 虚构示例含故意的 90% 错误例 / 计算示例）+ 规则说明 Markdown（含全额累进与超额累进各 1 个完整计算过程）+ 8 个计算示例 CSV + 分摊校验页与 2 张截图。全部比例、上限、日期与人员代号均为**虚构**，不涉及任何真实薪酬。

## 一条命令复跑

```
python tools/gen.py             # 重新生成 docs/ 下全部交付物
python tools/verify.py          # 逐条断言 AC（23 条），任何一条失败即非零退出
python -m pytest tests -q       # 用例逐条比对 CSV 期望值
python tools/mutate.py          # 变异测试：改坏引擎 12 处，每处都必须让 verify 变红
python tools/inject.py          # 缺陷注入：改坏产物与文案 14 处，每处都必须让 verify 变红
python tools/build_docs.py      # 由实跑结果重生成 README / DATA_PROVENANCE / ACCEPTANCE
python tools/make_zip.py        # 打包 + SHA256SUMS
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `pkg/engine.py` | 业务规则引擎 + 示例定义 + 情形编号 |
| `pkg/render.py` | 逐例 Markdown 渲染 |
| `docs/commission_rule.xlsx` | Excel 模板 5 sheet（规则主表 12 字段 / 阶梯与边界 / 空白模板含数据校验 / 虚构示例含 90% 错误例 / 计算示例） |
| `docs/commission_rule.md` | 规则说明：12 字段、区间口径自检、全额与超额累进各 1 个完整计算过程、续约/上限/扣回、精度与分摊校验 |
| `docs/commission_examples.csv` | 8 个计算示例（分口径、续约、80%/100%/120% 边界、上限截断） |
| `docs/split_check_error.html` | 分摊合计 90.00% 的校验错误页（AC3 截图证据来源） |
| `docs/split_check_ok.html` | 分摊合计 100.00% 的通过页（正向对照） |
| `docs/shots/` | 2 张真实浏览器截图：分摊校验错误 / 通过 |
| `tools/inject.py` | 缺陷注入器（14 处：改坏产物与文案，每处都必须让 verify 变红） |
| `tools/verify.py` | AC 断言器（23 条，非零退出可接 CI） |
| `tools/mutate.py` | 变异测试（12 处：改规则，每处先重跑 gen 再断言） |
| `tools/pii_scan.py` | PII 扫描（手机 / 邮箱 / 身份证 / 银行卡） |
| `report/` | 本次双平台实跑日志（打包时快照，不参与校验和） |

## 口径说明

- 12 字段：规则编号/适用角色/业务类型/提成基数口径/阶梯/续约系数/分摊规则/发放节点/扣回规则/单笔上限/生效日期/失效日期
- 阶梯按季度目标完成率，四档 2%/3%/4%/5%（虚构），区间一律左闭右开：80% 落在 80–100% 档
- 阶梯口径由模板选项决定：full=全额累进（整个基数乘所在档比例）、excess=超额累进（按目标比例切段逐段累加）
- 续约按新签比例的 50%（虚构）
- 分摊：合计必须等于 100%，不等则模板校验报错；拆分余数归末位，各份之和恒等于原额
- 发放节点：回款到账后按实收比例计提
- 扣回：入驻 6 个月内退租扣回 100%，6–12 个月扣回 50%（虚构）
- 单笔上限 80000.00 元（虚构），超过按上限计
- 提成金额以分为整数，按分四舍五入
