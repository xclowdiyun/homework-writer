"""发送给云端 OCR 之前的图像预处理：压平光照、压低纸张背面的透字。

背景：薄纸、强光下拍照时，纸背面的文字会以淡灰色“透”到正面，
云端 OCR 会把它和正面印刷体混在一起识别，出现 “ro dod aw sH” 这类乱码。
正面印刷字是最深的，背面透字明显更浅，所以：
1. 先用大范围背景估计把阴影、手影、光照不均除掉（纸面亮度归一为 1）；
2. 再做一次色阶：低于 low 的保持纯黑，高于 high 的变成纯白，
   背面透字落在 high 以上，被一起抹白，正面字迹基本不受影响。
只处理发送出去的副本，data/pages/ 里的 corrected.png 不会被修改。
"""

import cv2
import numpy as np

# 估计纸面亮度时先缩小到这个倍数，速度更快，结果也更平滑。
BACKGROUND_DOWNSCALE = 4


def estimate_background(gray):
    """估计每个位置的纸面亮度（去掉黑色文字后的底色）。"""
    height, width = gray.shape
    small = cv2.resize(
        gray,
        (max(1, width // BACKGROUND_DOWNSCALE), max(1, height // BACKGROUND_DOWNSCALE)),
        interpolation=cv2.INTER_AREA,
    )
    kernel_size = max(15, (max(small.shape) // 40) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    background = cv2.GaussianBlur(background, (0, 0), kernel_size / 3)
    return cv2.resize(background, (width, height), interpolation=cv2.INTER_LINEAR)


def clean_page(image, low, high):
    """返回处理后的灰度图：光照均匀，背面透字被抹白。"""
    if high <= low:
        raise ValueError("预处理参数不正确：HIGH 必须大于 LOW。")
    if image.ndim == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image
    background = estimate_background(gray).astype(np.float32)
    normalized = gray.astype(np.float32) / np.maximum(background, 1.0)
    levels = np.clip((normalized - low) / (high - low), 0.0, 1.0)
    return (levels * 255).astype(np.uint8)
