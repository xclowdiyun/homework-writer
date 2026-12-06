"""题目识别与写字区划分：把 OCR 行整理成题目和可填写区域。"""

import re

import cv2
import numpy as np

from app.core.config import MAX_ANSWER_BOX_RATIO
from app.services.picture_flag import has_picture

# 常见题号：1、 1. 1) （1） 一、
QUESTION_PATTERNS = [
    re.compile(r"^(\d{1,2})\s*[、.．]\s*"),
    re.compile(r"^(\d{1,2})\s*[)）]\s*"),
    re.compile(r"^[（]\s*(\d{1,2})\s*[）]\s*"),
    re.compile(r"^([一二三四五六七八九十]{1,3})\s*[、.．]\s*"),
]
OPTION_PATTERN = re.compile(r"^[A-DＡ-Ｄ]\s*[、.．)）]\s*")
BRACKET_PATTERN = re.compile(r"（\s*）")
BLANK_PATTERN = re.compile(r"[_＿]{2,}")
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")


def is_question_start(text):
    """判断一行文字是否是新题目的开头。"""
    stripped = text.strip()
    if not stripped or OPTION_PATTERN.match(stripped):
        return False

    for pattern in QUESTION_PATTERNS:
        match = pattern.match(stripped)
        if not match:
            continue
        # 排除 3.14、2024 年这类数字，避免误判成题号。
        rest = stripped[match.end():].lstrip()
        if rest and rest[0].isdigit():
            return False
        return True
    return False


def char_width(character):
    """估算字符宽度，中文字符按 1 计，英文数字按 0.55 计。"""
    return 1.0 if CJK_PATTERN.match(character) else 0.55


def union_box(boxes):
    """合并多个 [x1, y1, x2, y2] 框。"""
    usable = [box for box in boxes if box]
    if not usable:
        return None
    return [
        min(box[0] for box in usable),
        min(box[1] for box in usable),
        max(box[2] for box in usable),
        max(box[3] for box in usable),
    ]


def box_to_dict(box):
    """把 [x1, y1, x2, y2] 转为统一的前端坐标结构。"""
    x1, y1, x2, y2 = box
    return {
        "x": round(float(x1), 2),
        "y": round(float(y1), 2),
        "width": round(float(x2 - x1), 2),
        "height": round(float(y2 - y1), 2),
    }


def group_rows(lines):
    """把同一水平线上的 OCR 行合并，避免一道题被拆成多段。"""
    ordered = sorted(lines, key=lambda line: (line["box"][1], line["box"][0]))
    rows = []

    for line in ordered:
        height = line["box"][3] - line["box"][1]
        center = (line["box"][1] + line["box"][3]) / 2
        target = None
        for row in reversed(rows):
            row_height = row["box"][3] - row["box"][1]
            row_center = (row["box"][1] + row["box"][3]) / 2
            if abs(center - row_center) <= max(height, row_height) * 0.6:
                target = row
                break

        if target is None:
            rows.append(
                {
                    "text": line["text"],
                    "box": list(line["box"]),
                    "segments": [(0, len(line["text"]), list(line["box"]))],
                }
            )
            continue

        separator = "" if CJK_PATTERN.match(line["text"][:1]) and CJK_PATTERN.match(target["text"][-1:]) else " "
        start = len(target["text"]) + len(separator)
        target["text"] = f"{target['text']}{separator}{line['text']}"
        target["segments"].append((start, start + len(line["text"]), list(line["box"])))
        target["box"] = union_box([target["box"], line["box"]])

    return sorted(rows, key=lambda row: row["box"][1])


def x_at(row, index):
    """按字符序号估算横坐标，用于定位括号和空格线。"""
    for start, end, box in row["segments"]:
        if start <= index <= end:
            text_part = row["text"][start:end]
            total = sum(char_width(character) for character in text_part) or 1.0
            offset = sum(char_width(character) for character in text_part[: index - start])
            return box[0] + (box[2] - box[0]) * offset / total
    return row["box"][0]


def find_underlines(image, box):
    """在题目区域内检测水平长线，辅助识别没有下划线的填空。"""
    x1, y1, x2, y2 = [int(round(value)) for value in box]
    height, width = image.shape[:2]
    x1, x2 = max(0, x1), min(width, x2)
    y1, y2 = max(0, y1), min(height, y2)
    if x2 - x1 < 20 or y2 - y1 < 8:
        return []

    region = image[y1:y2, x1:x2]
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 10
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(12, (x2 - x1) // 20), 1))
    horizontal = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=1)
    contours, _ = cv2.findContours(horizontal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    found = []
    minimum_width = (x2 - x1) * 0.12
    for contour in contours:
        left, top, line_width, line_height = cv2.boundingRect(contour)
        if line_width < minimum_width or line_height > max(6, (y2 - y1) * 0.35):
            continue
        found.append(
            [
                x1 + left,
                y1 + top,
                x1 + left + line_width,
                y1 + top + max(line_height, 6),
            ]
        )
    return found


def answer_boxes_from_bracket(row):
    """选择题：只在括号内部生成写字区。"""
    boxes = []
    row_height = max(row["box"][3] - row["box"][1], 12)
    for match in BRACKET_PATTERN.finditer(row["text"]):
        left = x_at(row, match.start())
        right = x_at(row, match.end())
        if right - left < 4:
            right = left + row_height * 1.2
        boxes.append([left + 2, row["box"][1], max(right - 2, left + 8), row["box"][3]])
    return boxes


def answer_boxes_from_blanks(row):
    """填空题：按 OCR 文本中的下划线生成写字区。"""
    boxes = []
    row_height = max(row["box"][3] - row["box"][1], 12)
    for match in BLANK_PATTERN.finditer(row["text"]):
        left = x_at(row, match.start())
        right = x_at(row, match.end())
        if right - left < 10:
            right = left + row_height * 2
        boxes.append([left, row["box"][1], right, row["box"][3]])
    return boxes


def build_items(lines, image, image_width, image_height):
    """按题号分组，生成题目框和对应写字区。"""
    rows = group_rows(lines)
    if not rows:
        return []

    margin = max(6.0, image_width * 0.02)
    groups = []
    current = None

    for row in rows:
        if is_question_start(row["text"]):
            current = {"rows": [row]}
            groups.append(current)
        elif current is not None:
            current["rows"].append(row)
        # 第一题之前的页眉、姓名等信息直接忽略。

    items = []
    for index, group in enumerate(groups):
        question_rows = group["rows"]
        question_box = union_box([row["box"] for row in question_rows])
        question_box = [
            max(0.0, question_box[0] - margin),
            max(0.0, question_box[1] - margin),
            min(float(image_width), question_box[2] + margin),
            min(float(image_height), question_box[3] + margin),
        ]
        question_text = "\n".join(row["text"] for row in question_rows)

        candidate_boxes = []
        for row in question_rows:
            candidate_boxes.extend(answer_boxes_from_bracket(row))
            candidate_boxes.extend(answer_boxes_from_blanks(row))

        # 文本里没有下划线时，用 OpenCV 检测水平线作为补充。
        if not candidate_boxes:
            for row in question_rows:
                candidate_boxes.extend(find_underlines(image, row["box"]))

        if not candidate_boxes:
            # 解答题：题目下方到下一题之前的空白区域作为写字区。
            next_top = (
                union_box([row["box"] for row in groups[index + 1]["rows"]])[1]
                if index + 1 < len(groups)
                else image_height - margin
            )
            row_height = max(
                (row["box"][3] - row["box"][1]) for row in question_rows
            )
            gap_top = question_box[3] + margin
            gap_height = next_top - margin - gap_top
            if gap_height > row_height * 1.2:
                max_height = image_height * MAX_ANSWER_BOX_RATIO
                candidate_boxes.append(
                    [
                        question_box[0],
                        gap_top,
                        max(question_box[2], image_width * 0.6),
                        gap_top + min(gap_height, max_height),
                    ]
                )

        merged = []
        for box in candidate_boxes:
            box = [
                max(0.0, box[0]),
                max(0.0, box[1]),
                min(float(image_width), box[2]),
                min(float(image_height), box[3]),
            ]
            if box[2] - box[0] < 6 or box[3] - box[1] < 6:
                continue
            merged.append(box)

        answer_boxes = [
            {"id": f"answer_{order + 1}", **box_to_dict(box)}
            for order, box in enumerate(merged)
        ]
        items.append(
            {
                "id": index + 1,
                "question_text": question_text,
                "question_box": box_to_dict(question_box),
                "answer_boxes": answer_boxes,
                "has_picture": has_picture(question_text),
                "crop_path": "",
            }
        )

    return items