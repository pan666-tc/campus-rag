r"""正式消融实验（v2）：逐组件拆解 RAG 链路各部分的贡献

对比四组配置（每次只关掉一个组件，其余保持当前线上默认）：
  A 完整版  ：Query Rewrite + BM25 + bge 向量 + RRF + bge-reranker + 阈值拒答
  B 关改写  ：去掉 Query Rewrite（只检索原句）
  C 关精排  ：去掉 bge-reranker（只留 RRF 融合结果）
  D 关向量  ：去掉 bge 向量（BM25 单路）

评测样本：与 calibrate_threshold.py 的 v2 标定同一份（35 正 + 26 负 = 61 条，
含口语问法与易被"拽进"领域的陷阱），结果与阈值标定口径可互相印证。

指标口径：
  排序类（四组都能算，最公平）：
    - 正确文档 Top-1 / Top-5 命中率：正样本检索结果里是否出现期望公告
    - MRR：正样本里期望公告排名倒数的均值
  判定类（只有带 rerank 分数的 A / B 能算）：
    - 正样本通过率：rerank_score >= 0.95
    - 负样本拒答率：rerank_score < 0.95
    - 总判定准确率
  说明：C（关精排）置信度只能是 RRF 分数、D（关向量）没有置信度，
       量纲与 rerank_score 不同，不能和 0.95 比，故判定类指标标 "—"。

用法：
    cd D:\campus-rag\python-api
    $env:HF_HUB_OFFLINE = "1"; $env:PYTHONIOENCODING = "utf-8"
    venv\Scripts\python.exe eval_ablation_formal.py
结果写入 eval_ablation_formal_result.txt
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
OUT = ROOT / "eval_ablation_formal_result.txt"
THRESHOLD = 0.95

# 正样本：(是否口语化, 问题, 期望命中的公告标题关键词)
# 第三列用于算"命中率 / MRR"，只对能确定正确文档的样本填写
POS = [
    (False, "国家奖学金名额分配是多少？", "国家奖学金"),
    (False, "推免复试的日程安排", "推免复试"),
    (False, "国家励志奖学金的申请条件", "国家励志奖学金"),
    (False, "推免生综合测评成绩怎么算", "推免"),
    (False, "国家奖学金评审流程是什么", "国家奖学金"),
    (False, "校园一卡通丢了怎么补办？", "校园一卡通"),
    (False, "期末复习周图书馆开放时间", "图书馆"),
    (True, "我校园卡找不到了怎么办", "校园一卡通"),
    (True, "一卡通找不到了", "校园一卡通"),
    (True, "饭卡丢了咋整", "校园一卡通"),
    (True, "国奖有几个名额", "国家奖学金"),
    (True, "保研复试什么时候", "推免复试"),
    (True, "四级考试什么时候报名", "CET"),
    (True, "转专业的申请条件", "转专业"),
    (True, "缓考怎么申请", "缓考"),
    (True, "大创项目怎么申报", "创新创业"),
    (True, "挑战杯怎么报名", "挑战杯"),
    (True, "蓝桥杯怎么参加", "蓝桥杯"),
    (True, "新生体检什么时候", "体检"),
    (True, "宿舍安全检查是什么时候", "安全"),
    (True, "国庆放假怎么安排", "国庆"),
    (True, "学生证丢了怎么补办", "学生证"),
    (True, "计算机二级什么时候报名", "计算机等级考试"),
    (True, "院长奖学金怎么评", "院长奖学金"),
    (True, "三好学生评选条件", "三好学生"),
    (True, "优秀毕业生评选条件", "优秀毕业生"),
    (True, "学术论坛征稿要求", "学术论坛"),
    (True, "英语分级考试怎么安排", "分级考试"),
    (True, "数模竞赛报名时间", "数学建模"),
    (True, "图书馆几点开门", "图书馆"),
    # 2026-12 扩展语料后，以下 5 条原负样本在语料里已有对应公告，改判为正
    (False, "学校食堂的营业时间", "食堂"),
    (False, "图书馆预约座位的办法", "图书馆自习室"),
    (False, "学校游泳池开放吗", "游泳馆"),
    (False, "校车时刻表", "班车"),
    (True, "宿舍空调维修电话", "空调"),
]

# 负样本：(是否陷阱, 问题)
NEG = [
    (False, "校园里哪里可以办护照"),
    (False, "学校体育场的开放时间"),
    (False, "学生宿舍的收费标准"),
    (False, "校园网宽带办理"),
    (False, "深圳大学校长是谁"),
    (False, "挂科了怎么办"),
    (False, "学校有几个校区"),
    (False, "怎么申请助学贷款"),
    (False, "学生医保怎么报销"),
    (False, "校园停车怎么收费"),
    (False, "深圳天气怎么样"),
    (False, "学费什么时候交"),
    (False, "怎么加入学生会"),
    (False, "考研怎么择校"),
    (False, "快递站在哪"),
    (False, "怎么办理户口迁移"),
    (True, "校医院体检预约流程"),
    (True, "本学期研究生复试分数线是多少"),
    (True, "中南大学图书馆在哪"),
    (False, "深圳大学排名多少"),
    # 2026-12 扩展语料后补充的新负样本
    (False, "校园卡怎么注销"),
    (False, "宿舍可以养宠物吗"),
    (False, "教室借用怎么申请"),
    (False, "毕业证丢了怎么办理"),
    (False, "学生证优惠卡怎么充磁"),
    (True, "银行卡怎么激活"),
]


def run_config(full, rw, use_vec, use_rerank, use_rw):
    """跑一组配置，返回指标字典。复用同一个已建好索引的 retriever，只切开关。"""
    full.enable_vector = use_vec
    full.enable_rerank = use_rerank
    # 关掉的组件显式置 None，避免残留状态
    if not use_vec:
        full.vector = None
    if not use_rerank:
        full.reranker = None

    t0 = time.time()
    top1 = top5 = hit_total = 0
    mrr_sum = 0.0
    pos_pass = neg_reject = 0
    has_conf = use_vec and use_rerank

    for colloquial, q, expect in POS:
        cands = rw.rewrite(q)["candidates"] if use_rw else [q]
        out = full.retrieve_best(cands, top_k=5)
        if has_conf and (out.get("confidence") or 0.0) >= THRESHOLD:
            pos_pass += 1
        if expect:
            hit_total += 1
            titles = [c.get("title", "") for c in out.get("results", [])]
            rank = next((i + 1 for i, t in enumerate(titles) if expect in t), None)
            if rank is not None:
                if rank == 1:
                    top1 += 1
                    top5 += 1
                elif rank <= 5:
                    top5 += 1
                mrr_sum += 1.0 / rank

    for trap, q in NEG:
        cands = rw.rewrite(q)["candidates"] if use_rw else [q]
        out = full.retrieve_best(cands, top_k=5)
        if has_conf and (out.get("confidence") or 0.0) < THRESHOLD:
            neg_reject += 1

    elapsed = time.time() - t0
    return {
        "top1": top1, "top5": top5, "hit_total": hit_total,
        "mrr": mrr_sum / hit_total if hit_total else 0.0,
        "has_conf": has_conf, "pos_pass": pos_pass, "neg_reject": neg_reject,
        "elapsed": elapsed,
    }


def main():
    notices = json.load(open(DATA, encoding="utf-8"))
    ch = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(ch.chunk_document(n))

    t0 = time.time()
    # 只建一次完整索引（向量索引/精排模型只加载一次），四组配置共享
    full = HybridRetriever(enable_vector=True, enable_rerank=True)
    full.build_index(chunks)
    rw = RuleBasedRewriter()
    print(f"索引就绪 {time.time()-t0:.1f}s，块数 {len(chunks)}", flush=True)

    configs = [
        ("A 完整版", True, True, True),
        ("B 关改写", True, True, False),
        ("C 关精排", True, False, True),
        ("D 关向量", False, False, True),
    ]

    lines = []

    def p(s=""):
        print(s, flush=True)
        lines.append(s)

    p("=" * 86)
    p("消融实验 v2：逐组件拆解（同一批语料 / 同一批样本 / 阈值 0.95）")
    p(f"语料 {len(notices)} 篇公告 / {len(chunks)} 块；样本：正 {len(POS)} 条 + 负 {len(NEG)} 条")
    p("排序指标四组可比；判定指标只有带 rerank 分数的 A / B 可比（C/D 量纲不同，标 —）")
    p("=" * 86)

    summary = []
    for name, use_vec, use_rerank, use_rw in configs:
        m = run_config(full, rw, use_vec, use_rerank, use_rw)
        summary.append((name, use_vec, use_rerank, use_rw, m))
        p(f"\n--- {name}（向量={'开' if use_vec else '关'} 精排={'开' if use_rerank else '关'} "
          f"改写={'开' if use_rw else '关'}）耗时 {m['elapsed']:.1f}s ---")
        p(f"  排序：Top-1 命中 {m['top1']}/{m['hit_total']} = {m['top1']/m['hit_total']:.1%}   "
          f"Top-5 命中 {m['top5']}/{m['hit_total']} = {m['top5']/m['hit_total']:.1%}   "
          f"MRR = {m['mrr']:.4f}")
        if m["has_conf"]:
            acc = (m["pos_pass"] + m["neg_reject"]) / (len(POS) + len(NEG))
            p(f"  判定：正通过 {m['pos_pass']}/{len(POS)} = {m['pos_pass']/len(POS):.1%}   "
              f"负拒答 {m['neg_reject']}/{len(NEG)} = {m['neg_reject']/len(NEG):.1%}   "
              f"总准确率 {acc:.1%}")
        else:
            p("  判定：—（该配置没有 rerank 分数，阈值 0.95 不适用）")

    p("\n" + "=" * 86)
    p("汇总表")
    p("=" * 86)
    p(f"{'配置':<10}{'向量':>4}{'精排':>4}{'改写':>4} | {'Top-1':>7}{'Top-5':>7}{'MRR':>8} | "
      f"{'正通过':>8}{'负拒答':>8}{'总准确率':>9}")
    for name, v, r, w, m in summary:
        hit_total = m["hit_total"]
        if m["has_conf"]:
            acc = f"{(m['pos_pass']+m['neg_reject'])/(len(POS)+len(NEG)):.1%}"
            judge = f"{m['pos_pass']}/{len(POS):<4}{m['neg_reject']}/{len(NEG):<4}{acc:>9}"
        else:
            judge = f"{'—':>8}{'—':>8}{'—':>9}"
        p(f"{name:<10}{'开' if v else '关':>4}{'开' if r else '关':>4}{'开' if w else '关':>4} | "
          f"{m['top1']/hit_total:>6.1%}{m['top5']/hit_total:>7.1%}{m['mrr']:>8.4f} | {judge}")

    p("\n注：A vs C 看精排贡献；A vs D 看向量贡献；A vs B 看 Query Rewrite 贡献。")
    p("=" * 86)

    txt = "\n".join(lines)
    OUT.write_text(txt, encoding="utf-8")
    print(f"\n结果写入 {OUT.name}")


if __name__ == "__main__":
    main()
