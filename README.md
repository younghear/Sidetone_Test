#嘉立创EDA AI生态热身赛

# 嘉立创EDA .eprj3 原理图 AI 正交布线与丝印避让 Skill

## 安装：

将 Skill 安装到 WorkBuddy：把 `SKILL.md`、`scripts/`、`references/` 复制到 `~/.workbuddy/skills/schematic-routing-rules/`。



## 使用：

在对话框中输入：用 schematic-routing-rules 按 29 条规则重布 <你的工程路径>/<工程的图纸> ,比如工程和图纸的实际路径为：D:/hardware/Sidetone_Test/Schematic1/P1，然后skill会自动重新布线。

# 以下为本skil解决的问题和原理

## 1. 目前eda在原理图布线的中存在的问题

ai在布线的时候执行指令比较机械，绘制的连线很多不符合规则之处，比如：

-  导线穿过元件符号本体或引脚标识（pin bar / pin number）；
- 网络标号竖排、互相重叠，丝印/位号/参数值被导线或元件遮挡；
- 为追求零交叉拉出横跨整页的超长绕线，功能分组被打散；
- 同一网络拉出平行腿 + 远端短接的 U 形绕线，连接点/折点远多于必要的 T 形连接；
- EDA 自带 DRC 侧重电气连通，缺少面向「短距正交 + 丝印与导线/元件保持安全间距」的自动化布线与可复验审计闭环，人工逐条修图成本高。



## 2. 核心功能与 29 条规则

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
17. **可连接的引脚尽量直接相连，不留「视觉孤岛」**：同模块内同网引脚用一根真实导线直连（可旋转/镜像元件让引脚对齐），而不是各留一段短线再靠远处网络标号连接；**所有 NetLabel 必须紧贴其所属导线端点**（锚点距导线 ≤ 2 px、水平放置），不得为避让间距把标号挪出 20–85 px 造成引脚看似悬空；间距不足时延长短接线或移动元件文字，不挪远标号；确实未使用的引脚（如备用 RJ11 线对、变压器空脚）用自由文本明确标 `NC`。
18. **同一功能模块的信号回路必须一整条直连，严禁「同名网络标号孤岛」**：同一功能块内同一信号网出现两个及以上同名 NetLabel（如摘机回路中 `D_bridge DC+` 与 `SW_HOOK` 两端各挂一个 `BRIDGE_DC`）时，只要存在不违反规则 1/3/4/12/13 的正交路径，就必须删掉标号、用一根真实导线把两部分连成连续回路；NetLabel 仅用于跨模块信号（规则 5）与就近电源/地符号（规则 6），不强行拉长电源回线。
19. **电源/地符号的图形本体与名称文字都不得压盖或贴靠元件本体，至少 5 px 间距**：`getPrimitivesBBox()` 只返回 NetFlag 的名称文字（在锚点上方），而绘制的电源/地图形在锚点下方（约 `[x-10, y, x+10, y+19]`，原始几何夹具中以 `__<flagId>` 条目存在）；图形与文字都必须和任意元件本体/引脚标记/文字保持 5 px 间距。同一元件同网多脚（如滑臂短接电位器）应就近短接，JLCEDA 要求每条导线各有自己的 NetLabel/NetFlag 且 `addNetFlag` 必须落在**导线端点**才能给导线命名（落在中间点会退化为 `$1Nxxxx`），因此只允许在远离元件处放置互不拥挤的符号，不允许贴压在元件上。
20. **审计归零不等于视觉合理，先调整元件几何位置而不是绕线规避**：渲染全图并放大每个多器件局部回路，若串联/反串器件错位导致公共节点必须绕 U/S 形线，或元件虽移动但相对位置仍别扭，就平移/旋转元件及其属性、导线、标号与电源符号，让回路读成一条短直链（例如 D3/D4 水平反串），复跑网表与全部审计。
21. **按网络主干所在侧摆放元件，禁止异网导线切入引脚走廊**：移动元件前先查周边各网络导线；若某引脚的引出线会导致异网导线距已连接引脚 ≤ 5 px 或产生可避免的交叉，应把元件放到该网络主干所在的一侧（如把钳位二极管放在 R1/R2 下方，让 `NODE_A` 从 R1.2 竖直直下，而不是从 R2.2 旁 5 px 挤过），`scripts/audit_crossings.py` 校验 `pin_escape_cross=0 / near_endpoints=0`，不可消除的结构性交叉按规则 4 人工复核记录。

22. **网络标签必须正立可读，消除自动生成的 180° 倒置标号**：EDA 重建导线时可能生成 `rotation: 90` 或 `rotation: 180` 的 NetLabel；竖排标签属违规，180° 标签会上下颠倒显示（如 `B EDON`、`NNI A4U`），同样不可接受。用 `updateNetLabel` 把锚点移到所属导线上的合适位置并设 `rotation: 0`（`rot0` 文字在锚点上方、`rot180` 在锚点下方偏左），确保正立后的 8 px 高文字框与异网导线、元件本体、其他文字保持 ≥ 5 px。仅当两条相邻信号线间距仅 10 px（如 2.54 mm 排针 1/2 脚）无法容纳 8 px + 5 px 时，才允许把 180° 标号放在导线外侧并注明例外（本工程曾仅 `TIP` 一处，按规则 27 整理后已全部消除，27 个 NetLabel 竖排 0、180° 0）。

23. **交叉规划时先寻找最近连接点并移动元件，严禁导线穿越元件本体（规则 1 硬失败）**：出现导线交叉或导线压过元件本体时，不接受「绕线规避」；先定位两个冲突网络最近的合法连接点（导线端点、T 形分支点或引脚），再平移/旋转附近元件到其网络主干所在一侧，使直连更多、交叉更少。本工程两处实例：`V_REF` 水平主干原本穿过 `R_bal1` 本体（`316..324, 860..880`），将 `R_bal1` 下移 40 px 至 `(320,910)` 后仅保留一处干净的垂直交叉 `(320,865) BAL_MID×V_REF`；`J_MIC` 的 `MIC_MOD_OUT` 从 2 脚向右穿过排针本体与引脚号，将排针旋转 180°、电源/地符号移到同侧后实现零本体穿越。`scripts/audit_crossings.py --geom geom.json` 硬校验 `wire_body_cross=0 / pin_escape_cross=0 / near_endpoints=0`，并为每处保留的 `crossings_review` 输出 `nearest_anchor` 供后续布局优化。

24. **先整体对调上下两条异网支路，再接受交叉（支路对调规划）**：当一条水平主干与一条竖直支路相交时，先检查主干上下两侧的元件是否属于两条可互换的异网支路；不要只挪单个元件或绕线，而要把整条支路（元件本体、`Designator`/`Name` 属性、电源/地符号及附属导线）作为整体搬到对侧，并把该网络其余器件也移到同一侧，使每条网络的元件都落在自身主干的一侧，以 `crossings_review` 下降为判定标准。本工程以 `NODE_A` 主干 `y=970` 为界，原先 `R2`（`NODE_B`）在上方、`D3/D4`（`NODE_A`）在下方，导致 `NODE_B` 必须穿过 `NODE_A` 才能接到 `R_bal1`/`R5`；将 `D3/D4` 整体上移到 `y=1030`、`R2` 与 `R5` 下移到 `y=900..930` 后，同时消除了 `(320,970) NODE_A×NODE_B` 与 `(470,970) U4A_INN×U4A_INP` 两处交叉，结构性交叉由 3 处降到 1 处，逐脚网表仍为 0 差异。`scripts/audit_crossings.py` 对每处保留交叉输出 `BRANCH_SWAP_HINT`（`trunk_net`、`branch_net`、`upper_parts`、`lower_parts`），Case 11 以旧布局负例与新布局正例验证该规则。

> 库符号自身绘制的引脚号/引脚名与本体轮廓、以及与其所连接引脚的 escape 导线之间的固有间距（约 4.8 px，由元件库决定）属于固有豁免；NetLabel 与同网导线、以及密脚连接器（≤ 12 px 脚距）相邻引脚 escape 线之间的无重叠接触也属固有豁免；它们与其他导线、其他元件本体、其他文字仍须满足 5 px 间距。



25. **导线不得贴边掠过元件本体或穿越引脚引出线（本体 5 px 禁区 + 引线交叉硬失败）**：导线正好沿元件本体边缘（间距 0 px）或穿过两脚器件「本体边缘 ↔ 引脚」的外部引出段，即使几何上未穿透本体内部，视觉上仍是遮挡；须把元件整体移到净空走廊（`Designator`/`Name` 属性与附属导线同步移动），不得在 10 px 引脚间隙里硬挤走线。本工程 `U4A_INP` 主干 `x=430`（`y=920..970`）贴着 `R5` 本体右缘 `x=430` 并切断 `R5-2` 的引出线 `(430,930)→(440,930)`；将 `R5` 由 `y=930` 上移至 `y=870`，同步重排 `NODE_B`、`U4A_INN`、`V_REF` 后完全腾出走廊，逐脚网表 0 差异。`scripts/audit_crossings.py --geom` 现硬校验 `wire_body_cross=0`（含本体穿透与 <5 px 贴边）与 `wire_lead_cross=0`，Case 12 以旧布局负例与新布局正例验证。

26. **接受交叉前先把整条水平主干绕行到对侧支路组之外（主干绕行规划）**：规则 24 支路对调后仍被判「结构性」的交叉，先检查能否把水平主干整体移到对侧支路组（元件、电源/地符号、文字）之外的净空带，保持 ≥5 px 间距；只有确认无净空带时才按规则 4 记录保留。本工程 `V_REF` 水平主干 `y=865` 在 `(320,865)` 与 `BAL_MID` 竖直支路交叉；先向右避开 `C_b` 本体至 `x=190`，再把主干整体下移至 `y=735`（距 `R_bal2`/`C_bal` 的 AGND 符号图形下沿 11 px），偏置区交叉由 1 处降为 0 处。`scripts/audit_crossings.py` 对每处交叉输出 `TRUNK_DETOUR_HINT`（`clear_bands`），Case 12 复现旧交叉并验证推荐净空带。

27. **交叉前先把同源信号源/负载整体移到视觉上方净空带（上游整体上移规划）**：规则 24/25/26 只调支路或绕主干；当某网络的**源端**（分压器、`3V3_AVDD`/`AGND` 符号）与**负载端**（`R4` 等）都落在异网支路簇内部或下方时，主干必然穿越异网支路。此时须把「源端 + 负载端 + 电源/地符号 + `Designator`/`Name` 属性 + NetLabel」作为整体搬到视觉上方（EDA 坐标 `y` 增大方向）的净空带，让主干沿上方水平走线后竖直下接负载，而不是从下方交叉后再回头。本工程把 `R_b1(320,1110)`、`R_b2(320,1045)`、`C_b(390,1045)` 与 `R4(435,950)` 连同 `3V3_AVDD(320,1135)`、`AGND(320,1000)/(390,1000)` 及属性整体上移，`V_REF` 主干走 `y=1065` 后沿 `x=490` 下接 `R4-1(435,930)`，`U4A_INN` 留在 `y=926` 并在 `(620,926)` 显式建 T 顶点接 `R6-1`；`crossings_review` 由 1 处降为 **0 处（真正零交叉）**，27 个 NetLabel 全正立、0 游离，35 元件 / 86 引脚逐脚网表 0 差异。`scripts/audit_crossings.py` 输出 `UPSTREAM_PLACE_HINT`（`trunk_net`、`upper_parts`、`suggested_upper_band`），Case 13 以旧交叉负例与新上方布局正例验证。

28. **同网多引脚共线对齐，拉成一条直线（禁止端点小折）**：当一条网络串起 3 个及以上本应共线的引脚时，不接受「主干水平 + 两端下折/上折」去迁就错位元件；应把两端元件（连同 `Designator`/`Name` 属性、附属导线、NetLabel 与电源/地符号）整体平移到主干坐标，使所有引脚共线，再用一条直导线连接并在中间引脚处显式建 T 顶点。本工程 `NODE_B` 原为 `R2-2(280,900)`、`R_bal1-1(320,930)`、`R5-1(400,870)`，主干 `y=930` 两端各有一处折弯；把 `R2` 移到 `(260,930)`、`R5` 移到 `(420,930)` 后，`NODE_B` 变为 `[[280,930],[320,930],[400,930]]` 一条直线（折角 2 → 0），落点在 `(320,930)` 显式拆线形成 T 点，总导线长由 4401 px 降至 3989 px，`jogs=0`。Case 14 以旧双折角负例与直线正例验证。
29. **旋转/平移串联元件使两脚直线接入，不靠 U 形绕线**：当某个电阻/二极管夹在上方电源/基准主干与下方运放输入之间时，优先旋转（如 180°）并平移该元件，让它两脚分别与上下游主干共线直连，而不是把电源主干绕 U 形送到元件引脚。本工程将 `R4` 旋转 180° 并移到 `(460,1010)`：`V_REF` 从 `y=1065` 沿 `x=460` 直线下接 `R4-1(460,1030)`，`R4-2(460,990)` 直线上升汇入水平 `U4A_INP` 主干 `y=970`，旧四折角绕行 `[[390,1065],[490,1065],[490,960],[445,960],[445,930],[435,930]]` 收敛为单折角。同步移动位号/参数属性；密集区的 NET 属性可用 `align`（`LEFT_TOP` / `RIGHT_BOTTOM`）与沿所属导线的锚点调整保持 5 px 间距（规则 12/13）且不游离（规则 17）；元件位姿调整后必须复跑逐脚网表（0 差异）。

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

# 2. 一键运行 14 个可复现测试案例（不需要打开 EDA 客户端）
python tests/run_all.py

# 3. 单独运行某个案例
python tests/case1_audit_text.py
python tests/case2_merge_verify.py
python tests/case3_route.py
python tests/case4_topology.py
python tests/case5_jog.py
python tests/case6_power_flags.py
python tests/case7_connectivity.py
python tests/case8_rules1819.py
python tests/case9_crossings.py
python tests/case10_wire_body.py
python tests/case11_branch_swap.py
python tests/case12_lead_cross.py
python tests/case13_upstream_place.py
```



## 5. 目标验收表

| 编号 | 立项目标               | 验收指标                   | 验证方式                                      | 状态  |
| -- | ------------------ | ---------------------- | ----------------------------------------- | --- |
| A1 | 22 条可读性与丝印避让规则可执行化 | 规则文档 + 审计脚本覆盖规则 12/13（≥5 px 间距）、规则 14（T 形拓扑）、规则 15（禁止小弯）、规则 16（电源/地符号）、规则 17（可连接引脚直连 + 标号贴线）、规则 18（同模块信号直连无孤岛）与规则 19（符号图形本体 ≥5 px 避让元件）、规则 1/23（导线零穿越元件本体 + 最近连接点交叉规划） | `SKILL.md`、`scripts/audit_text.py --clearance 5`、`scripts/audit_topology.py`、`scripts/audit_power_flags.py`、`scripts/audit_connectivity.py`、`scripts/audit_islands.py`、`scripts/audit_crossings.py --geom`、Case 1 / Case 4 / Case 5 / Case 6 / Case 7 / Case 8 / Case 10 | 已达成 |
| A2 | A* 正交布线不穿本体/引脚条/文字 | 0 斜线、0 失败、246 引脚全覆盖    | `scripts/route_schematic.py`、Case 3       | 已达成 |
| A3 | 折线合并减少导线对象且不破坏连接   | 合并前后单元段集合完全相等，保留全部引脚断点 | `scripts/merge_wires.py`、Case 2           | 已达成 |
| A4 | 改版后电气完全等价          | 逐脚网表 0 差异              | `scripts/verify_netlist.py`、Case 2        | 已达成 |
| A5 | 丝印/标号与线、器件、文字保持清晰间距 | `--clearance 5` 下 wire-text / body-text / text-text = 0/0/0，逐脚网表 0 差异 | `scripts/audit_text.py`、Case 1 负例（2 px 贴线可检出）、本工程实测 | 已达成 |
| A6 | 连接点/折点尽量少、T 形连接替代 U 形绕线 | `U_detours = 0`；默认树形布线较星形缩短 20.7% 总长度、减少 5 处 U 形绕线；本工程 NODE_B/U4A_INN 两处 U 形改为 T 形，总长 3295 → 3090 px | `scripts/audit_topology.py`、`scripts/route_schematic.py`（`tree_routing: true`）、Case 4、本工程实测 | 已达成 |
| A7 | 消除 5 px 小弯，引脚与主干直线连接 | `jogs = 0`、`U_detours = 0`；本工程 4 处小弯（NODE_B / V_REF / U4A_INP / HOOK_POT）通过平移元件与对齐主干消除，逐脚网表 0 差异 | `scripts/audit_topology.py --max-jog 15`、`sch_SourcePrimitiveComponent.update`、Case 5、本工程实测 | 已达成 |
| A8 | 电源/地一律用专用电路符号，不用网络号 | 本工程 5 个电源/地网络（+5V_IN / 3V3_AVDD / AGND / DGND / LINE_GND）共 31 个 NetFlag，电源/地 NetLabel = 0、悬空符号 = 0；5 px 间距 0/0/0，`U_detours = 0`、`jogs = 0`，总长 3055 → 2915 px，逐脚网表 23 网 / 82 引脚 0 差异 | `scripts/audit_power_flags.py`、`scripts/audit_text.py --clearance 5`、`scripts/audit_topology.py`、Case 6、本工程实测 | 已达成 |
| A9 | 可连接引脚直连，标号贴回导线、空脚明确 NC | J1 与 MB6S 桥堆旋转/镜像后 TIP/RING 直线直连；36 个 NetLabel 全部锚定在所属导线上（`detached_labels = 0`、`dangling_stubs = 0`、`orphan_flags = 0`），4 个真正未用引脚（J1-3/4、T1-5/6）标 `NC`；逐脚网表 23 网 / 86 引脚 0 差异 | `scripts/audit_connectivity.py`、Case 7、本工程实测 | 已达成 |
| A10 | 功能块回路直连、电源/地符号不压元件 | 摘机回路 `BRIDGE_DC` 两处同名标号孤岛合并为一根直连导线；RV_hook 双接地符号移离元件本体 ≥14 px，`LINE_GND` 符号本体与名称文字均不再压盖 RV_hook；逐脚网表 0 差异 | `scripts/audit_islands.py`、Case 8、`docs/images/hook_after_rules1819.png` | 已达成 |
| A11 | 29 条规则全图 0 违规、电气完全等价 | 177 处文字 / 95 条线段 / 35 个元件本体 / 31 个电源地符号；28 个 NetLabel 竖排 0 个、180° 0 个：`wire-text=0 / body-text=0 / text-text=0 / flag-graphic=0`、`U_detours=0 / jogs=0`、`netlabel_violations=0 / floating_flags=0`、`detached_labels=0 / orphan_flags=0 / dangling_stubs=0 / power_netlabels=0`、`island_labels=0 / flag_body_clashes=0 / crowded_components=0`、`pin_escape_cross=0 / near_endpoints=0 / wire_body_cross=0`；按规则 24 将 `D3/D4`（`NODE_A` 钳位支路）与 `R2/R5`（`NODE_B` 支路）整体对调：`D3/D4` 上移至 y=1030、`R2/R5` 下移至 y=900..930，`NODE_A` 从 R1.2 竖直直上，无引脚走廊穿越；`R_bal1` 下移 40 px 消除 `V_REF` 穿本体，`J_MIC` 旋转 180° 消除排针穿本体；35 元件 / 86 引脚逐脚网表 0 差异；回归测试 14/14 通过 | `docs/test-results/zero_violations.txt`、`docs/images/full_zero_violations.png`、`python tests/run_all.py` | 已达成 |
| A12 | 按网络所在侧摆放元件，消除可避免的交叉与遮挡 | 元件放到其网络主干所在侧（D3/D4 在电桥下方、`NODE_A` 直下）；按规则 23 将 `R_bal1` 下移 40 px、`J_MIC` 翻转 180°；按规则 24 整体对调 `D3/D4` 与 `R2/R5`；按规则 26 将 `V_REF` 主干绕行至 `y=735`，消除偏置区 `(320,865) BAL_MID×V_REF` 交叉；按规则 25 将 `R5` 上移至 `y=870` 并重排 `NODE_B`/`U4A_INN`/`V_REF`，消除 `U4A_INP` 贴边掠过 `R5` 本体与切断 `R5-2` 引脚引出线的遮挡；硬指标 `wire_body_cross=0 / wire_lead_cross=0 / pin_escape_cross=0 / near_endpoints=0`；按规则 27 将 `V_REF` 源端分压器与 `R4` 整体上移到视觉上方净空带、主干从 `y=1065` 直下接入 `R4-1`，`(450,880) U4A_INN×V_REF` 交叉归零，`crossings_review=0`（真正零交叉）；28 个 NetLabel 竖排 0、180° 0、游离 0 | `scripts/audit_crossings.py`、Case 9 / Case 10 / Case 11 / Case 12 / Case 13、`docs/test-results/zero_violations.txt`、`docs/images/bias_upstream_rule27.png` | 已达成 |

| A14 | 共线多引脚直线化与串联元件位姿调整（规则 28/29） | `R2(260,930)` 与 `R5(420,930)` 上移对齐 `R_bal1-1(320,930)`，`NODE_B` 由两端折弯变为 `[[280,930],[320,930],[400,930]]` 一条直线（折角 2 → 0）；`R4` 旋转 180° 移到 `(460,1010)`，`V_REF` 沿 `x=460` 直线下接 `R4-1(460,1030)`、`R4-2(460,990)` 直线汇入 `U4A_INP` 主干 `y=970`（旧四折角绕行 → 单折角）；总线长 4401 → 3989 px，`U_detours=0 / jogs=0`，六项审计全 0 违规、35 元件 / 86 引脚逐脚网表 0 差异，回归 14/14 | `scripts/audit_all_rules.py`、`tests/case14_straighten.py`、`docs/images/straighten_rules2829.png`、`docs/test-results/zero_violations.txt` | 已达成 |

| A13 | EDA 多次拆建导线后的导出几何可信性 | `sch_Document.getElementsInRegion` 在多段导线反复删除/重建后会把 `line` 返回成无序 LINE 端点对；`scripts/sync_wires.py` 从已保存 `P1.esch2` 的 LINE 记录按 ticket 顺序重建连贯正交折线，58 条导线与磁盘完全一致；T 形分支在主干中显式建顶点（`(620,926)`），磁盘重载后逐脚网表仍 0 差异 | `scripts/sync_wires.py`、Case 10 / Case 11 / Case 12 / Case 13、`docs/test-results/zero_violations.txt` | 已达成 |

J_MIC 局部遮挡修复效果见 [`docs/images/jmic_after_clearance5.png`](docs/images/jmic_after_clearance5.png)；NODE_B / U4A_INN 由 U 形绕线改为 T 形连接的前后对比见 [`docs/images/nodeb_before.png`](docs/images/nodeb_before.png) 与 [`docs/images/nodeb_after_tbranch.png`](docs/images/nodeb_after_tbranch.png)；NODE_B 5 px 小弯改为直线后的效果见 [`docs/images/nodeb_after_nojog.png`](docs/images/nodeb_after_nojog.png)（对照 `nodeb_after_tbranch.png`）；电源/地全部符号化后的全图见 [`docs/images/full_after_netflags.png`](docs/images/full_after_netflags.png)；J1 与桥堆直连、标号贴回导线的局部效果见 [`docs/images/line_direct_connect.png`](docs/images/line_direct_connect.png)，最终全图见 [`docs/images/full_after_connect.png`](docs/images/full_after_connect.png)；规则 18/19 修复后的摘机回路直连与 RV_hook 接地符号避让见 [`docs/images/hook_after_rules1819.png`](docs/images/hook_after_rules1819.png)；29 条规则全图 0 违规的最终全图见 [`docs/images/full_zero_violations.png`](docs/images/full_zero_violations.png)；规则 27 源端/负载整体上移后的偏置区局部见 [`docs/images/bias_upstream_rule27.png`](docs/images/bias_upstream_rule27.png)；规则 28/29 直线化后的偏置区终版见 [`docs/images/straighten_rules2829.png`](docs/images/straighten_rules2829.png)；完整审计记录见 [`docs/test-results/zero_violations.txt`](docs/test-results/zero_violations.txt)、[`docs/test-results/rules1819.txt`](docs/test-results/rules1819.txt)、[`docs/test-results/clearance5.txt`](docs/test-results/clearance5.txt)、[`docs/test-results/topology.txt`](docs/test-results/topology.txt)、[`docs/test-results/power_flags.json`](docs/test-results/power_flags.json) 与 [`docs/test-results/connectivity.txt`](docs/test-results/connectivity.txt)。

```bash
# 0) 从保存的 P1.esch2 重建导线连贯折线（规避 EDA 无序 LINE 端点对问题）
python scripts/sync_wires.py text_dump.json sch/Schematic1/P1.esch2 -o audit_text.json
# 按 5 px 最小间距审计任意工程（0/0/0 为合格）
python scripts/audit_text.py audit_text.json geom.json --clearance 5
# 规则 14/15 拓扑审计（U_detours = 0 且 jogs = 0 为合格）
python scripts/audit_topology.py audit_text.json --max-jog 15
# 规则 16 电源/地符号审计（netlabel_violations = 0 且 floating_flags = 0 为合格）
python scripts/audit_power_flags.py audit_text.json
# 规则 17 连通性审计（detached_labels / orphan_flags / dangling_stubs / power_netlabels 全为 0）
python scripts/audit_connectivity.py audit_text.json geom.json --pins pins.json
# 规则 18/19 信号孤岛与电源/地符号本体遮挡审计（island_labels / flag_body_clashes / crowded_components 全为 0）
python scripts/audit_islands.py audit_text.json geom.json --clearance 5
# 规则 1/21/23/24/25/26/27/28/29 导线本体/引线穿越、交叉与上游整体上移规划审计（硬指标全为 0）
python scripts/audit_crossings.py audit_text.json --pins pins.json --geom geom.json
# 29 条规则逐项核验清单（含正交、平行线距、线长、标签方向、NC 标注）
python scripts/audit_all_rules.py --dump audit_text.json --geom geom.json --pins pins.json
```



## 6. 演示视频

`docs/video/sidetone_skill_demo.mp4`（2 分钟，H.264 / MP4，嘉立创EDA专业版 4.1.128 真实桌面录屏，无专业剪辑）：

- **使用场景**：目标用户、痛点，以及同一份 35 元件 / 23 网 / 82 引脚消侧音电路的分组前后对比。
- **操作演示**：先「不使用 Skill」人工直角直连（真实审计：穿元件 24、导线遮字 41、本体遮字 9、文字互压 11、网表差异 2），再「使用 Skill」A* 正交布线 + 折线合并（穿元件 3、0 斜线、逐脚网表 0 差异）；随后展示严格审计闭环在真实工程上的 0/0/0 结果，以及异常注入与 A* 阻塞兜底。
- **完成情况**：对照立项目标 A1–A4（规则升级后另增 A5/A6/A7/A8/A9）、现有限制与复现方法（`python tests/run_all.py`）；视频简介与片头均含 `#嘉立创EDA AI生态热身赛`。

## 已知限制

- 电源/地符号落点会改写所落导线的网络名，迁移符号前须校验同网；NetFlag 旋转 0/90/180/270 的 bbox 可按实测公式换算，密集区优先用旋转或移动元件属性避让，并复核逐脚网表。
- 极端密集的排针区域 A* 可能被完全围堵，需要按 `SKILL.md` 的 `explicit` 显式通道或微调元件/属性位置处理（Case 3 演示该流程）。
- 本仓库只做原理图源码级布线与审计，不含 PCB 自动布线。
- 演示视频录制于规则 16/17 升级之前，画面展示的是规则 1–15 的对比流程；规则 16–29 及全图 0 违规的效果以最新预览图 `docs/images/full_zero_violations.png`、`docs/images/straighten_rules2829.png`、`docs/test-results/zero_violations.txt` 与 `python tests/run_all.py` 为准。
- **早期审计盲点已修复并清零**：早期 `clearance5.txt` 传入的几何文件缺少 `body`/`bodyBBox`，导致 `audit_text.py` 输出 `bodies=0`，规则 12 的「元件本体遮挡文字」检查实际被架空；现已修复脚本并补充 `__<flagId>` 电源/地符号图形本体检查。用完整几何夹具 `tests/fixtures/geom_rules1819.json` 对 `Schematic1/P1` 全图逐处清理后，六项审计全部归零、`_workbuddy` 全过程备份保留于 `.workbuddy/backups/P1.esch2.bak-ZERO-20261229-1851`（详见 `docs/test-results/zero_violations.txt`）。
- **视觉拓扑优先于审计数字（规则 20/21/22/23/24/25/26）**：审计指标归零后仍需人工复核元件几何位置与所在侧。D3/D4 先由上下错位改为 y=1100 水平反串，但 `NODE_A` 竖直上升仍从 `R2.2(280,1030)` 旁 5 px 穿过（视觉上像切断 R2 引脚走线）；最终按用户反馈将两只稳压管移到 **R1/R2 下方 y=900**（`D4(180,900)`、`D3(260,900)`），形成 `AGND -- D4 -- CLAMP_MID -- D3 -- NODE_A` 水平反串链，`NODE_A` 从 `R1.2(280,970)` 竖直直下到 `D3.K(280,900)`，彻底消除引脚走廊穿越；同时把 `U4A_INN` 主干下移 1 px 避开 `U4A.4(520,920)` 5 px 走廊（备份 `.workbuddy/backups/P1.esch2.bak-D3D4`、`P1.esch2.bak-D3D4-BELOW`）；此后按规则 24 再次整体对调上下两支路，把 `D3/D4` 移到 `y=1030`、`R2/R5` 移到 `y=900..930`，使 `NODE_A×NODE_B` 与 `U4A_INN×U4A_INP` 全部归零（备份 `.workbuddy/backups/P1.esch2.bak-H0`）。
- **规则 24/25/26 最终布局**：`D3/D4`（`NODE_A` 钳位支路）整体上移 `y=1030`、`R2/R5`（`NODE_B` 支路）整体下移 `y=900..930` 后，`(320,970) NODE_A×NODE_B` 与 `(470,970) U4A_INN×U4A_INP` 两处交叉归零；按规则 26 将 `V_REF` 主干从 `y=865` 绕行至 `y=735`（先至 `x=190` 避开 `C_b` 本体，距 `R_bal2`/`C_bal` 的 AGND 符号图形下沿 11 px），`(320,865) BAL_MID×V_REF` 交叉归零；按规则 25 将 `R5` 从 `y=930` 上移至 `y=870`，`U4A_INP` 主干 `x=430` 不再贴边掠过 `R5` 本体或切断 `R5-2` 引脚引出线，同步重排 `NODE_B`、`U4A_INN`、`V_REF`；`scripts/audit_crossings.py --geom` 硬指标 `wire_body_cross=0 / wire_lead_cross=0 / pin_escape_cross=0 / near_endpoints=0` 全过，仅保留 1 处净空复核交叉 `(450,880) U4A_INN×V_REF`（输出 `nearest_anchor`、`BRANCH_SWAP_HINT`、`TRUNK_DETOUR_HINT`），逐脚网表 0 差异。备份 `.workbuddy/backups/P1.esch2.bak-I0`。
- **规则 27 最终布局（真正零交叉）**：按用户截图反馈，把 `V_REF` 源端 `R_b1(320,1110)/R_b2(320,1045)/C_b(390,1045)`、负载 `R4(435,950)` 连同 `3V3_AVDD(320,1135)`、`AGND(320,1000)/(390,1000)` 及属性整体上移到视觉上方净空带；`V_REF` 主干沿 `y=1065` 水平走线后经 `(490,1065)→(490,960)→(445,960)→(445,930)→(435,930)` 直下接入 `R4-1`，不再穿越 `U4A_INN`；`U4A_INN` 主干 `y=926` 在 `(620,926)` 显式建 T 顶点接 `R6-1`（磁盘重载后 EDA 才稳定识别该支路网络）；`R3` 位号、U4A `Pin Number 3/2/4` 与游离标签一并清理，`crossings_review` 1 → **0**、`wire-text/body-text/text-text/flag-graphic = 0/0/0/0`、`U_detours=0 / jogs=0`、`detached_labels=0`、28 个 NetLabel 竖排 0 / 180° 0，35 元件 / 86 引脚逐脚网表 0 差异，13/13 回归通过。备份 `.workbuddy/backups/P1.esch2.bak-J13`，最终预览 `docs/images/bias_upstream_rule27.png` 与 `docs/images/full_zero_violations.png`。
- **规则 28/29 最终直线化（本轮两张截图反馈）**：`R2(260,930)`、`R5(420,930)` 上移对齐 `R_bal1-1(320,930)`，`NODE_B` 直线 `[[280,930],[320,930],[400,930]]` 直连 `R5-1`，`U4A_INN` 主干同高 `y=930` 与 `R5-2` 直连，`R6-1(620,930)` 与 `C_f1-1(670,930)` 均落主干显式顶点；`R4` 旋转 180° 移到 `(460,1010)`，`V_REF` 沿 `x=460` 直线下接 `R4-1(460,1030)`，`R4-2(460,990)` 直连 `U4A_INP` 主干 `y=970`。总线长 4401 → 3989 px，六项审计全 0 违规、29/29 规则通过、14/14 回归通过、35 元件 / 86 引脚逐脚网表 0 差异。备份 `.workbuddy/backups/P1.esch2.bak-L0`，终版局部预览 `docs/images/straighten_rules2829.png`。




#嘉立创EDA AI生态热身赛
