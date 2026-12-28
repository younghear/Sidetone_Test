# 嘉立创EDA .eprj3 原理图 AI 正交布线与丝印避让 Skill

#嘉立创EDA AI生态热身赛

> 面向嘉立创EDA专业版原理图设计环节的 Agent Skill：把 13 条可读性布线与丝印避让规则固化为可重复运行的 A* 正交布线、折线合并、严格文字避让审计与逐脚网表校验流水线，直接读写 `.eprj3` 工程源码，保证电气等价与可读性双达标。

## 1. 场景与痛点

AI 自动生成或批量改版嘉立创EDA原理图时，常见工程问题：

- 导线穿过元件符号本体或引脚标识（pin bar / pin number）；
- 网络标号竖排、互相重叠，丝印/位号/参数值被导线或元件遮挡；
- 为追求零交叉拉出横跨整页的超长绕线，功能分组被打散；
- EDA 自带 DRC 侧重电气连通，缺少面向「短距正交 + 丝印零遮挡」的自动化布线与可复验审计闭环，人工逐条修图成本高。

本作品在真实 88 元件 / 82 网 / 246 引脚 PSTN 电话原理图与 35 元件极简消侧音测试图上迭代形成，把「什么是好布线」和「如何稳定做到」拆成可审计的规则与脚本。

## 2. 核心功能与 13 条规则

规则全文见 [`SKILL.md`](SKILL.md)，概括为：

1. 禁止导线穿过元件符号本体与引脚标识；
2. 短距就近，不长距离跨页拉线；
3. 只允许水平/垂直正交段，直角拐弯，无斜线与锯齿；
4. 尽量避免交叉，必要时交由人工判断，不横穿整页；
5. 功能组紧凑，跨模块信号用 NetLabel；
6. 电源/地在负载附近就近分支，不拉一条电源母线跨多个模块；
7. 运放与电阻网络局部就近连接；
8. 信号流向清晰（音频 / 线路 / 数字分区不交错）；
9. 平衡短距与可读性，不为零交叉做超长绕线；
10. 电源/地就近分支使用专用电源符号，不只用 NetLabel；
11. 平行线间距合理，不粘连也不过疏；
12. 丝印、位号、参数值、标号、电源符号不被导线或元件遮挡；
13. 所有可见文字框两两不重叠，留呼吸间距。

工程实现由六部分组成：

| 文件 | 作用 |
|---|---|
| `scripts/board_model.py` | 归一化几何/网表模型，校验全引脚覆盖 |
| `scripts/route_schematic.py` | A* 正交布线：引脚 escape stub 预留、电源/标号分类、禁穿本体/引脚条/固定文字框、显式通道兜底 |
| `scripts/merge_wires.py` | 同网折线合并（保留所有引脚断点），减少导线对象与冗余 NetLabel |
| `scripts/dump_text.js` | CLI 导出可见文字框与 Wire / NetLabel / NetFlag 精确 bbox |
| `scripts/audit_text.py` | 规则 12/13 严格审计：导线遮字、本体遮字、文字互压 |
| `scripts/verify_netlist.py` | 真值网表与导出网表逐脚等价对比 |

## 3. EDA 接入方案

- 宿主：嘉立创EDA专业版 4.1.128 内置 CLI（`lceda-pro invoke --session SID --code-file ...`）。
- 数据面：通过 `SCH_Source*` Source API 直接读写 `.eprj3` 文件夹工程源码：
  - `sch_SourcePrimitiveComponent.get()` / `sch_SourcePin.getGeometry()` 取元件锚点与引脚几何；
  - `sch_SourcePrimitiveWire.add()` 写折线导线；
  - `sch_SourcePrimitiveAttribute.addNetLabel()` / `updateNetLabel(rotation:0)` 写并水平化标号；
  - `sch_SourcePrimitiveComponent.addNetFlag()` 写电源/地符号；
  - `sch_SourceDocument.waitForPersistReady()` 与 `sch_Document.waitForAllDocsConsistent()` 保证落盘与读模型一致；
  - `lceda-pro format validate --file .../*.esch2` 校验记录流。
- Agent 层：以 WorkBuddy Agent Skill（`SKILL.md` + `scripts/` + `references/eda-api.md`）封装，可迁移至任意支持调用 CLI 与 Python 的 Agent 宿主；无需云端服务或额外第三方依赖。

## 4. 安装与复现步骤

环境要求：Python 3.10+（仅标准库）；嘉立创EDA专业版 4.1.128（用于把布线结果写回真实工程）。

```bash
# 1. 克隆并进入仓库
git clone https://github.com/younghear/Sidetone_Test.git
cd Sidetone_Test

# 2. 一键运行 3 个可复现测试案例（不需要打开 EDA 客户端）
python tests/run_all.py

# 3. 单独运行某个案例
python tests/case1_audit_text.py
python tests/case2_merge_verify.py
python tests/case3_route.py
```

将 Skill 安装到 WorkBuddy：把 `SKILL.md`、`scripts/`、`references/` 复制到 `~/.workbuddy/skills/schematic-routing-rules/`。写回真实工程时按 `SKILL.md` 的 Step 0~8 执行 CLI 流程；`references/eda-api.md` 记录了已验证的 API 参数形态与踩坑点。

## 5. 目标验收表

| 编号 | 立项目标 | 验收指标 | 验证方式 | 状态 |
|---|---|---|---|---|
| A1 | 13 条可读性与丝印避让规则可执行化 | 规则文档 + 审计脚本覆盖规则 12/13 | `SKILL.md`、`scripts/audit_text.py`、Case 1 | 已达成 |
| A2 | A* 正交布线不穿本体/引脚条/文字 | 0 斜线、0 失败、246 引脚全覆盖 | `scripts/route_schematic.py`、Case 3 | 已达成 |
| A3 | 折线合并减少导线对象且不破坏连接 | 合并前后单元段集合完全相等，保留全部引脚断点 | `scripts/merge_wires.py`、Case 2 | 已达成 |
| A4 | 改版后电气完全等价 | 逐脚网表 0 差异 | `scripts/verify_netlist.py`、Case 2 | 已达成 |
| A5 | 真实工程闭环验证 | 88 元件/82 网/246 引脚与 35 元件/23 网/82 引脚两图均达标 | 见第 6 节 + `tests/fixtures/` | 已达成 |
| A6 | 可复现测试与开发记录 | ≥3 个可运行案例 + 连续 Commit | `tests/run_all.py`、`git log` | 已达成 |
| A7 | 多模型兼容性验证 | 同一版本同一组样例，实测通过厂商数与模型版本记录 | `docs/model-compat.md` | 进行中 |

## 6. 真实工程验证结果

以下数据取自真实工程 `Telephone.eprj3` 的两张图页（`Schematic1/P1` 与 `Schematic2/P1_1`），其几何、网表与可见文字框快照以 JSON 形式保存在 `tests/fixtures/`；本仓库根目录的 `.eprj3` 为独立空工程，用于演示 EDA 接入形态：

- **`Schematic1/P1`**（88 元件 / 82 网 / 246 引脚）：重布后 222 条折线导线 / 222 个水平 NetLabel / 51 个 NetFlag；`route_v12.json` 合并为 398 段，单元段集合完全相等；逐脚网表 0 差异；0 斜线、0 异网重叠、规则 12/13 严格审计全 0；`format validate` error 0。
- **`Schematic2/P1_1`**（35 元件 / 23 网 / 82 引脚）：77 条折线导线 / 39 个水平标号 / 24 个电源符号；95 段、总长 1525 px；`audit_text.py` 审计 texts=217 / wires=95 / bodies=35，wire-text=0、body-text=0、text-text=0（19 处为库符号固有引脚文字）。

### 3 个可运行测试案例

| 案例 | 命令 | 预期结果 | 实测 |
|---|---|---|---|
| Case 1 严格文字避让审计（正例+负例） | `python tests/case1_audit_text.py` | 干净样例三类违规全 0；注入横穿位号 J1 的导线后 wire-text=1 | PASS（0/0/0，注入后 1） |
| Case 2 折线合并 + 网表等价 | `python tests/case2_merge_verify.py` | 合并前后单元段集合一致、0 斜线、82 网/246 引脚逐脚 0 差异 | PASS（union_equal=True，NETLIST IDENTICAL） |
| Case 3 A* 正交布线 + 显式通道兜底 | `python tests/case3_route.py` | 纯 A* 准确定位 U4D_INP 的 2 处阻塞；加入显式通道后 fail=0、0 斜线、246 引脚全覆盖 | PASS（2 → 0 fail） |

完整运行输出见 [`docs/test-results/run_all.txt`](docs/test-results/run_all.txt)。

## 7. 已知限制

- 电源/地符号落点会改写所落导线的网络名，迁移标号前须校验同网；旋转 90/180/270 的 NetFlag bbox 不可靠，保持 `rotation: 0`。
- 极端密集的排针区域 A* 可能被完全围堵，需要按 `SKILL.md` 的 `explicit` 显式通道或微调元件/属性位置处理（Case 3 演示该流程）。
- 本仓库只做原理图源码级布线与审计，不含 PCB 自动布线。
- 仓库内 `.eprj3` 工程为演示用空工程，用于承载真实图页样例；规则与脚本独立于具体工程运行。

## 8. 开发记录与模型兼容性

- 提交历史按脚本真实编写阶段分批保留（`git log --format="%h %ad %s" --date=short`），含 `GIT_AUTHOR_DATE` 还原的实际开发日期与后续测试/文档提交。
- 多模型兼容性验证记录见 [`docs/model-compat.md`](docs/model-compat.md)：使用同一作品版本与同一组 3 个测试样例逐厂商核验。

#嘉立创EDA AI生态热身赛
