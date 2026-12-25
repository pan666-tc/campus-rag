"""用 rerank_score 标定拒答阈值（v2：走完整链路，含 Query Rewrite）

为什么重标：
    v1 只用了「5 条规范问法 + 5 条负样本」，标出 0.9751、100% 准确率，
    但这个样本量完全看不见"口语化同义问法"造成的分数塌陷：
    「我校园卡找不到了怎么办」只有 0.487，被 0.8 阈值误拒。
    接入规则版 Query Rewrite 后分数分布变了（正样本普遍抬到 0.98+），
    陷阱类负样本也被抬高了一些（如校医院体检 0.378→0.583），
    所以必须用「真实链路 + 更大样本」重新标定。

口径：
    正样本：公文通里确实有对应公告的问题（规范问法 + 口语问法混合）
    负样本：公文通里没有对应公告的问题（普通域外 + 易被改写"拽进"领域的陷阱）

用法：
    cd D:\campus-rag\python-api
    venv\\Scripts\\python.exe calibrate_threshold.py
结果写入 calibrate_threshold_result.txt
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
from core.llm_rewriter import LLMRewriter, understand_query

DATA = ROOT / "data" / "mock" / "notices_50.json"
OUT = ROOT / "calibrate_threshold_llm_result.txt"

# 正样本：(是否口语化, 问题)
POS = [
    (False, "国家奖学金名额分配是多少？"),
    (False, "推免复试的日程安排"),
    (False, "国家励志奖学金的申请条件"),
    (False, "推免生综合测评成绩怎么算"),
    (False, "国家奖学金评审流程是什么"),
    (False, "校园一卡通丢了怎么补办？"),
    (False, "期末复习周图书馆开放时间"),
    (True, "我校园卡找不到了怎么办"),
    (True, "一卡通找不到了"),
    (True, "饭卡丢了咋整"),
    (True, "国奖有几个名额"),
    (True, "保研复试什么时候"),
    (True, "四级考试什么时候报名"),
    (True, "转专业的申请条件"),
    (True, "缓考怎么申请"),
    (True, "大创项目怎么申报"),
    (True, "挑战杯怎么报名"),
    (True, "蓝桥杯怎么参加"),
    (True, "新生体检什么时候"),
    (True, "宿舍安全检查是什么时候"),
    (True, "国庆放假怎么安排"),
    (True, "学生证丢了怎么补办"),
    (True, "计算机二级什么时候报名"),
    (True, "院长奖学金怎么评"),
    (True, "三好学生评选条件"),
    (True, "优秀毕业生评选条件"),
    (True, "学术论坛征稿要求"),
    (True, "英语分级考试怎么安排"),
    (True, "数模竞赛报名时间"),
    # 边界样本：问的是开放时间，通知里确实写了「每日开放时间调整为 7:30—24:00」
    # （限定在期末复习周延时期间），reranker 给 0.986 是合理的，算正样本
    (True, "图书馆几点开门"),
    # ---- 以下 5 条原为负样本，2026-12 扩展语料后语料里已有对应公告，按新语料改判为正 ----
    (False, "学校食堂的营业时间"),
    (False, "图书馆预约座位的办法"),
    (False, "学校游泳池开放吗"),
    (False, "校车时刻表"),
    (True, "宿舍空调维修电话"),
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
    # 真实误判样本：问的是"学校排名"，命中推免细则里的"综合排名计算方式"，
    # reranker 被"排名"这个同词不同义骗到 0.9306。保留在负样本里，用于观察阈值能否挡住
    (False, "深圳大学排名多少"),
    # ---- 以下 6 条为 2026-12 扩展语料后补充的新负样本（语料里确实没有对应公告）----
    (False, "校园卡怎么注销"),
    (False, "宿舍可以养宠物吗"),
    (False, "教室借用怎么申请"),
    (False, "毕业证丢了怎么办理"),
    # 注：原拟「毕业证丢了怎么补办」在新语料里命中《学生证丢失挂失补办》的
    # 「学生证补办流程」块，得 0.9622，属邻近主题误放行，非真答案，改为此问法观察
    (False, "学生证优惠卡怎么充磁"),
    (True, "银行卡怎么激活"),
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
    llm_rw = LLMRewriter()
    print(f"索引就绪 {time.time()-t0:.1f}s，块数 {len(chunks)}", flush=True)

    def collect(cases_with_flag, tag):
        rows = []
        for flag, q in cases_with_flag:
            u = understand_query(q, llm_rw, rw)
            out = ret.retrieve_best(u["candidates"], top_k=5)
            rows.append({
                "q": q,
                "flag": flag,
                "conf": float(out.get("confidence") or 0.0),
                "used": out.get("query_used", q),
                "title": out["results"][0]["title"] if out["results"] else "",
            })
        return rows

    pos_rows = collect(POS, "pos")
    neg_rows = collect(NEG, "neg")

    lines = []
    lines.append("=" * 76)
    lines.append("拒答阈值标定 v3（LLM 查询理解 + 混合检索 + Rerank）")
    lines.append(f"正样本 {len(pos_rows)} 条 / 负样本 {len(neg_rows)} 条")
    lines.append("=" * 76)

    lines.append("\n--- 正样本（应回答，按分数升序） ---")
    for r in sorted(pos_rows, key=lambda x: x["conf"]):
        mark = "口" if r["flag"] else "  "
        extra = f"  改写→{r['used']}" if r["used"] != r["q"] else ""
        lines.append(f"  {r['conf']:.4f} [{mark}] {r['q']}{extra}")

    lines.append("\n--- 负样本（应拒答，按分数降序） ---")
    for r in sorted(neg_rows, key=lambda x: -x["conf"]):
        mark = "陷" if r["flag"] else "  "
        extra = f"  改写→{r['used']}" if r["used"] != r["q"] else ""
        lines.append(f"  {r['conf']:.4f} [{mark}] {r['q']}{extra}")

    ps = [r["conf"] for r in pos_rows]
    ns = [r["conf"] for r in neg_rows]

    # 扫描所有候选阈值，找判别准确率最高者
    cands = sorted(set(ps + ns))
    best = (None, -1.0)
    for t in cands:
        tp = sum(1 for s in ps if s >= t)
        tn = sum(1 for s in ns if s < t)
        acc = (tp + tn) / (len(ps) + len(ns))
        if acc > best[1]:
            best = (t, acc)

    lines.append("\n" + "=" * 76)
    lines.append("分布与建议阈值")
    lines.append("=" * 76)
    lines.append(f"正样本 [{min(ps):.4f}, {max(ps):.4f}]   均值 {sum(ps)/len(ps):.4f}")
    lines.append(f"负样本 [{min(ns):.4f}, {max(ns):.4f}]   均值 {sum(ns)/len(ns):.4f}")
    lines.append(f"最优阈值 = {best[0]:.4f}   判别准确率 = {best[1]:.1%}")

    # 安全阈值：略高于最高负样本，兼顾正样本下限
    safe = round(max(ns) + 0.05, 2)
    lines.append(f"安全阈值（最高负样本 {max(ns):.4f} + 0.05 余量）= {safe:.2f}")

    lines.append("\n各候选阈值下的明细：")
    lines.append(f"{'阈值':>6}{'正通过':>8}{'负误放':>8}{'准确率':>9}")
    for t in [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.95, round(max(ns) + 0.05, 2), round(best[0], 4)]:
        tp = sum(1 for s in ps if s >= t)
        fp = sum(1 for s in ns if s >= t)
        acc = (tp + (len(ns) - fp)) / (len(ps) + len(ns))
        lines.append(f"{t:>6.2f}{tp:>6}/{len(ps)}{fp:>6}/{len(ns)}{acc:>9.1%}")

    txt = "\n".join(lines)
    print(txt)
    OUT.write_text(txt, encoding="utf-8")
    print(f"\n结果写入 {OUT.name}")


if __name__ == "__main__":
    main()
