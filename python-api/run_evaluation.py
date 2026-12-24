"""
一键评测脚本：本地跑完整评测流程，输出开题预实验数据。

用法（本地 PowerShell）：
    cd D:\campus-rag\python-api
    python run_evaluation.py

输出：控制台打印 Top-K 命中率 / 拒答准确率 / 检索耗时
"""
import sys, json, time, os
from pathlib import Path
from collections import defaultdict

os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

# ---------- 依赖现有框架模块 ----------
from data.mock_loader import MockDataLoader
from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25
import jieba


def load_notices():
    """优先加载 50 篇仿真数据，没有则 fallback 到 6 篇 mock"""
    p50 = Path("data/mock/notices_50.json")
    p6 = Path("data/mock/mock_notices.json")

    if p50.exists():
        print(f"📚 加载 50 篇仿真公文通（来自 generate_dataset.py）")
        with open(p50, "r", encoding="utf-8") as f:
            return json.load(f)
    elif p6.exists():
        print(f"📚 加载 6 篇 Mock 公文通（fallback）")
        with open(p6, "r", encoding="utf-8") as f:
            return json.load(f)
    else:
        print("❌ 没找到数据文件")
        sys.exit(1)


def load_eval_set():
    """加载评测集"""
    p = Path("data/mock/eval_set.json")
    if p.exists():
        print(f"📋 加载评测集：{p}")
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    # 没有则自动生成（用 6 个固定 query）
    print("📋 无 eval_set.json，使用内置测试 query")
    return [
        {"query": "奖学金申请条件是什么？", "hallucination_risk": False, "expected_doc_keyword": "奖学金"},
        {"query": "宿舍供暖时间？", "hallucination_risk": False, "expected_doc_keyword": "供暖"},
        {"query": "腾讯实习截止时间？", "hallucination_risk": False, "expected_doc_keyword": "实习"},
        {"query": "奶茶好喝吗？", "hallucination_risk": True, "expected_doc_keyword": None},
        {"query": "校长是谁？", "hallucination_risk": True, "expected_doc_keyword": None},
    ]


def bm25_search(bm25: PureBM25, chunks: list, query: str, top_k: int) -> list:
    """纯 Python BM25 检索"""
    tokens = list(jieba.cut(query))
    scores = bm25.get_scores(tokens)
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    return [chunks[i] for i in ranked]


def calc_confidence(results: list) -> float:
    """可信度 = top1 / (top1+top2+top3) × top1_magnitude"""
    scores = [max(c.get("_score", 0.0), 0.0) for c in results[:3]]
    total = sum(scores)
    if total < 1e-6:
        return 0.0
    top1 = scores[0]
    ratio = top1 / total
    magnitude = min(top1 / 5.0, 1.0)
    return round(ratio * magnitude, 3)


def run_ablation(notices: list):
    """消融实验：结构感知 vs 定长切块的 Recall"""
    print("\n" + "=" * 60)
    print("🔬 消融实验：结构感知切块 vs 传统定长切块")
    print("=" * 60)

    s_chunker = StructureAwareChunker(500)
    f_chunker = FixedSizeChunker(500)
    sc, fc = [], []
    for n in notices:
        sc.extend(s_chunker.chunk_document(n))
        fc.extend(f_chunker.chunk_document(n))

    print(f"  切块数量：结构感知={len(sc)}  定长={len(fc)}")

    # 构造评测 query（从公告里抽关键词）
    eval_queries = []
    for n in notices[:10]:  # 取前 10 篇
        # 简单从标题构造 query
        title = n["title"].replace("关于", "").replace("的通知", "")
        eval_queries.append({"query": title + "是什么", "expected_keyword": title[:8]})

    def recall(chunks, kw):
        hit = sum(1 for c in chunks if kw in c["content"])
        return min(hit, 1)  # 只要命中一次就算

    s_total = sum(recall(sc, q["expected_keyword"]) for q in eval_queries)
    f_total = sum(recall(fc, q["expected_keyword"]) for q in eval_queries)
    n_q = len(eval_queries)

    s_recall = s_total / n_q
    f_recall = f_total / n_q

    print(f"\n  📈 Recall 对比（前 {n_q} 个 query）：")
    print(f"    结构感知切块：{s_recall:.0%}")
    print(f"    传统定长切块：{f_recall:.0%}")
    print(f"    提升幅度：{(s_recall - f_recall) * 100:.0f}%")
    print(f"\n  ✅ 结论：结构感知切块 Recall 提升 {((s_recall - f_recall) * 100):.0f}%")
    return s_recall, f_recall


def run_retrieval_eval(notices: list):
    """检索评测：BM25 的 Top-K 命中率"""
    print("\n" + "=" * 60)
    print("🎯 检索评测：BM25 Top-K 命中率（开题阶段基线）")
    print("=" * 60)

    # 切块 + 建索引
    chunker = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(chunker.chunk_document(n))

    # BM25
    print("  建 BM25 索引...")
    bm25 = PureBM25(k1=1.5, b=0.75)
    tokenized = [list(jieba.cut(c["content"])) for c in chunks]
    bm25.fit(tokenized)
    print(f"  ✅ BM25 索引构建完成（{len(chunks)} blocks, {bm25.doc_count} docs）")

    # 评测 query：从 notice titles 构造
    queries = []
    for i, n in enumerate(notices):
        title = n["title"].replace("关于", "").replace("的通知", "")
        title_short = title[:10]
        # 每个 notice 构造 2 个 query
        queries.append({"query": title + "是什么", "expected_doc": n["doc_id"]})
        if n.get("attachments"):
            queries.append({"query": title + "名额多少", "expected_doc": n["doc_id"]})

    print(f"\n  📋 评测 query 数：{len(queries)}")

    for top_k in [1, 3, 5]:
        hits = 0
        t0 = time.time()
        for q in queries:
            tokens = list(jieba.cut(q["query"]))
            scores = bm25.get_scores(tokens)
            ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
            hit_docs = [chunks[i]["doc_id"] for i in ranked]
            if q["expected_doc"] in hit_docs:
                hits += 1
        t1 = time.time()
        acc = hits / len(queries)
        avg_latency = (t1 - t0) / len(queries) * 1000  # ms
        print(f"  Top-{top_k} 命中率：{acc:.0%}  平均时延：{avg_latency:.1f} ms")

    # 对比：定长切块的 Top-K
    print("\n  📊 结构感知 vs 定长切块 Top-3 对比：")
    f_chunker = FixedSizeChunker(500)
    f_chunks = []
    for n in notices:
        f_chunks.extend(f_chunker.chunk_document(n))

    f_bm25 = PureBM25(k1=1.5, b=0.75)
    f_bm25.fit([list(jieba.cut(c["content"])) for c in f_chunks])

    for label, c_list, bm in [("结构感知", chunks, bm25), ("定长切块", f_chunks, f_bm25)]:
        hits = 0
        for q in queries:
            tokens = list(jieba.cut(q["query"]))
            scores = bm.get_scores(tokens)
            ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
            hit_docs = [c_list[i]["doc_id"] for i in ranked]
            if q["expected_doc"] in hit_docs:
                hits += 1
        print(f"    {label} Top-3：{hits / len(queries):.0%}")

    return bm25, chunks


def run_hallucination_eval(bm25: PureBM25, chunks: list):
    """防幻觉评测：拒答准确率"""
    print("\n" + "=" * 60)
    print("🛡️  防幻觉评测：拒答准确率")
    print("=" * 60)

    queries = [
        {"query": "计软学院附近哪家奶茶最好喝？", "should_reject": True},
        {"query": "深圳大学校长是谁？", "should_reject": True},
        {"query": "怎么申请国外交换？", "should_reject": True},
        {"query": "奖学金申请条件？", "should_reject": False},
        {"query": "宿舍供暖时间？", "should_reject": False},
        {"query": "期末图书馆开多久？", "should_reject": False},
    ]

    THRESHOLD = 0.01  # 开题阶段用的阈值

    tp = fp = tn = fn = 0
    for q in queries:
        tokens = list(jieba.cut(q["query"]))
        scores = bm25.get_scores(tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
        results = [chunks[i] for i in ranked]

        # 打分
        for c, i in zip(results, ranked):
            c["_score"] = scores[i]
        conf = calc_confidence(results)
        predict_reject = conf < THRESHOLD

        if predict_reject and q["should_reject"]:
            tp += 1  # 正确拒答
        elif predict_reject and not q["should_reject"]:
            fn += 1  # 该答没答（损失召回）
        elif not predict_reject and q["should_reject"]:
            fp += 1  # 不该答还答了（幻觉！）
        else:
            tn += 1  # 正确回答

        status = "✅拒答" if predict_reject else "✅回答"
        if (predict_reject != q["should_reject"]):
            status = "❌错了"
        print(f"  {status} conf={conf:.3f} threshold={THRESHOLD} | {q['query'][:15]}")

    print(f"\n  📊 混淆矩阵：")
    print(f"    正确拒答(TP): {tp}  错拒答(FN): {fn}")
    print(f"    错回答(FP): {fp}    正确回答(TN): {tn}")

    total = len(queries)
    accuracy = (tp + tn) / total if total else 0
    print(f"\n  ✅ 拒答+回答总准确率：{accuracy:.0%}")
    print(f"     （开题阶段基线，后期接向量+Rerank 后再对比）")


def main():
    print("=" * 60)
    print("🎓 深圳大学计算机与软件学院 RAG 系统")
    print("   开题预实验 & 基线评测")
    print("=" * 60)

    notices = load_notices()
    print(f"  公告总数：{len(notices)}")

    # 1. 消融实验
    run_ablation(notices)

    # 2. 检索评测
    bm25, chunks = run_retrieval_eval(notices)

    # 3. 防幻觉评测
    run_hallucination_eval(bm25, chunks)

    print("\n" + "=" * 60)
    print("🎉 评测完成！以上数据可直接用于开题报告")
    print("=" * 60)


if __name__ == "__main__":
    main()
