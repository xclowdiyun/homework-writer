"use strict";

/* 独立的四点选框模块，让主页面 JS 保持简短。 */
window.CropEditor = (() => {
    let canvas = null;
    let context = null;
    let image = null;
    let points = [];
    let initialPoints = [];
    let scale = 1;
    let displayWidth = 0;
    let activeIndex = -1;
    let activePointerId = null;

    /** 复制坐标，避免修改自动检测的原始数据。 */
    function copyPoints(source) {
        return source.map((point) => [Number(point[0]), Number(point[1])]);
    }

    /** 初始化 Canvas 和鼠标、触摸共用的 Pointer Events。 */
    function init(canvasElement) {
        canvas = canvasElement;
        context = canvas.getContext("2d");
        canvas.addEventListener("pointerdown", handlePointerDown);
        canvas.addEventListener("pointermove", handlePointerMove);
        canvas.addEventListener("pointerup", finishDragging);
        canvas.addEventListener("pointercancel", finishDragging);
        window.addEventListener("resize", resizeCanvas);
        new ResizeObserver(resizeCanvas).observe(canvas.parentElement);
    }

    /** 载入原图和自动角点，图片加载完成后绘制选框。 */
    function loadImage(source, detectedPoints) {
        return new Promise((resolve, reject) => {
            image = new Image();
            image.onload = () => {
                points = copyPoints(detectedPoints);
                initialPoints = copyPoints(detectedPoints);
                resizeCanvas();
                resolve();
            };
            image.onerror = () => reject(new Error(window.I18n.t("crop.loadFailed")));
            image.src = source;
        });
    }

    /** 按容器和 devicePixelRatio 设置画布，保存坐标仍使用原图像素。 */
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

    /** 绘制原图、四边选框和触摸友好的四个角点。 */
    function draw() {
        if (!context || !image) {
            return;
        }
        const ratio = window.devicePixelRatio || 1;
        context.setTransform(1, 0, 0, 1, 0, 0);
        context.clearRect(0, 0, canvas.width, canvas.height);
        context.setTransform(ratio * scale, 0, 0, ratio * scale, 0, 0);
        context.drawImage(image, 0, 0);

        context.beginPath();
        points.forEach((point, index) => {
            if (index === 0) {
                context.moveTo(point[0], point[1]);
            } else {
                context.lineTo(point[0], point[1]);
            }
        });
        context.closePath();
        context.strokeStyle = "#2563eb";
        context.lineWidth = 3 / scale;
        context.setLineDash([9 / scale, 6 / scale]);
        context.stroke();
        context.setLineDash([]);

        points.forEach((point, index) => {
            context.beginPath();
            context.arc(point[0], point[1], 13 / scale, 0, Math.PI * 2);
            context.fillStyle = "rgba(255, 255, 255, 0.9)";
            context.fill();
            context.lineWidth = 4 / scale;
            context.strokeStyle = "#2563eb";
            context.stroke();

            context.fillStyle = "#1e40af";
            context.font = `${14 / scale}px sans-serif`;
            context.textAlign = "center";
            context.textBaseline = "middle";
            context.fillText(String(index + 1), point[0], point[1]);
        });
    }

    /** 把浏览器上的指针位置换算为原始图片像素坐标。 */
    function getImagePosition(event) {
        const rectangle = canvas.getBoundingClientRect();
        return {
            x: (event.clientX - rectangle.left) / scale,
            y: (event.clientY - rectangle.top) / scale,
        };
    }

    /** 按下角点时开始拖动，实际命中区域约 48px。 */
    function handlePointerDown(event) {
        if (!image) {
            return;
        }
        const position = getImagePosition(event);
        const hitRadius = 24 / scale;
        let nearestDistance = Infinity;
        points.forEach((point, index) => {
            const distance = Math.hypot(point[0] - position.x, point[1] - position.y);
            if (distance < nearestDistance && distance <= hitRadius) {
                nearestDistance = distance;
                activeIndex = index;
            }
        });

        if (activeIndex >= 0) {
            activePointerId = event.pointerId;
            canvas.setPointerCapture(event.pointerId);
            event.preventDefault();
        }
    }

    /** 拖动时更新原图像素坐标，并限制角点不离开图片。 */
    function handlePointerMove(event) {
        if (activeIndex < 0 || event.pointerId !== activePointerId) {
            return;
        }
        const position = getImagePosition(event);
        points[activeIndex][0] = Math.max(0, Math.min(image.naturalWidth - 1, position.x));
        points[activeIndex][1] = Math.max(0, Math.min(image.naturalHeight - 1, position.y));
        draw();
        event.preventDefault();
    }

    /** 松开或取消触摸时结束拖动。 */
    function finishDragging(event) {
        if (event.pointerId !== activePointerId) {
            return;
        }
        activeIndex = -1;
        activePointerId = null;
        event.preventDefault();
    }

    /** 返回当前四角的原图像素坐标，供后端透视校正。 */
    function getPoints() {
        return copyPoints(points);
    }

    /** 恢复本次自动检测得到的四个角点。 */
    function resetPoints() {
        points = copyPoints(initialPoints);
        draw();
    }

    return { init, loadImage, getPoints, resetPoints, resizeCanvas };
})();
