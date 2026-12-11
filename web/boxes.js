"use strict";

/* 题目框与写字区框的 Canvas 编辑器，单独成文件便于维护。 */
window.BoxEditor = (() => {
    const QUESTION_COLOR = "#2563eb";
    const ANSWER_COLOR = "#b84f5d";
    const MIN_SIZE = 24;
    const HANDLE_HIT = 26;
    const HANDLE_RADIUS = 8;

    let canvas = null;
    let context = null;
    let image = null;
    let items = [];
    let scale = 1;
    let displayWidth = 0;
    let selection = null;
    let activePointerId = null;
    let dragState = null;
    let onSelectionChange = null;

    /** 把 [x, y, w, h] 限制在图片范围内。 */
    function clampBox(box) {
        if (!image) {
            return box;
        }
        const width = Math.max(MIN_SIZE, Math.min(box.width, image.naturalWidth));
        const height = Math.max(MIN_SIZE, Math.min(box.height, image.naturalHeight));
        return {
            x: Math.max(0, Math.min(box.x, image.naturalWidth - width)),
            y: Math.max(0, Math.min(box.y, image.naturalHeight - height)),
            width,
            height,
        };
    }

    /** 初始化画布和鼠标、触摸共用的事件。 */
    function init(canvasElement, selectionCallback) {
        canvas = canvasElement;
        context = canvas.getContext("2d");
        onSelectionChange = selectionCallback;
        canvas.addEventListener("pointerdown", handlePointerDown);
        canvas.addEventListener("pointermove", handlePointerMove);
        canvas.addEventListener("pointerup", endDrag);
        canvas.addEventListener("pointercancel", endDrag);
        window.addEventListener("resize", resizeCanvas);
        new ResizeObserver(resizeCanvas).observe(canvas.parentElement);
    }

    /** 载入校正图片和识别结果。 */
    function load(source, newItems) {
        return new Promise((resolve, reject) => {
            items = newItems;
            selection = null;
            image = new Image();
            image.onload = () => {
                resizeCanvas();
                notifySelection();
                resolve();
            };
            image.onerror = () => reject(new Error(window.I18n.t("boxes.loadFailed")));
            image.src = source;
        });
    }

    /** 按容器宽度和 devicePixelRatio 设置画布尺寸。 */
    function resizeCanvas() {
        if (!canvas || !image || !image.naturalWidth) {
            return;
        }
        displayWidth = canvas.parentElement.clientWidth;
        if (displayWidth <= 0) {
            return;
        }
        const displayHeight = displayWidth * image.naturalHeight / image.naturalWidth;
        const ratio = window.devicePixelRatio || 1;
        canvas.style.width = `${displayWidth}px`;
        canvas.style.height = `${displayHeight}px`;
        canvas.width = Math.round(displayWidth * ratio);
        canvas.height = Math.round(displayHeight * ratio);
        scale = displayWidth / image.naturalWidth;
        draw();
    }

    /** 判断指针是否落在框内。 */
    function insideBox(box, point) {
        return (
            point.x >= box.x && point.x <= box.x + box.width &&
            point.y >= box.y && point.y <= box.y + box.height
        );
    }

    /** 计算选中框的四个角点坐标。 */
    function cornerPoints(box) {
        return {
            nw: { x: box.x, y: box.y },
            ne: { x: box.x + box.width, y: box.y },
            sw: { x: box.x, y: box.y + box.height },
            se: { x: box.x + box.width, y: box.y + box.height },
        };
    }

    /** 取得当前选中的框对象，未选中时返回 null。 */
    function getSelectedBox() {
        if (!selection) {
            return null;
        }
        const item = items[selection.itemIndex];
        if (!item) {
            return null;
        }
        if (selection.kind === "question") {
            return item.question_box;
        }
        return item.answer_boxes[selection.answerIndex] || null;
    }

    /** 绘制整张图片、连线、题目框、写字框和选中手柄。 */
    function draw() {
        if (!context || !image) {
            return;
        }
        const ratio = window.devicePixelRatio || 1;
        context.setTransform(1, 0, 0, 1, 0, 0);
        context.clearRect(0, 0, canvas.width, canvas.height);
        context.setTransform(ratio * scale, 0, 0, ratio * scale, 0, 0);
        context.drawImage(image, 0, 0, image.naturalWidth, image.naturalHeight);

        const activeQuestion = selection ? selection.itemIndex : -1;

        // 先画连线，避免盖住框线。
        context.lineWidth = 2 / scale;
        items.forEach((item, itemIndex) => {
            const highlighted = itemIndex === activeQuestion;
            item.answer_boxes.forEach((answer) => {
                context.beginPath();
                context.strokeStyle = highlighted ? ANSWER_COLOR : "rgba(37, 99, 235, 0.45)";
                context.moveTo(item.question_box.x, item.question_box.y + item.question_box.height);
                context.lineTo(answer.x, answer.y + answer.height / 2);
                context.stroke();
            });
        });

        items.forEach((item, itemIndex) => {
            const isSelected = selection && selection.kind === "question" && selection.itemIndex === itemIndex;
            const isRelated = itemIndex === activeQuestion;
            context.setLineDash([10 / scale, 7 / scale]);
            context.lineWidth = (isSelected ? 5 : 3) / scale;
            context.strokeStyle = QUESTION_COLOR;
            context.strokeRect(item.question_box.x, item.question_box.y, item.question_box.width, item.question_box.height);
            context.setLineDash([]);

            if (isSelected) {
                context.lineWidth = 2 / scale;
                context.strokeStyle = "rgba(37, 99, 235, 0.35)";
                context.strokeRect(
                    item.question_box.x - 5 / scale,
                    item.question_box.y - 5 / scale,
                    item.question_box.width + 10 / scale,
                    item.question_box.height + 10 / scale,
                );
            }

            // 左上角蓝色序号圆标。
            const badgeRadius = 16 / scale;
            const badgeX = item.question_box.x + badgeRadius;
            const badgeY = item.question_box.y + badgeRadius;
            context.beginPath();
            context.arc(badgeX, badgeY, badgeRadius, 0, Math.PI * 2);
            context.fillStyle = QUESTION_COLOR;
            context.fill();
            context.fillStyle = "#ffffff";
            context.font = `bold ${16 / scale}px sans-serif`;
            context.textAlign = "center";
            context.textBaseline = "middle";
            context.fillText(String(itemIndex + 1), badgeX, badgeY);

            item.answer_boxes.forEach((answer, answerIndex) => {
                const answerSelected =
                    selection && selection.kind === "answer" &&
                    selection.itemIndex === itemIndex && selection.answerIndex === answerIndex;
                context.setLineDash([8 / scale, 6 / scale]);
                context.lineWidth = (answerSelected ? 5 : 3) / scale;
                context.strokeStyle = ANSWER_COLOR;
                context.strokeRect(answer.x, answer.y, answer.width, answer.height);
                context.setLineDash([]);

                if (!isRelated && !answerSelected) {
                    context.fillStyle = "rgba(255, 255, 255, 0.18)";
                    context.fillRect(answer.x, answer.y, answer.width, answer.height);
                }
            });
        });

        // 选中框的四个缩放手柄。
        const selectedBox = getSelectedBox();
        if (selectedBox) {
            const corners = cornerPoints(selectedBox);
            Object.values(corners).forEach((point) => {
                context.beginPath();
                context.arc(point.x, point.y, HANDLE_RADIUS / scale, 0, Math.PI * 2);
                context.fillStyle = "#ffffff";
                context.fill();
                context.lineWidth = 3 / scale;
                context.strokeStyle = QUESTION_COLOR;
                context.stroke();
            });
        }
    }

    /** 把浏览器坐标换算成图片像素坐标。 */
    function getPosition(event) {
        const rectangle = canvas.getBoundingClientRect();
        return {
            x: (event.clientX - rectangle.left) / scale,
            y: (event.clientY - rectangle.top) / scale,
        };
    }

    /** 判断是否按在缩放手柄上。 */
    function hitHandle(point, box) {
        const corners = cornerPoints(box);
        const hitRadius = HANDLE_HIT / scale;
        for (const [name, corner] of Object.entries(corners)) {
            if (Math.hypot(corner.x - point.x, corner.y - point.y) <= hitRadius) {
                return name;
            }
        }
        return null;
    }

    /** 从上到下寻找被点中的框，写字区优先。 */
    function hitBox(point) {
        for (let itemIndex = items.length - 1; itemIndex >= 0; itemIndex -= 1) {
            const item = items[itemIndex];
            for (let answerIndex = item.answer_boxes.length - 1; answerIndex >= 0; answerIndex -= 1) {
                if (insideBox(item.answer_boxes[answerIndex], point)) {
                    return { kind: "answer", itemIndex, answerIndex };
                }
            }
            if (insideBox(item.question_box, point)) {
                return { kind: "question", itemIndex, answerIndex: -1 };
            }
        }
        return null;
    }

    /** 通知外部选中状态变化，用于刷新右侧面板。 */
    function notifySelection() {
        if (onSelectionChange) {
            onSelectionChange(selection, items);
        }
    }

    /** 按下时开始移动或缩放，未点中框则取消选中。 */
    function handlePointerDown(event) {
        if (!image) {
            return;
        }
        const point = getPosition(event);
        const selectedBox = getSelectedBox();

        if (selectedBox) {
            const handle = hitHandle(point, selectedBox);
            if (handle) {
                dragState = {
                    mode: "resize",
                    handle,
                    start: point,
                    origin: { ...selectedBox },
                };
                activePointerId = event.pointerId;
                canvas.setPointerCapture(event.pointerId);
                event.preventDefault();
                return;
            }
        }

        const hit = hitBox(point);
        selection = hit;
        notifySelection();
        draw();

        if (hit) {
            const box = hit.kind === "question"
                ? items[hit.itemIndex].question_box
                : items[hit.itemIndex].answer_boxes[hit.answerIndex];
            dragState = { mode: "move", start: point, origin: { ...box } };
            activePointerId = event.pointerId;
            canvas.setPointerCapture(event.pointerId);
            event.preventDefault();
        }
    }

    /** 拖动时更新选中框的位置或大小。 */
    function handlePointerMove(event) {
        if (!dragState || event.pointerId !== activePointerId) {
            return;
        }
        const point = getPosition(event);
        const deltaX = point.x - dragState.start.x;
        const deltaY = point.y - dragState.start.y;
        const box = getSelectedBox();
        if (!box) {
            return;
        }
        const origin = dragState.origin;

        if (dragState.mode === "move") {
            const moved = clampBox({
                x: origin.x + deltaX,
                y: origin.y + deltaY,
                width: origin.width,
                height: origin.height,
            });
            Object.assign(box, moved);
        } else {
            const left = dragState.handle.includes("w") ? origin.x + deltaX : origin.x;
            const top = dragState.handle.includes("n") ? origin.y + deltaY : origin.y;
            let width = dragState.handle.includes("w") ? origin.width - deltaX : origin.width + deltaX;
            let height = dragState.handle.includes("n") ? origin.height - deltaY : origin.height + deltaY;
            width = Math.max(MIN_SIZE, width);
            height = Math.max(MIN_SIZE, height);
            Object.assign(box, clampBox({ x: left, y: top, width, height }));
        }

        draw();
        event.preventDefault();
    }

    /** 结束拖动并刷新面板。 */
    function endDrag(event) {
        if (dragState && event.pointerId === activePointerId) {
            dragState = null;
            activePointerId = null;
            notifySelection();
        }
    }

    /** 新增一个题目框，放在页面中部。 */
    function addQuestion() {
        if (!image) {
            return;
        }
        const width = image.naturalWidth * 0.6;
        const height = Math.min(image.naturalHeight * 0.12, 160);
        items.push({
            id: items.length + 1,
            question_text: window.I18n.t("boxes.newQuestionText"),
            question_box: {
                x: (image.naturalWidth - width) / 2,
                y: image.naturalHeight * 0.4 + items.length * 12,
                width,
                height,
            },
            answer_boxes: [],
            has_picture: false,
            crop_path: "",
        });
        selection = { kind: "question", itemIndex: items.length - 1, answerIndex: -1 };
        draw();
        notifySelection();
    }

    /** 给当前选中的题目新增一个写字区。 */
    function addAnswer() {
        if (!selection) {
            return "boxes.pickQuestionFirst";
        }
        const item = items[selection.itemIndex];
        if (!item) {
            return "boxes.pickQuestionFirst";
        }
        const width = Math.min(item.question_box.width, image.naturalWidth * 0.6);
        const height = Math.min(90, image.naturalHeight * 0.08);
        item.answer_boxes.push({
            id: `answer_${item.answer_boxes.length + 1}`,
            x: item.question_box.x,
            y: Math.min(
                item.question_box.y + item.question_box.height + 8,
                image.naturalHeight - height,
            ),
            width,
            height,
        });
        selection = {
            kind: "answer",
            itemIndex: selection.itemIndex,
            answerIndex: item.answer_boxes.length - 1,
        };
        draw();
        notifySelection();
        return "";
    }

    /** 删除当前选中的题目或写字区；删除题目时一并删除其写字区。 */
    function deleteSelected() {
        if (!selection) {
            return "boxes.pickBoxToDelete";
        }
        if (selection.kind === "question") {
            items.splice(selection.itemIndex, 1);
            items.forEach((item, index) => {
                item.id = index + 1;
            });
        } else {
            const item = items[selection.itemIndex];
            item.answer_boxes.splice(selection.answerIndex, 1);
            item.answer_boxes.forEach((answer, index) => {
                answer.id = `answer_${index + 1}`;
            });
        }
        selection = null;
        draw();
        notifySelection();
        return "";
    }

    /** 把选中的写字区改到另一道题目下。 */
    function reassignAnswer(targetItemIndex) {
        if (!selection || selection.kind !== "answer") {
            return "boxes.pickAnswerFirst";
        }
        const target = items[targetItemIndex];
        const source = items[selection.itemIndex];
        if (!target || !source) {
            return "boxes.targetMissing";
        }
        const [answer] = source.answer_boxes.splice(selection.answerIndex, 1);
        if (!answer) {
            return "boxes.answerGone";
        }
        answer.id = `answer_${target.answer_boxes.length + 1}`;
        target.answer_boxes.push(answer);
        source.answer_boxes.forEach((box, index) => {
            box.id = `answer_${index + 1}`;
        });
        selection = {
            kind: "answer",
            itemIndex: targetItemIndex,
            answerIndex: target.answer_boxes.length - 1,
        };
        draw();
        notifySelection();
        return "";
    }

    /** 更新选中题目的文字内容。 */
    function updateQuestionText(text) {
        if (!selection) {
            return;
        }
        const item = items[selection.itemIndex];
        if (item) {
            item.question_text = text;
            notifySelection();
        }
    }

    /** 返回最终编辑结果，供保存接口使用。 */
    function getItems() {
        // 返回副本，避免保存请求的序列化过程影响画布上的原始数据。
        return items.map((item, index) => ({
            id: index + 1,
            question_text: item.question_text,
            question_box: { ...item.question_box },
            answer_boxes: item.answer_boxes.map((box) => ({ ...box })),
            has_picture: item.has_picture,
            crop_path: item.crop_path,
        }));
    }

    /** 选中指定的题目或写字区，索引无效时保持当前状态。 */
    function select(kind, itemIndex, answerIndex = -1) {
        const item = items[itemIndex];
        if (!item) {
            return;
        }
        if (kind === "answer" && !item.answer_boxes[answerIndex]) {
            return;
        }
        selection = { kind, itemIndex, answerIndex };
        draw();
        notifySelection();
    }

    /** 返回当前选中状态（切换语言后重绘右侧面板用）。 */
    function getSelection() {
        return selection;
    }

    return {
        init, load, addQuestion, addAnswer, deleteSelected,
        reassignAnswer, updateQuestionText, getItems, select, getSelection,
    };
})();