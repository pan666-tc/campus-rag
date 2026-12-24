import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
from core.chunker import StructureAwareChunker
print("A: SA imported")

from core.chunker import FixedSizeChunker
print("B: FS imported")

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("C: loaded", len(notices))

s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    r1 = s.chunk_document(n)
    r2 = f.chunk_document(n)
    print("D: chunked", n["doc_id"], "-> S:", len(r1), "F:", len(r2))
    sc.extend(r1)
    fc.extend(r2)
print("E: total S:", len(sc), "F:", len(fc))

print("F: saving...")
json.dump({"sc": sc, "fc": fc}, open("chunks.json", "w", encoding="utf-8"), ensure_ascii=False)
print("G: saved!")
