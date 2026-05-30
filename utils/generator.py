"""生成器：调用 DeepSeek API 基于检索结果生成回答"""
from typing import List, Dict, Optional
import httpx
from openai import OpenAI
from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, \
    DEEPSEEK_TEMPERATURE, DEEPSEEK_MAX_TOKENS

SYSTEM_PROMPT = """你是一个网络安全基线专家助手。请根据提供的参考文档内容，准确回答用户关于网络安全基线的问题。

要求：
1. 只基于参考文档内容回答，不要编造不存在的安全要求
2. 如果参考文档中没有相关信息，明确告知用户"参考文档中未找到相关内容"
3. 回答时标注信息来源（文档名和章节）
4. 用中文回答，语言简洁专业
5. 如果涉及具体配置项，尽量给出准确的参数值
6. 涉及安全红线问题时，明确标注违规等级"""


def build_context(results: List[Dict]) -> str:
    """将检索结果组装成上下文"""
    sections = []
    for i, r in enumerate(results, 1):
        source = r.get("source", "未知")
        chapter = r.get("chapter", "")
        text = r.get("text", "")
        header = f"[{i}] 来源: {source}"
        if chapter:
            header += f" / {chapter}"
        sections.append(f"{header}\n{text}\n")
    return "\n---\n".join(sections)


def generate(
    query: str,
    results: List[Dict],
    history: Optional[List[Dict]] = None,
    api_key: Optional[str] = None,
    settings: Optional[Dict] = None,
) -> str:
    """调用 DeepSeek API 生成回答"""
    key = api_key or DEEPSEEK_API_KEY
    if not key:
        return "未配置 DeepSeek API Key，请在 .env 中设置 DEEPSEEK_API_KEY"

    model = (settings or {}).get("model", DEEPSEEK_MODEL)
    temperature = (settings or {}).get("temperature", DEEPSEEK_TEMPERATURE)
    max_tokens = (settings or {}).get("max_tokens", DEEPSEEK_MAX_TOKENS)

    context = build_context(results)

    messages = []
    # 系统提示
    messages.append({"role": "system", "content": SYSTEM_PROMPT})

    # 对话历史
    if history:
        for msg in history:
            role = msg.get("role", "")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": msg.get("content", "")})

    # 当前查询 + 上下文
    user_content = f"""请根据以下参考文档回答用户问题。

参考文档：
{context}

用户问题：{query}"""
    messages.append({"role": "user", "content": user_content})

    try:
        # 绕过系统代理，直连 DeepSeek API
        http_client = httpx.Client(verify=True, follow_redirects=True, trust_env=False)
        client = OpenAI(api_key=key, base_url=DEEPSEEK_BASE_URL, http_client=http_client)
        resp = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        return f"调用 DeepSeek API 失败: {e}"


def generate_stream(
    query: str,
    results: List[Dict],
    history: Optional[List[Dict]] = None,
    api_key: Optional[str] = None,
    settings: Optional[Dict] = None,
):
    """流式调用 DeepSeek API，逐 token 产出"""
    key = api_key or DEEPSEEK_API_KEY
    if not key:
        yield "未配置 DeepSeek API Key，请在 .env 中设置 DEEPSEEK_API_KEY"
        return

    model = (settings or {}).get("model", DEEPSEEK_MODEL)
    temperature = (settings or {}).get("temperature", DEEPSEEK_TEMPERATURE)
    max_tokens = (settings or {}).get("max_tokens", DEEPSEEK_MAX_TOKENS)

    context = build_context(results)

    messages = []
    messages.append({"role": "system", "content": SYSTEM_PROMPT})
    if history:
        for msg in history:
            role = msg.get("role", "")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": msg.get("content", "")})

    user_content = f"""请根据以下参考文档回答用户问题。

参考文档：
{context}

用户问题：{query}"""
    messages.append({"role": "user", "content": user_content})

    try:
        http_client = httpx.Client(verify=True, follow_redirects=True, trust_env=False)
        client = OpenAI(api_key=key, base_url=DEEPSEEK_BASE_URL, http_client=http_client)
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        for chunk in response:
            content = chunk.choices[0].delta.content or ""
            if content:
                yield content
    except Exception as e:
        yield f"\n\n[调用 DeepSeek API 失败: {e}]"


def generate_followups(
    query: str,
    answer: str,
    api_key: Optional[str] = None,
    settings: Optional[Dict] = None,
) -> list:
    """基于已生成的问答对，生成 2-3 个追问问题"""
    key = api_key or DEEPSEEK_API_KEY
    if not key:
        return []

    model = (settings or {}).get("model", DEEPSEEK_MODEL)
    followup_prompt = f"""基于以下问答对，生成 2-3 个用户可能继续追问的相关问题。

问题：{query}
回答：{answer}

要求：
- 每个问题一行，不要编号和前缀
- 问题要简洁，14 字以内
- 与网络安全基线相关
- 不要重复已有问题"""

    try:
        http_client = httpx.Client(verify=True, follow_redirects=True, trust_env=False)
        client = OpenAI(api_key=key, base_url=DEEPSEEK_BASE_URL, http_client=http_client)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": followup_prompt}],
            temperature=0.1,
            max_tokens=256,
            stream=False,
        )
        text = resp.choices[0].message.content.strip()
        lines = [l.strip().lstrip("0123456789.、- ") for l in text.split("\n") if l.strip()]
        return lines[:3]
    except Exception:
        return []
