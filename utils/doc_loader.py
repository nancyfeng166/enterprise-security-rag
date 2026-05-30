"""文档加载器：基于 MarkItDown 统一文档预处理引擎

将 PDF/DOCX/TXT/MD/PPTX/XLSX/HTML/EPUB 等 15+ 格式统一转为 Markdown，
替代了原来的 PyPDFLoader、python-docx 等 5 个零散解析库。
"""
from pathlib import Path
from typing import List, Optional

from langchain_core.documents import Document
from markitdown import MarkItDown

from config import SUPPORTED_EXTENSIONS
from utils.text_utils import clean_text


def load_document(file_path: str) -> Optional[List[Document]]:
    """加载单个文档，返回 Document 列表（统一使用 MarkItDown 引擎）"""
    path = Path(file_path)
    if not path.exists():
        print(f"  文件不存在: {file_path}")
        return None
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        print(f"  不支持的格式: {path.suffix}")
        return None

    try:
        md = MarkItDown()
        result = md.convert(str(path))
        text = result.text_content

        if not text or len(text.strip()) < 10:
            print(f"  警告: {path.name} 转换结果过短，可能是扫描版或加密文件")
            return None

        text = clean_text(text)
        return [Document(
            page_content=text,
            metadata={"source": path.name, "file_path": str(path)},
        )]
    except Exception as e:
        print(f"  加载失败 [{path.name}]: {e}")
        return None


def load_documents_from_dir(directory: str) -> List[Document]:
    """递归加载目录下所有支持的文档"""
    all_docs = []
    dir_path = Path(directory)
    if not dir_path.exists():
        print(f"目录不存在: {directory}")
        return all_docs

    files = [p for p in dir_path.rglob("*") if p.suffix.lower() in SUPPORTED_EXTENSIONS]
    print(f"找到 {len(files)} 个文档")

    for file in files:
        docs = load_document(str(file))
        if docs:
            all_docs.extend(docs)
            print(f"  + {file.name} ({len(docs)} 页/段)")

    return all_docs
