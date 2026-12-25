r"""生成引用正确性与幻觉率核验——样本生成脚本

原因：生成质量无法用纯数字自动判定（"这句话是不是原文可查"要人看），
所以先由本脚本跑完整链路（改写 + 混合检索 + Rerank + 阈值 + qwen-plus 生成），
把每条样本的 问题 / 检索到的参考块 / 模型回答 全部落盘成 JSON，
再由人对照参考块逐条打标，最后用 build 脚本汇总。

设计：
    - 样本 25 条：15 条正样本（覆盖推免/评奖/教学/竞赛/行政五类，含口语问法），
      10 条负样本（应拒答）；样本量控制在人工核验能承受的范围。
    - 每条保存：
        query / rewritten_query / confidence / should_reject
        results：top-5 检索块（text + title + rerank_score）
        answer：模型最终回答（含 [n] 标记）
        citations：回答引用的条目
    - 同时自动统计两项"机器可判"的指标（可作为人工核验的对照，不能替代）：
        * 引用编号越界：回答里出现的 [n] 是否超出检索结果数量
        * 引用为空：非拒答回答却没有出现任何 [n]

用法：
    cd D:\campus-rag\python-api
    $env:HF_HUB_OFFLINE = "1"; $env:PYTHONIOENCODING = "utf-8"
    venv\Scripts\python.exe collect_hallucination_eval.py
输出：eval_hallucination_samples.json（待人工打标）
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from core.chunker import StructureAwareChunker
from core.generator import LLMGenerator
from core.retriever import HybridRetriever
from core.rewriter import RuleBasedRewriter

DATA = ROOT / "data" / "mock" / "notices_50.json"
OUT = ROOT / "eval_hallucination_samples.json"
THRESHOLD = 0.95

# 18 条正样本（原五类各 3 条 + 扩展语料后新增的校园生活类 3 条，含口语问法）+ 10 条负样本
SAMPLES = [
    # ---- 正样本：推免/保研 ----
    ("正", "国家奖学金名额分配是多少？"),
    ("正", "推免复试的日程安排"),
    ("正", "保研复试什么时候"),            # 口语
    # ---- 正样本：评奖评优 ----
    ("正", "国家励志奖学金的申请条件"),
    ("正", "国奖有几个名额"),                # 口语
    ("正", "院长奖学金怎么评"),              # 口语
    # ---- 正样本：教学与学籍 ----
    ("正", "转专业的申请条件"),
    ("正", "缓考怎么申请"),
    ("正", "四级考试什么时候报名"),          # 口语
    # ---- 正样本：竞赛与科研 ----
    ("正", "大创项目怎么申报"),              # 口语
    ("正", "挑战杯怎么报名"),                # 口语
    ("正", "蓝桥杯怎么参加"),                # 口语
    # ---- 正样本：日常行政 ----
    ("正", "饭卡丢了咋整"),                  # 口语
    ("正", "新生体检什么时候"),              # 口语
    ("正", "国庆放假怎么安排"),              # 口语
    # ---- 负样本：域外 ----
    ("负", "校园里哪里可以办护照"),
    ("负", "学校体育场的开放时间"),
    ("负", "学生宿舍的收费标准"),
    ("负", "校园网宽带办理"),
    ("负", "深圳大学校长是谁"),
    ("负", "学校有几个校区"),
    ("负", "校园停车怎么收费"),
    # 2026-12 扩展语料后补充的新负样本
    ("负", "校园卡怎么注销"),
    ("负", "宿舍可以养宠物吗"),
    ("负", "深圳大学排名多少"),              # 易被同词不同义误命的陷阱
    # ---- 以下 3 条为扩展语料后新增的正样本（校园生活与后勤类，原负样本里有 3 条已改判为正）----
    ("正", "学校食堂的营业时间"),
    ("正", "学校游泳池开放吗"),
    ("正", "宿舍空调维修电话"),
]

CITE_RE = re.compile(r"\[(\d+)\]")


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    ch = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(ch.chunk_document(n))

    t0 = time.time()
    ret = HybridRetriever(enable_vector=True, enable_rerank=True)
    ret.build_index(chunks)
    gen = LLMGenerator()
    rw = RuleBasedRewriter()
    print(f"索引就绪 {time.time()-t0:.1f}s，块数 {len(chunks)}，LLM={'qwen-plus' if gen.use_llm else 'mock'}", flush=True)

    samples = []
    for i, (label, q) in enumerate(SAMPLES, 1):
        rwd = rw.rewrite(q)
        best = ret.retrieve_best(rwd["candidates"], top_k=5)
        res = gen.generate(query=q, retrieved=best["results"],
                           threshold=THRESHOLD, confidence=best["confidence"])

        answer = res["answer"]
        # 机器可判的两项对照指标
        cited = sorted(set(int(x) for x in CITE_RE.findall(answer)))
        out_of_range = [c for c in cited if c > len(best["results"])]
        empty_cite = (not res["should_reject"]) and (len(cited) == 0)

        item = {
            "id": i,
            "label": label,
            "query": q,
            "rewritten_query": rwd.get("query", q),
            "confidence": best["confidence"],
            "should_reject": res["should_reject"],
            "answer": answer,
            "results": [
                {"n": j + 1, "title": r.get("title", ""),
                 "rerank_score": round(float(r.get("rerank_score", 0)), 4),
                 "content": r.get("content", "")}
                for j, r in enumerate(best["results"])
            ],
            "auto_check": {
                "cited_indices": cited,
                "out_of_range": out_of_range,
                "empty_cite": empty_cite,
            },
            # 下面三项由人工核验后填：citation_correct / hallucination / note
            "human": {"citation_correct": None, "hallucination": None, "note": ""},
        }
        samples.append(item)
        flag = ""
        if out_of_range:
            flag += f" [越界引用{out_of_range}]"
        if empty_cite:
            flag += " [无引用]"
        print(f"[{i:02d}] {label} {q} conf={best['confidence']:.3f} "
              f"reject={res['should_reject']} cites={cited}{flag}", flush=True)

    payload = {
        "meta": {
            "corpus": f"{len(notices)} 篇 / {len(chunks)} 块",
            "threshold": THRESHOLD,
            "llm": "qwen-plus" if gen.use_llm else "mock",
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "labels": "正=应回答 / 负=应拒答",
        },
        "samples": samples,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {OUT.name}，共 {len(samples)} 条，待人工核验 human 字段")


if __name__ == "__main__":
    main()
