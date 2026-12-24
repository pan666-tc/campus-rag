"""开题预实验评测（极简版，带进度打印）"""
import os, sys, json, time
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

print("1/6 导入依赖...")
from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25

def ngram(t):
    t = t.replace("\n", "").replace(" ", "")
    return [t[i:i+2] for i in range(len(t)-1)] if len(t) > 1 else [t]

print("2/6 加载数据...")
d = json.load(open("data/mock/notices_20.json", "r", encoding="utf-8"))
print("   加载", len(d), "篇")

print("3/6 切块...")
t0 = time.time()
s_chunker = StructureAwareChunker(500)
f_chunker = FixedSizeChunker(500)
sc, fc = [], []
for i, n in enumerate(d):
    sc.extend(s_chunker.chunk_document(n))
    fc.extend(f_chunker.chunk_document(n))
    if (i+1) % 5 == 0:
        print("   已切", i+1, "篇...")
print("   结构块:", len(sc), "定长块:", len(fc), "耗时:", round(time.time()-t0, 2), "s")

print("4/6 分词 + BM25 索引...")
t0 = time.time()
st = [ngram(c["content"]) for c in sc]
ft = [ngram(c["content"]) for c in fc]
bm1 = PureBM25(k1=1.5, b=0.75); bm1.fit(st)
bm2 = PureBM25(k1=1.5, b=0.75); bm2.fit(ft)
print("   完成, 耗时:", round(time.time()-t0, 2), "s")

print("5/6 预计算 query scores...")
qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in d[:15]]
t0 = time.time()
# 预缓存 scores，后面直接查
sc_scores = {q["q"]: bm1.get_scores(ngram(q["q"])) for q in qs}
fc_scores = {q["q"]: bm2.get_scores(ngram(q["q"])) for q in qs}
print("   完成, 耗时:", round(time.time()-t0, 2), "s")

print("6/6 计算指标...")
nq = len(qs)
OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s+"\n"); OUT.flush()

p("=" * 50)
p("深圳大学计软学院 RAG — 开题预实验评测")
p("=" * 50)

p("\n--- 消融实验：结构感知 vs 定长 Top-K 命中率 ---")
for k in [1, 3, 5]:
    sh = 0; fh = 0
    for q in qs:
        rk_s = sorted(range(len(sc)), key=lambda i: sc_scores[q["q"]][i], reverse=True)[:k]
        rk_f = sorted(range(len(fc)), key=lambda i: fc_scores[q["q"]][i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["e"] for i in rk_s): sh += 1
        if any(fc[i]["doc_id"] == q["e"] for i in rk_f): fh += 1
    p("Top-{}  结构感知={:.0%}  定长={:.0%}  提升={:+.0f}%".format(k, sh/nq, fh/nq, (sh-fh)/nq*100))

p("\n--- 检索评测：BM25 Top-K（结构感知） ---")
for k in [1, 3, 5]:
    hits = 0
    for q in qs * 2:
        # 从预缓存取（重复 query 就用相同 score）
        scores = sc_scores.get(q["q"]) or bm1.get_scores(ngram(q["q"]))
        rk = sorted(range(len(sc)), key=lambda i: scores[i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["e"] for i in rk): hits += 1
    p("Top-{}  命中率={:.0%}".format(k, hits/(nq*2)))

p("\n--- 防幻觉评测（阈值=0.01） ---")
H = [("奶茶哪家好",True),("校长是谁",True),("国外交换",True),
     ("奖学金条件",False),("供暖时间",False),("图书馆几点开",False),
     ("推免截止",False),("院长奖学金多少",False)]
TP=FP=TN=FN=0
for query, should_reject in H:
    scores = bm1.get_scores(ngram(query))
    rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    sv = [max(scores[i],0.0) for i in rk]
    tot = sum(sv)
    conf = (sv[0]/tot * min(sv[0]/5.0, 1.0)) if tot > 1e-6 else 0.0
    reject = conf < 0.01
    if reject and should_reject: TP+=1; tag="OK拒答"
    elif reject and not should_reject: FN+=1; tag="BAD该答没答"
    elif not reject and should_reject: FP+=1; tag="BAD幻觉!"
    else: TN+=1; tag="OK回答"
    p("  {} conf={:.3f} | {}".format(tag, conf, query[:12]))

p("\n混淆矩阵: TP={} FP={} FN={} TN={}".format(TP,FP,FN,TN))
p("总准确率: {:.0%}".format((TP+TN)/len(H)))
hr = FP/sum(1 for _,sr in H if sr) if FP > 0 else 0
p("幻觉率: {:.0%}".format(hr))
p("=" * 50)
OUT.close()
print("\n✅ 完成！结果在 eval_result.txt")
