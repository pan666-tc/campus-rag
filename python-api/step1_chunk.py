import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, os.path.join(os.getcwd(), "app"))
from core.chunker import StructureAwareChunker, FixedSizeChunker

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))

json.dump({"sc": sc, "fc": fc}, open("chunks.json", "w", encoding="utf-8"), ensure_ascii=False)
print("saved sc={} fc={} to chunks.json".format(len(sc), len(fc)))
