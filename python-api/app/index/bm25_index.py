"""
纯 Python BM25 索引（无 numpy/OpenBLAS 依赖）。
开题阶段用 PureBM25，后期可替换 rank-bm25 或 Elasticsearch。
"""
import jieba
from typing import List, Dict
from index.pure_bm25 import PureBM25


class BM25Index:
    """轻量 BM25，不需要部署 ES 服务，也不依赖 numpy"""

    def __init__(self):
        self.bm25 = PureBM25(k1=1.5, b=0.75)
        self.chunks: List[Dict] = []

    def build(self, chunks: List[Dict]):
        """从切块列表构建 BM25 索引"""
        self.chunks = chunks
        # PureBM25.fit 需要 list of list[str]
        tokenized = [list(jieba.cut(c["content"])) for c in chunks]
        self.bm25.fit(tokenized)

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """BM25 检索，返回带 bm25_score 的块"""
        if self.bm25 is None:
            raise RuntimeError("BM25 索引尚未构建，请先调用 build()")

        query_tokens = list(jieba.cut(query))
        scores = self.bm25.get_scores(query_tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
        return [{**self.chunks[i], "bm25_score": scores[i]} for i in ranked]
