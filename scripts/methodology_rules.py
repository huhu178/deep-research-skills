"""
Methodology rules configuration and evaluators.

ISDoc:
- 功能: 提供方法学 lint 与缺失项分类的独立配置层
- 目标: 从 research.py 中解耦规则定义，保持外部输出契约不变
"""
from __future__ import annotations


SUGGESTION_MAP: dict[str, str] = {
    "validation": "补充内部验证与外部验证方案（如交叉验证+外部队列验证）。",
    "population": "明确目标人群定义（纳入/排除标准、分层策略）。",
    "outcome": "明确主要结局定义与测量口径。",
    "IV selection": "明确工具变量筛选阈值、独立性与强度约束。",
    "pleiotropy test": "补充多效性检验（如 MR-Egger/异质性检验）。",
    "sensitivity analysis": "补充敏感性分析策略（替代模型/稳健性分析）。",
    "time zero": "定义目标试验起始时点与纳入窗口。",
    "treatment strategy": "明确治疗策略与暴露定义规则。",
    "follow-up": "明确随访起止、删失规则与观察窗口。",
}


AUTO_REPAIRABLE_BY_CATEGORY: dict[str, set[str]] = {
    "prediction": {"outcome", "validation", "population", "analysis_plan"},
    "mr": {"IV selection", "pleiotropy test", "sensitivity analysis"},
    "tte": {"time zero", "treatment strategy", "follow-up", "censoring", "estimand"},
    "generic": {"population", "outcome", "validation", "follow-up"},
}


def detect_design_category(design_type: str) -> str:
    """
    ISDoc:
    - 功能: 识别研究设计类别（prediction/mr/tte/generic）
    """
    d = (design_type or "").lower()
    if any(k in d for k in ["ml", "dl", "predict", "prediction", "模型"]):
        return "prediction"
    if "mr" in d or "mendelian randomization" in d:
        return "mr"
    if "tte" in d or "target trial" in d:
        return "tte"
    return "generic"


def evaluate_design_missing(design: dict) -> dict:
    """
    ISDoc:
    - 功能: 计算单个设计的缺失项、严重级别与命中规则
    """
    design_type = (design.get("design_type") or "").lower()
    analysis = (design.get("analysis_method") or "").lower()
    population = (design.get("population") or "").strip()
    outcome = (design.get("outcome") or "").strip()
    sample = (design.get("sample_size_estimate") or "").lower()

    missing: list[str] = []
    critical_missing: list[str] = []
    minor_missing: list[str] = []
    applied_rules: list[str] = []

    if any(k in design_type for k in ["ml", "dl", "predict", "prediction", "模型"]):
        applied_rules.append("prediction_model")
        if not population or "需进一步补充" in population:
            missing.append("population")
            minor_missing.append("population")
        if not outcome or "需进一步补充" in outcome:
            missing.append("outcome")
            critical_missing.append("outcome")
        if "validation" not in analysis and "验证" not in analysis:
            missing.append("validation")
            critical_missing.append("validation")

    if "mr" in design_type or "mendelian randomization" in design_type:
        applied_rules.append("mr")
        if not ("iv" in analysis or "instrument" in analysis or "工具变量" in analysis):
            missing.append("IV selection")
            critical_missing.append("IV selection")
        if not ("pleiotropy" in analysis or "多效性" in analysis):
            missing.append("pleiotropy test")
            minor_missing.append("pleiotropy test")
        if not ("sensitivity" in analysis or "敏感性" in analysis):
            missing.append("sensitivity analysis")
            minor_missing.append("sensitivity analysis")

    if "tte" in design_type or "target trial" in design_type:
        applied_rules.append("tte")
        joined = f"{analysis} {sample}"
        if not ("time zero" in joined or "起始时间" in joined):
            missing.append("time zero")
            critical_missing.append("time zero")
        if not ("treatment strategy" in joined or "治疗策略" in joined):
            missing.append("treatment strategy")
            critical_missing.append("treatment strategy")
        if not ("follow-up" in joined or "随访" in joined):
            missing.append("follow-up")
            minor_missing.append("follow-up")

    return {
        "rules_applied": applied_rules,
        "missing_items": missing,
        "critical_missing": critical_missing,
        "minor_missing": minor_missing,
    }


def classify_missing_items(design_type: str, missing_items: list[str]) -> dict:
    """
    ISDoc:
    - 功能: 按设计类型将缺失项分为自动可修与人工处理
    """
    category = detect_design_category(design_type)
    auto_set = AUTO_REPAIRABLE_BY_CATEGORY.get(category, AUTO_REPAIRABLE_BY_CATEGORY["generic"])

    auto: list[str] = []
    manual: list[str] = []
    for item in missing_items:
        if item in auto_set:
            auto.append(item)
        else:
            manual.append(item)
    return {
        "auto_repairable_missing": auto,
        "manual_review_required": manual,
    }

