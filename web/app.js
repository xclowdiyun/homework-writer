"use strict";

const statusBox = document.getElementById("backend-status");
const statusText = document.getElementById("status-text");
const cameraButton = document.getElementById("camera-button");
const fileButton = document.getElementById("file-button");
const cameraInput = document.getElementById("camera-input");
const fileInput = document.getElementById("file-input");
const uploadHint = document.getElementById("upload-hint");
const uploadStatus = document.getElementById("upload-status");
const previewSection = document.getElementById("preview-section");
const imagePreview = document.getElementById("image-preview");
const selectedFile = document.getElementById("selected-file");
const uploadResult = document.getElementById("upload-result");
const imageId = document.getElementById("image-id");
const savedPath = document.getElementById("saved-path");
const cropSection = document.getElementById("crop-section");
const cropStatus = document.getElementById("crop-status");
const detectAgainButton = document.getElementById("detect-again-button");
const warpButton = document.getElementById("warp-button");
const correctedSection = document.getElementById("corrected-section");
const correctedPreview = document.getElementById("corrected-preview");
const correctedPath = document.getElementById("corrected-path");
const correctedPixels = document.getElementById("corrected-pixels");
const paperForm = document.getElementById("paper-form");
const paperWidth = document.getElementById("paper-width");
const paperHeight = document.getElementById("paper-height");
const saveSizeButton = document.getElementById("save-size-button");
const sizeStatus = document.getElementById("size-status");
const paperResult = document.getElementById("paper-result");
const historyEmpty = document.getElementById("history-empty");
const historyList = document.getElementById("history-list");
const analyzeButton = document.getElementById("analyze-button");
const analyzeStatus = document.getElementById("analyze-status");
const boxesSection = document.getElementById("boxes-section");
const boxStatus = document.getElementById("box-status");
const addQuestionButton = document.getElementById("add-question-button");
const addAnswerButton = document.getElementById("add-answer-button");
const deleteBoxButton = document.getElementById("delete-box-button");
const selectionInfo = document.getElementById("selection-info");
const questionText = document.getElementById("question-text");
const reassignRow = document.getElementById("reassign-row");
const answerOwner = document.getElementById("answer-owner");
const itemList = document.getElementById("item-list");
const saveAssignmentButton = document.getElementById("save-assignment-button");
const saveStatus = document.getElementById("save-status");
const saveResult = document.getElementById("save-result");

const allowedTypes = new Set(["image/jpeg", "image/png", "image/webp"]);
const allowedExtensions = new Set(["jpg", "jpeg", "png", "webp"]);
const historyCookieName = "homework_paper_sizes";

let previewUrl = "";
let maxUploadMb = 10;
let currentImageId = "";
let editorReady = false;
let paperSizeSaved = false;
let boxEditorReady = false;

/** 请求 JSON 接口，并统一提取后端错误提示。 */
async function requestJson(url, options = {}) {
    const response = await fetch(url, options);
    let data = null;
    try {
        data = await response.json();
    } catch (error) {
        data = null;
    }
    if (!response.ok) {
        const message = data && typeof data.detail === "string" ? data.detail : "请求失败，请稍后重试。";
        throw new Error(message);
    }
    return data;
}

/** 更新页面顶部的后端连接状态。 */
function setBackendStatus(type, message) {
    statusBox.className = `status ${type}`;
    statusText.textContent = message;
}

/** 请求健康检查接口，并读取本机上传大小限制。 */
async function checkBackendConnection() {
    setBackendStatus("checking", "正在检查后端连接");
    try {
        const data = await requestJson("/api/health");
        if (data.status !== "ok") {
            throw new Error("后端状态异常");
        }
        maxUploadMb = data.max_upload_mb;
        uploadHint.textContent = `支持 JPG、JPEG、PNG、WEBP，单张不超过 ${maxUploadMb} MB。`;
        setBackendStatus("connected", "后端连接正常");
    } catch (error) {
        console.error("后端连接检查失败：", error);
        setBackendStatus("failed", "后端连接失败，请检查服务是否启动");
    }
}

/** 更新上传区提示文字和颜色。 */
function setUploadStatus(message, type = "") {
    uploadStatus.textContent = message;
    uploadStatus.className = `upload-status ${type}`.trim();
}

/** 上传期间禁用两个入口，防止重复提交。 */
function setUploading(isUploading) {
    cameraButton.disabled = isUploading;
    fileButton.disabled = isUploading;
    cameraInput.disabled = isUploading;
    fileInput.disabled = isUploading;
}

/** 选择图片后显示本地预览，并隐藏上一张图的处理区域。 */
function showPreview(file) {
    if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
    }
    previewUrl = URL.createObjectURL(file);
    imagePreview.src = previewUrl;
    selectedFile.textContent = `${file.name} · ${(file.size / 1024 / 1024).toFixed(2)} MB`;
    previewSection.hidden = false;
    uploadResult.hidden = true;
    cropSection.hidden = true;
    correctedSection.hidden = true;
    boxesSection.hidden = true;
    paperSizeSaved = false;
    boxEditorReady = false;
}

/** 上传图片，成功后立即进入自动四角检测。 */
async function uploadImage(file) {
    const formData = new FormData();
    formData.append("file", file);
    setUploading(true);
    setUploadStatus("正在上传，请稍候……");

    try {
        const data = await requestJson("/api/upload", { method: "POST", body: formData });
        currentImageId = data.image_id;
        imageId.textContent = data.image_id;
        savedPath.textContent = data.original_image;
        uploadResult.hidden = false;
        setUploadStatus("上传成功，正在准备纸张选框。", "success");
        await prepareCropEditor(true);
    } catch (error) {
        console.error("图片上传失败：", error);
        setUploadStatus(error.message || "上传失败，请检查网络后重试。", "error");
    } finally {
        setUploading(false);
    }
}

/** 获取自动角点并加载 Canvas，检测失败时允许手动调整边框。 */
async function prepareCropEditor(shouldScroll = false) {
    if (!currentImageId) {
        return;
    }
    cropSection.hidden = false;
    correctedSection.hidden = true;
    boxesSection.hidden = true;
    editorReady = false;
    warpButton.disabled = true;
    detectAgainButton.disabled = true;
    cropStatus.className = "process-status";
    cropStatus.textContent = "正在自动检测纸张四角……";

    try {
        const data = await requestJson(`/api/upload/${currentImageId}/corners`);
        await window.CropEditor.loadImage(
            `/api/upload/${currentImageId}/source`,
            data.points,
        );
        editorReady = true;
        warpButton.disabled = false;
        cropStatus.textContent = data.detected
            ? "已自动找到纸张轮廓，请检查四角后确认校正。"
            : "没有找到可靠的纸张轮廓，已生成页面边框，请手动拖动四角。";
        cropStatus.classList.add(data.detected ? "success" : "warning");
        setUploadStatus("上传成功，原件已自动归类保存。", "success");
        if (shouldScroll) {
            cropSection.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    } catch (error) {
        console.error("四角检测失败：", error);
        cropStatus.textContent = error.message;
        cropStatus.classList.add("error");
    } finally {
        detectAgainButton.disabled = false;
    }
}

/** 把确认后的四角坐标发送给后端，显示校正图片和尺寸表单。 */
async function createCorrectedImage() {
    if (!editorReady) {
        return;
    }
    warpButton.disabled = true;
    detectAgainButton.disabled = true;
    cropStatus.className = "process-status";
    cropStatus.textContent = "正在进行透视校正……";

    try {
        const data = await requestJson(`/api/upload/${currentImageId}/warp`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ points: window.CropEditor.getPoints() }),
        });
        correctedPreview.src = `${data.corrected_url}?time=${Date.now()}`;
        correctedPath.textContent = data.corrected_image;
        correctedPixels.textContent = `校正图片：${data.image_width_px} × ${data.image_height_px} 像素`;
        correctedSection.hidden = false;
        boxesSection.hidden = true;
        paperSizeSaved = false;
        analyzeButton.disabled = true;
        analyzeStatus.className = "process-status";
        analyzeStatus.textContent = "请先保存纸张尺寸。";
        paperResult.hidden = true;
        sizeStatus.textContent = "";
        cropStatus.textContent = "校正完成，请在下方填写这张校正图对应的实际纸张尺寸。";
        cropStatus.classList.add("success");
        correctedSection.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
        console.error("透视校正失败：", error);
        cropStatus.textContent = error.message;
        cropStatus.classList.add("error");
        warpButton.disabled = false;
    } finally {
        detectAgainButton.disabled = false;
    }
}

/** 检查 cm 输入是否为大于 0 且最多两位小数的数字。 */
function isValidPaperSize(value) {
    return /^\d+(\.\d{1,2})?$/.test(value) && Number(value) > 0;
}

/** 从 Cookie 读取 URL 编码的 JSON 尺寸历史。 */
function readPaperHistory() {
    const cookie = document.cookie.split("; ").find((item) => item.startsWith(`${historyCookieName}=`));
    if (!cookie) {
        return [];
    }
    try {
        const json = decodeURIComponent(cookie.slice(historyCookieName.length + 1));
        const history = JSON.parse(json);
        if (!Array.isArray(history)) {
            return [];
        }
        return history.filter((item) => isValidPaperSize(item.width) && isValidPaperSize(item.height)).slice(0, 10);
    } catch (error) {
        console.warn("尺寸历史 Cookie 无法读取，已忽略。", error);
        return [];
    }
}

/** 在页面显示最近尺寸按钮，点击即可回填。 */
function renderPaperHistory() {
    const history = readPaperHistory();
    historyList.replaceChildren();
    historyEmpty.hidden = history.length > 0;

    history.forEach((item) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "history-button";
        button.textContent = `${item.width} × ${item.height} cm`;
        button.addEventListener("click", () => {
            paperWidth.value = item.width;
            paperHeight.value = item.height;
            sizeStatus.className = "process-status";
            sizeStatus.textContent = "已填入历史尺寸，请确认后保存。";
        });
        historyList.appendChild(button);
    });
}

/** 把成功保存的尺寸去重后加入 Cookie，只保留最近 10 次。 */
function savePaperHistory(width, height) {
    const history = readPaperHistory().filter((item) => item.width !== width || item.height !== height);
    history.unshift({ width, height });
    const json = JSON.stringify(history.slice(0, 10));
    document.cookie = `${historyCookieName}=${encodeURIComponent(json)}; path=/; max-age=31536000; SameSite=Lax`;
    renderPaperHistory();
}

/** 校验并保存纸张尺寸，后端统一转换为 mm。 */
async function savePaperSize(event) {
    event.preventDefault();
    const width = paperWidth.value.trim();
    const height = paperHeight.value.trim();
    sizeStatus.className = "process-status";
    paperResult.hidden = true;

    if (!isValidPaperSize(width) || !isValidPaperSize(height)) {
        sizeStatus.textContent = "请输入大于 0 的数字，最多保留两位小数，不能包含其他字符。";
        sizeStatus.classList.add("error");
        return;
    }

    saveSizeButton.disabled = true;
    sizeStatus.textContent = "正在保存尺寸……";
    try {
        const data = await requestJson(`/api/upload/${currentImageId}/paper-size`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ width_cm: width, height_cm: height }),
        });
        const normalizedWidth = Number(width).toFixed(2);
        const normalizedHeight = Number(height).toFixed(2);
        paperWidth.value = normalizedWidth;
        paperHeight.value = normalizedHeight;
        savePaperHistory(normalizedWidth, normalizedHeight);
        sizeStatus.textContent = "尺寸保存成功，可以开始识别题目。";
        sizeStatus.classList.add("success");
        paperResult.textContent = `已保存：宽 ${data.paper_width_mm} mm，长 ${data.paper_height_mm} mm。`;
        paperResult.hidden = false;
        paperSizeSaved = true;
        analyzeButton.disabled = false;
        analyzeStatus.className = "process-status";
        analyzeStatus.textContent = "尺寸已就绪，点击上方按钮开始 OCR 识别。";
    } catch (error) {
        console.error("尺寸保存失败：", error);
        sizeStatus.textContent = error.message;
        sizeStatus.classList.add("error");
    } finally {
        saveSizeButton.disabled = false;
    }
}

/** 调用 OCR 与题目划分接口，并把结果交给选框编辑器。 */
async function analyzePage() {
    if (!currentImageId || !paperSizeSaved) {
        return;
    }
    analyzeButton.disabled = true;
    analyzeStatus.className = "process-status";
    analyzeStatus.textContent = "正在识别题目，请稍候……";

    try {
        const data = await requestJson(`/api/analyze/${currentImageId}`, { method: "POST" });
        boxesSection.hidden = false;
        boxStatus.className = "process-status";
        boxStatus.textContent = `识别完成：${data.items.length} 道题，共 ${data.ocr_line_count} 行文字（模式 ${data.ocr_mode}）。`;
        boxStatus.classList.add("success");
        // 先打开面板开关，编辑器载入完成时会立即回调一次选中状态。
        boxEditorReady = true;
        await window.BoxEditor.load(`${data.corrected_url}?time=${Date.now()}`, data.items);
        renderPanel(null, window.BoxEditor.getItems());
        analyzeStatus.textContent = "识别完成，请在下方检查框的位置。";
        analyzeStatus.classList.add("success");
        boxesSection.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
        console.error("题目识别失败：", error);
        analyzeStatus.textContent = error.message;
        analyzeStatus.classList.add("error");
        analyzeButton.disabled = false;
    }
}

/** 刷新右侧面板：选中信息、题目文字、归属选择和题目列表。 */
function renderPanel(selection, items) {
    if (!boxEditorReady) {
        return;
    }
    const total = items.length;
    if (!selection) {
        selectionInfo.textContent = `未选中任何框，共 ${total} 道题。`;
        questionText.value = "";
        questionText.disabled = true;
        reassignRow.hidden = true;
    } else {
        const item = items[selection.itemIndex];
        if (selection.kind === "question") {
            selectionInfo.textContent = `已选中题目 ${selection.itemIndex + 1}，包含 ${item.answer_boxes.length} 个写字区。`;
            questionText.disabled = false;
        } else {
            selectionInfo.textContent = `已选中题目 ${selection.itemIndex + 1} 的写字区 ${selection.answerIndex + 1}。`;
            questionText.disabled = true;
        }
        questionText.value = item.question_text;

        answerOwner.replaceChildren();
        items.forEach((option, index) => {
            const element = document.createElement("option");
            element.value = String(index);
            element.textContent = `题目 ${index + 1}`;
            answerOwner.appendChild(element);
        });
        answerOwner.value = String(selection.itemIndex);
        reassignRow.hidden = selection.kind !== "answer";
    }

    itemList.replaceChildren();
    items.forEach((item, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "item-button";
        if (selection && selection.itemIndex === index) {
            button.classList.add("active");
        }

        const number = document.createElement("span");
        number.className = "item-number";
        number.textContent = String(index + 1);

        const text = document.createElement("span");
        text.className = "item-text";
        const summary = item.question_text.replace(/\s+/g, " ").slice(0, 28);
        text.textContent = `${summary || "（无文字）"} · ${item.answer_boxes.length} 个写字区`;

        button.append(number, text);
        if (item.has_picture) {
            const flag = document.createElement("span");
            flag.className = "item-flag";
            flag.textContent = "看图";
            button.appendChild(flag);
        }
        button.addEventListener("click", () => {
            window.BoxEditor.select("question", index);
        });
        itemList.appendChild(button);
    });
}

/** 保存最终编辑结果到数据库。 */
async function saveAssignment() {
    if (!currentImageId || !boxEditorReady) {
        return;
    }
    saveAssignmentButton.disabled = true;
    saveStatus.className = "process-status";
    saveStatus.textContent = "正在保存到数据库……";
    saveResult.hidden = true;

    try {
        const data = await requestJson(`/api/save/${currentImageId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ items: window.BoxEditor.getItems() }),
        });
        saveStatus.textContent = "保存成功。";
        saveStatus.classList.add("success");
        saveResult.textContent = `作业编号 ${data.assignment_id}，共保存 ${data.item_count} 道题。数据已写入 data/round1.db。`;
        saveResult.hidden = false;
    } catch (error) {
        console.error("保存失败：", error);
        saveStatus.textContent = error.message;
        saveStatus.classList.add("error");
    } finally {
        saveAssignmentButton.disabled = false;
    }
}

/** 检查文件类型和大小，再预览并上传。 */
function handleFileSelection(event) {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) {
        return;
    }
    const extension = file.name.split(".").pop().toLowerCase();
    if (!allowedTypes.has(file.type) && !allowedExtensions.has(extension)) {
        setUploadStatus("只支持 JPG、JPEG、PNG、WEBP 图片。", "error");
        return;
    }
    if (file.size > maxUploadMb * 1024 * 1024) {
        setUploadStatus(`图片不能超过 ${maxUploadMb} MB。`, "error");
        return;
    }

    showPreview(file);
    uploadImage(file);
}

/** 统一处理选框按钮的提示信息。 */
function applyEditorMessage(message) {
    boxStatus.className = "process-status";
    if (message) {
        boxStatus.textContent = message;
        boxStatus.classList.add("error");
        return false;
    }
    boxStatus.textContent = "已更新选框，记得点击保存。";
    boxStatus.classList.add("success");
    return true;
}

cameraButton.addEventListener("click", () => cameraInput.click());
fileButton.addEventListener("click", () => fileInput.click());
cameraInput.addEventListener("change", handleFileSelection);
fileInput.addEventListener("change", handleFileSelection);
detectAgainButton.addEventListener("click", () => prepareCropEditor(false));
warpButton.addEventListener("click", createCorrectedImage);
paperForm.addEventListener("submit", savePaperSize);
analyzeButton.addEventListener("click", analyzePage);
saveAssignmentButton.addEventListener("click", saveAssignment);

addQuestionButton.addEventListener("click", () => {
    window.BoxEditor.addQuestion();
    applyEditorMessage("");
});
addAnswerButton.addEventListener("click", () => {
    applyEditorMessage(window.BoxEditor.addAnswer());
});
deleteBoxButton.addEventListener("click", () => {
    applyEditorMessage(window.BoxEditor.deleteSelected());
});
questionText.addEventListener("input", () => {
    window.BoxEditor.updateQuestionText(questionText.value);
});
answerOwner.addEventListener("change", () => {
    applyEditorMessage(window.BoxEditor.reassignAnswer(Number(answerOwner.value)));
});

window.addEventListener("beforeunload", () => {
    if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
    }
});

window.CropEditor.init(document.getElementById("crop-canvas"));
window.BoxEditor.init(document.getElementById("box-canvas"), renderPanel);

document.addEventListener("DOMContentLoaded", () => {
    checkBackendConnection();
    renderPaperHistory();
});