"""开题预实验评测（无 jieba 版，零依赖，字符级分词）"""
import os, sys, json, time
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25

# ========== 字符级分词（零依赖，比 jieba 快 100 倍）==========
def char_ngram(text, n=2):
    """中文双字切分："奖学金申请条件" -> "奖学 学金 学金 申请 申请 条件"（滑窗 n=2）"""
    text = text.replace("\n", " ").replace(" ", "")
    if len(text) < n:
        return [text]
    return [text[i:i+n] for i in range(len(text) - n + 1)]

print("=" * 50)
print("深圳大学计软学院 RAG — 开题预实验评测（字符级分词）")
print("=" * 50)

data_path = "data/mock/notices_20.json"
notices = json.load(open(data_path, "r", encoding="utf-8"))
print("公告总数:", len(notices))

s_chunker = StructureAwareChunker(500)
f_chunker = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s_chunker.chunk_document(n))
    fc.extend(f_chunker.chunk_document(n))
print("结构块: {}  定长块: {}".format(len(sc), len(fc)))

sc_tokens = [char_ngram(c["content"]) for c in sc]
fc_tokens = [char_ngram(c["content"]) for c in fc]
print("字符级分词完成（零耗时）")

bm25s = PureBM25(k1=1.5, b=0.75); bm25s.fit(sc_tokens)
bm25f = PureBM25(k1=1.5, b=0.75); bm25f.fit(fc_tokens)
print("BM25 索引构建完成")

qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in notices[:15]]
nq = len(qs)

OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s+"\n"); OUT.flush()

p("\n=== 消融实验：结构感知 vs 定长 Top-K 命中率 ===")
for k in [1, 3, 5]:
    sh = sum(1 for q in qs if any(sc[i]["doc_id"]==q["e"] for i in sorted(range(len(sc)), key=lambda i: bm25s.get_scores(char_ngram(q["q"]))[i], reverse=True)[:k]))
    fh = sum(1 for q in qs if any(fc[i]["doc_id"]==q["e"] for i in sorted(range(len(fc)), key=lambda i: bm25f.get_scores(char_ngram(q["q"]))[i], reverse=True)[:k]))
    p("Top-{}  结构感知={:.0%}  定长={:.0%}  提升={:+.0f}%".format(k, sh/nq, fh/nq, (sh-fh)/nq*100))

p("\n=== 检索评测：BM25 Top-K 命中率（结构感知） ===")
for k in [1, 3, 5]:
    hits = 0; t0 = time.time()
    for q in qs * 2:
        sr = sorted(range(len(sc)), key=lambda i: bm25s.get_scores(char_ngram(q["q"]))[i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["e"] for i in sr): hits += 1
    t1 = time.time()
    p("Top-{}  命中率={:.0%}  平均时延={:.1f}ms".format(k, hits/(nq*2), (t1-t0)/(nq*2)*1000))

p("\n=== 防幻觉评测：拒答准确率（阈值=0.01） ===")
H = [("奶茶哪家好",True),("校长是谁",True),("国外交换",True),
     ("奖学金条件",False),("供暖时间",False),("图书馆几点开",False),
     ("推免截止",False),("院长奖学金多少",False)]
TP=FP=TN=FN=0
for query, should_reject in H:
    scores = bm25s.get_scores(char_ngram(query))
    rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    sv = [max(scores[i],0.0) for i in rk]
    tot = sum(sv)
    conf = (sv[0]/tot * min(sv[0]/5.0,1.0)) if tot > 1e-6 else 0.0
    reject = conf < 0.01
    if reject and should_reject: TP+=1; tag="OK拒答"
    elif reject and not should_reject: FN+=1; tag="BAD该答没答"
    elif not reject and should_reject: FP+=1; tag="BAD幻觉!"
    else: TN+=1; tag="OK回答"
    p("  {} conf={:.3f} | {}".format(tag, conf, query[:12]))

p("\n混淆矩阵: TP={} FP={} FN={} TN={}".format(TP,FP,FN,TN))
p("拒答+回答 总准确率: {:.0%}".format((TP+TN)/len(H)))
halluc_rate = FP/sum(1 for _,sr in H if sr) if FP > 0 else 0
p("幻觉率(不该答却答): {:.0%}".format(halluc_rate))
print("\n结果已保存到 eval_result.txt")
OUT.close()
