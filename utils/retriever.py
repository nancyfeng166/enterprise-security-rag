"""混合检索器：BM25 + FAISS + RRF 融合 + Reranker 精排"""
import pickle
import json
from pathlib import Path
from typing import List, Dict, Optional
import numpy as np
import faiss
from langchain_core.documents import Document
from config import (
    FAISS_DIR, BM25_DIR, TOP_K_RETRIEVE, TOP_K_RERANK,
    SCORE_THRESHOLD, RRF_K,
)


class HybridRetriever:
    """混合检索器，整合 BM25 关键词检索 + FAISS 向量检索 + RRF 融合"""

    def __init__(self, embedder=None, reranker=None):
        self.embedder = embedder
        self.reranker = reranker
        self.faiss_index: Optional[faiss.Index] = None
        self.bm25 = None
        self.chunks: List[Dict] = []
        self.doc_ids: List[str] = []
        self.bm25_ready = False
        self.faiss_ready = False

    # ----- 索引加载 -----

    def load_faiss(self):
        """加载 FAISS 索引"""
        index_path = FAISS_DIR / "index.faiss"
        meta_path = FAISS_DIR / "index.pkl"
        if not index_path.exists() or not meta_path.exists():
            print("FAISS 索引不存在，请先运行 ingest.py")
            return False
        self.faiss_index = faiss.read_index(str(index_path))
        with open(meta_path, "rb") as f:
            self.chunks = pickle.load(f)
        self.faiss_ready = True
        print(f"FAISS 索引加载完成 ({len(self.chunks)} 块)")
        return True

    def load_bm25(self):
        """加载 BM25 索引"""
        from rank_bm25 import BM25Okapi
        import jieba

        param_path = BM25_DIR / "bm25_params.pkl"
        if not param_path.exists():
            print("BM25 索引不存在，请先运行 ingest.py")
            return False

        with open(param_path, "rb") as f:
            data = pickle.load(f)
        self.bm25 = BM25Okapi(data["tokenized"])
        self.doc_ids = data["doc_ids"]
        self.bm25_ready = True
        print(f"BM25 索引加载完成 ({len(self.doc_ids)} 文档)")
        return True

    def load_all(self):
        """加载所有索引"""
        faiss_ok = self.load_faiss()
        bm25_ok = self.load_bm25()
        return faiss_ok and bm25_ok

    # ----- BM25 检索 -----

    def _search_bm25(self, query: str, top_k: int) -> List[Dict]:
        """BM25 关键词检索"""
        import jieba
        tokens = list(jieba.cut(query))
        scores = self.bm25.get_scores(tokens)
        top_indices = np.argsort(scores)[::-1][:top_k]

        results = []
        for idx in top_indices:
            if scores[idx] <= 0:
                continue
            doc_id = self.doc_ids[idx]
            # 找到对应 chunk
            chunk = None
            for c in self.chunks:
                if _chunk_id(c) == doc_id:
                    chunk = c
                    break
            if chunk:
                results.append({
                    "text": chunk.page_content if hasattr(chunk, "page_content") else chunk["text"],
                    "source": chunk.metadata.get("source", "unknown") if hasattr(chunk, "metadata") else chunk.get("source", "unknown"),
                    "chapter": chunk.metadata.get("chapter", "") if hasattr(chunk, "metadata") else chunk.get("chapter", ""),
                    "file_path": chunk.metadata.get("file_path", "") if hasattr(chunk, "metadata") else chunk.get("file_path", ""),
                    "bm25_score": float(scores[idx]),
                    "vector_score": 0.0,
                })
        return results

    # ----- 向量检索 -----

    def _search_vector(self, query_emb: np.ndarray, top_k: int) -> List[Dict]:
        """FAISS 向量检索"""
        distances, indices = self.faiss_index.search(query_emb.reshape(1, -1), top_k)

        results = []
        for i, idx in enumerate(indices[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            chunk = self.chunks[idx]
            # FAISS L2 距离转余弦相似度（因为归一化了，cos ≈ 2 - l2²/2）
            # 用 similarity = 1 / (1 + distance) 映射到 (0, 1]
            similarity = 1.0 / (1.0 + float(distances[0][i]))
            results.append({
                "text": chunk.page_content if hasattr(chunk, "page_content") else chunk["text"],
                "source": chunk.metadata.get("source", "unknown") if hasattr(chunk, "metadata") else chunk.get("source", "unknown"),
                "chapter": chunk.metadata.get("chapter", "") if hasattr(chunk, "metadata") else chunk.get("chapter", ""),
                "file_path": chunk.metadata.get("file_path", "") if hasattr(chunk, "metadata") else chunk.get("file_path", ""),
                "vector_score": similarity,
                "bm25_score": 0.0,
            })
        return results

    # ----- RRF 融合 -----

    def _rrf_fusion(self, bm25_results: List[Dict], vector_results: List[Dict]) -> List[Dict]:
        """Reciprocal Rank Fusion 融合"""
        seen_texts = {}
        all_items = []

        for rank, item in enumerate(bm25_results):
            key = item["text"][:100]  # 用文本前缀做去重 key
            rrf_score = 1.0 / (rank + RRF_K)
            item["rrf_score"] = rrf_score
            seen_texts[key] = item
            all_items.append(item)

        for rank, item in enumerate(vector_results):
            key = item["text"][:100]
            if key in seen_texts:
                seen_texts[key]["rrf_score"] += 1.0 / (rank + RRF_K)
                seen_texts[key]["vector_score"] = item["vector_score"]
            else:
                rrf_score = 1.0 / (rank + RRF_K)
                item["rrf_score"] = rrf_score
                seen_texts[key] = item
                all_items.append(item)

        # 按 RRF 分数排序
        ranked = sorted(all_items, key=lambda x: x["rrf_score"], reverse=True)
        return ranked

    # ----- 主检索入口 -----

    def retrieve(self, query: str, history: Optional[List] = None) -> List[Dict]:
        """检索主入口

        1. Query Rewrite（多轮改写）
        2. BM25 + FAISS 并行检索
        3. RRF 融合
        4. Reranker 精排
        5. 分数阈值过滤
        """
        # Query Rewrite
        from utils.query_rewrite import rewrite
        rewritten = rewrite(query, history or [])
        if rewritten != query:
            print(f"  改写查询: {query} → {rewritten}")
        final_query = rewritten

        # 并行检索
        bm25_results = self._search_bm25(final_query, TOP_K_RETRIEVE) if self.bm25_ready else []
        if self.embedder and self.faiss_ready:
            query_emb = self.embedder.encode_query(final_query)
            vector_results = self._search_vector(query_emb, TOP_K_RETRIEVE)
        else:
            vector_results = []

        # RRF 融合
        if bm25_results and vector_results:
            fused = self._rrf_fusion(bm25_results, vector_results)
        elif bm25_results:
            fused = bm25_results
        elif vector_results:
            fused = vector_results
        else:
            return []

        # Reranker 精排
        if self.reranker and fused:
            fused = self.reranker.rerank(final_query, fused, TOP_K_RERANK)

        # 只保留 TOP_K_RERANK 条
        final = fused[:TOP_K_RERANK]

        # 分数阈值过滤
        for item in final:
            score = item.get("rerank_score") or item.get("rrf_score") or 0
            item["final_score"] = round(score, 4)

        # 标记是否触发拒绝机制
        max_score = max((item["final_score"] for item in final), default=0)
        if max_score < SCORE_THRESHOLD:
            return []  # 全部低于阈值，触发拒绝

        return final

    def retrieve_with_details(self, query: str, history: Optional[List] = None) -> dict:
        """检索主入口（带过程详情），返回 {results, details}"""
        import time
        steps = {}
        t0 = time.time()

        # 1. Query Rewrite
        from utils.query_rewrite import rewrite
        rewritten = rewrite(query, history or [])
        steps["query_rewrite"] = {
            "original": query,
            "rewritten": rewritten,
            "changed": rewritten != query,
        }
        final_query = rewritten

        # 2. BM25 检索
        t1 = time.time()
        bm25_results = self._search_bm25(final_query, TOP_K_RETRIEVE) if self.bm25_ready else []
        steps["bm25"] = {
            "count": len(bm25_results),
            "time": round(time.time() - t1, 3),
        }

        # 3. FAISS 向量检索
        t2 = time.time()
        if self.embedder and self.faiss_ready:
            query_emb = self.embedder.encode_query(final_query)
            vector_results = self._search_vector(query_emb, TOP_K_RETRIEVE)
        else:
            vector_results = []
        steps["faiss"] = {
            "count": len(vector_results),
            "time": round(time.time() - t2, 3),
        }

        # 4. RRF 融合
        t3 = time.time()
        if bm25_results and vector_results:
            fused = self._rrf_fusion(bm25_results, vector_results)
            method = "RRF 融合 (BM25 + FAISS)"
        elif bm25_results:
            fused = bm25_results
            method = "仅 BM25"
        elif vector_results:
            fused = vector_results
            method = "仅 FAISS"
        else:
            return {"results": [], "details": {"steps": steps, "error": "无检索结果"}}

        steps["fusion"] = {
            "method": method,
            "before_count": len(fused),
            "time": round(time.time() - t3, 3),
        }

        # 5. Reranker
        t4 = time.time()
        if self.reranker and fused:
            fused = self.reranker.rerank(final_query, fused, TOP_K_RERANK)
            steps["reranker"] = {
                "enabled": True,
                "time": round(time.time() - t4, 3),
            }
        else:
            steps["reranker"] = {"enabled": False}

        # 6. 截取 + 阈值过滤
        final = fused[:TOP_K_RERANK]
        for item in final:
            score = item.get("rerank_score") or item.get("rrf_score") or 0
            item["final_score"] = round(score, 4)

        max_score = max((item["final_score"] for item in final), default=0)
        rejected = max_score < SCORE_THRESHOLD
        steps["filter"] = {
            "candidates": len(final),
            "max_score": round(max_score, 4),
            "threshold": SCORE_THRESHOLD,
            "rejected": rejected,
        }

        steps["total"] = round(time.time() - t0, 3)

        if rejected:
            return {"results": [], "details": {"steps": steps, "reason": f"最高分数 {max_score:.4f} 低于阈值 {SCORE_THRESHOLD}"}}

        return {"results": final, "details": {"steps": steps}}


def _chunk_id(chunk) -> str:
    """生成 chunk 的唯一 ID"""
    if hasattr(chunk, "metadata"):
        src = chunk.metadata.get("source", "unknown")
        idx = chunk.metadata.get("chunk_index", 0)
        chap = chunk.metadata.get("chapter", "")
        return f"{src}_{chap}_{idx}"
    return str(id(chunk))
