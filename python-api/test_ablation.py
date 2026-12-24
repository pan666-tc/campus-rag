import sys, json, os
print("1. imports ok")

os.chdir(os.path.dirname(os.path.abspath(__file__)))
print("2. chdir ok:", os.getcwd())

sys.path.insert(0, os.path.join(os.getcwd(), "app"))
print("3. sys.path ok")

from core.chunker import StructureAwareChunker, FixedSizeChunker
print("4. chunker import ok")

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("5. data loaded:", len(notices))

s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
print("6. chunking done:", len(sc), len(fc))
