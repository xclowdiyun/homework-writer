"use strict";

/*
 * 中英文界面切换（lang = zh / en）。
 * - 静态文字：元素上写 data-i18n="键"（纯文字）或 data-i18n-html="键"（含 <br> 的受信任文案）；
 *   属性用 data-i18n-attr="placeholder:键;aria-label:键"。
 * - 动态文字：用 I18n.set(元素, 键, 参数)，切换语言时会自动重新渲染；
 *   后端返回的原始提示用 I18n.setRaw / I18n.backend 处理。
 * - 语言选择顺序：地址栏 ?lang=en > 上次选择（localStorage）> 浏览器语言（中文→zh，其他→en）。
 */
window.I18n = (() => {
    const STORAGE_KEY = "homework_writer_lang";
    const SUPPORTED = ["zh", "en"];
    const HTML_LANG = { zh: "zh-CN", en: "en" };

    const messages = {
        zh: {
            "meta.title": "Homework Writer",
            "meta.description": "基于 3D 打印技术的手写作业识别与处理工具",
            "lang.label": "语言 / Language",

            "brand.subtitle": "手写作业识别与处理工具",
            "status.checking": "正在检查后端连接",
            "status.connected": "后端连接正常",
            "status.failed": "后端连接失败，请检查服务是否启动",

            "hero.stage": "01 · 拍照与上传",
            "hero.title": "拍下作业，<br>从这里开始。",
            "hero.description": "上传后自动寻找纸张四角，校正正面视角，再自动识别题目和写字区，最后人工确认并保存到数据库。",
            "upload.title": "选择作业图片",
            "upload.subtitle": "选择图片后将自动上传并检测纸张四角。",
            "upload.camera": "拍照",
            "upload.file": "上传文件",
            "upload.hint": "支持 JPG、JPEG、PNG、WEBP，单张不超过 {max} MB。",
            "upload.none": "尚未选择图片",
            "upload.uploading": "正在上传，请稍候……",
            "upload.success": "上传成功，正在准备纸张选框。",
            "upload.archived": "上传成功，原件已自动归类保存。",
            "upload.failed": "上传失败，请检查网络后重试。",
            "upload.badType": "只支持 JPG、JPEG、PNG、WEBP 图片。",
            "upload.tooBig": "图片不能超过 {max} MB。",

            "preview.alt": "已选择的作业图片预览",
            "preview.label": "上传结果",
            "preview.title": "原件已保存",
            "preview.imageId": "图片 ID",
            "preview.path": "原图路径",

            "crop.stage": "02 · 自动选框与校正",
            "crop.title": "确认纸张四个角",
            "crop.description": "拖动蓝色圆点调整位置，触摸时圆点周围也有操作区域。",
            "crop.canvasLabel": "纸张四角选框，可拖动四个角点",
            "crop.detectAgain": "重新自动检测",
            "crop.warp": "确认校正",
            "crop.detecting": "正在自动检测纸张四角……",
            "crop.found": "已自动找到纸张轮廓，请检查四角后确认校正。",
            "crop.notFound": "没有找到可靠的纸张轮廓，已生成整张图的边框，请手动拖动四角。",
            "crop.warping": "正在进行透视校正……",
            "crop.done": "校正完成，请在下方填写这张校正图对应的实际纸张尺寸。",
            "crop.loadFailed": "原图加载失败，请重新上传。",

            "corrected.stage": "03 · 实际尺寸与识别",
            "corrected.title": "校正结果与纸张尺寸",
            "corrected.alt": "透视校正后的作业图片",
            "corrected.pixels": "校正图片：{width} × {height} 像素",
            "paper.heading": "输入校正后纸张的实际尺寸",
            "paper.description": "宽度对应图片横向，长度对应图片纵向；单位 cm，最多两位小数。",
            "paper.widthLabel": "纸张宽度（cm）",
            "paper.heightLabel": "纸张长度（cm）",
            "paper.widthPlaceholder": "例如 21.00",
            "paper.heightPlaceholder": "例如 29.70",
            "paper.save": "保存尺寸",
            "paper.invalid": "请输入大于 0 的数字，最多保留两位小数，不能包含其他字符。",
            "paper.saving": "正在保存尺寸……",
            "paper.saved": "尺寸保存成功，可以开始识别题目。",
            "paper.result": "已保存：宽 {width} mm，长 {height} mm。",
            "paper.historyFilled": "已填入历史尺寸，请确认后保存。",
            "paper.historyHeading": "最近 10 次尺寸",
            "paper.historyEmpty": "暂无历史记录",

            "analyze.button": "开始识别题目",
            "analyze.needSize": "请先保存纸张尺寸。",
            "analyze.ready": "尺寸已就绪，点击上方按钮开始 OCR 识别。",
            "analyze.running": "正在识别题目，请稍候……",
            "analyze.done": "识别完成，请在下方检查框的位置。",
            "analyze.summary": "识别完成：{items} 道题，共 {lines} 行文字（模式 {mode}）。",

            "boxes.stage": "04 · 题目框与写字区",
            "boxes.title": "检查并调整识别结果",
            "boxes.description": "蓝色虚线是题目框，红色虚线是写字区。拖动框可移动，拖四角圆点可缩放，点空白处取消选中。",
            "boxes.addQuestion": "增加题目框",
            "boxes.addAnswer": "增加写字区",
            "boxes.delete": "删除选中",
            "boxes.canvasLabel": "题目框和写字区编辑画布",
            "boxes.selectionNone": "未选中任何框",
            "boxes.selectionNoneTotal": "未选中任何框，共 {total} 道题。",
            "boxes.selectedQuestion": "已选中题目 {n}，包含 {answers} 个写字区。",
            "boxes.selectedAnswer": "已选中题目 {n} 的写字区 {a}。",
            "boxes.textLabel": "题目文字（可人工修改）",
            "boxes.textPlaceholder": "选中一道题目后可修改文字",
            "boxes.ownerLabel": "该写字区所属题目",
            "boxes.ownerOption": "题目 {n}",
            "boxes.listHeading": "题目列表",
            "boxes.noText": "（无文字）",
            "boxes.itemSummary": "{summary} · {answers} 个写字区",
            "boxes.pictureFlag": "看图",
            "boxes.newQuestionText": "（人工新增题目，请补充文字）",
            "boxes.updated": "已更新选框，记得点击保存。",
            "boxes.pickQuestionFirst": "请先选中一道题目，再添加写字区。",
            "boxes.pickBoxToDelete": "请先选中要删除的框。",
            "boxes.pickAnswerFirst": "请先选中一个写字区。",
            "boxes.targetMissing": "目标题目不存在。",
            "boxes.answerGone": "这个写字区已经不存在，请重新选中。",
            "boxes.loadFailed": "校正图片加载失败，请重试。",

            "save.button": "保存到数据库",
            "save.saving": "正在保存到数据库……",
            "save.success": "保存成功。",
            "save.result": "作业编号 {id}，共保存 {count} 道题。数据已写入 data/round1.db。",

            "footer.note": "第一轮识别与保存",
            "error.generic": "请求失败，请稍后重试。"
        },

        en: {
            "meta.title": "Homework Writer",
            "meta.description": "Handwritten homework recognition and processing tool for a 3D-printed writing robot",
            "lang.label": "Language / 语言",

            "brand.subtitle": "Handwritten homework recognition & processing",
            "status.checking": "Checking backend connection",
            "status.connected": "Backend connected",
            "status.failed": "Backend connection failed. Is the server running?",

            "hero.stage": "01 · Photo & upload",
            "hero.title": "Snap your homework,<br>start right here.",
            "hero.description": "After upload the page corners are found automatically and the view is straightened, then questions and writing areas are detected. You review the result and save it to the database.",
            "upload.title": "Choose a homework image",
            "upload.subtitle": "The image is uploaded and the page corners are detected automatically.",
            "upload.camera": "Take photo",
            "upload.file": "Upload file",
            "upload.hint": "JPG, JPEG, PNG or WEBP, up to {max} MB each.",
            "upload.none": "No image selected yet",
            "upload.uploading": "Uploading, please wait…",
            "upload.success": "Upload complete. Preparing the page outline.",
            "upload.archived": "Upload complete. The original has been filed.",
            "upload.failed": "Upload failed. Check your network and try again.",
            "upload.badType": "Only JPG, JPEG, PNG and WEBP images are supported.",
            "upload.tooBig": "The image must not exceed {max} MB.",

            "preview.alt": "Preview of the selected homework image",
            "preview.label": "Upload result",
            "preview.title": "Original saved",
            "preview.imageId": "Image ID",
            "preview.path": "Original image path",

            "crop.stage": "02 · Auto outline & correction",
            "crop.title": "Confirm the four page corners",
            "crop.description": "Drag the blue dots into place. On touch screens the area around each dot is draggable too.",
            "crop.canvasLabel": "Page corner outline with four draggable corner points",
            "crop.detectAgain": "Detect again",
            "crop.warp": "Confirm correction",
            "crop.detecting": "Detecting page corners automatically…",
            "crop.found": "Page outline found. Check the four corners, then confirm the correction.",
            "crop.notFound": "No reliable page outline was found, so the whole image is outlined. Drag the four corners by hand.",
            "crop.warping": "Applying perspective correction…",
            "crop.done": "Correction done. Enter the real paper size of this corrected image below.",
            "crop.loadFailed": "Failed to load the original image. Please upload it again.",

            "corrected.stage": "03 · Real size & recognition",
            "corrected.title": "Corrected image & paper size",
            "corrected.alt": "Homework image after perspective correction",
            "corrected.pixels": "Corrected image: {width} × {height} px",
            "paper.heading": "Enter the real size of the corrected paper",
            "paper.description": "Width is the horizontal side of the image, height the vertical side. Unit: cm, at most two decimals.",
            "paper.widthLabel": "Paper width (cm)",
            "paper.heightLabel": "Paper height (cm)",
            "paper.widthPlaceholder": "e.g. 21.00",
            "paper.heightPlaceholder": "e.g. 29.70",
            "paper.save": "Save size",
            "paper.invalid": "Enter numbers greater than 0 with at most two decimals and no other characters.",
            "paper.saving": "Saving size…",
            "paper.saved": "Size saved. You can start recognizing questions.",
            "paper.result": "Saved: width {width} mm, height {height} mm.",
            "paper.historyFilled": "A previous size was filled in. Check it, then save.",
            "paper.historyHeading": "Last 10 sizes",
            "paper.historyEmpty": "No history yet",

            "analyze.button": "Recognize questions",
            "analyze.needSize": "Save the paper size first.",
            "analyze.ready": "Size is ready. Click the button above to start OCR.",
            "analyze.running": "Recognizing questions, please wait…",
            "analyze.done": "Recognition finished. Check the box positions below.",
            "analyze.summary": "Done: {items} questions, {lines} text lines (mode: {mode}).",

            "boxes.stage": "04 · Question boxes & writing areas",
            "boxes.title": "Check and adjust the result",
            "boxes.description": "Blue dashed boxes are questions, red dashed boxes are writing areas. Drag a box to move it, drag a corner dot to resize it, click empty space to deselect.",
            "boxes.addQuestion": "Add question box",
            "boxes.addAnswer": "Add writing area",
            "boxes.delete": "Delete selected",
            "boxes.canvasLabel": "Canvas for editing question boxes and writing areas",
            "boxes.selectionNone": "Nothing selected",
            "boxes.selectionNoneTotal": "Nothing selected, {total} questions in total.",
            "boxes.selectedQuestion": "Question {n} selected, with {answers} writing area(s).",
            "boxes.selectedAnswer": "Writing area {a} of question {n} selected.",
            "boxes.textLabel": "Question text (editable)",
            "boxes.textPlaceholder": "Select a question to edit its text",
            "boxes.ownerLabel": "Question this writing area belongs to",
            "boxes.ownerOption": "Question {n}",
            "boxes.listHeading": "Question list",
            "boxes.noText": "(no text)",
            "boxes.itemSummary": "{summary} · {answers} writing area(s)",
            "boxes.pictureFlag": "Picture",
            "boxes.newQuestionText": "(Manually added question, please fill in the text)",
            "boxes.updated": "Boxes updated. Remember to save.",
            "boxes.pickQuestionFirst": "Select a question first, then add a writing area.",
            "boxes.pickBoxToDelete": "Select the box you want to delete first.",
            "boxes.pickAnswerFirst": "Select a writing area first.",
            "boxes.targetMissing": "The target question does not exist.",
            "boxes.answerGone": "This writing area no longer exists. Please select again.",
            "boxes.loadFailed": "Failed to load the corrected image. Please try again.",

            "save.button": "Save to database",
            "save.saving": "Saving to the database…",
            "save.success": "Saved.",
            "save.result": "Assignment #{id}, {count} questions saved to data/round1.db.",

            "footer.note": "Round 1: recognize & save",
            "error.generic": "Request failed. Please try again later."
        }
    };

    // 后端目前返回中文提示；英文界面按原文精确匹配翻译，匹配不到就原样显示。
    const backendExact = new Map([
        ["图片 ID 格式不正确。", "The image ID format is invalid."],
        ["找不到这张图片，请重新上传。", "Image not found. Please upload it again."],
        ["原始图片不存在，请重新上传。", "The original image does not exist. Please upload it again."],
        ["校正图片不存在，请先完成四角校正。", "The corrected image does not exist. Finish the corner correction first."],
        ["图片内容为空，请重新选择。", "The image is empty. Please choose another one."],
        ["只支持有效的 JPG、JPEG、PNG、WEBP 图片。", "Only valid JPG, JPEG, PNG and WEBP images are supported."],
        ["无法读取这张图片，请重新上传有效图片。", "This image cannot be read. Please upload a valid image."],
        ["四角坐标格式不正确。", "The corner coordinates are malformed."],
        ["四角坐标超出图片范围，请重新调整。", "The corner coordinates are outside the image. Please adjust them."],
        ["选框太小，请重新拖动四个角。", "The outline is too small. Drag the four corners again."],
        ["校正图片保存失败，请重试。", "Failed to save the corrected image. Please try again."],
        ["纸张尺寸必须是数字。", "The paper size must be a number."],
        ["纸张尺寸必须大于 0。", "The paper size must be greater than 0."],
        ["纸张尺寸最多保留两位小数。", "The paper size allows at most two decimals."],
        ["校正图片无法读取。", "The corrected image cannot be read."],
        ["无法读取校正图片，请重新完成校正。", "The corrected image cannot be read. Please redo the correction."],
        ["发送前压缩图片失败，请重试。", "Failed to compress the image before sending. Please try again."],
        ["还没有配置云端 OCR 密钥。请在 .env 中填写 HOMEWORK_WRITER_OCR_API_KEY，然后重新启动网站。",
            "The cloud OCR key is not configured. Set HOMEWORK_WRITER_OCR_API_KEY in .env and restart the site."],
        ["云端 OCR 超时，请检查网络后重试。", "The cloud OCR timed out. Check your network and try again."],
        ["云端 OCR 密钥无效，请检查 .env 中的 API Key。", "The cloud OCR key is invalid. Check the API key in .env."],
        ["云端 OCR 返回的不是 JSON，请检查接口地址。", "The cloud OCR did not return JSON. Check the API URL."],
        ["OCR 服务返回的内容不是有效结构。", "The OCR service returned an invalid structure."],
        ["OCR 没有返回可用的文字行，请换一张更清晰的图片。", "OCR returned no usable text lines. Try a clearer image."],
        ["本地 OCR 适配器尚未接入，请把 OCR 模式改为 api 或 mock。", "The local OCR adapter is not available yet. Set the OCR mode to api or mock."],
        ["没有识别到题目，请检查图片清晰度，或用人工方式添加题目框。", "No questions were recognized. Check the image sharpness or add question boxes by hand."],
        ["没有可保存的题目。", "There are no questions to save."],
        ["题目数量过多，请分批保存。", "Too many questions. Please save in batches."],
        ["请先填写并保存纸张实际尺寸。", "Enter and save the real paper size first."],
        ["找不到这次作业记录。", "Assignment record not found."]
    ]);
    const backendPatterns = [
        [/^图片不能超过 (\d+) MB。$/, "The image must not exceed $1 MB."],
        [/^无法连接云端 OCR：(.*)$/s, "Cannot reach the cloud OCR: $1"],
        [/^云端 OCR 返回错误（HTTP (\d+)），请稍后重试。$/, "The cloud OCR returned an error (HTTP $1). Please try again later."]
    ];

    const listeners = [];
    let lang = detectLanguage();

    function normalize(value) {
        const short = String(value || "").toLowerCase().slice(0, 2);
        return SUPPORTED.includes(short) ? short : "";
    }

    function detectLanguage() {
        const fromUrl = normalize(new URLSearchParams(window.location.search).get("lang"));
        if (fromUrl) {
            try { window.localStorage.setItem(STORAGE_KEY, fromUrl); } catch (error) { /* 隐私模式下忽略 */ }
            return fromUrl;
        }
        try {
            const saved = normalize(window.localStorage.getItem(STORAGE_KEY));
            if (saved) {
                return saved;
            }
        } catch (error) { /* 读取失败时按浏览器语言 */ }
        return normalize(navigator.language) === "zh" ? "zh" : "en";
    }

    /** 取翻译并替换 {参数}；当前语言缺失时退回中文，再退回键名。 */
    function t(key, params = {}) {
        const template = (messages[lang] && messages[lang][key]) ?? messages.zh[key] ?? key;
        return template.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
    }

    /** 写入动态文字，并记住键和参数，切换语言时自动重渲染。 */
    function set(element, key, params) {
        element.dataset.i18n = key;
        if (params) {
            element.dataset.i18nParams = JSON.stringify(params);
        } else {
            delete element.dataset.i18nParams;
        }
        element.textContent = t(key, params || {});
    }

    /** 写入不需要翻译的原文（如文件名），同时取消自动重渲染。 */
    function setRaw(element, text) {
        delete element.dataset.i18n;
        delete element.dataset.i18nParams;
        element.textContent = text;
    }

    /** 把后端中文提示翻译成当前语言；没有对应译文时原样返回。 */
    function backend(message) {
        if (lang === "zh" || typeof message !== "string") {
            return message;
        }
        if (backendExact.has(message)) {
            return backendExact.get(message);
        }
        for (const [pattern, replacement] of backendPatterns) {
            if (pattern.test(message)) {
                return message.replace(pattern, replacement);
            }
        }
        return message;
    }

    function readParams(element) {
        if (!element.dataset.i18nParams) {
            return {};
        }
        try {
            return JSON.parse(element.dataset.i18nParams);
        } catch (error) {
            return {};
        }
    }

    /** 重新渲染页面上所有带翻译标记的元素。 */
    function apply() {
        document.documentElement.lang = HTML_LANG[lang];
        document.title = t("meta.title");
        document.querySelectorAll("[data-i18n]").forEach((element) => {
            element.textContent = t(element.dataset.i18n, readParams(element));
        });
        document.querySelectorAll("[data-i18n-html]").forEach((element) => {
            element.innerHTML = t(element.dataset.i18nHtml);
        });
        document.querySelectorAll("[data-i18n-attr]").forEach((element) => {
            element.dataset.i18nAttr.split(";").forEach((pair) => {
                const [attribute, key] = pair.split(":").map((part) => part.trim());
                if (attribute && key) {
                    element.setAttribute(attribute, t(key));
                }
            });
        });
        document.querySelectorAll("[data-lang]").forEach((button) => {
            button.setAttribute("aria-pressed", String(button.dataset.lang === lang));
        });
    }

    function setLanguage(next) {
        const value = normalize(next);
        if (!value || value === lang) {
            return;
        }
        lang = value;
        try { window.localStorage.setItem(STORAGE_KEY, lang); } catch (error) { /* 忽略 */ }
        apply();
        listeners.forEach((listener) => listener(lang));
    }

    function onChange(listener) {
        listeners.push(listener);
    }

    document.querySelectorAll("[data-lang]").forEach((button) => {
        button.addEventListener("click", () => setLanguage(button.dataset.lang));
    });
    apply();

    return { t, set, setRaw, backend, apply, setLanguage, onChange, getLanguage: () => lang };
})();
