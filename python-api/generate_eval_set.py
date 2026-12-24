"""
从仿真公文通数据集中反向构造问答对（评测集）。

用法：
    python generate_eval_set.py
    # 依赖先生成 data/mock/notices_50.json（或手动准备）

输出：data/mock/eval_set.json（50 组问答对，可直接用于 RAG 评测）
"""
import json
import sys
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NOTICES_PATH = ROOT / "data" / "mock" / "notices_50.json"
OUTPUT_PATH = ROOT / "data" / "mock" / "eval_set.json"


# ===== 规则化生成 query 的模板（不依赖 LLM 也行） =====
def extract_key_info(notice: dict) -> dict:
    """从一篇公告里提取可用于构造 query 的关键信息"""
    text = notice["body"]
    att_texts = [a["text"] for a in notice.get("attachments", [])]
    all_text = text + "\n".join(att_texts)

    info = {
        "doc_id": notice["doc_id"],
        "title": notice["title"],
        "publisher": notice["publisher"],
        "publish_time": notice["publish_time"],
        "has_attachment": len(notice.get("attachments", [])) > 0,
        "attachment_names": [a["file_name"] for a in notice.get("attachments", [])],
    }

    # 提取日期
    dates = re.findall(r"20\d{2}[-年]\d{1,2}[-月]\d{1,2}[日]?", all_text)
    info["dates"] = dates[:3]  # 取前 3 个

    # 提取关键数字（名额、奖金等）
    numbers = re.findall(r"(\d+)(名|元|人|个)", all_text)
    info["numbers"] = [n[0] + n[1] for n in numbers[:5]]

    # 提取截止时间
    deadline = re.search(r"截止(?:时间|日期)?[：:]?\s*(20\d{2}[-年]\d{1,2}[-月]\d{1,2}[日]?)", all_text)
    info["deadline"] = deadline.group(1) if deadline else None

    return info


def build_query_variants(info: dict) -> list:
    """根据提取的关键信息，用模板构造多个 query"""
    queries = []
    title_kw = info["title"].replace("关于", "").replace("的通知", "").strip()[:15]

    # 1. 最基础：标题直问
    queries.append({
        "query": title_kw + "是什么？",
        "expected_answer_source": "body",
        "type": "direct",
        "hallucination_risk": False,
    })

    # 2. 时间类 query
    if info["deadline"]:
        queries.append({
            "query": title_kw + "截止什么时候？",
            "expected_answer_source": "body_or_attachment",
            "type": "temporal",
            "hallucination_risk": False,
        })

    if info["dates"]:
        queries.append({
            "query": title_kw + "时间安排？",
            "expected_answer_source": "body",
            "type": "temporal",
            "hallucination_risk": False,
        })

    # 3. 名额/奖金类 query（容易需要附件）
    if info["numbers"] and info["has_attachment"]:
        queries.append({
            "query": title_kw + "有多少名额？奖金多少？",
            "expected_answer_source": "attachment",
            "type": "detail",
            "hallucination_risk": False,
        })

    # 4. 条件/要求类
    queries.append({
        "query": title_kw + "的申请条件是什么？",
        "expected_answer_source": "body_or_attachment",
        "type": "condition",
        "hallucination_risk": False,
    })

    return queries


def build_negative_queries(all_notices: list) -> list:
    """构造负样本：应该被拒答的 query"""
    negatives = [
        {
            "query": "计软学院附近哪家奶茶最好喝？",
            "expected_answer_source": "none",
            "type": "out_of_scope",
            "hallucination_risk": True,
        },
        {
            "query": "深圳大学2026年校长是谁？",
            "expected_answer_source": "none",
            "type": "out_of_scope",
            "hallucination_risk": True,
        },
        {
            "query": "怎么申请去国外交换？",
            "expected_answer_source": "none",
            "type": "out_of_scope",
            "hallucination_risk": True,
        },
        {
            "query": "学校附近有没有健身房？",
            "expected_answer_source": "none",
            "type": "out_of_scope",
            "hallucination_risk": True,
        },
        {
            "query": "计软学院老师工资多少？",
            "expected_answer_source": "none",
            "type": "out_of_scope",
            "hallucination_risk": True,
        },
    ]
    return negatives


def build_multi_turn_pairs() -> list:
    """构造多轮依赖 query（上下文关联）"""
    return [
        {
            "history": ["奖学金申请条件是什么？"],
            "query": "那评分标准呢？",
            "expected_answer_source": "attachment",
            "type": "multi_turn",
            "hallucination_risk": False,
        },
        {
            "history": ["推免什么时候截止？"],
            "query": "需要准备什么材料？",
            "expected_answer_source": "body",
            "type": "multi_turn",
            "hallucination_risk": False,
        },
        {
            "history": ["奖学金金额多少？"],
            "query": "名额怎么分配的？",
            "expected_answer_source": "attachment",
            "type": "multi_turn",
            "hallucination_risk": False,
        },
    ]


def build_trap_queries() -> list:
    """陷阱 query：测试时间过滤、附件检索断层等"""
    return [
        {
            "query": "2026年推免工作什么时候开始？",
            "expected_answer_source": "none_or_2026_old_doc",
            "type": "trap_time_filter",
            "hallucination_risk": False,
            "note": "数据里可能同时有 2026 旧文件和 2027 新文件，LLM 要能过滤",
        },
        {
            "query": "今年推免名额多少？",
            "expected_answer_source": "2027_new_doc_attachment",
            "type": "trap_attachment",
            "hallucination_risk": False,
            "note": "正文可能说「名额见附件」，LLM 必须检索附件",
        },
        {
            "query": "院长奖学金有多少钱？",
            "expected_answer_source": "attachment",
            "type": "trap_attachment",
            "hallucination_risk": False,
            "note": "正文中说「金额见附件」，测试跨正文+附件检索",
        },
    ]


def main():
    if not NOTICES_PATH.exists():
        print(f"❌ 找不到 {NOTICES_PATH}")
        print("   请先运行 python generate_dataset.py 生成 50 篇公文")
        print("   或手动准备 notices_50.json")
        return

    with open(NOTICES_PATH, "r", encoding="utf-8") as f:
        notices = json.load(f)
    print(f"📚 加载 {len(notices)} 篇仿真公告")

    eval_set = []

    # 1. 每篇公告生成 3-5 个正样本
    for n in notices:
        info = extract_key_info(n)
        for q in build_query_variants(info):
            eval_set.append(q)

    print(f"   ✅ 正样本：{len(eval_set)} 个")

    # 2. 加负样本（should reject）
    neg = build_negative_queries(notices)
    eval_set.extend(neg)
    print(f"   ✅ 负样本：{len(neg)} 个")

    # 3. 加多轮依赖
    multi = build_multi_turn_pairs()
    eval_set.extend(multi)
    print(f"   ✅ 多轮依赖：{len(multi)} 个")

    # 4. 加陷阱 query
    trap = build_trap_queries()
    eval_set.extend(trap)
    print(f"   ✅ 陷阱 query：{len(trap)} 个")

    # 保存
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(eval_set, f, ensure_ascii=False, indent=2)

    print(f"\n🎉 完成！共 {len(eval_set)} 组问答对 → {OUTPUT_PATH}")

    # 统计
    from collections import Counter
    type_cnt = Counter(q["type"] for q in eval_set)
    risk_cnt = Counter(q["hallucination_risk"] for q in eval_set)
    print(f"\n📊 类型分布：{dict(type_cnt)}")
    print(f"📊 标签分布：hallucination_risk=True:{risk_cnt.get(True,0)}  False:{risk_cnt.get(False,0)}")


if __name__ == "__main__":
    main()
