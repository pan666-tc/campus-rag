print("=== START ===")
import sys, json, os
os.chdir(r"D:\campus-rag\python-api")
sys.path.insert(0, r"D:\campus-rag\python-api\app")
print("A. imports done")

from core.chunker import StructureAwareChunker, FixedSizeChunker
print("B. chunker imported")

notices = json.load(open("data/mock/mock_notices.json", "r", encoding="utf-8"))
print("C. loaded", len(notices), "notices")

s = StructureAwareChunker(500)
f = FixedSizeChunker(500)
sc, fc = [], []
print("D. chunkers instantiated, starting chunk loop...")

for n in notices:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
print("E. chunking done:", len(sc), len(fc))

def rec(chunks, kws):
    hit = 0
    for kw in kws:
        for c in chunks:
            if kw in c["content"]:
                hit += 1
                break
    return hit / len(kws) if kws else 0
print("F. rec defined")

queries = [
    ("奖学金申请条件", ["绩点排名专业前30%", "无违纪处分", "社会实践"]),
    ("奖学金评分标准", ["学业成绩（60%）", "社会实践（20%）", "科技创新（20%）"]),
]
print("G. queries defined, len =", len(queries))

print("\nH. start query loop:")
for i, (q, kws) in enumerate(queries):
    sr = rec(sc, kws); fr = rec(fc, kws); d = (sr - fr) * 100
    print("  [{}] {} | S={:.0%} F={:.0%} D={:+.0f}%".format(i, q, sr, fr, d))

print("=== DONE ===")
