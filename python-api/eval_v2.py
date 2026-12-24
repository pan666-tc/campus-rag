"""最小评测：分 4 段跑，每段独立，避免 sandbox timeout"""
import os, sys, json, time
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import jieba
print("[OK] jieba")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25
print("[OK] imports")

data_path = "data/mock/notices_20.json"
notices = json.load(open(data_path, "r", encoding="utf-8"))
print("加载", len(notices), "篇")

sc, fc = [], []
s = StructureAwareChunker(500); f = FixedSizeChunker(500)
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
print("切块 done:", len(sc), len(fc))

sc_tokens = [list(jieba.cut(c["content"])) for c in sc]
fc_tokens = [list(jieba.cut(c["content"])) for c in fc]
print("分词 done")

bm25s = PureBM25(k1=1.5, b=0.75); bm25s.fit(sc_tokens)
bm25f = PureBM25(k1=1.5, b=0.75); bm25f.fit(fc_tokens)
print("BM25 done")

qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in notices[:15]]
nq = len(qs)

OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s+"\n"); OUT.flush()

p("=== 消融实验 ===")
for k in [1, 3, 5]:
    sh = sum(1 for q in qs if any(sc[i]["doc_id"]==q["e"] for i in sorted(range(len(sc)), key=lambda i: bm25s.get_scores(list(jieba.cut(q["q"])))[i], reverse=True)[:k]))
    fh = sum(1 for q in qs if any(fc[i]["doc_id"]==q["e"] for i in sorted(range(len(fc)), key=lambda i: bm25f.get_scores(list(jieba.cut(q["q"])))[i], reverse=True)[:k]))
    p("Top-{} 结构={:.0%} 定长={:.0%} 提升={:+.0f}%".format(k, sh/nq, fh/nq, (sh-fh)/nq*100))

p("=== BM25 Top-K ===")
for k in [1, 3, 5]:
    hits = sum(1 for q in qs*2 if any(sc[i]["doc_id"]==q["e"] for i in sorted(range(len(sc)), key=lambda i: bm25s.get_scores(list(jieba.cut(q["q"])))[i], reverse=True)[:k]))
    p("Top-{} 命中率={:.0%}".format(k, hits/(nq*2)))

p("=== 防幻觉 ===")
H = [("奶茶哪家好",True),("校长是谁",True),("国外交换",True),("奖学金条件",False),("供暖时间",False),("图书馆几点开",False),("推免截止",False),("院长奖学金多少",False)]
TP=FP=TN=FN=0
for query, sr in H:
    scores = bm25s.get_scores(list(jieba.cut(query)))
    rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    sv = [max(scores[i],0.0) for i in rk]
    tot = sum(sv)
    conf = (sv[0]/tot * min(sv[0]/5.0,1.0)) if tot>1e-6 else 0.0
    reject = conf < 0.01
    if reject and sr: TP+=1
    elif reject and not sr: FN+=1
    elif not reject and sr: FP+=1
    else: TN+=1
    tag = "OK" if (reject==sr) else "BAD"
    p("{} conf={:.3f} {} 应拒={}".format(tag, conf, query[:10], sr))

p("TP={} FP={} FN={} TN={}".format(TP,FP,FN,TN))
p("总准确率={:.0%}".format((TP+TN)/len(H)))
hr = FP/sum(1 for _,sr in H if sr) if FP>0 else 0
p("幻觉率={:.0%}".format(hr))
OUT.close()
print("ALL DONE")
