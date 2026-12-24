"""
Cross-encoder 精排：bge-reranker-base。

两阶段检索的第二阶段：
  第一阶段（召回）：BM25 + 向量 → RRF 融合，取 Top-N（如 20）
  第二阶段（精排）：Cross-encoder 对 (query, chunk) 逐对打分，重排取 Top-K

Cross-encoder 与 bi-encoder 的区别：
  bi-encoder（向量检索）：query / doc 分别编码后再算相似度 → 快，但精度有限
  cross-encoder（rerank）：query 与 doc 拼接后过同一个 Transformer → 慢，但更准
所以只在召回的小候选集上做精排，兼顾效率与精度。
"""
import os
from typing import List, Dict, Optional

_CROSS_ENCODER_CACHE = {}


def _load_cross_encoder(model_name: str, cache_dir: str):
    """进程内缓存 CrossEncoder 模型"""
    key = (model_name, cache_dir)
    if key in _CROSS_ENCODER_CACHE:
        return _CROSS_ENCODER_CACHE[key]

    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    from sentence_transformers import CrossEncoder

    model = CrossEncoder(model_name, cache_folder=cache_dir)
    _CROSS_ENCODER_CACHE[key] = model
    return model


class Reranker:
    """Cross-encoder 精排器"""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-base",
        cache_dir: Optional[str] = None,
    ):
        self.model_name = model_name
        self.cache_dir = cache_dir or r"D:\campus-rag\models"
        self.model = None

    def rerank(self, query: str, candidates: List[Dict], top_k: int = 5) -> List[Dict]:
        """对候选块逐对打分并按 rerank_score 降序返回 top_k"""
        if not candidates:
            return []

        self.model = self.model or _load_cross_encoder(self.model_name, self.cache_dir)

        # 拼接 (query, 标题+正文)：标题带上有助于精排判断主题相关性
        pairs = [
            (query, self._pair_text(c))
            for c in candidates
        ]
        scores = self.model.predict(pairs)  # numpy array, 越大越相关

        ranked = []
        for c, s in zip(candidates, scores):
            item = dict(c)
            item["rerank_score"] = float(s)
            ranked.append(item)

        ranked.sort(key=lambda x: x["rerank_score"], reverse=True)
        return ranked[:top_k]

    @staticmethod
    def _pair_text(chunk: Dict) -> str:
        title = chunk.get("title", "")
        content = chunk.get("content", "")
        return f"{title}\n{content}".strip() if title else content
