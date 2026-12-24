print("test str.contains...")
import time
texts = ["这是一条很长的关于奖学金申请条件的公告，绩点排名专业前30%才能申请"] * 1000
kws = ["绩点排名专业前30%", "无违纪处分", "社会实践"]
t0 = time.time()
for kw in kws:
    for t in texts:
        if kw in t:
            pass
t1 = time.time()
print("1000*3 checks in {:.3f}s".format(t1 - t0))
print("ok")
