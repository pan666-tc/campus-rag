import os, sys, json
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from core.chunker import StructureAwareChunker, FixedSizeChunker
from index.pure_bm25 import PureBM25
d = json.load(open("data/mock/notices_20.json", "r", encoding="utf-8"))
sc = []; fc = []
s = StructureAwareChunker(500); f = FixedSizeChunker(500)
for n in d:
    sc.extend(s.chunk_document(n))
    fc.extend(f.chunk_document(n))
def ngram(t):
    t = t.replace("\n","").replace(" ","")
    return [t[i:i+2] for i in range(len(t)-1)] if len(t)>1 else [t]
st = [ngram(c["content"]) for c in sc]
bm1 = PureBM25(k1=1.5, b=0.75); bm1.fit(st)
qs = [n["title"].replace("关于","").replace("的通知","")+"是什么" for n in d[:5]]
for q in qs:
    scs = bm1.get_scores(ngram(q))
    rk = sorted(range(len(sc)), key=lambda i: scs[i], reverse=True)[:3]
    top = [(sc[i]["title"][:20], round(scs[i],2)) for i in rk]
    print("Q:", q[:15], "→", top)
print("ALL DONE")
