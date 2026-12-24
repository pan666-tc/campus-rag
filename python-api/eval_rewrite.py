"""规则版 Query Rewrite 效果评测：改写前 vs 改写后

样本口径：
  - 正样本：公文通里确实有对应公告的问题（应回答）
      包含「规范问法」和「口语化同义问法」两类，后者是本次要救的对象
  - 负样本：公文通里没有对应公告的问题（应拒答）
      包含普通域外问题 + 容易被规则/改写"拽进"领域的陷阱问题

用法：
    cd D:\campus-rag\python-api
    venv\Scripts\python.exe eval_rewrite.py
结果写入 eval_rewrite_result.txt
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

from core.chunker import StructureAwareChunker
from core.retriever import HybridRetriever
from core.rewriter import RuleBasedRewriter

DATA = ROOT / "data" / "mock" / "notices_50.json"
THRESHOLD = 0.95
OUT = ROOT / "eval_rewrite_result.txt"

# 正样本：(是否口语化, 问题)
POS_CASES = [
    (False, "校园一卡通丢了怎么补办？"),
    (False, "一卡通遗失如何补办"),
    (False, "一卡通补办流程"),
    (False, "校园卡丢了怎么挂失"),
    (True, "我校园卡找不到了怎么办"),
    (True, "校园卡找不到怎么办"),
    (True, "一卡通找不到了"),
    (True, "我卡丢了怎么办"),
    (True, "饭卡丢了咋整"),
    (True, "校园卡掉哪去了"),
    (True, "卡不见了咋弄"),
    (False, "国家奖学金名额分配是多少？"),
    (False, "推免复试的日程安排"),
    (False, "国家励志奖学金的申请条件"),
    (True, "保研复试什么时候"),
    (True, "国奖有几个名额"),
    (True, "推免的成绩怎么算"),
    (False, "期末复习周图书馆开放时间"),
    (True, "图书馆期末开到几点"),
]

# 负样本：(是否陷阱, 问题)
NEG_CASES = [
    (False, "学校食堂的营业时间"),
    (False, "学校体育场的开放时间"),
    (False, "学生宿舍的收费标准"),
    (False, "图书馆预约座位的办法"),
    (False, "深圳大学校长是谁"),
    (False, "校园网宽带办理"),
    (False, "挂科了怎么办"),
    (True, "中南大学图书馆在哪"),
    (True, "校医院体检预约流程"),
    (True, "本学期研究生复试分数线是多少"),
    (True, "宿舍空调维修电话"),
    (True, "校园里哪里可以办护照"),
]


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    ch = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(ch.chunk_document(n))

    t0 = time.time()
    ret = HybridRetriever(enable_vector=True, enable_rerank=True)
    ret.build_index(chunks)
    rw = RuleBasedRewriter()
    print(f"索引就绪 {time.time()-t0:.1f}s，块数 {len(chunks)}", flush=True)

    lines = []
    stat = {"正-改写前": 0, "正-改写后": 0, "负-改写前": 0, "负-改写后": 0}

    def fmt(r):
        return f"{r['confidence']:.3f}"

    lines.append("=" * 78)
    lines.append(f"规则版 Query Rewrite 评测（阈值 {THRESHOLD}）")
    lines.append("=" * 78)
    lines.append("\n--- ① 正样本（应回答） ---")
    lines.append(f"{'改写前':>8}{'改写后':>8}  问题 / 改写后实际用于检索的问法")

    for colloquial, q in POS_CASES:
        before = ret.retrieve_with_confidence(q, top_k=5)
        r = rw.rewrite(q)
        after = ret.retrieve_best(r["candidates"], top_k=5)
        ok_b = before["confidence"] >= THRESHOLD
        ok_a = after["confidence"] >= THRESHOLD
        stat["正-改写前"] += ok_b
        stat["正-改写后"] += ok_a
        tag = "口" if colloquial else "  "
        mark = "" if ok_b == ok_a else ("  ↑救回" if ok_a else "  ↓退化")
        lines.append(f"{fmt(before):>8}{fmt(after):>8}  [{tag}] {q}{mark}")
        if after.get("query_used") != q:
            lines.append(f"{'':>16}  → 检索用: {after['query_used']}  规则={r['rules']}")

    lines.append("\n--- ② 负样本（应拒答） ---")
    lines.append(f"{'改写前':>8}{'改写后':>8}  问题")

    for trap, q in NEG_CASES:
        before = ret.retrieve_with_confidence(q, top_k=5)
        r = rw.rewrite(q)
        after = ret.retrieve_best(r["candidates"], top_k=5)
        ok_b = before["confidence"] < THRESHOLD
        ok_a = after["confidence"] < THRESHOLD
        stat["负-改写前"] += ok_b
        stat["负-改写后"] += ok_a
        tag = "陷" if trap else "  "
        mark = "" if ok_b == ok_a else ("  ↑救回" if ok_a else "  ↓误放行")
        lines.append(f"{fmt(before):>8}{fmt(after):>8}  [{tag}] {q}{mark}")
        if after.get("query_used") != q:
            lines.append(f"{'':>16}  → 检索用: {after['query_used']}  规则={r['rules']}")

    np_, nn = len(POS_CASES), len(NEG_CASES)
    lines.append("\n" + "=" * 78)
    lines.append(f"正样本通过率：改写前 {stat['正-改写前']}/{np_} = {stat['正-改写前']/np_:.1%}"
                 f"  →  改写后 {stat['正-改写后']}/{np_} = {stat['正-改写后']/np_:.1%}")
    lines.append(f"负样本拒答率：改写前 {stat['负-改写前']}/{nn} = {stat['负-改写前']/nn:.1%}"
                 f"  →  改写后 {stat['负-改写后']}/{nn} = {stat['负-改写后']/nn:.1%}")
    total_b = stat["正-改写前"] + stat["负-改写前"]
    total_a = stat["正-改写后"] + stat["负-改写后"]
    lines.append(f"总判定正确率：改写前 {total_b}/{np_+nn} = {total_b/(np_+nn):.1%}"
                 f"  →  改写后 {total_a}/{np_+nn} = {total_a/(np_+nn):.1%}")
    lines.append("=" * 78)

    txt = "\n".join(lines)
    print(txt)
    OUT.write_text(txt, encoding="utf-8")
    print(f"\n结果写入 {OUT.name}")


if __name__ == "__main__":
    main()
