"""回答类型、闲聊与澄清文案，以及证据缺口说明。"""

CHAT_TEXT = "你好，请问想查阅哪些金融资料？"
CLARIFY_TEXT = "请补充需要查询的主体、年份或指标。"
NO_EVIDENCE = "当前可用资料中缺少支持该问题的证据。"
CITED_KINDS = ("EVIDENCE", "PARTIAL")  # 只有有据轮次可进入记忆


def gap_note(missing: tuple[str, ...]) -> str:
    """列出未获证据支持的所问年份，不推断也不补写缺失值。"""
    if not missing:
        return ""
    return "缺少以下所问年份的依据：" + "、".join(missing) + "。"


def refusal(missing: tuple[str, ...]) -> str:
    """检索正常但没有依据时，直接说明缺失项。"""
    return NO_EVIDENCE + gap_note(missing)
