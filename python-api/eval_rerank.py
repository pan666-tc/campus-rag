"""
Cross-encoder Rerank 评测：对比 混合 RRF vs 混合 RRF + bge-reranker-base 精排。

用法：
    cd D:\campus-rag\python-api
    venv\Scripts\python.exe eval_rerank.py
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from app.core.chunker import StructureAwareChunker, _uid as _uid_of
from app.core.retriever import HybridRetriever

DATA = ROOT / "data" / "mock" / "notices_50.json"
OUT = ROOT / "eval_rerank_result.txt"


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    ch = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(ch.chunk_document(n))

    t0 = time.time()
    ret = HybridRetriever(enable_vector=True, enable_rerank=True)
    ret.build_index(chunks)
    print(f"索引构建（向量+Reranker）完成 {time.time()-t0:.1f}s", flush=True)

    qs = [{"q": n["title"].replace("关于", "").replace("的通知", "").strip() + "是什么？",
           "uid": _uid_of(n)} for n in notices]

    lines = []
    def p(s):
        print(s); lines.append(s)

    p("=" * 56)
    p(f"Rerank 评测（{len(qs)} 条 query / {len(chunks)} 块）")
    p("=" * 56)
    p(f"{'方案':<24}{'Top-1':>10}{'Top-3':>10}{'Top-5':>10}")

    def hit(fn, k):
        return sum(1 for it in qs
                   if any(r.get("uid") == it["uid"] for r in fn(it["q"], k)[:k])) / len(qs)

    def bm25_fn(q, k):
        return ret.bm25.search(q, top_k=k)
    def vec_fn(q, k):
        return ret.vector.search(q, top_k=k)
    def rrf_fn(q, k):
        return ret.rrf_fusion(ret.bm25.search(q, top_k=max(k*4, 20)),
                              ret.vector.search(q, top_k=max(k*4, 20)))
    def rrf_rr_fn(q, k):
        return ret.retrieve(q, top_k=k)

    for name, fn in (("BM25 单路", bm25_fn), ("向量单路", vec_fn),
                     ("混合 RRF", rrf_fn), ("混合 RRF + Rerank", rrf_rr_fn)):
        vals = [hit(fn, k) for k in (1, 3, 5)]
        p(f"{name:<24}{vals[0]:>10.1%}{vals[1]:>10.1%}{vals[2]:>10.1%}")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n结果写入", OUT.name)


if __name__ == "__main__":
    main()
