# Homework Writer

**简体中文** | [English](README.md)

基于 Python、FastAPI 和原生 HTML/CSS/JavaScript 的手写作业识别与处理网站，为后续 3D 打印手写机器人准备数据。

**当前完成阶段 1–9：拍照上传 → 自动四角检测 → 透视校正 → 实际尺寸记录 → OCR 识别 → 题目与写字区划分 → 选框人工编辑 → 看图题裁剪 → 第一轮入库。**

不做的事情（刻意保留）：AI 答题、生成答案、分析图片内容、生成 G-code、连接打印机、第二/三轮逻辑。

## 1. 完整流程

1. **拍照或上传**：手机用 `capture="environment"` 调起后置相机，电脑可选择本地文件。支持 JPG / JPEG / PNG / WEBP。
2. **自动归类**：后端按真实文件头校验格式，存到 `data/uploads/图片ID/original.扩展名`，每张图一个独立目录。
3. **自动四角检测**：缩放后用 OpenCV 找最大四边形；找不到就退回整张图的四个角点（不再内缩，免得切掉页边题号）并标记 `detected=false`，由你手动拖动。
4. **人工微调 + 透视校正**：Canvas 四点拖拽（Pointer Events，命中半径 24px），`warpPerspective` 输出 `data/pages/图片ID/corrected.png`。
5. **记录实际尺寸**：输入纸张宽/长（cm，最多两位小数），换算成 mm 存到同目录 `paper_size.json`，最近 10 次写进 Cookie。
6. **OCR**：发送前先做预处理（压平阴影、抹掉纸张背面透过来的字，见 3.3），默认调用云端文档解析接口（`HOMEWORK_WRITER_OCR_MODE=api`），返回的三种可能结构都会归一化成统一的文字行，低置信度噪声行会被丢弃。原始结果另存 `data/ocr/图片ID.json`。
7. **题目与写字区划分**：按题号切题，选项/填空找括号与下划线生成写字区，解答题按纸张比例留白。
8. **看图题**：命中关键词（如下图、如图、图中……）的题目生成 `has_picture=true`，并把题目区域裁到 `data/crops/图片ID/q序号.png`，**不分析图片内容**。
9. **选框编辑 + 入库**：可增、删、移动、缩放题目框和写字区，可改题目文字、改写字区归属，最后写入 `data/round1.db` 的 `assignment` 与 `item` 两张表。

## 2. 环境要求与依赖安装

建议 Python 3.11。在项目目录打开 PowerShell：

```powershell
cd D:\3dprinthomework\homework-writer
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

不能激活虚拟环境时直接用虚拟环境里的解释器：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3. 配置 .env

项目提供两个文件：

- `.env`：本机实际配置，已被 Git 忽略，**不要提交**。
- `.env.example`：完整配置要求与注释，可提交。

新电脑首次使用：

```powershell
Copy-Item .env.example .env
```

| 环境变量 | 用途 |
| --- | --- |
| `HOMEWORK_WRITER_HOST` | 监听地址，手机局域网访问用 `0.0.0.0` |
| `HOMEWORK_WRITER_PORT` | 网站端口，默认 `8000` |
| `HOMEWORK_WRITER_DATA_DIR` | 运行时数据目录，相对路径以项目根为基准 |
| `HOMEWORK_WRITER_UPLOAD_MAX_MB` | 单张图片最大 MB 数，必须大于 0 |
| `HOMEWORK_WRITER_OCR_MODE` | `api`（云端，默认）/ `mock`（离线测试数据）/ `local`（预留未接入） |
| `HOMEWORK_WRITER_OCR_API_URL` | 云端文档解析接口地址 |
| `HOMEWORK_WRITER_OCR_API_KEY` | 云端 Access Token，只写本机 `.env`，不要带 `token ` 前缀 |
| `HOMEWORK_WRITER_OCR_API_TIMEOUT` | 单次请求超时秒数 |
| `HOMEWORK_WRITER_OCR_MAX_SIDE` | 发送前限制长边像素，超了就等比缩小，`0` 表示不缩放 |
| `HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY` | 发送格式的 JPEG 质量（1–95），`0` 表示发送无损 PNG |
| `HOMEWORK_WRITER_OCR_PREPROCESS` | 发送前预处理（压平光照、抹掉背面透字），`1` 开（默认）/ `0` 关 |
| `HOMEWORK_WRITER_OCR_PREPROCESS_LOW` / `_HIGH` | 预处理色阶范围，默认 `0.40` / `0.68`，见 3.3 |
| `HOMEWORK_WRITER_OCR_MIN_CONFIDENCE` | 低于该置信度的文字行当噪声丢弃（括号、下划线除外），默认 `0.5`，`0` 不过滤 |
| `HOMEWORK_WRITER_OCR_LOCAL_ENGINE` / `_MODEL_PATH` | 本地 OCR 预留配置 |
| `HOMEWORK_WRITER_MAX_ANSWER_BOX_RATIO` | 自动生成的写字区最大高度，按纸张高度比例 |
| `HOMEWORK_WRITER_PICTURE_KEYWORDS` | 看图题关键词，英文逗号分隔 |

`.env.example` 末尾的 `HOMEWORK_WRITER_LLM_*` 只是未来占位，程序不读取。

**密钥没填时不会崩**：点“开始识别题目”会提示“还没有配置云端 OCR 密钥”。想先跑通流程，把 `HOMEWORK_WRITER_OCR_MODE` 改成 `mock` 即可，用的是固定测试文字。

### 3.1 发送体积是怎么控制的

**上传不压缩**：`/api/upload` 把收到的字节原样写进 `data/uploads/图片ID/original.扩展名`，不重新编码、不缩放。

**校正图会变大**：OCR 吃的是 `data/pages/图片ID/corrected.png`，用 PNG 无损保存。实测一张 4.9 MB 手机照片，校正后是 3333×4439、约 14 MB；再 base64 编码后请求体接近 19 MB，传输慢且容易触发接口上限或超时。

**所以发送前单独压一份**（只影响发出去的副本，`corrected.png` 保持原样）：

1. 长边超过 `HOMEWORK_WRITER_OCR_MAX_SIDE` 就等比缩小，A4 长边 3500 约等于 300 DPI；
2. 按 `HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY` 转成 JPEG 发送，`fileType` 仍是 1；
3. 同一张图实测 14 MB → 约 1 MB，请求体约 1.4 MB，字迹细节基本无损。

想对比“原图直发”和“压缩后发送”的识别差异：把 `SEND_JPEG_QUALITY` 改 0、`MAX_SIDE` 改 0，重启后重跑同一张图，对比 `data/ocr/图片ID.json` 里的文字行即可。

**分辨率本身没被程序降低**：校正图的像素数只取决于拍照时纸张在画面里占了多少像素。一张 1600×2000 的照片拍整页 A4，校正后就是 847×1387（约 100 DPI），字迹偏糊；纸占满画面才能到 300 DPI 以上。

### 3.2 切题是怎么做的

云端返回的坐标是**按实际发送的那张图**算的。发送前缩过，坐标就得按比例放大回校正图尺寸，否则题目框会整体偏小偏左上（`ocr_base.normalize_payload` 的 `source_width/source_height` 负责这件事）。

切题优先用云端返回的版面块 `parsing_res_list`：

1. 每行文字按中心点归到所属版面块，块内的行再合并成行；
2. 窄且贴页面右侧的块当成材料栏（如“居民公约”），文字按纵向重叠补进对应题目，不参与切题；
3. 其余块按 y 排序后顺序扫描，只有行首是 `23.（2024夏学考）` 这种“数字.+括号”才算新题，“一、二、”这类小节标题不再当题号；
4. 选择题认不出“（ ）”时，在题干末行右侧（正文右边界附近）补一个写字区，避免整题 0 写字区。

没有版面块时才退回按竖直空白带分栏的老逻辑。想离线验证切题效果，用 `data/raw_sample.json` 里的原始返回跑一遍即可，不必重新调接口。

### 3.3 识别效果差时：是图片问题，还是接口问题？

先看 `data/ocr/图片ID.json`：整页平均置信度低、夹杂 `ro dod aw sH` 这类乱码，通常是**图片本身**的问题，不是接口坏了。

实测一张英语作业（薄纸 + 强光，背面的字透到正面，还有手影）：

| 发送内容 | 平均置信度 | 结果 |
| --- | --- | --- |
| 手机原图直发 | 0.71 | 满屏乱码，43–45 题正文被背面透字污染 |
| 校正图（旧流程：缩放 + JPEG） | 0.71 | 同样乱码 |
| 校正图 + 预处理（现流程） | 0.96 | 正文完整、置信度 0.99–1.00 |

原图和旧流程同样出错、预处理后立刻正常，说明云端接口本身没问题，是它把“背面透字”当成正文读了。所以做了两件事：

1. **预处理**（`app/services/preprocess.py`）：先用大范围背景估计去掉阴影和光照不均，再做一次色阶——印刷字最深（归一化亮度约 0.15–0.35），背面透字明显更浅（约 0.6–0.85），高于 `HIGH` 的统统抹白。只处理发出去的副本，`corrected.png` 不变。字迹发虚就调大 `HIGH`（如 0.75），透字还在就调小（如 0.62）。
2. **丢弃低置信度噪声行**：白边、横线附近被误认的单个字符会被丢弃；单独的“）”“（”、下划线等写字区定位符号不受影响。

另一个真正的代码问题：以前找不到纸张轮廓时，兜底边框向内缩 2%，纸张占满画面的照片会被切掉页边（如把 “24.” 的 “2” 切掉，OCR 只读到 “4.”）。现在兜底边框就是整张图。**改完后已有的校正图要重新“确认校正”才会生效。**

拍照建议：纸背面尽量垫一张白纸或深色垫板，避免强光斜照，纸张占满画面，手和手机不要挡光。

## 4. 启动网站

推荐双击项目根目录的 **`start.cmd`**（等于运行 `run.ps1`）。脚本会自动切到项目目录、用 `.venv` 里的解释器启动服务，并提示访问地址。

也可以用 PowerShell 手动启动（必须在项目目录下执行，否则会报 `ModuleNotFoundError: No module named 'app'`）：

```powershell
cd D:\3dprinthomework\homework-writer
.\.venv\Scripts\python.exe -m app.main
```

**这个窗口就是服务本身**：关掉窗口或按 `Ctrl+C`，服务立即停止，端口 8000 随之释放，不会在后台残留进程。看到 `Uvicorn running on http://0.0.0.0:8000` 就表示启动成功。

不要用 `Start-Process ... -WindowStyle Hidden` 之类的方式把服务藏到后台：那样关掉窗口服务还在跑，反复启动会堆出一堆监听同一端口的进程。

检查端口有没有被占用：

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen
```

有输出说明还有服务在跑，用返回的 `OwningProcess` 结束它：

```powershell
Stop-Process -Id <OwningProcess> -Force
```

改了 `.env` 之后必须重启进程（`Ctrl+C` 再重新运行），刷新浏览器不会生效。

## 5. 访问与操作

- 电脑首页：<http://127.0.0.1:8000>
- 健康检查：<http://127.0.0.1:8000/api/health>
- API 文档：<http://127.0.0.1:8000/api/docs>

操作顺序：

1. 拍照或上传一张作业图片。
2. 在 02 段检查四个蓝点，拖到纸张四角，点“确认校正”。
3. 在 03 段输入纸张宽、长（cm），点“保存尺寸”。
4. 点“开始识别题目”，等 04 段出现蓝色题目框和红色写字区。
5. 在 04 段修正：拖框移动、拖四角缩放、增删框、改题目文字、改写字区归属。
6. 点“保存到数据库”，页面会显示作业编号和题目数量。

**界面语言**：右上角可切换“中文 / English”，选择会记在浏览器里；也可以用 `http://127.0.0.1:8000/?lang=en` 或 `?lang=zh` 直接指定。页面的 `<html lang>` 会随之变成 `zh-CN` 或 `en`。首次访问按浏览器语言选择（中文浏览器显示中文，其他显示英文）。文案集中在 `web/i18n.js`，新增语言只需在里面再加一份字典。后端返回的错误提示目前是中文，英文界面会按原文翻译，没有对应译文时原样显示。

## 6. 手机局域网访问

1. 电脑与手机连同一个 Wi-Fi，`.env` 保持 `HOMEWORK_WRITER_HOST=0.0.0.0`。
2. `ipconfig` 查 WLAN 的 IPv4，例如 `192.168.1.208`。
3. 手机浏览器打开 `http://192.168.1.208:8000`（换成实际地址）。
4. 点“拍照”，允许相机权限。

电脑能访问而手机不能时，检查 Windows 防火墙是否允许 Python 在专用网络通信，以及路由器是否开了设备隔离。不要把服务暴露到公网。

## 7. 响应式测试

1. 按 `F12`，再按 `Ctrl+Shift+M` 打开设备工具栏。
2. 分别测 `360×800`、`390×844`、`1440×900`。
3. 检查没有横向滚动条、按钮触摸区 ≥44px、正文 ≥16px。
4. 04 段在手机上画布与面板上下堆叠，宽屏（≥900px）才左右分栏。

## 8. 接口清单

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| GET | `/` | 首页 |
| GET | `/api/health` | 通信检查，返回上传大小限制 |
| POST | `/api/upload` | 上传并校验图片，自动归类保存 |
| GET | `/api/upload/{image_id}/source` | 原图 |
| GET | `/api/upload/{image_id}/corrected` | 校正图 |
| GET | `/api/upload/{image_id}/corners` | 自动检测纸张四角坐标 |
| POST | `/api/upload/{image_id}/warp` | 四点透视校正，生成 corrected.png |
| POST | `/api/upload/{image_id}/paper-size` | 保存实际纸张尺寸（cm → mm） |
| POST | `/api/analyze/{image_id}` | OCR + 题目划分 + 看图题裁剪 |
| POST | `/api/save/{image_id}` | 保存编辑后的题目框与写字区 |
| GET | `/api/assignment/{id}` | 读取已保存的一条作业 |

## 9. 数据落盘结构

```text
data/
├── uploads/图片ID/original.jpg          # 原图
├── pages/图片ID/corrected.png           # 校正图
├── pages/图片ID/paper_size.json         # 实际尺寸（mm）
├── crops/图片ID/q2.png                  # 看图题题目区裁剪
├── ocr/图片ID.json                      # 原始 OCR 文字行
└── round1.db                            # assignment + item 两张表
```

数据库字段要点：

- `assignment`：原图路径、校正图路径、纸张宽高（mm）、图片像素宽高、创建时间。
- `item`：所属作业、题目文字、题目框 JSON、写字区 JSON（一题可多个）、`has_picture`、裁剪图路径；主键 `(id, assignment_id)`，作业删除时级联删除。

所有坐标都是**校正图的原始像素**，不是屏幕坐标。

## 10. 项目目录

```text
homework-writer/
├── README.md                # English
├── README.zh-CN.md          # 简体中文
├── requirements.txt
├── start.cmd                # 双击启动
├── run.ps1                  # 启动脚本，窗口即服务
├── .gitignore
├── .env                     # 本机配置，不提交
├── .env.example             # 配置要求与示例
├── app/
│   ├── main.py              # FastAPI 入口
│   ├── api/
│   │   ├── upload.py        # 上传、四角、校正、尺寸
│   │   ├── detect.py        # OCR、划分、看图题裁剪
│   │   └── save.py          # 保存与读取
│   ├── core/
│   │   ├── config.py        # 读取 .env
│   │   ├── db.py            # SQLite 初始化与读写
│   │   └── units.py         # cm/mm 换算
│   ├── services/
│   │   ├── warp.py          # 四角检测与透视校正
│   │   ├── ocr_base.py      # OCR 结果归一化
│   │   ├── ocr_api.py       # 云端 OCR
│   │   ├── ocr_mock.py      # 离线测试数据
│   │   ├── ocr_local.py     # 本地 OCR 占位
│   │   ├── preprocess.py    # 发送前预处理：压平光照、抹掉背面透字
│   │   ├── segment.py       # 题目切分与写字区
│   │   ├── picture_flag.py  # 看图题判断
│   │   └── llm_client.py    # 未来占位，不使用
│   └── prompts/
├── web/
│   ├── index.html           # 四个操作区
│   ├── style.css            # 蓝色主色 + 淡红辅色
│   ├── i18n.js              # 中英文界面文案与切换
│   ├── crop.js              # 四角拖拽编辑器
│   ├── boxes.js             # 题目框/写字区编辑器
│   └── app.js               # 全流程交互
├── data/
└── tests/
```

## 11. 常见问题

- **点识别提示没有密钥**：`.env` 里的 `HOMEWORK_WRITER_OCR_API_KEY` 还是空的，填上真实 Token 后重启服务。
- **识别报 502**：接口地址、Token、网络三选一有问题；错误信息会说明是超时、401 还是返回内容无法解析。
- **偶发 SSL EOF 或超时**：多是本地网络切换或代理抖动，先原样重试一次；连续失败就检查代理/VPN，必要时重启服务进程。
- **识别结果满是乱码、置信度低**：多半是纸背面的字透过来了或有阴影，见 3.3；确认 `HOMEWORK_WRITER_OCR_PREPROCESS=1`，必要时调 `_HIGH`。
- **没有识别到题目**：图片太糊或被裁掉题号；可以手动“增加题目框”再保存。
- **保存报 409**：还没保存纸张尺寸，回到 03 段先保存。
- **写字区没有自动生成**：只在括号、下划线、横线处生成；解答题按比例留白，可以手动加框。

## 12. Git 与数据安全

`.env`、`config.yaml`、`data/`、`.venv/` 都已加入 `.gitignore`。`.env.example` 不含真实密钥，可以提交。不要把身份证、真实姓名等隐私内容写进提交文件。