#嘉立创EDA AI生态热身赛

# 嘉立创EDA .eprj3 原理图 AI 正交布线与丝印避让 Skill

## 安装：

将 Skill 安装到 WorkBuddy：把 `SKILL.md`、`scripts/`、`references/` 复制到 `~/.workbuddy/skills/schematic-routing-rules/`。



## 使用：

在对话框中输入：用 schematic-routing-rules 按 13 条规则重布 <你的工程路径>/<工程的图纸> ,比如工程和图纸的实际路径为：D:/hardware/Sidetone_Test/Schematic1/P1，然后skill会自动重新布线。





> 面向嘉立创EDA专业版原理图设计环节的 Agent Skill：把 13 条可读性布线与丝印避让规则固化为可重复运行的 A* 正交布线、折线合并、严格文字避让审计与逐脚网表校验流水线，直接读写 `.eprj3` 工程源码，保证电气等价与可读性双达标。

## 1. 目前eda在原理图布线的中存在的问题

ai在布线的时候执行指令比较机械，绘制的连线很多不符合规则之处，比如：

-  导线穿过元件符号本体或引脚标识（pin bar / pin number）；
- 网络标号竖排、互相重叠，丝印/位号/参数值被导线或元件遮挡；
- 为追求零交叉拉出横跨整页的超长绕线，功能分组被打散；
- EDA 自带 DRC 侧重电气连通，缺少面向「短距正交 + 丝印零遮挡」的自动化布线与可复验审计闭环，人工逐条修图成本高。



## 2. 核心功能与 13 条规则

为了解决这些问题，将一些特定的规则和标准整理为一个skill,下面是其中的关键规则。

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



## 3. EDA 原理和接入方案（只是使用的话，可以跳过）

这部分大概是原理和接入思路

- 需要安装嘉立创EDA专业版 4.1.128 内置 CLI
- 涉及到的   `SCH_Source*` Source API 直接读写 `.eprj3` 文件夹工程源码：
  - `sch_SourcePrimitiveComponent.get()` / `sch_SourcePin.getGeometry()` 取元件锚点与引脚几何；
  - `sch_SourcePrimitiveWire.add()` 写折线导线；
  - `sch_SourcePrimitiveAttribute.addNetLabel()` / `updateNetLabel(rotation:0)` 写并水平化标号；
  - `sch_SourcePrimitiveComponent.addNetFlag()` 写电源/地符号；
  - `sch_SourceDocument.waitForPersistReady()` 与 `sch_Document.waitForAllDocsConsistent()` 保证落盘与读模型一致；
  - `lceda-pro format validate --file .../*.esch2` 校验记录流。
- Agent ：以 WorkBuddy Agent Skill（`SKILL.md` + `scripts/` + `references/eda-api.md`）封装，理论上支持有调用 CLI 与 Python 的 Agent 能力的其他宿主

## 4. 复现和测试过程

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



## 5. 目标验收表

| 编号 | 立项目标               | 验收指标                                     | 验证方式                                      | 状态  |
| -- | ------------------ | ---------------------------------------- | ----------------------------------------- | --- |
| A1 | 13 条可读性与丝印避让规则可执行化 | 规则文档 + 审计脚本覆盖规则 12/13                    | `SKILL.md`、`scripts/audit_text.py`、Case 1 | 已达成 |
| A2 | A* 正交布线不穿本体/引脚条/文字 | 0 斜线、0 失败、246 引脚全覆盖                      | `scripts/route_schematic.py`、Case 3       | 已达成 |
| A3 | 折线合并减少导线对象且不破坏连接   | 合并前后单元段集合完全相等，保留全部引脚断点                   | `scripts/merge_wires.py`、Case 2           | 已达成 |
| A4 | 改版后电气完全等价          | 逐脚网表 0 差异                                | `scripts/verify_netlist.py`、Case 2        | 已达成 |
| A5 | 真实工程闭环验证           | 88 元件/82 网/246 引脚与 35 元件/23 网/82 引脚两图均达标 | 见第 6 节 + `tests/fixtures/`                | 已达成 |
| A6 | 可复现测试与开发记录         | ≥3 个可运行案例 + 连续 Commit                    | `tests/run_all.py`、`git log`              | 已达成 |
| A7 | 多模型兼容性验证           | 同一版本同一组样例，实测通过厂商数与模型版本记录                 | `docs/model-compat.md`                    | 进行中 |



## 6. 已知限制

- 电源/地符号落点会改写所落导线的网络名，迁移标号前须校验同网；旋转 90/180/270 的 NetFlag bbox 不可靠，保持 `rotation: 0`。
- 极端密集的排针区域 A* 可能被完全围堵，需要按 `SKILL.md` 的 `explicit` 显式通道或微调元件/属性位置处理（Case 3 演示该流程）。
- 本仓库只做原理图源码级布线与审计，不含 PCB 自动布线。



#嘉立创EDA AI生态热身赛
