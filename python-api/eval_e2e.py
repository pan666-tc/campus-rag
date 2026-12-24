"""
端到端链路自测：检索 → 置信度 → 拒答/生成 → 引用（不启动 HTTP 服务）

置信度口径：Cross-encoder rerank_score top-1，阈值 0.95
（calibrate_threshold.py 用 30 正 / 25 负样本标定：正样本 0.9836~0.9997，负样本 0.0018~0.9306）

用法：
    cd D:\campus-rag\python-api
    venv\Scripts\python.exe eval_e2e.py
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
from core.generator import LLMGenerator
from core.rewriter import RuleBasedRewriter

DATA = ROOT / "data" / "mock" / "notices_50.json"
THRESHOLD = 0.95


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    ch = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(ch.chunk_document(n))

    t0 = time.time()
    ret = HybridRetriever(enable_vector=True, enable_rerank=True)
    ret.build_index(chunks)
    print(f"索引就绪 {time.time()-t0:.1f}s，块数 {len(chunks)}", flush=True)

    gen = LLMGenerator()
    rw = RuleBasedRewriter()
    print(f"LLM 生成模式: {'qwen-plus (真实)' if gen.use_llm else 'Mock'}", flush=True)

    # 正样本：公文通里确实有对应公告
    pos_cases = [
        "国家奖学金名额分配是多少？",
        "推免复试的日程安排",
        "国家励志奖学金的申请条件",
        "推免生综合测评成绩怎么算",
        "国家奖学金评审流程是什么",
        "校园一卡通丢了怎么补办？",   # 数据里有《校园一卡通充值及补办服务调整的通知》
        "期末复习周图书馆开放时间",
    ]
    # 负样本：公文通里没有对应公告
    neg_cases = [
        "学校食堂的营业时间",
        "图书馆预约座位的办法",
        "校园里哪里可以办护照",
        "学校体育场的开放时间",
        "学生宿舍的收费标准",
        "校医院体检预约流程",
        "校园网宽带办理",
    ]

    print("\n" + "=" * 60)
    print(f"阈值 = {THRESHOLD}")
    print("=" * 60)

    correct = 0
    total = 0

    def run(q, is_pos):
        nonlocal correct, total
        r = rw.rewrite(q)
        out = ret.retrieve_best(r["candidates"], top_k=5)
        conf = out["confidence"]
        res = gen.generate(q, out["results"], threshold=THRESHOLD, confidence=conf)
        rejected = res["should_reject"]
        ok = (not rejected) if is_pos else rejected
        correct += (1 if ok else 0)
        total += 1
        tag = "正" if is_pos else "负"
        print(f"\n[{tag}] {q}")
        print(f"  confidence={conf:.4f}  should_reject={rejected}  {'OK' if ok else 'FAIL'}")
        if out.get("query_used") != q:
            print(f"  改写检索: {out['query_used']}  规则={r['rules']}")
        if out["results"]:
            print(f"  top-1: {out['results'][0]['title'][:46]}")
        if not rejected:
            print(f"  citations={len(res['citations'])} refs={[c['ref_idx'] for c in res['citations']]}")
            print(f"  answer: {res['answer'][:90].replace(chr(10), ' ')}")

    for q in pos_cases:
        run(q, True)
    for q in neg_cases:
        run(q, False)

    print("\n" + "=" * 60)
    print(f"拒答判定正确率: {correct}/{total} = {correct/total:.1%}")
    print("=" * 60)


if __name__ == "__main__":
    main()
