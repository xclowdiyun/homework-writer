"""使用 OpenCV 检测纸张四角，并生成正对照相的校正图片。"""

import cv2
import numpy as np


def read_image(image_path):
    """读取图片，读取失败时给出清晰提示。"""
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("无法读取这张图片，请重新上传有效图片。")
    return image


def order_points(points):
    """把四个点统一排列为左上、右上、右下、左下。"""
    array = np.asarray(points, dtype=np.float32)
    if array.shape != (4, 2) or not np.isfinite(array).all():
        raise ValueError("四角坐标格式不正确。")

    sums = array.sum(axis=1)
    differences = np.diff(array, axis=1).ravel()
    ordered = np.array(
        [
            array[np.argmin(sums)],
            array[np.argmin(differences)],
            array[np.argmax(sums)],
            array[np.argmax(differences)],
        ],
        dtype=np.float32,
    )
    return ordered


def detect_paper_points(image_path):
    """寻找最大的四边形纸张轮廓，失败时生成可手动调整的页面边框。"""
    image = read_image(image_path)
    image_height, image_width = image.shape[:2]
    scale = min(1.0, 1000 / max(image_width, image_height))
    small = cv2.resize(
        image,
        (int(image_width * scale), int(image_height * scale)),
        interpolation=cv2.INTER_AREA,
    )

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, np.ones((5, 5), dtype=np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    minimum_area = small.shape[0] * small.shape[1] * 0.15
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:10]:
        if cv2.contourArea(contour) < minimum_area:
            continue
        perimeter = cv2.arcLength(contour, True)
        approximation = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approximation) == 4:
            points = approximation.reshape(4, 2).astype(np.float32) / scale
            ordered = order_points(points)
            return ordered.tolist(), True, image_width, image_height

    # 没找到可靠轮廓时不假装识别成功，给出贴近原图边缘的四个可调点。
    margin_x = max(2, round(image_width * 0.02))
    margin_y = max(2, round(image_height * 0.02))
    fallback = [
        [margin_x, margin_y],
        [image_width - 1 - margin_x, margin_y],
        [image_width - 1 - margin_x, image_height - 1 - margin_y],
        [margin_x, image_height - 1 - margin_y],
    ]
    return fallback, False, image_width, image_height


def warp_image(image_path, output_path, points):
    """按照用户确认的四角进行透视变换，并以 PNG 保存校正图。"""
    image = read_image(image_path)
    image_height, image_width = image.shape[:2]
    ordered = order_points(points)

    for x, y in ordered:
        if not (0 <= x < image_width and 0 <= y < image_height):
            raise ValueError("四角坐标超出图片范围，请重新调整。")

    top_left, top_right, bottom_right, bottom_left = ordered
    output_width = round(
        max(np.linalg.norm(bottom_right - bottom_left), np.linalg.norm(top_right - top_left))
    )
    output_height = round(
        max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    )
    if output_width < 10 or output_height < 10:
        raise ValueError("选框太小，请重新拖动四个角。")

    destination = np.array(
        [
            [0, 0],
            [output_width - 1, 0],
            [output_width - 1, output_height - 1],
            [0, output_height - 1],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(ordered, destination)
    corrected = cv2.warpPerspective(
        image,
        matrix,
        (output_width, output_height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    success = cv2.imwrite(
        str(output_path),
        corrected,
        [cv2.IMWRITE_PNG_COMPRESSION, 3],
    )
    if not success:
        raise ValueError("校正图片保存失败，请重试。")
    return output_width, output_height


def get_image_size(image_path):
    """返回图片的像素宽度和高度。"""
    image = read_image(image_path)
    image_height, image_width = image.shape[:2]
    return image_width, image_height
