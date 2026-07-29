"""快速测试 PaddleOCR 新版 API"""
import os
os.environ["FLAGS_use_mkldnn"] = "0"
os.environ["MKLDNN_CACHE_CAPACITY"] = "0"

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from paddleocr import PaddleOCR

ocr = PaddleOCR(lang="ch", ocr_version="PP-OCRv4")

# 查看可用方法
print("=== PaddleOCR 实例方法 ===")
methods = [m for m in dir(ocr) if not m.startswith("_")]
for m in methods:
    print(f"  {m}")

print(f"\n=== 尝试 predict() ===")
test_img = r"data\screenshots\detect\round_20260707_155437\page_1.png"
try:
    result = ocr.predict(test_img)
    print(f"predict() 返回类型: {type(result)}")
    if result:
        # 看第一个元素的结构
        first = result[0] if isinstance(result, list) else result
        print(f"第一个元素类型: {type(first)}")
        if hasattr(first, '__iter__'):
            for i, item in enumerate(first):
                print(f"  item[{i}] 类型={type(item)}")
                if hasattr(item, 'keys'):
                    print(f"    keys={list(item.keys())}")
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    print(f"    内容={item[:2]}")
                else:
                    print(f"    内容={str(item)[:200]}")
                if i >= 3:
                    print("  ...")
                    break
except Exception as e:
    print(f"predict() 失败: {e}")

print(f"\n=== 尝试 ocr() 无参数 ===")
try:
    result2 = ocr.ocr(test_img)
    print(f"ocr() 返回类型: {type(result2)}")
    if result2 and result2[0]:
        print(f"result2[0] 长度: {len(result2[0])}")
        print(f"result2[0][0]: {result2[0][0]}")
except Exception as e:
    print(f"ocr() 失败: {e}")
