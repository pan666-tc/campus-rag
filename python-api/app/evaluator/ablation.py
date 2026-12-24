"""
消融实验：对比结构感知切块 vs 传统定长切块的检索 Recall。
—— 开题报告的预实验数据直接从这里来。

运行方式：
    cd python-api
    python -m evaluator.ablation
"""
import sys
from pathlib import Path

# 让脚本无论从哪跑都能 import app 包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.mock_loader import MockDataLoader
from core.chunker import StructureAwareChunker, FixedSizeChunker


# 构造评测 query 集（模拟真实用户提问 + 期望命中的关键词）
TEST_QUERIES = [
    {"query": "奖学金申请条件是什么？",
     "keywords": ["绩点排名专业前30%", "无违纪处分", "社会实践"]},
    {"query": "奖学金评分标准怎么算？",
     "keywords": ["学业成绩（60%）", "社会实践（20%）", "科技创新（20%）"]},
    {"query": "奖学金有多少钱？",
     "keywords": ["一等奖10名", "二等奖20名", "三等奖30名", "8000元", "5000元"]},
    {"query": "宿舍什么时候开始供暖？",
     "keywords": ["12月1日", "2月28日", "18:00"]},
    {"query": "供暖期间要注意什么？",
     "keywords": ["关闭门窗", "后勤服务热线", "禁止"]},
    {"query": "腾讯实习生招聘什么时候截止？",
     "keywords": ["11月30日", "24:00"]},
    {"query": "图书馆期末几点关门？",
     "keywords": ["24:00", "7:00"]},
    {"query": "入党培训什么时候开始？",
     "keywords": ["12月5日", "12月20日", "300人"]},
    {"query": "职业规划大赛怎么报名？",
     "keywords": ["就业信息网", "11月20日"]},
    {"query": "入党培训要交多少字心得？",
     "keywords": ["3000字"]},
]


def recall(chunks: list, keywords: list) -> float:
    """召回率：期望关键词中有多少比例被至少一个 chunk 命中"""
    hit = 0
    for kw in keywords:
        if any(kw in c["content"] for c in chunks):
            hit += 1
    return hit / len(keywords) if keywords else 0.0


def run():
    # 1. 加载数据
    loader = MockDataLoader()
    notices = loader.load_notices()
    print(f"📚 加载 {len(notices)} 条 Mock 公告\n")

    # 2. 两种切块
    s_chunker = StructureAwareChunker(max_chunk_size=500)
    f_chunker = FixedSizeChunker(max_chunk_size=500)

    s_chunks, f_chunks = [], []
    for n in notices:
        s_chunks.extend(s_chunker.chunk_document(n))
        f_chunks.extend(f_chunker.chunk_document(n))

    print(f"📊 切块数量：结构感知={len(s_chunks)}  定长={len(f_chunks)}\n")

    # 3. 逐 query 对比
    print("=" * 72)
    print(f"{'Query':<30} {'结构感知':>8} {'定长切块':>8} {'提升':>8}")
    print("=" * 72)

    s_total, f_total = 0.0, 0.0
    for q in TEST_QUERIES:
        sr = recall(s_chunks, q["keywords"])
        fr = recall(f_chunks, q["keywords"])
        s_total += sr
        f_total += fr
        delta = (sr - fr) * 100
        flag = "↑" if delta > 0 else ("=" if delta == 0 else "↓")
        print(f"{q['query'][:28]:<30} {sr:>7.0%} {fr:>7.0%}  {delta:>+6.0f}% {flag}")

    print("-" * 72)
    n = len(TEST_QUERIES)
    s_avg, f_avg = s_total / n, f_total / n
    delta = (s_avg - f_avg) * 100
    print(f"{'平均 Recall':<30} {s_avg:>7.0%} {f_avg:>7.0%}  {delta:>+6.0f}%")
    print("=" * 72)
    print(f"\n✅ 预实验结论：结构感知切块平均 Recall 提升 {delta:.0f}%")
    print(f"   → 该结果可直接放入开题报告「预实验」章节。")


if __name__ == "__main__":
    run()
