"""Query Rewrite：多轮对话改写"""
import re
from typing import List, Dict


def rewrite(query: str, history: List[Dict]) -> str:
    """基于规则的多轮对话改写

    处理代词替换、上下文补充等。
    history 格式: [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
    """
    if not history or len(history) < 2:
        return query

    # 简单的规则：如果当前问题很短或包含指代词，追加上一轮上下文
    need_rewrite = False
    pronouns = ["它", "他", "她", "它们", "他们", "她们", "这", "那", "上述",
                "以上", "该", "其", "这个", "那个", "这些", "那些"]

    for p in pronouns:
        if p in query:
            need_rewrite = True
            break

    if len(query) < 8:
        need_rewrite = True

    if need_rewrite:
        # 取最近一轮用户问题作为上下文补充
        last_user_q = ""
        for msg in reversed(history):
            if msg.get("role") == "user":
                last_user_q = msg["content"]
                break

        if last_user_q:
            return f"{last_user_q} {query}"

    return query
