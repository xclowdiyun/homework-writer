"""题目识别与写字区划分：把 OCR 行整理成题目和可填写区域。"""

import re

import cv2
import numpy as np

from app.core.config import MAX_ANSWER_BOX_RATIO
from app.services.picture_flag import has_picture

# 常见题号：1、 1. 1) （1）
# 不再把“一、二、”当成题号：试卷里的“二、尊老爱幼”这类分栏小标题会被误切成新题。
QUESTION_PATTERNS = [
    re.compile(r"^(\d{1,2})\s*[、.．]\s*"),
    re.compile(r"^(\d{1,2})\s*[)）]\s*"),
    re.compile(r"^[（]\s*(\d{1,2})\s*[）]\s*"),
]
OPTION_PATTERN = re.compile(r"^[A-DＡ-Ｄ]\s*[、.．)）]\s*")
OPTION_MARK_PATTERN = re.compile(r"([A-DＡ-Ｄ])\s*[、.．)）]")
BRACKET_PATTERN = re.compile(r"（\s*）")
BRACKET_ONLY_PATTERN = re.compile(r"^[（）()［］\[\]\s]+$")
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
            if abs(center - row_center) > max(height, row_height) * 0.6:
                continue
            # 同一高度但中间隔着很宽的空白，说明是左右两栏，不能拼成一行。
            gap = max(
                row["box"][0] - line["box"][2],
                line["box"][0] - row["box"][2],
                0,
            )
            if gap > max(height, row_height) * 3:
                continue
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


def split_columns(lines, image_width):
    """按竖向空白带把文字行切成若干栏，兼容试卷的左右分栏排版。"""
    if not lines:
        return []

    intervals = sorted((line["box"][0], line["box"][2]) for line in lines)
    merged = []
    for left, right in intervals:
        if merged and left <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], right)
        else:
            merged.append([left, right])

    text_top = min(line["box"][1] for line in lines)
    text_bottom = max(line["box"][3] for line in lines)
    text_height = max(text_bottom - text_top, 1)
    minimum_gap = max(image_width * 0.01, 24)

    boundaries = [0.0]
    for order in range(len(merged) - 1):
        gap_left, gap_right = merged[order][1], merged[order + 1][0]
        if gap_right - gap_left < minimum_gap:
            continue
        left_lines = [line for line in lines if line["box"][2] <= gap_left + 1]
        right_lines = [line for line in lines if line["box"][0] >= gap_right - 1]
        if len(left_lines) < 2 or len(right_lines) < 2:
            continue
        # 真正的分栏空白会贯穿大半个页面；同一行里两个选项之间的空档不会。
        left_span = max(line["box"][3] for line in left_lines) - min(
            line["box"][1] for line in left_lines
        )
        right_span = max(line["box"][3] for line in right_lines) - min(
            line["box"][1] for line in right_lines
        )
        if min(left_span, right_span) < text_height * 0.08:
            continue
        boundaries.append((gap_left + gap_right) / 2)
    boundaries.append(float(image_width))

    columns = []
    for order in range(len(boundaries) - 1):
        left, right = boundaries[order], boundaries[order + 1]
        selected = [
            line
            for line in lines
            if left <= (line["box"][0] + line["box"][2]) / 2 < right
        ]
        if selected:
            columns.append(selected)

    # 切得太碎说明版面很乱，退回整页处理更安全。
    if not columns or len(columns) > 3:
        return [lines]
    return columns


def merge_bracket_fragments(rows):
    """把单独成行的“（”“）”碎片并回同一栏里最近的一行。"""
    fragments = [row for row in rows if BRACKET_ONLY_PATTERN.match(row["text"].strip())]
    if not fragments:
        return rows

    kept = [row for row in rows if row not in fragments]
    for fragment in fragments:
        center = (fragment["box"][1] + fragment["box"][3]) / 2
        best = None
        best_distance = None
        for row in kept:
            row_center = (row["box"][1] + row["box"][3]) / 2
            distance = abs(center - row_center)
            limit = max(row["box"][3] - row["box"][1], 12) * 2.2
            if distance <= limit and (best_distance is None or distance < best_distance):
                best = row
                best_distance = distance
        if best is None:
            kept.append(fragment)
            continue
        # 在右边就补在后面，在左边就补在前面，同时记下这段文字来自哪个坐标框。
        if fragment["box"][0] >= best["box"][2] - 2:
            text = best["text"]
            best["text"] = f"{text} {fragment['text'].strip()}"
            best["segments"].append((len(text) + 1, len(best["text"]), list(fragment["box"])))
        else:
            text = best["text"]
            fragment_text = fragment["text"].strip()
            best["text"] = f"{fragment_text} {text}"
            best["segments"] = [(start + len(fragment_text) + 1, end + len(fragment_text) + 1, box) for start, end, box in best["segments"]]
            best["segments"].insert(0, (0, len(fragment_text), list(fragment["box"])))
        best["box"] = union_box([best["box"], fragment["box"]])
        best["box"] = union_box([best["box"], fragment["box"]])
    return kept


def has_option_rows(rows):
    """判断这道题是不是选择题：A/B/C/D 选项标记或 ①②③④ 组合出现两种以上。"""
    letters = set()
    circled = set()
    for row in rows:
        for match in OPTION_MARK_PATTERN.finditer(row["text"]):
            letters.add(match.group(1))
        for match in CIRCLED_PATTERN.finditer(row["text"]):
            circled.add(match.group(0))
    return len(letters) >= 2 or len(circled) >= 2


CIRCLED_PATTERN = re.compile(r"[①②③④⑤⑥⑦⑧]")


LIST_MARK_PATTERN = re.compile(r"^[①②③④⑤⑥⑦⑧⑨⑩]")


def stem_end_row(rows):
    """选择题干最后一行：跳过 ①②③④ 和 A/B/C/D 这些选项行。"""
    candidates = [
        row
        for row in rows
        if not OPTION_PATTERN.match(row["text"].strip())
        and not LIST_MARK_PATTERN.match(row["text"].strip())
    ]
    if not candidates:
        candidates = rows
    return max(candidates, key=lambda item: item["box"][1])


def choice_answer_box(rows, image_width, margin, content_right):
    """选择题识别不到括号时，在题干末行右端（正文右边界）补一个写字区。

    试卷排版通常把“（ ）”右对齐到正文右边，OCR 又常漏掉它，
    所以这里直接靠右放，比贴在文字末尾更接近真实括号位置。
    """
    row = stem_end_row(rows)
    height = max(row["box"][3] - row["box"][1], 16)
    width = min(height * 2.2, image_width * 0.12)
    # 试卷正文一般只排到页面 75% 宽，括号就贴在这个右边距上，再往右是材料栏。
    limit = image_width * 0.75 - width
    left = row["box"][2] + height * 0.4
    if limit - left > width * 1.5:
        # 题干写到半行就断了，右边还空着一大截，说明括号是右对齐排的。
        left = limit
    left = min(left, limit)
    return [max(0.0, left), row["box"][1], max(0.0, left) + width, row["box"][3]]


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
    minimum_width = max((x2 - x1) * 0.2, 40)
    for contour in contours:
        left, top, line_width, line_height = cv2.boundingRect(contour)
        # 只认又长又扁、贴近行底的线，避免把笔画识别成下划线。
        if line_width < minimum_width or line_height > max(6, (y2 - y1) * 0.35):
            continue
        if top < (y2 - y1) * 0.45 or line_width < line_height * 4:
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
        # 括号宽度明显超过一行里该有的尺寸，说明这行的坐标估算不可靠，直接放弃。
        if right - left > row_height * 4:
            continue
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


def build_items_from_blocks(lines, image, image_width, image_height, margin):
    """按云端版面块切题：块已经分好栏和段落，比按坐标硬切更稳。"""
    grouped = {}
    for line in lines:
        grouped.setdefault(line.get("block", -1), []).append(line)

    blocks = []
    for block_lines in grouped.values():
        rows = merge_bracket_fragments(group_rows(block_lines))
        if not rows:
            continue
        box = union_box([row["box"] for row in rows])
        blocks.append({"rows": rows, "box": box})

    # 右侧或左侧的窄块（材料、公约正文、批注）不当作题目，只补文字。
    main_blocks = []
    side_rows = []
    for block in blocks:
        x1, _, x2, _ = block["box"]
        narrow = (x2 - x1) < image_width * 0.45
        on_right_edge = x1 > image_width * 0.55
        if narrow and on_right_edge:
            side_rows.extend(block["rows"])
        else:
            main_blocks.append(block)

    main_blocks.sort(key=lambda block: (block["box"][1], block["box"][0]))
    rows = []
    for block in main_blocks:
        rows.extend(sorted(block["rows"], key=lambda row: row["box"][1]))

    # 正文右边界：取所有行右端出现最多的位置。右侧材料栏只占少数行，
    # 用众数不会被它们带偏；直接取最大值则会跑到材料栏里。
    content_right = common_right_edge(lines, image_width)

    groups = []
    current = None
    for row in rows:
        if is_question_start(row["text"]):
            current = [row]
            groups.append(current)
        elif current is not None:
            current.append(row)

    # 用真正进了题目的行来定右边距，页眉和右侧材料栏都不会掺进来。
    question_rows = [row for group in groups for row in group]
    content_right = max([row["box"][2] for row in question_rows] or [content_right])

    items = [
        build_item(group, image, image_width, image_height, margin, content_right)
        for group in groups
    ]
    items.sort(key=lambda item: (item["_top"], item["_column"]))
    for order, item in enumerate(items):
        item["id"] = order + 1
        item.pop("_column", None)
        item.pop("_top", None)

    attach_material_text(items, [{"rows": side_rows}], image_width)
    return limit_answer_boxes(items, content_right)


def build_items(lines, image, image_width, image_height):
    """按版面块或分栏切题，生成题目框和对应写字区。"""
    margin = max(6.0, image_width * 0.02)

    # 云端返回了版面块时，按块处理最稳：块本身就是按分栏和段落切好的。
    if any(line.get("block", -1) >= 0 for line in lines):
        items = build_items_from_blocks(
            lines, image, image_width, image_height, margin
        )
        if items:
            return items

    columns = split_columns(lines, image_width)
    if not columns:
        return []

    # 每一栏单独成行、单独切题，避免左右两栏的文字被拼到同一行里。
    column_rows = []
    for column_lines in columns:
        rows = merge_bracket_fragments(group_rows(column_lines))
        if not rows:
            continue
        column_rows.append(
            {
                "rows": rows,
                "has_question": any(is_question_start(row["text"]) for row in rows),
            }
        )
    if not column_rows:
        return []

    # 有题号的栏按题目处理；没有题号的窄栏（如实操材料、公约正文）只补文字。
    question_columns = [column for column in column_rows if column["has_question"]]
    material_columns = [column for column in column_rows if not column["has_question"]]
    if not question_columns:
        question_columns = column_rows
        material_columns = []

    content_right = common_right_edge(lines, image_width)

    items = []
    for column in question_columns:
        groups = []
        current = None
        for row in column["rows"]:
            if is_question_start(row["text"]):
                current = [row]
                groups.append(current)
            elif current is not None:
                current.append(row)
            # 第一题之前的页眉、姓名等信息直接忽略。

        for group in groups:
            items.append(build_item(group, image, image_width, image_height, margin, content_right))

    # 按栏从左到右、栏内从上到下排序，序号才能和纸张阅读顺序一致。
    items.sort(key=lambda item: (item["_column"], item["_top"]))
    for order, item in enumerate(items):
        item["id"] = order + 1
        item.pop("_column", None)
        item.pop("_top", None)

    attach_material_text(items, material_columns, image_width)
    return limit_answer_boxes(items, content_right)


def common_right_edge(lines, image_width):
    """统计行右端出现最多的位置，当作正文右边距。"""
    if not lines:
        return float(image_width)
    counts = {}
    for line in lines:
        key = int(round(line["box"][2] / 40.0))
        counts[key] = counts.get(key, 0) + 1
    best = max(counts.items(), key=lambda pair: (pair[1], pair[0]))[0]
    return min(float(image_width), best * 40.0 + 20.0)


def limit_answer_boxes(items, content_right):
    """把写字区收回正文范围内，并压掉明显过宽的框。"""
    # 正文右边界再往右一般是空白或材料栏，写字框不该越过去。
    edge = content_right * 0.81
    for item in items:
        kept = []
        for box in item["answer_boxes"]:
            x1, y1, x2, y2 = box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]
            height = max(y2 - y1, 1)
            width = min(x2 - x1, height * 2.6)
            if x1 + width > edge:
                x1 = max(0.0, edge - width)
            if width < 8 or height < 8:
                continue
            kept.append({"id": f"answer_{len(kept) + 1}", **box_to_dict([x1, y1, x1 + width, y2])})
        item["answer_boxes"] = kept
    return items


def build_item(question_rows, image, image_width, image_height, margin, content_right=None):
    """把同一道题的多行文字整理成一个题目对象。"""
    question_box = union_box([row["box"] for row in question_rows])
    question_box = [
        max(0.0, question_box[0] - margin),
        max(0.0, question_box[1] - margin),
        min(float(image_width), question_box[2] + margin),
        min(float(image_height), question_box[3] + margin),
    ]
    question_text = "\n".join(row["text"] for row in question_rows)

    is_choice = has_option_rows(question_rows)
    candidate_boxes = []
    for row in question_rows:
        candidate_boxes.extend(answer_boxes_from_bracket(row))
        candidate_boxes.extend(answer_boxes_from_blanks(row))

    # 文本里没有下划线时，用 OpenCV 检测水平线作为补充；选择题不适用，容易认成笔画。
    if not candidate_boxes and not is_choice:
        for row in question_rows:
            candidate_boxes.extend(find_underlines(image, row["box"]))

    # 选择题兜底：识别不到括号，就在题干末行右端补一个写字区，避免整题没有填空处。
    if not candidate_boxes and is_choice:
        # 用这道题自己最靠右的行来定右边距，避免被页面右侧的材料栏带偏。
        own_right = max(row["box"][2] for row in question_rows)
        candidate_boxes.append(
            choice_answer_box(question_rows, image_width, margin, own_right)
        )

    if not candidate_boxes:
        # 解答题：题目下方到下一题之前的空白区域作为写字区。
        next_top = estimate_next_top(question_rows, image_height, margin)
        row_height = max((row["box"][3] - row["box"][1]) for row in question_rows)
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
    return {
        "id": 0,
        "question_text": question_text,
        "question_box": box_to_dict(question_box),
        "answer_boxes": answer_boxes,
        "has_picture": has_picture(question_text),
        "crop_path": "",
        "_column": question_box[0],
        "_top": question_box[1],
    }


def estimate_next_top(question_rows, image_height, margin):
    """估算这道题下方还有多少空白：用到页底的距离做保守估计。"""
    bottom = max(row["box"][3] for row in question_rows)
    return min(float(image_height) - margin, bottom + image_height * 0.25)


def attach_material_text(items, material_columns, image_width):
    """把没有题号的栏（如材料正文）按纵向重叠补进对应题目的文字里。"""
    if not items or not material_columns:
        return

    for column in material_columns:
        for row in column["rows"]:
            center = (row["box"][1] + row["box"][3]) / 2
            target = None
            best_distance = None
            for item in items:
                box = item["question_box"]
                top, bottom = box["y"], box["y"] + box["height"]
                if top <= center <= bottom:
                    target = item
                    break
                distance = min(abs(center - top), abs(center - bottom))
                if best_distance is None or distance < best_distance:
                    target = item
                    best_distance = distance
            if target is None:
                continue
            target["question_text"] = f"{target['question_text']}\n{row['text']}"
            target["has_picture"] = target["has_picture"] or has_picture(row["text"])