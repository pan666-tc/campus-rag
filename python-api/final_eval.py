"""开题预实验评测（极简版 — 完全绕开 chunker.py）

思路：
  对比 A = 结构感知切块（每篇公告 -> 多个条款块）
  对比 B = 整篇公告当一个块（不切块）
  测两者在 BM25 检索下的 Top-K 命中率差异

这样完全绕开 chunker.py 里的内存问题。
"""
import os, sys, json, time
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

print("加载 pure_bm25...")
from index.pure_bm25 import PureBM25

def ngram(t):
    t = t.replace("\n", "").replace(" ", "")
    return [t[i:i+2] for i in range(len(t)-1)] if len(t) > 1 else [t]

print("加载数据...")
d = json.load(open("data/mock/notices_20.json", "r", encoding="utf-8"))
print("共", len(d), "篇")

# ========== 对比 B：整篇公告当块（不切块）==========
print("\n对比 B：整篇公告当一块...")
blocks_b = []
for n in d:
    full_text = n["body"] + "\n".join(a.get("text","") for a in n.get("attachments",[]))
    blocks_b.append({
        "doc_id": n["doc_id"],
        "title": n["title"],
        "content": full_text,
    })
print("  块数:", len(blocks_b))
t0 = time.time()
tokens_b = [ngram(b["content"]) for b in blocks_b]
bm25_b = PureBM25(k1=1.5, b=0.75); bm25_b.fit(tokens_b)
print("  BM25 索引耗时:", round(time.time()-t0, 2), "s")

# ========== 对比 A：结构感知切块（手写正则，不调 chunker.py）==========
print("\n对比 A：结构感知切块（手写）...")
import re

PATTERNS = [
    r"[一二三四五六七八九十]+[、.．]",
    r"第[一二三四五六七八九十]+条",
    r"\d+[、.．)]",
    r"[（(]\d+[）)]",
]
combined = "|".join(PATTERNS)

def structure_chunk(text, max_size=500, overlap=50):
    """纯手写结构切块，和 chunker.py 里的结构感知逻辑一样"""
    if not text or not text.strip():
        return []
    matches = list(re.finditer(combined, text, re.MULTILINE))
    sections = []
    if matches:
        if matches[0].start() > 0:
            intro = text[:matches[0].start()].strip()
            if intro: sections.append(intro)
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i+1].start() if i+1 < len(matches) else len(text)
            sec = text[start:end].strip()
            if sec: sections.append(sec)
    else:
        sections = [text.strip()]

    # 每个 section 再按 max_size 切
    result = []
    for sec in sections:
        if len(sec) <= max_size:
            result.append(sec)
        else:
            s = 0
            while s < len(sec):
                e = min(s + max_size, len(sec))
                result.append(sec[s:e])
                s = e - overlap
    return result

blocks_a = []
for n in d:
    full_text = n["body"] + "\n".join(a.get("text","") for a in n.get("attachments",[]))
    chunks = structure_chunk(full_text)
    for c in chunks:
        blocks_a.append({
            "doc_id": n["doc_id"],
            "title": n["title"],
            "content": c,
        })
print("  块数:", len(blocks_a))
t0 = time.time()
tokens_a = [ngram(b["content"]) for b in blocks_a]
bm25_a = PureBM25(k1=1.5, b=0.75); bm25_a.fit(tokens_a)
print("  BM25 索引耗时:", round(time.time()-t0, 2), "s")

# ========== 消融实验 ==========
print("\n" + "=" * 50)
print("消融实验：结构感知切块 vs 整篇公告（不切块）")
print("=" * 50)

# eval query
qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in d[:15]]
nq = len(qs)
print("评测 query:", nq)

OUT = open("eval_result.txt", "w", encoding="utf-8")
def p(s): print(s); OUT.write(s+"\n"); OUT.flush()

p("=== 消融实验：结构感知 vs 不切块 Top-K 命中率 ===")
for k in [1, 3, 5]:
    # 结构感知
    hits_a = 0
    for q in qs:
        scs = bm25_a.get_scores(ngram(q["q"]))
        rk = sorted(range(len(blocks_a)), key=lambda i: scs[i], reverse=True)[:k]
        if any(blocks_a[i]["doc_id"] == q["e"] for i in rk): hits_a += 1
    # 整篇公告
    hits_b = 0
    for q in qs:
        scs = bm25_b.get_scores(ngram(q["q"]))
        rk = sorted(range(len(blocks_b)), key=lambda i: scs[i], reverse=True)[:k]
        if any(blocks_b[i]["doc_id"] == q["e"] for i in rk): hits_b += 1
    p("Top-{}  结构感知={:.0%}  不切块={:.0%}  提升={:+.0f}%".format(
        k, hits_a/nq, hits_b/nq, (hits_a-hits_b)/nq*100))

p("\n=== 防幻觉评测（结构感知，阈值=0.01） ===")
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
