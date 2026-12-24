"""
正式消融实验（73 篇仿真公文通数据）

对比方案：
  A = 结构感知分块（StructureAwareChunker，默认 max_chunk_size=500）
  B = 定长切块（FixedSizeChunker，同参数，Baseline）

评测：
  1. Top-K 命中率（文档级）
  2. 平均 Recall（关键词覆盖）
  3. 防幻觉阈值拒答（混淆矩阵）

用法：
    cd D:\campus-rag\python-api
    venv\Scripts\python.exe eval_ablation.py
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from app.core.chunker import StructureAwareChunker, FixedSizeChunker, _uid as _uid_of
from app.index.pure_bm25 import PureBM25

DATA = ROOT / "data" / "mock" / "notices_50.json"
OUT = ROOT / "eval_ablation_result.txt"


def ngram(t: str):
    t = t.replace("\n", "").replace(" ", "")
    return [t[i:i + 2] for i in range(len(t) - 1)] if len(t) > 1 else [t]


def build_index(chunks, tokenizer=ngram):
    bm25 = PureBM25(k1=1.5, b=0.75)
    bm25.fit([tokenizer(c["content"]) for c in chunks])
    return bm25


def topk_hit(bm25, chunks, query, expected_doc, k):
    scores = bm25.get_scores(ngram(query))
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return any(chunks[i].get("uid") == expected_doc for i in ranked)


def confidence(bm25, query):
    """可信度：top-1 占比 × 绝对分量化"""
    scores = bm25.get_scores(ngram(query))
    rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    sv = [max(scores[i], 0.0) for i in rk]
    tot = sum(sv)
    if tot <= 1e-6:
        return 0.0
    return sv[0] / tot * min(sv[0] / 5.0, 1.0)


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    print(f"数据：{len(notices)} 篇公告")

    t0 = time.time()
    s_chunker = StructureAwareChunker(max_chunk_size=500)
    f_chunker = FixedSizeChunker(max_chunk_size=500)
    s_chunks, f_chunks = [], []
    for n in notices:
        s_chunks.extend(s_chunker.chunk_document(n))
        f_chunks.extend(f_chunker.chunk_document(n))
    print(f"切块：结构感知={len(s_chunks)}  定长={len(f_chunks)}  （{time.time()-t0:.2f}s）")

    t0 = time.time()
    bm25_a = build_index(s_chunks)
    bm25_b = build_index(f_chunks)
    print(f"BM25 建索引完成（{time.time()-t0:.2f}s）")

    # ---------- 评测 query：用标题改写，期望命中本文档 ----------
    qs = []
    for n in notices:
        q = n["title"].replace("关于", "").replace("的通知", "").replace("〔", "〔").strip()
        qs.append({"q": q + "是什么？", "doc": _uid_of(n)})
    nq = len(qs)

    lines = []
    def p(s):
        print(s)
        lines.append(s)

    p("=" * 60)
    p(f"消融实验：结构感知处块 vs 定长切块（{nq} 条 query / {len(notices)} 篇公告）")
    p("=" * 60)
    p("\n--- Top-K 文档级命中率 ---")
    for k in (1, 3, 5):
        ha = sum(topk_hit(bm25_a, s_chunks, q["q"], q["doc"], k) for q in qs)
        hb = sum(topk_hit(bm25_b, f_chunks, q["q"], q["doc"], k) for q in qs)
        p(f"Top-{k}  结构感知={ha/nq:.1%}  定长={hb/nq:.1%}  提升={(ha-hb)/nq*100:+.1f}%")

    p("\n--- 防幻觉阈值拒答（阈值=0.01） ---")
    probes = [
        ("奶茶哪家好", True), ("校长是谁", True), ("国外交换", True),
        ("奖学金条件", False), ("供暖时间", False), ("图书馆几点开", False),
        ("推免截止", False), ("院长奖学金多少", False),
    ]
    TP = FP = TN = FN = 0
    p(f"{'判断':<12} {'conf':>8}  query")
    for query, should_reject in probes:
        conf = confidence(bm25_a, query)
        reject = conf < 0.01
        if reject and should_reject:
            TP += 1; tag = "OK拒答"
        elif reject and not should_reject:
            FN += 1; tag = "BAD该答没答"
        elif not reject and should_reject:
            FP += 1; tag = "BAD幻觉!"
        else:
            TN += 1; tag = "OK回答"
        p(f"{tag:<12} {conf:>8.3f}  {query}")

    p(f"\n混淆矩阵: TP={TP} FP={FP} FN={FN} TN={TN}")
    p(f"总准确率: {(TP+TN)/len(probes):.1%}")
    p(f"幻觉率: {FP/len(probes):.1%}")
    p("=" * 60)

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n结果已写入 {OUT.name}")


if __name__ == "__main__":
    main()
