# 多模型兼容性验证记录

> 按赛事「模型接入与兼容性」要求：使用**同一作品版本**与**同一组测试样例**逐厂商验证，只统计实测通过厂商，同一厂商只计一次；每家注明模型名称及版本、测试样例、预期结果及运行命令。

## 统一验证基线

- 作品版本：本仓库 `main` 分支（以 `git rev-parse HEAD` 为准）
- 测试样例：`python tests/run_all.py`（Case 1 严格文字避让审计正/负例、Case 2 折线合并与网表等价、Case 3 A* 正交布线与显式通道兜底）
- 预期结果：`ALL 3 CASES PASSED`；Case 1 干净样例 0/0/0 且注入后 wire-text=1；Case 2 union_equal=True 且 82 网/246 引脚 NETLIST IDENTICAL；Case 3 基线 2 fail → 显式通道 0 fail
- 运行命令：
  ```bash
  git clone https://github.com/younghear/Sidetone_Test.git
  cd Sidetone_Test
  python tests/run_all.py
  ```
- 运行输出归档：`docs/test-results/run_all.txt`

## 已验证厂商

| 厂商 | 模型名称及版本 | 宿主 / 接入方式 | 运行命令 | 预期结果 | 实测结果 | 备注 |
|---|---|---|---|---|---|---|
| 腾讯 | Tencent Hunyuan Hy（WorkBuddy 5.13.2，2026-12-28） | WorkBuddy Agent（本地 CLI + Python 3.13.12） | `python tests/run_all.py` | ALL 3 CASES PASSED | PASS（3/3） | 作品开发宿主；直接调用 CLI 与脚本流水线 |

## 待验证厂商（同版本、同组样例）

| 厂商 | 模型名称及版本 | 宿主 / 接入方式 | 运行命令 | 实测结果 |
|---|---|---|---|---|
| Anthropic | 待填写 | Claude Code | `python tests/run_all.py` | 待实测 |
| DeepSeek | 待填写 | API / Agent 宿主 | `python tests/run_all.py` | 待实测 |
| 阿里 | 待填写 | Qwen / API | `python tests/run_all.py` | 待实测 |
| OpenAI | 待填写 | Codex / API | `python tests/run_all.py` | 待实测 |

> 每完成一家，将实测输出保存到 `docs/test-results/<vendor>.txt`，并更新上表；未实测不得计入兼容性加分。
