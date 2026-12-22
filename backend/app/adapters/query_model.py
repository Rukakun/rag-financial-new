"""查询理解及假设文本的模型调用。"""

from app.config import PROJECT_ROOT


def complete(model, question: str, prompt_name: str) -> str:
    prompt = (PROJECT_ROOT / "prompts/query" / f"{prompt_name}.txt").read_text(encoding="utf8")
    settings = ({"temperature": 0, "response_format": {"type": "json_object"}}
                if prompt_name == "understand" else {"temperature": 0.3, "max_tokens": 300})
    response = model.request("chat/completions", "LLM_DEFAULT_MODEL", {
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": question}],
        **settings,
    })
    content = response["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("模型输出为空")
    return content.strip()
