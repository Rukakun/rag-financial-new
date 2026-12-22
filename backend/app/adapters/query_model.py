"""查询理解及假设文本的模型调用。"""

import json

from app.config import PROJECT_ROOT

ANSWER_LIMIT = 600


def complete(model, question: str, prompt_name: str, history: tuple = ()) -> str:
    """按提示词调用模型，理解节点可附带最近几轮问答用于消解指代。"""
    prompt = (PROJECT_ROOT / "prompts/query" / f"{prompt_name}.txt").read_text(encoding="utf8")
    settings = ({"temperature": 0, "response_format": {"type": "json_object"}}
                if prompt_name == "understand" else {"temperature": 0.3, "max_tokens": 300})
    content = question if not history else json.dumps({
        "question": question,
        "history": [{"question": turn.question, "answer": turn.answer[:ANSWER_LIMIT]} for turn in history],
    }, ensure_ascii=False)
    response = model.request("chat/completions", "LLM_DEFAULT_MODEL", {
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": content}],
        **settings,
    })
    content = response["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("模型输出为空")
    return content.strip()
