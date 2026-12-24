print("start t1")
import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
from core.chunker import StructureAwareChunker, FixedSizeChunker
print("imports ok")

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("loaded:", len(notices))

s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
print("chunk done:", len(sc), len(fc))

# 最简 recall - 完全内联，不用函数
print("testing recall inline...")
kws = ["绩点排名专业前30%", "无违纪处分", "社会实践"]
hit_s = 0
for kw in kws:
    for c in sc:
        if kw in c["content"]:
            hit_s += 1
            break
recall_s = hit_s / len(kws)

hit_f = 0
for kw in kws:
    for c in fc:
        if kw in c["content"]:
            hit_f += 1
            break
recall_f = hit_f / len(kws)

print("query1: S={:.0%} F={:.0%}".format(recall_s, recall_f))
print("DONE")
