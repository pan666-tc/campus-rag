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

print("testing recall now...")
kws = ["绩点排名专业前30%", "无违纪处分", "社会实践"]
hits = [sum(1 for kw in kws if any(kw in c["content"] for c in chunks)) / len(kws) for chunks in (sc, fc)]
print("query1 S={:.0%} F={:.0%}".format(hits[0], hits[1]))

kws2 = ["12月1日", "2月28日", "18:00"]
hits2 = [sum(1 for kw in kws2 if any(kw in c["content"] for c in chunks)) / len(kws2) for chunks in (sc, fc)]
print("query2 S={:.0%} F={:.0%}".format(hits2[0], hits2[1]))
print("done!")
