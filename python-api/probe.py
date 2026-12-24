import os, sys
print("1. cwd =", os.getcwd())
print("2. sys.path[0] =", sys.path[0])

os.chdir(os.path.dirname(os.path.abspath(__file__)))
print("3. chdir done, cwd =", os.getcwd())

jieba_ok = False
try:
    import jieba
    jieba_ok = True
    print("4. jieba import OK:", jieba.__version__)
except Exception as e:
    print("4. jieba import FAIL:", e)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
print("5. sys.path after insert:", sys.path[:3])

try:
    import jieba
    print("6. jieba still OK:", jieba.__version__)
except Exception as e:
    print("6. jieba now FAIL:", e)
