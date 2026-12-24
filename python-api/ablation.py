import sys, json, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.getcwd(), "app"))

from core.chunker import StructureAwareChunker, FixedSizeChunker

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))

print("公告数:", len(notices))
print("结构感知块:", len(sc), "定长块:", len(fc))

queries = [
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

def rec(chunks, kws):
    hit = sum(1 for kw in kws if any(kw in c["content"] for c in chunks))
    return hit / len(kws) if kws else 0

for q, kws in queries:
    sr = rec(sc, kws); fr = rec(fc, kws); d = (sr - fr) * 100
    print("{:<20} S={:.0%} F={:.0%} D={:+.0f}%".format(q, sr, fr, d))

st = sum(rec(sc, k) for _, k in queries) / len(queries)
ft = sum(rec(fc, k) for _, k in queries) / len(queries)
print("---")
print("平均 S={:.0%} F={:.0%} 提升={:+.0f}%".format(st, ft, (st-ft)*100))
