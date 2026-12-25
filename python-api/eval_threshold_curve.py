r"""阈值-准确率曲线实验

目的：
    拒答阈值 0.95 是"标定"出来的，但标定只报了一个点。论文里需要一张曲线，
    说明阈值从低到高时：正样本通过率↑、负样本误放行↓、总判定准确率怎么变，
    以及 0.95 为什么是拐点、两侧余量各有多少。

做法：
    走完整线上链路（Query Rewrite + 混合检索 + Rerank），对 35 条正样本、26 条负样本
    逐条算出置信度（top-1 rerank_score），然后扫描阈值 t，统计：
      - 正通过：正样本中 conf >= t 的数量（这些会被回答）
      - 负误放：负样本中 conf >= t 的数量（这些会被错误地回答 → 幻觉/误答）
      - 总准确率 = (正通过 + 负拒答) / 61
    另外找三个关键点：最优阈值、安全余量、以及 0.95 的处境。

用法：
    cd D:\campus-rag\python-api
    $env:HF_HUB_OFFLINE = "1"; $env:PYTHONIOENCODING = "utf-8"
    venv\Scripts\python.exe eval_threshold_curve.py
结果写入 eval_threshold_curve_result.txt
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
OUT = ROOT / "eval_threshold_curve_result.txt"

# 与 calibrate_threshold.py 的 v2 样本同一份（35 正 + 26 负）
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
    (True, "图书馆几点开门"),
    # 2026-12 扩展语料后，以下 5 条原负样本在语料里已有对应公告，改判为正
    (False, "学校食堂的营业时间"),
    (False, "图书馆预约座位的办法"),
    (False, "学校游泳池开放吗"),
    (False, "校车时刻表"),
    (True, "宿舍空调维修电话"),
]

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

    pos_scores, neg_scores = [], []
    t1 = time.time()
    for flag, q in POS:
        out = ret.retrieve_best(rw.rewrite(q)["candidates"], top_k=5)
        pos_scores.append((float(out.get("confidence") or 0.0), flag, q))
    for flag, q in NEG:
        out = ret.retrieve_best(rw.rewrite(q)["candidates"], top_k=5)
        neg_scores.append((float(out.get("confidence") or 0.0), flag, q))
    print(f"打分完成 {time.time()-t1:.1f}s", flush=True)

    ps = sorted(s for s, _, _ in pos_scores)
    ns = sorted(s for s, _, _ in neg_scores)
    npos, nneg = len(ps), len(ns)

    def stat(t):
        """返回 (正通过数, 负误放数, 总准确率)"""
        tp = sum(1 for s in ps if s >= t)
        fp = sum(1 for s in ns if s >= t)
        acc = (tp + (nneg - fp)) / (npos + nneg)
        return tp, fp, acc

    lines = []

    def p(s=""):
        print(s, flush=True)
        lines.append(s)

    p("=" * 78)
    p(f"阈值-准确率曲线（完整链路：改写 + 混合检索 + Rerank，{npos} 正 / {nneg} 负）")
    p("=" * 78)
    p(f"正样本分数 [{min(ps):.4f}, {max(ps):.4f}]  均值 {sum(ps)/npos:.4f}")
    p(f"负样本分数 [{min(ns):.4f}, {max(ns):.4f}]  均值 {sum(ns)/nneg:.4f}")
    p("")

    # 细网格扫描（低段稀疏看趋势，0.90 以上加密看拐点）
    p("--- 阈值扫描（0.90 以上加密） ---")
    p(f"{'阈值':>8}{'正通过':>8}{'负误放':>8}{'总准确率':>10}")
    for t in [0.50, 0.55, 0.60, 0.70, 0.80, 0.90, 0.92, 0.93, 0.94, 0.95,
              0.96, 0.97, 0.98, 0.9836, 0.985, 0.99]:
        tp, fp, acc = stat(t)
        mark = "  ←当前" if abs(t - 0.95) < 1e-9 else ""
        p(f"{t:>8.4f}{tp:>5}/{npos}{fp:>6}/{nneg}{acc:>10.1%}{mark}")

    # 关键阈值
    p("")
    p("--- 关键阈值 ---")
    best_t, best_acc = None, -1.0
    for t in sorted(set(ps + ns)):
        tp, fp, acc = stat(t)
        if acc > best_acc:
            best_acc, best_t = acc, t
    p(f"最优阈值（样本内准确率最高）= {best_t:.4f}  准确率 = {best_acc:.1%}")
    p(f"最高负样本 = {max(ns):.4f}（{next(q for s,_,q in neg_scores if s==max(ns))}）")
    p(f"最低正样本 = {min(ps):.4f}（{next(q for s,_,q in pos_scores if s==min(ps))}）")
    p(f"安全区间 = ({max(ns):.4f}, {min(ps):.4f})，宽度 {min(ps)-max(ns):.4f}")

    # 0.95 的余量
    margin_down = 0.95 - max(ns)
    margin_up = min(ps) - 0.95
    p(f"当前阈值 0.95：距最高负样本余量 {margin_down:.4f}，距最低正样本余量 {margin_up:.4f}")
    if margin_up > 0 and margin_down > 0:
        p(f"→ 0.95 落在安全区间内，两侧均有正余量，{npos+nneg}/{npos+nneg} 全对")
    else:
        p("→ 注意：0.95 不在安全区间内")

    # 拐点观察：哪几个负样本在什么阈值下被挡住
    p("")
    p("--- 负样本误放行随阈值变化（只看被误放的） ---")
    for t in [0.70, 0.80, 0.90, 0.95]:
        bad = sorted([(s, q) for s, _, q in neg_scores if s >= t], reverse=True)
        if not bad:
            p(f"阈值 {t:.2f}：无负样本被误放行")
        else:
            p(f"阈值 {t:.2f}：误放行 {len(bad)} 条")
            for s, q in bad:
                p(f"      {s:.4f}  {q}")

    p("")
    p("--- 正样本被误拒随阈值变化（只看被误拒的） ---")
    for t in [0.95, 0.98, 0.985, 0.99]:
        # 打印统一用 3 位小数，避免 0.98 与 0.985 在标签里显示成同一个数
        bad = sorted([(s, q) for s, _, q in pos_scores if s < t])
        if not bad:
            p(f"阈值 {t:.3f}：无正样本被误拒")
        else:
            p(f"阈值 {t:.3f}：误拒 {len(bad)} 条")
            for s, q in bad:
                p(f"      {s:.4f}  {q}")

    p("")
    p("=" * 78)

    txt = "\n".join(lines)
    OUT.write_text(txt, encoding="utf-8")
    print(f"\n结果写入 {OUT.name}")


if __name__ == "__main__":
    main()
