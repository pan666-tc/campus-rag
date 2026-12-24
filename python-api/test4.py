print("step 1")
import sys, json, os
print("step 2")
os.chdir(r"D:\campus-rag\python-api")
print("step 3 - chdir ok")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
print("step 4")
from core.chunker import StructureAwareChunker, FixedSizeChunker
print("step 5 - chunker imported")
notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("step 6 - data loaded:", len(notices))
