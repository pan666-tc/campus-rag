"""
混合检索：BM25 稀疏 + bge 稠密向量 + RRF 融合。
Cross-encoder Rerank 留扩展点（下一步接 bge-reranker-base）。

渐进式开关：
  enable_vector=False  → BM25 单路（基线）
  enable_vector=True   → BM25 + 向量 → RRF 融合（当前阶段）
  enable_rerank=True   → 融合结果再过 Cross-encoder 精排（下一步）
"""
from typing import List, Dict, Optional

from index.bm25_index import BM25Index
from index.vector_index import VectorIndex
from index.reranker import Reranker


class HybridRetriever:
    """混合检索器"""

    def __init__(
        self,
        enable_vector: bool = True,
        enable_rerank: bool = False,
        vector_model: str = "BAAI/bge-large-zh-v1.5",
        rerank_model: str = "BAAI/bge-reranker-base",
        rrf_k: int = 60,
    ):
        self.bm25 = BM25Index()
        self.vector: Optional[VectorIndex] = (
            VectorIndex(model_name=vector_model) if enable_vector else None
        )
        self.reranker: Optional[Reranker] = (
            Reranker(model_name=rerank_model) if enable_rerank else None
        )
        self.enable_vector = enable_vector
        self.enable_rerank = enable_rerank
        self.rrf_k = rrf_k
        self.chunks: List[Dict] = []

    # ---------- 建索引 ----------

    def build_index(self, chunks: List[Dict]):
        self.chunks = chunks
        self.bm25.build(chunks)
        if self.enable_vector and self.vector is not None:
            self.vector.build(chunks)

    # ---------- 检索主入口 ----------

    def retrieve(self, query: str, top_k: int = 5) -> List[Dict]:
        """
        Phase 1: BM25 单路
        Phase 2: BM25 + 向量 → RRF 融合
        Phase 3: 融合 + Rerank
        """
        bm25_results = self.bm25.search(query, top_k=max(top_k * 4, 20))

        if not self.enable_vector or self.vector is None:
            return bm25_results[:top_k]

        vector_results = self.vector.search(query, top_k=max(top_k * 4, 20))
        fused = self.rrf_fusion(bm25_results, vector_results)

        if self.enable_rerank and self.reranker is not None:
            # 召回阶段取更多候选（20）交给 Cross-encoder 精排，再截 Top-K
            return self.rerank(query, fused[:max(top_k * 4, 20)], top_k=top_k)

        return fused[:top_k]

    # ---------- 带置信度的检索（供 LLM 拒答用） ----------

    def retrieve_with_confidence(self, query: str, top_k: int = 5) -> Dict:
        """
        检索并给出拒答置信度。

        置信度口径（按启用阶段选择）：
          - 启用 Rerank：Cross-encoder top-1 rerank_score
            （区分度远大于余弦：相关 ~0.7 / 无关 ~0.00004）
          - 仅向量：向量余弦 top-1（阈值 0.644，eval_vector.py 标定）
        注意：RRF 融合后 bm25_score / vector_score 会被后写入者覆盖，
        所以置信度取的是重排/检索结果里 top-1 的对应分数。
        """
        results = self.retrieve(query, top_k=top_k)

        if results and "rerank_score" in results[0]:
            return {"results": results, "confidence": float(results[0]["rerank_score"])}

        if not self.enable_vector or self.vector is None:
            # 纯 BM25 降级：没有向量分数时不给置信度（调用方自行处理）
            return {"results": results, "confidence": None}

        vec_top = self.vector.search(query, top_k=1)
        confidence = vec_top[0]["vector_score"] if vec_top else 0.0
        return {"results": results, "confidence": float(confidence)}

    def retrieve_best(self, queries: List[str], top_k: int = 5, early_stop: float = 0.98) -> Dict:
        """
        多候选检索：对每个候选问题各检索一次，取置信度最高的那组结果。

        用途：配合 core/rewriter.py 的规则版 Query Rewrite —— 原句分数低时，
        规范化后的问法往往能拿到高分，从而避免口语化问法被阈值误拒。

        early_stop：某个候选已经拿到足够高的分数就直接返回，不再试后面的候选。
        这一步很关键——CPU 上 bge-reranker 单次精排约 5 秒，少试一个候选就省 5 秒，
        而取最高分的语义不受影响（分数已高于阈值，多试也不会改变"答"的结论）。
        """
        best: Optional[Dict] = None
        for q in queries:
            if not q:
                continue
            out = self.retrieve_with_confidence(q, top_k=top_k)
            out["query_used"] = q
            if best is None or (out.get("confidence") or 0.0) > (best.get("confidence") or 0.0):
                best = out
            if (best.get("confidence") or 0.0) >= early_stop:
                break
        if best is None:
            return {"results": [], "confidence": 0.0, "query_used": ""}
        return best

    # ---------- RRF 融合 ----------

    def rrf_fusion(
        self,
        bm25_results: List[Dict],
        vector_results: List[Dict],
    ) -> List[Dict]:
        """
        Reciprocal Rank Fusion：
        score(d) = Σ 1 / (k + rank_i(d))
        两路结果按 chunk_id 对齐，原始分数保留为 bm25_score / vector_score
        """
        scores: Dict[str, float] = {}
        pool: Dict[str, Dict] = {}

        for rank, item in enumerate(bm25_results, start=1):
            cid = item["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)
            pool.setdefault(cid, {}).update(item)

        for rank, item in enumerate(vector_results, start=1):
            cid = item["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)
            pool.setdefault(cid, {}).update(item)

        fused = []
        for cid, s in scores.items():
            item = dict(pool[cid])
            item["rrf_score"] = s
            fused.append(item)

        fused.sort(key=lambda x: x["rrf_score"], reverse=True)
        return fused

    # ---------- Rerank ----------

    def rerank(self, query: str, results: List[Dict], top_k: int) -> List[Dict]:
        """Cross-encoder 精排：对候选 (query, chunk) 逐对打分重排"""
        if not results:
            return []
        if self.reranker is None:
            self.reranker = Reranker()
        return self.reranker.rerank(query, results, top_k=top_k)
