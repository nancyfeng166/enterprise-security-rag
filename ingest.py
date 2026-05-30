"""摄取管道：加载 → 分块 → 嵌入 → FAISS 索引 + BM25 索引"""
import argparse
import pickle
import time
from pathlib import Path
import faiss
import numpy as np
from langchain_core.documents import Document
from config import RAW_DIR, CATEGORIZED_DIR, FAISS_DIR, BM25_DIR
from utils.doc_loader import load_documents_from_dir
from utils.chunker import chunk_document
from utils.embedder import Embedder


def build_faiss_index(chunks: list, embedder: Embedder):
    """构建 FAISS 向量索引"""
    print("\n正在生成嵌入向量...")
    texts = [
        c.page_content if hasattr(c, "page_content") else c["text"]
        for c in chunks
    ]
    embeddings = embedder.encode(texts)

    dimension = embeddings.shape[1]
    index = faiss.IndexIDMap(faiss.IndexFlatIP(dimension))
    ids = np.arange(len(chunks)).astype(np.int64)
    index.add_with_ids(embeddings, ids)

    # 持久化
    FAISS_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(FAISS_DIR / "index.faiss"))
    with open(FAISS_DIR / "index.pkl", "wb") as f:
        pickle.dump(chunks, f)

    print(f"  FAISS 索引保存完成（维度: {dimension}，向量数: {len(chunks)}）")
    return index


def build_bm25_index(chunks: list):
    """构建 BM25 关键词索引"""
    import jieba
    from rank_bm25 import BM25Okapi

    print("\n正在构建 BM25 索引...")
    tokenized = []
    doc_ids = []
    for c in chunks:
        text = c.page_content if hasattr(c, "page_content") else c["text"]
        tokens = list(jieba.cut(text))
        if tokens:
            tokenized.append(tokens)
            src = c.metadata.get("source", "unknown") if hasattr(c, "metadata") else c.get("source", "unknown")
            chap = c.metadata.get("chapter", "") if hasattr(c, "metadata") else c.get("chapter", "")
            idx = c.metadata.get("chunk_index", 0) if hasattr(c, "metadata") else c.get("chunk_index", 0)
            doc_ids.append(f"{src}_{chap}_{idx}")

    bm25 = BM25Okapi(tokenized)

    BM25_DIR.mkdir(parents=True, exist_ok=True)
    with open(BM25_DIR / "bm25_params.pkl", "wb") as f:
        pickle.dump({"tokenized": tokenized, "doc_ids": doc_ids}, f)

    print(f"  BM25 索引保存完成（文档数: {len(tokenized)}）")
    return bm25


def ingest(directory: str = None):
    """执行摄取"""
    if directory is None:
        print("未指定目录，默认同时摄取 RAW_DIR 和 CATEGORIZED_DIR")
        dirs = [RAW_DIR, CATEGORIZED_DIR]
    else:
        dirs = [Path(directory)]

    start_time = time.time()

    # 加载文档
    all_docs = []
    for d in dirs:
        if d.exists():
            docs = load_documents_from_dir(str(d))
            all_docs.extend(docs)

    if not all_docs:
        print("没有找到可处理的文档")
        return

    print(f"\n文档加载完成: {len(all_docs)} 页/段")

    # 分块
    print("\n正在分块...")
    chunks = chunk_document(all_docs)
    print(f"分块完成: {len(chunks)} 块")

    # 嵌入 + FAISS
    embedder = Embedder()
    build_faiss_index(chunks, embedder)

    # BM25
    build_bm25_index(chunks)

    elapsed = time.time() - start_time
    print(f"\n=== 摄取完成! 耗时: {elapsed:.1f}s ===")
    print(f"  文档数: {len(all_docs)}")
    print(f"  块数: {len(chunks)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="摄取文档到知识库")
    parser.add_argument("--dir", type=str, help="文档目录路径")
    args = parser.parse_args()
    ingest(args.dir)
