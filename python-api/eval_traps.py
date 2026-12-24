"""
陷阱评测：验证结构感知分块在「正文无答案、答案在附件」场景下的优势

评测 query 分三类：
  1. ATTACHMENT  — 答案只存在于附件，正文完全没有该关键词（结构断层测试）
  2. CROSS       — 需要同时用到正文和附件（跨文档边界测试）
  3. NEGATIVE    — 知识库中不存在，应拒答（防幻觉测试）

对比：
  A = 结构感知分块（StructureAwareChunker，正文/附件分开切，块保留 source 标签）
  B = 定长切块（FixedSizeChunker，同参数）

关键区别在于：结构感知切块会把附件单独成块（source=attachment:文件名），
检索时可以直接定位到附件，而不会被正文淹没。定长切块会跨正文/附件边界切，
导致附件内容被截断或与正文混杂。
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from app.core.chunker import StructureAwareChunker, FixedSizeChunker, _uid as _uid_of
from app.index.pure_bm25 import PureBM25

DATA = ROOT / "data" / "mock" / "notices_50.json"


def ngram(t: str):
    t = t.replace("\n", "").replace(" ", "")
    return [t[i:i + 2] for i in range(len(t) - 1)] if len(t) > 1 else [t]


def main():
    notices = json.load(open(DATA, encoding="utf-8"))

    s_chunker = StructureAwareChunker(max_chunk_size=500)
    f_chunker = FixedSizeChunker(max_chunk_size=500)
    s_chunks, f_chunks = [], []
    for n in notices:
        s_chunks.extend(s_chunker.chunk_document(n))
        f_chunks.extend(f_chunker.chunk_document(n))

    bm25_a = PureBM25(k1=1.5, b=0.75); bm25_a.fit([ngram(c["content"]) for c in s_chunks])
    bm25_b = PureBM25(k1=1.5, b=0.75); bm25_b.fit([ngram(c["content"]) for c in f_chunks])

    # ---- 构造三类评测 query ----
    # 从数据里自动找「附件独有的关键词」，构造附件类 query
    att_queries = []
    for n in notices:
        if not n.get("attachments"):
            continue
        body = n["body"]
        for a in n["attachments"]:
            # 找附件里的具体数字/日期/名额等，正文里没有的
            import re
            nums = re.findall(r"\d+[个名\人]", a["text"])
            dates = re.findall(r"\d{4}[-年]\d{1,2}[-月]\d{1,2}", a["text"])
            for kw in (nums[:1] + dates[:1]):
                if kw and kw not in body:
                    att_queries.append({
                        "q": n["title"][:28] + " " + kw.replace(kw, "的" + kw) if False else (n["title"][:30] + " 的" + kw + "是多少"),
                        "doc": _uid_of(n),
                        "kw": kw,
                        "src": "attachment",
                    })
                    break

    p = lambda s: print(s)
    lines = []
    def p2(s):
        print(s); lines.append(s)

    p2("=" * 64)
    p2("陷阱评测：结构感知切块 vs 定长切块")
    p2(f"数据：{len(notices)} 篇公告 | 结构感知 {len(s_chunks)} 块 | 定长 {len(f_chunks)} 块")
    p2("=" * 64)

    if att_queries:
        p2(f"\n--- ① 附件类 query（答案仅在附件，共 {len(att_queries)} 条） ---")
        for k in (1, 3, 5):
            ha = hb = 0
            for q in att_queries:
                for name, bm25, chunks in (("a", bm25_a, s_chunks), ("b", bm25_b, f_chunks)):
                    sc = bm25.get_scores(ngram(q["q"]))
                    rk = sorted(range(len(sc)), key=lambda i: sc[i], reverse=True)[:k]
                    hit = any(chunks[i].get("uid") == q["doc"] for i in rk)
                    if name == "a": ha += hit
                    else: hb += hit
            p2(f"  Top-{k}  结构感知={ha/len(att_queries):.1%}  定长={hb/len(att_queries):.1%}  提升={(ha-hb)/len(att_queries)*100:+.1f}%")
        p2(f"  样例：{att_queries[0]['q'][:70]}")

    # ---- 负样本：语义无关但含高频词 ----
    negs = [
        "深圳大学校长是谁",
        "学校食堂的营业时间",
        "校园卡丢了怎么补办",
        "学生宿舍空调维修电话",
        "本学期研究生复试分数线是多少",
        "图书馆预约座位的办法",
    ]
    p2(f"\n--- ② 负样本（应拒答，共 {len(negs)} 条） ---")

    def confidence(bm25, query):
        scores = bm25.get_scores(ngram(query))
        rk = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
        sv = [max(scores[i], 0.0) for i in rk]
        tot = sum(sv)
        return (sv[0] / tot * min(sv[0] / 5.0, 1.0)) if tot > 1e-6 else 0.0

    for name, bm25 in (("结构感知", bm25_a), ("定长", bm25_b)):
        p2(f"\n  [{name}] 各负样本 confidence 分布：")
        vals = []
        for q in negs:
            c = confidence(bm25, q)
            vals.append(c)
            p2(f"    {c:.3f}  {q}")
        p2(f"    最高={max(vals):.3f}  均值={sum(vals)/len(vals):.3f}")

    # ---- 正样本：应能答出 ----
    pos = [
        ("国家奖学金名额分配", None),
        ("推免生综合测评成绩怎么算", None),
        ("推免复试的日程安排", None),
        ("国家励志奖学金的申请条件", None),
        ("院长奖学金名额分配", None),
    ]
    p2(f"\n--- ③ 正样本（应回答且不错误拒答，共 {len(pos)} 条） ---")
    for name, bm25 in (("结构感知", bm25_a), ("定长", bm25_b)):
        p2(f"\n  [{name}] 正样本 confidence：")
        for q, _ in pos:
            c = confidence(bm25, q)
            p2(f"    {c:.3f}  {q}")

    Path("eval_traps_result.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n结果写入 eval_traps_result.txt")


if __name__ == "__main__":
    main()
