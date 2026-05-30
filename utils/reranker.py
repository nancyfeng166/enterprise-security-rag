"""Reranker：BGE-Reranker 精排封装"""
from typing import List, Dict
from sentence_transformers import CrossEncoder
from config import RERANKER_MODEL, RERANKER_DEVICE


class Reranker:
    """BGE-Reranker 精排"""

    def __init__(self, model_name=None):
        self._model_name = model_name or RERANKER_MODEL
        self._model = None

    @property
    def model(self):
        if self._model is None:
            if not self._model_name:
                print("  未配置 Reranker 模型，跳过重排序")
                return None
            print("正在加载 Reranker 模型...")
            try:
                self._model = CrossEncoder(
                    self._model_name,
                    device=RERANKER_DEVICE,
                )
                print("  Reranker 加载完成")
            except Exception as e:
                print(f"  Reranker 加载失败: {e}")
                self._model = None
        return self._model

    def rerank(self, query: str, candidates: List[Dict], top_k: int = 5) -> List[Dict]:
        """对候选项重排序，返回精排后的 Top-K"""
        if not candidates:
            return []

        model = self.model
        if model is None:
            return candidates[:top_k]

        pairs = [(query, c["text"]) for c in candidates]
        scores = model.predict(pairs)

        for i, score in enumerate(scores):
            candidates[i]["rerank_score"] = float(score)

        ranked = sorted(candidates, key=lambda x: x["rerank_score"], reverse=True)
        return ranked[:top_k]
