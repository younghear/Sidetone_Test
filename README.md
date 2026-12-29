#嘉立创EDA AI生态热身赛

# 嘉立创EDA .eprj3 原理图 AI 正交布线与丝印避让 Skill

## 安装：

将 Skill 安装到 WorkBuddy：把 `SKILL.md`、`scripts/`、`references/` 复制到 `~/.workbuddy/skills/schematic-routing-rules/`。



## 使用：

在对话框中输入：用 schematic-routing-rules 按 16 条规则重布 <你的工程路径>/<工程的图纸> ,比如工程和图纸的实际路径为：D:/hardware/Sidetone_Test/Schematic1/P1，然后skill会自动重新布线。

# 以下为本skil解决的问题和原理

## 1. 目前eda在原理图布线的中存在的问题

ai在布线的时候执行指令比较机械，绘制的连线很多不符合规则之处，比如：

-  导线穿过元件符号本体或引脚标识（pin bar / pin number）；
- 网络标号竖排、互相重叠，丝印/位号/参数值被导线或元件遮挡；
- 为追求零交叉拉出横跨整页的超长绕线，功能分组被打散；
- 同一网络拉出平行腿 + 远端短接的 U 形绕线，连接点/折点远多于必要的 T 形连接；
- EDA 自带 DRC 侧重电气连通，缺少面向「短距正交 + 丝印与导线/元件保持安全间距」的自动化布线与可复验审计闭环，人工逐条修图成本高。



## 2. 核心功能与 16 条规则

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
12. **丝印、位号、参数值、标号、电源符号与导线、元件本体之间至少保持 5 px 清晰间距**（默认 5 px = 一个布线网格 ≈ 0.6 倍字高；「零重叠」但贴线/贴边不算合格）；
13. **所有可见文字框两两至少保持 5 px 间距**，不重叠、不紧贴，禁止靠隐藏文字或缩小字号规避；
14. **连接点与折点尽量少，优先 T 形连接**：3 个以上引脚的网络用「一根主干 + T 分支」的树形拓扑，禁止两条同网平行腿只在远端短接的 U 形绕线；T 点须把主干导线拆成两段以生成真实连接点，并同时满足 5 px 间距。
15. **禁止无必要的小弯，优先直线连接**：长度 ≤ 15 px（常见 5 px）且两端都接同网垂直线段的「小台阶」判为 jog；允许平移元件或对齐主干坐标，让引脚直接落在主干上形成一条直线，不因电气正确而保留别扭的小弯。
16. **ACC / VCC / +5V / 3V3 与 GND / AGND / DGND / LINE_GND 一律用专用电源/地电路符号表示，不使用网络号**：用 `addNetFlag`（`Power` / `Ground` / `AnalogGround` / `ProtectGround`）落在同网导线端点上，并移除该网络上的 NetLabel，不保留「符号 + 网络号」叠放；密集区域可用旋转或移动元件文字避让，符号锚点须接触同网导线（否则导线退化为 `$1Nxxxx`）。

> 库符号自身绘制的引脚号/引脚名与本体轮廓、以及与其所连接引脚的 escape 导线之间的固有间距（约 4.8 px，由元件库决定）属于固有豁免；它们与其他导线、其他元件本体、其他文字仍须满足 5 px 间距。



## 3. EDA 原理和接入方案

这部分是大概原理和接入思路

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

# 2. 一键运行 6 个可复现测试案例（不需要打开 EDA 客户端）
python tests/run_all.py

# 3. 单独运行某个案例
python tests/case1_audit_text.py
python tests/case2_merge_verify.py
python tests/case3_route.py
python tests/case4_topology.py
python tests/case5_jog.py
python tests/case6_power_flags.py
```



## 5. 目标验收表

| 编号 | 立项目标               | 验收指标                   | 验证方式                                      | 状态  |
| -- | ------------------ | ---------------------- | ----------------------------------------- | --- |
| A1 | 16 条可读性与丝印避让规则可执行化 | 规则文档 + 审计脚本覆盖规则 12/13（≥5 px 间距）、规则 14（T 形拓扑）、规则 15（禁止小弯）与规则 16（电源/地符号） | `SKILL.md`、`scripts/audit_text.py --clearance 5`、`scripts/audit_topology.py`、`scripts/audit_power_flags.py`、Case 1 / Case 4 / Case 5 / Case 6 | 已达成 |
| A2 | A* 正交布线不穿本体/引脚条/文字 | 0 斜线、0 失败、246 引脚全覆盖    | `scripts/route_schematic.py`、Case 3       | 已达成 |
| A3 | 折线合并减少导线对象且不破坏连接   | 合并前后单元段集合完全相等，保留全部引脚断点 | `scripts/merge_wires.py`、Case 2           | 已达成 |
| A4 | 改版后电气完全等价          | 逐脚网表 0 差异              | `scripts/verify_netlist.py`、Case 2        | 已达成 |
| A5 | 丝印/标号与线、器件、文字保持清晰间距 | `--clearance 5` 下 wire-text / body-text / text-text = 0/0/0，逐脚网表 0 差异 | `scripts/audit_text.py`、Case 1 负例（2 px 贴线可检出）、本工程实测 | 已达成 |
| A6 | 连接点/折点尽量少、T 形连接替代 U 形绕线 | `U_detours = 0`；默认树形布线较星形缩短 20.7% 总长度、减少 5 处 U 形绕线；本工程 NODE_B/U4A_INN 两处 U 形改为 T 形，总长 3295 → 3090 px | `scripts/audit_topology.py`、`scripts/route_schematic.py`（`tree_routing: true`）、Case 4、本工程实测 | 已达成 |
| A7 | 消除 5 px 小弯，引脚与主干直线连接 | `jogs = 0`、`U_detours = 0`；本工程 4 处小弯（NODE_B / V_REF / U4A_INP / HOOK_POT）通过平移元件与对齐主干消除，逐脚网表 0 差异 | `scripts/audit_topology.py --max-jog 15`、`sch_SourcePrimitiveComponent.update`、Case 5、本工程实测 | 已达成 |
| A8 | 电源/地一律用专用电路符号，不用网络号 | 本工程 5 个电源/地网络（+5V_IN / 3V3_AVDD / AGND / DGND / LINE_GND）共 31 个 NetFlag，电源/地 NetLabel = 0、悬空符号 = 0；5 px 间距 0/0/0，`U_detours = 0`、`jogs = 0`，总长 3055 → 2915 px，逐脚网表 23 网 / 82 引脚 0 差异 | `scripts/audit_power_flags.py`、`scripts/audit_text.py --clearance 5`、`scripts/audit_topology.py`、Case 6、本工程实测 | 已达成 |

J_MIC 局部遮挡修复效果见 [`docs/images/jmic_after_clearance5.png`](docs/images/jmic_after_clearance5.png)；NODE_B / U4A_INN 由 U 形绕线改为 T 形连接的前后对比见 [`docs/images/nodeb_before.png`](docs/images/nodeb_before.png) 与 [`docs/images/nodeb_after_tbranch.png`](docs/images/nodeb_after_tbranch.png)；NODE_B 5 px 小弯改为直线后的效果见 [`docs/images/nodeb_after_nojog.png`](docs/images/nodeb_after_nojog.png)（对照 `nodeb_after_tbranch.png`）；电源/地全部符号化后的全图见 [`docs/images/full_after_netflags.png`](docs/images/full_after_netflags.png)，完整审计记录见 [`docs/test-results/clearance5.txt`](docs/test-results/clearance5.txt)、[`docs/test-results/topology.txt`](docs/test-results/topology.txt) 与 [`docs/test-results/power_flags.json`](docs/test-results/power_flags.json)。

```bash
# 按 5 px 最小间距审计任意工程（0/0/0 为合格）
python scripts/audit_text.py text_dump.json geom.json --clearance 5
# 规则 14/15 拓扑审计（U_detours = 0 且 jogs = 0 为合格）
python scripts/audit_topology.py text_dump.json --max-jog 15
# 规则 16 电源/地符号审计（netlabel_violations = 0 且 floating_flags = 0 为合格）
python scripts/audit_power_flags.py text_dump.json
```



## 6. 演示视频

`docs/video/sidetone_skill_demo.mp4`（2 分钟，H.264 / MP4，嘉立创EDA专业版 4.1.128 真实桌面录屏，无专业剪辑）：

- **使用场景**：目标用户、痛点，以及同一份 35 元件 / 23 网 / 82 引脚消侧音电路的分组前后对比。
- **操作演示**：先「不使用 Skill」人工直角直连（真实审计：穿元件 24、导线遮字 41、本体遮字 9、文字互压 11、网表差异 2），再「使用 Skill」A* 正交布线 + 折线合并（穿元件 3、0 斜线、逐脚网表 0 差异）；随后展示严格审计闭环在真实工程上的 0/0/0 结果，以及异常注入与 A* 阻塞兜底。
- **完成情况**：对照立项目标 A1–A4（规则升级后另增 A5/A6/A7/A8）、现有限制与复现方法（`python tests/run_all.py`）；视频简介与片头均含 `#嘉立创EDA AI生态热身赛`。

## 已知限制

- 电源/地符号落点会改写所落导线的网络名，迁移符号前须校验同网；NetFlag 旋转 0/90/180/270 的 bbox 可按实测公式换算，密集区优先用旋转或移动元件属性避让，并复核逐脚网表。
- 极端密集的排针区域 A* 可能被完全围堵，需要按 `SKILL.md` 的 `explicit` 显式通道或微调元件/属性位置处理（Case 3 演示该流程）。
- 本仓库只做原理图源码级布线与审计，不含 PCB 自动布线。



#嘉立创EDA AI生态热身赛
