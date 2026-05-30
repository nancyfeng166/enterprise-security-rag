"""文档加载器：支持 PDF/TXT/MD/DOCX"""
from pathlib import Path
from typing import List, Optional
from langchain_core.documents import Document
from config import SUPPORTED_EXTENSIONS
from utils.text_utils import read_text_with_fallback, clean_text


def load_document(file_path: str) -> Optional[List[Document]]:
    """加载单个文档，返回 Document 列表"""
    path = Path(file_path)
    if not path.exists():
        print(f"  文件不存在: {file_path}")
        return None
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        print(f"  不支持的格式: {path.suffix}")
        return None

    try:
        ext = path.suffix.lower()
        if ext == ".pdf":
            return _load_pdf(path)
        elif ext == ".txt":
            return _load_txt(path)
        elif ext == ".md":
            return _load_md(path)
        elif ext == ".docx":
            return _load_docx(path)
    except Exception as e:
        print(f"  加载失败 [{path.name}]: {e}")
        return None


def _load_pdf(path: Path) -> List[Document]:
    """加载 PDF 文件"""
    from langchain_community.document_loaders import PyPDFLoader
    loader = PyPDFLoader(str(path))
    docs = loader.load()
    text_len = sum(len(d.page_content) for d in docs)
    if text_len < 10:
        print(f"  警告: {path.name} 可能是扫描版 PDF（提取文本过短）")
    return docs


def _load_txt(path: Path) -> List[Document]:
    """加载 TXT 文件（含编码回退）"""
    text = read_text_with_fallback(str(path))
    text = clean_text(text)
    return [Document(
        page_content=text,
        metadata={"source": path.name, "file_path": str(path)}
    )]


def _load_md(path: Path) -> List[Document]:
    """加载 Markdown 文件"""
    text = read_text_with_fallback(str(path))
    text = clean_text(text)
    return [Document(
        page_content=text,
        metadata={"source": path.name, "file_path": str(path)}
    )]


def _load_docx(path: Path) -> List[Document]:
    """加载 DOCX 文件"""
    from docx import Document as DocxDocument
    doc = DocxDocument(str(path))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    text = "\n".join(paragraphs)
    text = clean_text(text)
    return [Document(
        page_content=text,
        metadata={"source": path.name, "file_path": str(path)}
    )]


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
