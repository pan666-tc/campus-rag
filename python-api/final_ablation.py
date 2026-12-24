print("start")
import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
from core.chunker import StructureAwareChunker, FixedSizeChunker
notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
print("chunks:", len(sc), len(fc))

def rec(chunks, kws):
    hit = 0
    for kw in kws:
        found = False
        for c in chunks:
            if kw in c["content"]:
                found = True
                break
        if found:
            hit += 1
    if len(kws) == 0:
        return 0.0
    return hit / len(kws)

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

print("{:<22} {:>7} {:>7} {:>7}".format("Query", "结构", "定长", "提升"))
print("-" * 47)

st = 0.0
ft = 0.0
for q, kws in queries:
    sr = rec(sc, kws)
    fr = rec(fc, kws)
    st += sr
    ft += fr
    d = (sr - fr) * 100
    print("{:<22} {:>6.0%} {:>6.0%} {:>+6.0f}%".format(q, sr, fr, d))

n = len(queries)
sa = st / n
fa = ft / n
delta = (sa - fa) * 100
print("-" * 47)
print("{:<22} {:>6.0%} {:>6.0%} {:>+6.0f}%".format("平均 Recall", sa, fa, delta))
print()
print("✅ 结构感知切块平均 Recall 提升 {:.0f}%".format(delta))
