# 汇报讲稿提纲（对应 `project_briefing.html`）

## 开场（30 秒）
- 这不是单纯的 Gemini 调用壳，而是已经形成“多阶段门控的科研规划流水线”。
- 我们现在的优化重点，不是继续堆文本，而是强化判断、门控、质控和可维护性。

## 1. 项目定位（1 分钟）
- 项目是基于 Google Gemini Interactions API 的通用 Agent Skill。
- 目标是把深度研究能力转成稳定、可审计、可复盘的结构化产物链。
- 关键价值：从“能写长报告”升级为“能生成可执行科研规划并给出风险状态”。

## 2. 端到端流程（1 分钟）
- 从用户输入与上下文 grounding 开始，先形成 report/sources/metadata。
- 再进入 URPE：抽取规划单元、做方法学 lint、对失败单元定点修复。
- 最后进入 P3 判断门控：topic_triage + evidence_strength，控制主文准入。

## 3. 系统框架（1 分钟）
- Deep Research 层：负责检索与综合。
- URPE 规划层：负责结构化规划。
- 方法学质控层：负责规则检查与状态分级。
- 有限自动修复层：负责局部修复而非整篇重写。
- P3 判断层：负责“该不该进主文”的最终门控。

## 4. 真实产物示例（1.5 分钟）
- `report.md` 体现强叙事与丰富信息整合能力。
- `research_plan.md` 暴露过“证据缺口/假设/路径未自动识别”等空槽问题。
- `项目总结与完善路线图.md` 明确了结构化输出契约与分层产物。
- 本轮结果已出现 triage/strength/repair 摘要，说明判断层与修复链路已接入主流程。

## 5. Before / After 价值（1 分钟）
- Before：长文强、结构弱、无门控。
- After：有 planning units、lint 分级、targeted regeneration、P3 门控，主文按准入输出。
- 这一步的产品价值是“可控性和可审计性”，而不是“篇幅更长”。

## 6. 一次运行交付物（1 分钟）
- 交付不止 `report.md`，还包含：`planning_units.json`、`research_plan_trace.json`、`topic_triage.json`、`evidence_strength.json`、`targeted_regeneration.json` 等。
- 这些工件支持复盘、评审、回归测试与后续自动化决策。

## 7. 下一步路线图（1 分钟）
- 收口 `research.py`：继续薄层化。
- 抽规则层：把 methodology / p3 规则配置化。
- 补 `scientific_review`：从“结构门控”走向“科学判断门控”。

## 收束结论（15 秒）
- 当前项目所处阶段：已从 Deep Research CLI 工具链，演进为具备规划、质控、有限修复与初步门控能力的科研规划流水线。

