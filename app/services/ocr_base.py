"""OCR 统一接口：把不同服务返回的结构整理成统一的文字行列表。"""

import re

SPACE_PATTERN = re.compile(r"[\s\u3000]+")
INVISIBLE_PATTERN = re.compile(r"[\u200b-\u200f\ufeff]")


def clean_text(text):
    """整理 OCR 文本：去掉不可见字符、合并空白、统一全角括号。"""
    if text is None:
        return ""
    value = INVISIBLE_PATTERN.sub("", str(text))
    value = value.replace("\r", " ").replace("\n", " ")
    value = SPACE_PATTERN.sub(" ", value).strip()
    # OCR 常在中文里混用半角括号，统一后更利于题号和填空判断。
    value = value.replace("(", "（").replace(")", "）")
    return value


def polygon_to_box(polygon):
    """把四点或多点坐标转换为 [x1, y1, x2, y2]。"""
    if not polygon:
        return None
    xs = []
    ys = []
    for point in polygon:
        if isinstance(point, (list, tuple)) and len(point) >= 2:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
    if not xs or not ys:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def flat_box(box):
    """校验并整理 [x1, y1, x2, y2] 形式的坐标。"""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        values = [float(value) for value in box]
    except (TypeError, ValueError):
        return None
    x1, y1, x2, y2 = values
    if x2 <= x1 or y2 <= y1:
        return None
    return values


def build_line(text, box, confidence=1.0, source="ocr"):
    """生成统一格式的 OCR 行。"""
    cleaned = clean_text(text)
    cleaned_box = flat_box(box)
    if not cleaned or cleaned_box is None:
        return None
    try:
        score = float(confidence)
    except (TypeError, ValueError):
        score = 1.0
    return {
        "text": cleaned,
        "box": cleaned_box,
        "confidence": round(score, 4),
        "source": source,
    }


def lines_from_overall_ocr(overall, source="overall_ocr", blocks=None):
    """从整页 OCR 的 rec_texts、rec_scores、rec_polys 生成行。"""
    texts = overall.get("rec_texts") or []
    scores = overall.get("rec_scores") or []
    polygons = overall.get("rec_polys") or overall.get("dt_polys") or []
    boxes = overall.get("rec_boxes") or []
    block_boxes = []
    for block in blocks or []:
        bbox = flat_box(block.get("block_bbox"))
        if bbox:
            block_boxes.append(bbox)
    lines = []

    for index, text in enumerate(texts):
        box = None
        if index < len(polygons):
            box = polygon_to_box(polygons[index])
        if box is None and index < len(boxes):
            box = flat_box(boxes[index])
        confidence = scores[index] if index < len(scores) else 1.0
        line = build_line(text, box, confidence, source)
        if line:
            line["block"] = find_block_index(line["box"], block_boxes)
            lines.append(line)
    return lines


def find_block_index(box, block_boxes):
    """判断这行文字属于哪个版面块，找不到返回 -1。"""
    center_x = (box[0] + box[2]) / 2
    center_y = (box[1] + box[3]) / 2
    for index, (x1, y1, x2, y2) in enumerate(block_boxes):
        if x1 - 4 <= center_x <= x2 + 4 and y1 - 4 <= center_y <= y2 + 4:
            return index
    return -1


def lines_from_blocks(blocks, source="layout_block"):
    """从版面块 parsing_res_list 生成行，图片块会被忽略。"""
    lines = []
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        label = str(block.get("block_label", "")).lower()
        if label in {"image", "figure", "chart", "seal"}:
            continue
        content = block.get("block_content") or block.get("text") or ""
        box = flat_box(block.get("block_bbox")) or polygon_to_box(block.get("block_polygon_points"))
        # 一个版面块可能包含多行，按换行拆开并用块高度均分。
        parts = [part for part in str(content).split("\n") if part.strip()]
        if not parts or box is None:
            continue
        if len(parts) == 1:
            line = build_line(parts[0], box, block.get("score", 1.0), source)
            if line:
                lines.append(line)
            continue
        height = (box[3] - box[1]) / len(parts)
        for index, part in enumerate(parts):
            part_box = [box[0], box[1] + height * index, box[2], box[1] + height * (index + 1)]
            line = build_line(part, part_box, block.get("score", 1.0), source)
            if line:
                lines.append(line)
    return lines


def lines_from_markdown(markdown_text, image_width, image_height):
    """没有坐标信息时，把 Markdown 按行排布成估算位置。"""
    rows = [row.strip() for row in str(markdown_text or "").split("\n") if row.strip()]
    if not rows:
        return []
    margin = max(8.0, image_width * 0.06)
    usable_height = max(image_height - margin * 2, 1)
    row_height = usable_height / len(rows)
    lines = []
    for index, row in enumerate(rows):
        text = re.sub(r"^[#>*\-\s]+", "", row)
        box = [
            margin,
            margin + row_height * index,
            image_width - margin,
            margin + row_height * (index + 1),
        ]
        line = build_line(text, box, 0.5, "markdown_estimated")
        if line:
            lines.append(line)
    return lines


def normalize_payload(payload, image_width, image_height, source_width=None, source_height=None):
    """整理服务返回内容，优先使用带坐标的行级结果。

    云端返回的坐标是按“实际发送的图片”算的；发送前可能缩放压缩过，
    所以要用 source_width/source_height 把坐标换算回校正图的原始尺寸。
    """
    if not isinstance(payload, dict):
        raise ValueError("OCR 服务返回的内容不是有效结构。")

    # 兼容 {"result": {...}} 和直接返回 result 两种情况。
    root = payload.get("result", payload)
    if isinstance(root, list):
        pages = root
    elif isinstance(root, dict):
        pages = (
            root.get("layoutParsingResults")
            or root.get("layout_parsing_results")
            or [root]
        )
    else:
        pages = []

    lines = []
    for page in pages or []:
        if not isinstance(page, dict):
            continue
        pruned = page.get("prunedResult") or page.get("pruned_result") or page
        overall = pruned.get("overall_ocr_res") or {}
        page_lines = lines_from_overall_ocr(
            overall, blocks=pruned.get("parsing_res_list")
        )
        if not page_lines:
            page_lines = lines_from_blocks(pruned.get("parsing_res_list"))
        if not page_lines:
            markdown = page.get("markdown") or {}
            markdown_text = markdown.get("text") if isinstance(markdown, dict) else ""
            page_lines = lines_from_markdown(markdown_text, image_width, image_height)
        lines.extend(page_lines)

    if not lines:
        raise ValueError("OCR 没有返回可用的文字行，请换一张更清晰的图片。")

    # 发送图被缩放过时，把坐标按比例放大回原始尺寸。
    if source_width and source_height:
        scale_x = image_width / float(source_width)
        scale_y = image_height / float(source_height)
        if abs(scale_x - 1) > 0.001 or abs(scale_y - 1) > 0.001:
            for line in lines:
                x1, y1, x2, y2 = line["box"]
                line["box"] = [x1 * scale_x, y1 * scale_y, x2 * scale_x, y2 * scale_y]
    return lines