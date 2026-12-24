"""开题预实验评测 — 终极极简版

思路：
  对比 A：正文 + 每个附件 = 单独的块（天然多块）
  对比 B：正文 + 所有附件拍扁 = 一整块
  
  完全跳过循环切片，用 Python 原生 list.append 单步操作
  这样绝对不可能爆内存。
"""
import os, sys, json, time
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

print("加载数据...")
d = json.load(open("data/mock/notices_20.json", "r", encoding="utf-8"))
print("共", len(d), "篇")

def ngram(t):
    t = t.replace("\n", "").replace(" ", "")
    return [t[i:i+2] for i in range(len(t)-1)] if len(t) > 1 else [t]

print("加载 BM25...")
from index.pure_bm25 import PureBM25

# ========== 对比 A：正文+每个附件各成一块 ==========
print("构建对比 A（正文+附件分开 = 多块）...")
blocks_a = []
for n in d:
    # 正文
    blocks_a.append({"doc_id": n["doc_id"], "title": n["title"], "content": n["body"]})
    # 每个附件单独成块
    for att in n.get("attachments", []):
        blocks_a.append({
            "doc_id": n["doc_id"],
            "title": n["title"],
            "content": att.get("text", ""),
        })
print("  块数:", len(blocks_a))
tokens_a = [ngram(b["content"]) for b in blocks_a]
bm25_a = PureBM25(k1=1.5, b=0.75); bm25_a.fit(tokens_a)

# ========== 对比 B：正文+所有附件拍扁成一块 ==========
print("构建对比 B（拍扁 = 一整块/篇）...")
blocks_b = []
for n in d:
    flat = n["body"] + "\n" + "\n".join(a.get("text", "") for a in n.get("attachments", []))
    blocks_b.append({"doc_id": n["doc_id"], "title": n["title"], "content": flat})
print("  块数:", len(blocks_b))
tokens_b = [ngram(b["content"]) for b in blocks_b]
bm25_b = PureBM25(k1=1.5, b=0.75); bm25_b.fit(tokens_b)

# ========== 评测 ==========
qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in d[:15]]
nq = len(qs)

OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s+"\n"); OUT.flush()

p("=" * 50)
p("开题预实验 — 结构感知(分开) vs 拍扁")
p("=" * 50)

p("\n--- 消融实验：Top-K 命中率 ---")
for k in [1, 3, 5]:
    ha = 0; hb = 0
    for q in qs:
        sa = bm25_a.get_scores(ngram(q["q"]))
        rk_a = sorted(range(len(blocks_a)), key=lambda i: sa[i], reverse=True)[:k]
        if any(blocks_a[i]["doc_id"] == q["e"] for i in rk_a): ha += 1
        sb = bm25_b.get_scores(ngram(q["q"]))
        rk_b = sorted(range(len(blocks_b)), key=lambda i: sb[i], reverse=True)[:k]
        if any(blocks_b[i]["doc_id"] == q["e"] for i in rk_b): hb += 1
    p("Top-{}  分开={:.0%}  拍扁={:.0%}  提升={:+.0f}%".format(k, ha/nq, hb/nq, (ha-hb)/nq*100))

p("\n--- 防幻觉评测（阈值=0.01） ---")
H = [("奶茶哪家好",True),("校长是谁",True),("国外交换",True),
     ("奖学金条件",False),("供暖时间",False),("图书馆几点开",False),
     ("推免截止",False),("院长奖学金多少",False)]
TP=FP=TN=FN=0
for query, should_reject in H:
    scores = bm25_a.get_scores(ngram(query))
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
