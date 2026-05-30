"""嵌入器：BGE 模型封装"""
import numpy as np
from typing import List
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL, EMBEDDING_DEVICE, EMBEDDING_DIM, BGE_QUERY_INSTRUCTION, EMBED_BATCH_SIZE


class Embedder:
    """BGE 嵌入封装，自动处理查询前缀"""

    def __init__(self):
        self._model = None
        self._dimension = EMBEDDING_DIM

    @property
    def model(self):
        if self._model is None:
            print("正在加载嵌入模型...")
            self._model = SentenceTransformer(
                EMBEDDING_MODEL,
                device=EMBEDDING_DEVICE,
            )
            self._dimension = self._model.get_sentence_embedding_dimension()
            print(f"  模型加载完成 (维度: {self._dimension})")
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    def encode(self, texts: List[str]) -> np.ndarray:
        """嵌入文档/块（不加 BGE 前缀）"""
        return self.model.encode(
            texts,
            batch_size=EMBED_BATCH_SIZE,
            show_progress_bar=True,
            normalize_embeddings=True,
        )

    def encode_query(self, query: str) -> np.ndarray:
        """嵌入查询（自动加 BGE 前缀）"""
        prefixed = f"{BGE_QUERY_INSTRUCTION}{query}"
        return self.model.encode(
            [prefixed],
            batch_size=1,
            show_progress_bar=False,
            normalize_embeddings=True,
        )[0]
