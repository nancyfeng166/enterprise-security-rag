"""结构化分块器：先按标题层级分块，再递归字符分割"""
import re
from typing import List
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import CHUNK_SIZE, CHUNK_OVERLAP, SEPARATORS


def _split_by_headings(text: str) -> List[dict]:
    """按 Markdown 标题层级分割，保留章节元数据"""
    heading_pattern = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)
    sections = []
    last_pos = 0
    last_level = 0
    last_title = ""
    last_section = ""

    for match in heading_pattern.finditer(text):
        if last_pos > 0:
            sections.append({
                "level": last_level,
                "title": last_title,
                "content": text[last_pos:match.start()].strip(),
            })
        last_level = len(match.group(1))
        last_title = match.group(2).strip()
        last_pos = match.start()

    if last_pos > 0:
        sections.append({
            "level": last_level,
            "title": last_title,
            "content": text[last_pos:].strip(),
        })
    else:
        sections.append({
            "level": 0,
            "title": "",
            "content": text.strip(),
        })

    return sections


def chunk_document(documents: List[Document]) -> List[Document]:
    """两阶段分块：
    1. 按标题层级分割成语义章节
    2. 对过长的章节用递归字符分割再切分
    """
    all_chunks = []

    for doc in documents:
        text = doc.page_content
        base_meta = doc.metadata.copy()
        source = base_meta.get("source", "unknown")

        # 阶段1：按标题分割
        sections = _split_by_headings(text)

        for section in sections:
            content = section["content"]
            if not content:
                continue

            # 构建章节路径
            chapter_path = section["title"] if section["title"] else "(无标题)"

            # 阶段2：对过长内容递归分割
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=CHUNK_SIZE,
                chunk_overlap=CHUNK_OVERLAP,
                separators=SEPARATORS,
                length_function=len,
            )

            sub_chunks = splitter.split_text(content)
            if not sub_chunks:
                continue

            for i, chunk_text in enumerate(sub_chunks):
                if len(chunk_text) < 10:
                    continue  # 跳过过短的块
                chunk_meta = {
                    **base_meta,
                    "chapter": chapter_path,
                    "chunk_index": i,
                }
                all_chunks.append(Document(
                    page_content=chunk_text,
                    metadata=chunk_meta,
                ))

    return all_chunks
