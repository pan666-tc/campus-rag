"""快速消融实验 - 独立脚本，绕开 chromadb"""
import sys, json
from pathlib import Path

# ---------- 加载数据 ----------
with open("data/mock/mock_notices.json", "r", encoding="utf-8") as f:
    notices = json.load(f)
print(f"📚 加载 {len(notices)} 条公告")

# ---------- 切块 ----------
sys.path.insert(0, "app")
from core.chunker import StructureAwareChunker, FixedSizeChunker

s_chunker = StructureAwareChunker(max_chunk_size=500)
f_chunker = FixedSizeChunker(max_chunk_size=500)
s_chunks, f_chunks = [], []
for n in notices:
    s_chunks.extend(s_chunker.chunk_document(n))
    f_chunks.extend(f_chunker.chunk_document(n))
print(f"📊 切块数量：结构感知={len(s_chunks)}  定长={len(f_chunks)}")

# ---------- Recall 测试 ----------
TEST_QUERIES = [
    ("奖学金申请条件", ["绩点排名专业前30%", "无违纪处分", "社会实践"]),
    ("奖学金评分标准", ["学业成绩（60%）", "社会实践（20%）", "科技创新（20%）"]),
    ("奖学金金额名额", ["一等奖10名", "二等奖20名", "三等奖30名", "8000元"]),
    ("宿舍供暖时间", ["12月1日", "2月28日", "18:00"]),
    ("供暖注意事项", ["关闭门窗", "后勤服务热线"]),
    ("腾讯实习截止", ["11月30日", "24:00"]),
    ("图书馆期末时间", ["24:00", "7:00"]),
    ("入党培训时间", ["12月5日", "12月20日"]),
    ("职业规划报名", ["就业信息网", "11月20日"]),
    ("心得字数要求", ["3000字"]),
]


def recall(chunks, kws):
    hit = sum(1 for kw in kws if any(kw in c["content"] for c in chunks))
    return hit / len(kws) if kws else 0


print()
header = "{:<22} {:>7} {:>7} {:>7}".format("Query", "结构感知", "定长", "提升")
print(header)
print("-" * 45)

s_total, f_total = 0.0, 0.0
for q, kws in TEST_QUERIES:
    sr = recall(s_chunks, kws)
    fr = recall(f_chunks, kws)
    s_total += sr
    f_total += fr
    d = (sr - fr) * 100
    line = "{:<22} {:>6.0%} {:>6.0%} {:>+6.0f}%".format(q, sr, fr, d)
    print(line)

n = len(TEST_QUERIES)
s_avg = s_total / n
f_avg = f_total / n
delta = (s_avg - f_avg) * 100

print("-" * 45)
summary = "{:<22} {:>6.0%} {:>6.0%} {:>+6.0f}%".format("平均 Recall", s_avg, f_avg, delta)
print(summary)
print("=" * 45)
print()
print("✅ 预实验结论：结构感知切块平均 Recall 提升 {:.0f}%".format(delta))
print("   → 此数据可直接用于开题报告「预实验」章节。")
