print("start")
import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
from core.chunker import StructureAwareChunker
notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("loaded", len(notices))
s = StructureAwareChunker(500)
sc = []
for n in notices:
    r = s.chunk_document(n)
    print(" chunked", n["doc_id"], "->", len(r), "blocks")
    sc.extend(r)
print("total:", len(sc))
print("done")
