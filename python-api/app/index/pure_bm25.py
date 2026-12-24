"""
纯 Python BM25 实现（无 numpy/OpenBLAS 依赖）。
开题 MVP 阶段用这个，后期可替换成 rank_bm25 或 Elasticsearch。

公式参考：https://en.wikipedia.org/wiki/Okapi_BM25
"""
import math
from collections import Counter


class PureBM25:
    """极简 BM25：只实现 search 功能，无外部依赖"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_count = 0
        self.avgdl = 0.0
        self.df = Counter()     # term → doc freq
        self.docs = []          # list of Counter(term → freq)

    def fit(self, tokenized_docs):
        """
        输入：list of list[str]，每个元素是一个文档的 token 列表（jieba 分词结果）
        """
        self.docs = [Counter(d) for d in tokenized_docs]
        self.doc_count = len(self.docs)
        total_len = sum(sum(c.values()) for c in self.docs)
        self.avgdl = total_len / max(self.doc_count, 1)

        # doc freq
        for c in self.docs:
            for term in c.keys():
                self.df[term] += 1

        # IDF 预计算（存 dict 避免重复算 log）
        self.idf = {
            t: math.log((self.doc_count - df + 0.5) / (df + 0.5) + 1)
            for t, df in self.df.items()
        }

    def get_scores(self, query_tokens):
        """返回每个文档的 BM25 分数列表（长度 = doc_count）"""
        scores = [0.0] * self.doc_count
        if self.doc_count == 0:
            return scores

        for term in query_tokens:
            if term not in self.idf:
                continue
            idf = self.idf[term]
            for i, doc in enumerate(self.docs):
                if term not in doc:
                    continue
                tf = doc[term]
                dl = sum(doc.values())
                denom = tf + self.k1 * (1 - self.b + self.b * dl / max(self.avgdl, 1e-9))
                scores[i] += idf * (tf * (self.k1 + 1)) / denom
        return scores
