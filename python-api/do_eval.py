"""开题预实验评测脚本（自动写输出文件）"""
import os, sys, json, time

OUT_FILE = open("eval_result.txt", "w", encoding="utf-8")

def p(msg):
    print(msg)
    OUT_FILE.write(msg + "\n")
    OUT_FILE.flush()

os.chdir(os.path.dirname(os.path.abspath(__file__)))

try:
    import jieba
    p("[OK] jieba " + jieba.__version__)
except Exception as e:
    p("[FAIL] jieba: " + repr(e))
    OUT_FILE.close()
    sys.exit(1)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

try:
    from core.chunker import StructureAwareChunker, FixedSizeChunker
    p("[OK] core.chunker")
except Exception as e:
    p("[FAIL] core.chunker: " + repr(e))
    OUT_FILE.close()
    sys.exit(1)

try:
    from index.pure_bm25 import PureBM25
    p("[OK] index.pure_bm25")
except Exception as e:
    p("[FAIL] index.pure_bm25: " + repr(e))
    OUT_FILE.close()
    sys.exit(1)

p("=" * 50)
p("深圳大学计软学院 RAG — 开题预实验评测")
p("=" * 50)

data_path = "data/mock/notices_20.json" if os.path.exists("data/mock/notices_20.json") else (
    "data/mock/notices_50.json" if os.path.exists("data/mock/notices_50.json") else "data/mock/mock_notices.json")
notices = json.load(open(data_path, "r", encoding="utf-8"))
p("加载数据: " + data_path)
p("公告总数: " + str(len(notices)))

p("开始切块...")
s_chunker = StructureAwareChunker(500)
f_chunker = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s_chunker.chunk_document(n))
    fc.extend(f_chunker.chunk_document(n))
p("结构块: " + str(len(sc)) + "  定长块: " + str(len(fc)))

p("开始分词...")
t0 = time.time()
sc_tokens = [list(jieba.cut(c["content"])) for c in sc]
fc_tokens = [list(jieba.cut(c["content"])) for c in fc]
p("分词耗时: {:.1f}s".format(time.time() - t0))

p("构建 BM25 索引...")
bm25s = PureBM25(k1=1.5, b=0.75); bm25s.fit(sc_tokens)
bm25f = PureBM25(k1=1.5, b=0.75); bm25f.fit(fc_tokens)
p("BM25 索引完成")

qs = [{"q": n["title"].replace("关于","").replace("的通知","")+"是什么", "e": n["doc_id"]} for n in notices[:15]]
nq = len(qs)

p("\n--- 消融实验：结构感知 vs 定长 Top-K ---")
for k in [1, 3, 5]:
    sh = 0; fh = 0
    for q in qs:
        stokens = list(jieba.cut(q["q"]))
        sr = sorted(range(len(sc)), key=lambda i: bm25s.get_scores(stokens)[i], reverse=True)[:k]
        fr = sorted(range(len(fc)), key=lambda i: bm25f.get_scores(stokens)[i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["e"] for i in sr): sh += 1
        if any(fc[i]["doc_id"] == q["e"] for i in fr): fh += 1
    p("Top-{}  结构感知={:.0%}  定长={:.0%}  提升={:+.0f}%".format(
        k, sh/nq, fh/nq, (sh-fh)/nq*100))

p("\n--- 检索评测：BM25 Top-K ---")
for k in [1, 3, 5]:
    hits = 0; t0 = time.time()
    for q in qs * 2:
        stokens = list(jieba.cut(q["q"]))
        sr = sorted(range(len(sc)), key=lambda i: bm25s.get_scores(stokens)[i], reverse=True)[:k]
        if any(sc[i]["doc_id"] == q["e"] for i in sr): hits += 1
    t1 = time.time()
    p("Top-{}  命中率={:.0%}  时延={:.1f}ms".format(k, hits/(nq*2), (t1-t0)/(nq*2)*1000))

p("\n--- 防幻觉评测 ---")
H = [("奶茶哪家好", True), ("校长是谁", True), ("国外交换", True),
     ("奖学金条件", False), ("供暖时间", False), ("图书馆几点开", False),
     ("推免截止", False), ("院长奖学金多少", False)]
TP=FP=TN=FN=0
for query, should_reject in H:
    tokens = list(jieba.cut(query))
    scores = bm25s.get_scores(tokens)
    rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    sv = [max(scores[i], 0.0) for i in rk]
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
halluc_rate = FP/sum(1 for _,sr in H if sr) if FP > 0 else 0
p("幻觉率: {:.0%}".format(halluc_rate))
p("=" * 50)
p("DONE! 结果已保存到 eval_result.txt")
OUT_FILE.close()
