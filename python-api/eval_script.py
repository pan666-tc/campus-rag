import sys, json, time, os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25
import jieba

OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s + "\n")

p("=" * 60)
p("深圳大学计软学院 RAG 系统 — 开题预实验评测")
p("=" * 60)

# 1. 加载
notices = json.load(open("data/mock/notices_50.json", "r", encoding="utf-8"))
p("公告总数：{}".format(len(notices)))

# 2. 切块
s_chunker = StructureAwareChunker(500)
f_chunker = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s_chunker.chunk_document(n))
    fc.extend(f_chunker.chunk_document(n))
p("结构感知块：{}  定长块：{}".format(len(sc), len(fc)))

# 3. BM25 索引
bm25_s = PureBM25(k1=1.5, b=0.75)
bm25_s.fit([list(jieba.cut(c["content"])) for c in sc])
bm25_f = PureBM25(k1=1.5, b=0.75)
bm25_f.fit([list(jieba.cut(c["content"])) for c in fc])

# 4. 评测 query
qs = []
for n in notices[:15]:
    t = n["title"].replace("关于","").replace("的通知","")
    qs.append({"query": t + "是什么", "expected": n["doc_id"]})

p("\n--- 消融实验：结构感知 vs 定长 ---")
for k in [1, 3, 5]:
    sh = sum(1 for q in qs if any(sc[i]["doc_id"]==q["expected"] for i in sorted(range(len(bm25_s.get_scores(list(jieba.cut(q['query']))))), key=lambda x: bm25_s.get_scores(list(jieba.cut(q['query'])))[x], reverse=True)[:k]))
    fh = sum(1 for q in qs if any(fc[i]["doc_id"]==q["expected"] for i in sorted(range(len(bm25_f.get_scores(list(jieba.cut(q['query']))))), key=lambda x: bm25_f.get_scores(list(jieba.cut(q['query'])))[x], reverse=True)[:k]))
    nq = len(qs)
    p("Top-{}  结构={:.0%}  定长={:.0%}  提升={:+.0f}%".format(k, sh/nq, fh/nq, (sh-fh)/nq*100))

# 5. 检索评测（结构感知）
p("\n--- 检索评测：BM25 Top-K 命中率 ---")
bm25 = PureBM25(k1=1.5, b=0.75)
bm25.fit([list(jieba.cut(c["content"])) for c in sc])
for k in [1, 3, 5]:
    hits = 0
    t0 = time.time()
    for q in qs * 2:
        tokens = list(jieba.cut(q["query"]))
        scores = bm25.get_scores(tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["expected"] for i in ranked):
            hits += 1
    t1 = time.time()
    p("Top-{} 命中率={:.0%}  平均时延={:.1f} ms".format(k, hits/len(qs)/2, (t1-t0)/len(qs)/2*1000))

# 6. 防幻觉
p("\n--- 防幻觉评测：拒答准确率 ---")
HALLUC = [
    ("计软奶茶哪家好", True), ("校长是谁", True), ("国外交换", True),
    ("奖学金条件", False), ("供暖时间", False), ("图书馆几点开", False),
    ("推免截止", False), ("院长奖学金多少", False),
]
TP=FP=TN=FN=0
for query, should_reject in HALLUC:
    tokens = list(jieba.cut(query))
    scores = bm25.get_scores(tokens)
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    results = [(sc[i], scores[i]) for i in ranked]
    s_vals = [max(s,0) for _,s in results[:3]]
    tot = sum(s_vals)
    conf = (s_vals[0]/tot * min(s_vals[0]/5.0, 1.0)) if tot > 1e-6 else 0.0
    reject = conf < 0.01
    if reject and should_reject: TP+=1
    elif reject and not should_reject: FN+=1
    elif not reject and should_reject: FP+=1
    else: TN+=1
    tag = "OK" if (reject==should_reject) else "BAD"
    p("{} conf={:.3f} {} 应拒={}".format(tag, conf, query[:10], should_reject))

p("\n混淆矩阵：TP={} FP={} FN={} TN={}".format(TP,FP,FN,TN))
p("总准确率：{:.0%}".format((TP+TN)/len(HALLUC)))
p("幻觉率：{:.0%}".format(FP/sum(1 for _,sr in HALLUC if sr)))
p("=" * 60)
p("完成！结果已保存到 eval_result.txt")
OUT.close()
