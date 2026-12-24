"""
向量检索评测 + 拒答阈值标定（bge-large-zh-v1.5）

目标：
  1. 对比 BM25 单路 / 向量单路 / 混合(RRF) 的 Top-K 命中率
  2. 测正样本 vs 负样本的余弦相似度分布，标定可用阈值
  3. 验证向量检索能否区分「语义相关」与「字面碰巧相似」

用法：
    cd D:\campus-rag\python-api
    venv\Scripts\python.exe eval_vector.py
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
OUT = ROOT / "eval_vector_result.txt"


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    chunker = StructureAwareChunker(max_chunk_size=500)
    chunks = []
    for n in notices:
        chunks.extend(chunker.chunk_document(n))
    print(f"数据 {len(notices)} 篇 → {len(chunks)} 块", flush=True)

    t0 = time.time()
    ret = HybridRetriever(enable_vector=True)
    ret.build_index(chunks)
    print(f"混合索引构建完成（{time.time()-t0:.1f}s），向量维度 {ret.vector.embeddings.shape}", flush=True)

    lines = []
    def p(s):
        print(s); lines.append(s)

    # ---------- 1. 命中率对比 ----------
    qs = []
    for n in notices:
        q = n["title"].replace("关于", "").replace("的通知", "").strip()
        qs.append({"q": q + "是什么？", "uid": _uid_of(n)})
    nq = len(qs)

    p("=" * 64)
    p(f"检索对比（{nq} 条 query / {len(notices)} 篇公告 / {len(chunks)} 块）")
    p("=" * 64)
    p(f"{'方案':<22}{'Top-1':>10}{'Top-3':>10}{'Top-5':>10}")

    def hit_rate(mode, k):
        hits = 0
        for item in qs:
            if mode == "bm25":
                res = ret.bm25.search(item["q"], top_k=k)
            elif mode == "vector":
                res = ret.vector.search(item["q"], top_k=k)
            else:
                res = ret.retrieve(item["q"], top_k=k)
            if any(r.get("uid") == item["uid"] for r in res[:k]):
                hits += 1
        return hits / nq

    for mode, label in (("bm25", "BM25 单路"), ("vector", "向量单路 bge"), ("hybrid", "混合 RRF")):
        vals = [hit_rate(mode, k) for k in (1, 3, 5)]
        p(f"{label:<22}{vals[0]:>10.1%}{vals[1]:>10.1%}{vals[2]:>10.1%}")

    # ---------- 2. 相似度分布：正样本 vs 负样本 ----------
    negs = [
        "深圳大学校长是谁",
        "学校食堂的营业时间",
        "校园卡丢了怎么补办",
        "学生宿舍空调维修电话",
        "本学期研究生复试分数线是多少",
        "图书馆预约座位的办法",
    ]
    pos = [
        "国家奖学金名额分配",
        "推免生综合测评成绩怎么算",
        "推免复试的日程安排",
        "国家励志奖学金的申请条件",
        "院长奖学金名额分配",
    ]

    p("\n" + "=" * 64)
    p("余弦相似度分布（top-1 分数）")
    p("=" * 64)

    def top1_sim(query):
        res, _ = ret.vector.search_with_scores(query, top_k=1)
        return res[0]["vector_score"]

    pos_sims = [top1_sim(q) for q in pos]
    neg_sims = [top1_sim(q) for q in negs]

    p("\n[正样本]")
    for q, s in zip(pos, pos_sims):
        p(f"  {s:.4f}  {q}")
    p("\n[负样本]")
    for q, s in zip(negs, neg_sims):
        p(f"  {s:.4f}  {q}")

    p(f"\n正样本范围: {min(pos_sims):.4f} ~ {max(pos_sims):.4f}")
    p(f"负样本范围: {min(neg_sims):.4f} ~ {max(neg_sims):.4f}")

    # 最优分割阈值
    best_t, best_acc = 0.0, 0.0
    cands = sorted(pos_sims + neg_sims)
    for t in cands:
        acc = sum(1 for s in pos_sims if s >= t) / len(pos_sims) \
            + sum(1 for s in neg_sims if s < t) / len(negs)
        if acc > best_acc:
            best_acc, best_t = acc, t
    p(f"\n最优阈值候选: {best_t:.4f}，判别准确率: {best_acc/2:.1%}")

    # ---------- 3. 混合检索单条示例 ----------
    p("\n" + "=" * 64)
    p("混合检索示例：国家奖学金名额分配")
    p("=" * 64)
    res = ret.retrieve("国家奖学金名额分配", top_k=3)
    for i, r in enumerate(res, 1):
        p(f"{i}. {r['doc_id']} | {r.get('source','')} | rrf={r.get('rrf_score',0):.4f}")
        p(f"   {r['content'][:100].replace(chr(10),' ')}")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n结果写入", OUT.name)


if __name__ == "__main__":
    main()
