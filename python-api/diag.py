"""诊断：找出是哪篇公告/哪个附件爆内存"""
import json, os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))

d = json.load(open("data/mock/notices_20.json", "r", encoding="utf-8"))
print("共", len(d), "篇\n")

all_texts = []
for i, n in enumerate(d):
    body_len = len(n.get("body", ""))
    att_lens = []
    for att in n.get("attachments", []):
        al = len(att.get("text", ""))
        att_lens.append((att.get("file_name", "?"), al))
    total = body_len + sum(a[1] for a in att_lens)
    all_texts.append((total, i, n["title"][:25], body_len, att_lens))
    print("#{}  总计={}字 | 正文={} | 附件={}  {}".format(i, total, body_len, len(att_lens), n["title"][:25]))
    for aname, alen in att_lens:
        if alen > 1000:
            print("  ⚠️ 大附件! {}={}字".format(aname, alen))

all_texts.sort(reverse=True)
print("\nTOP5 最长公告:")
for t, i, title, bl, als in all_texts[:5]:
    print("  #{} total={}  {}".format(i, t, title))

# 估算切块后内存占用
total_len = sum(t for t, *_ in all_texts)
est_blocks = total_len // 500 * 2  # 结构切块 + 定长切块
print("\n总字符: {}  估算切块总数: {}".format(total_len, est_blocks))
print("预估内存(块数×字典~300B): ~{} MB".format(est_blocks * 300 // 1024 // 1024))
