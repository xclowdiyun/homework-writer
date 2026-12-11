# Homework Writer

[简体中文](README.zh-CN.md) | **English**

A handwritten-homework recognition and processing website built with Python, FastAPI and plain HTML/CSS/JavaScript. It prepares data for a future 3D-printed handwriting robot.

**Stages 1–9 are done: take/upload a photo → automatic corner detection → perspective correction → record the real paper size → OCR → split into questions and writing areas → manual box editing → crop picture questions → save round 1 to the database.**

Deliberately not done: AI answering, generating answers, analysing picture content, G-code generation, printer control, rounds 2 and 3.

## 1. Workflow

1. **Photo or upload**: on phones `capture="environment"` opens the rear camera; on a PC pick a local file. JPG / JPEG / PNG / WEBP are supported.
2. **Filing**: the backend validates the real file header and stores the image at `data/uploads/<image id>/original.<ext>`, one directory per image.
3. **Automatic corner detection**: OpenCV looks for the largest quadrilateral on a downscaled copy. If none is found it falls back to the four corners of the whole image (no inset) and marks `detected=false`, so you can drag them by hand.
4. **Manual fine-tuning + perspective correction**: a four-point canvas (Pointer Events, 24 px hit radius); `warpPerspective` writes `data/pages/<image id>/corrected.png`.
5. **Real size**: enter paper width/height in cm (max two decimals); converted to mm and stored in `paper_size.json` next to the corrected image. The last 10 sizes are kept in a cookie.
6. **OCR**: the image is pre-processed first (flatten shadows, wipe out show-through from the back of the paper, see 3.3), then sent to the cloud document-parsing API (`HOMEWORK_WRITER_OCR_MODE=api`, default). The three possible response shapes are normalised into one list of text lines, and low-confidence noise lines are dropped. The raw result is saved to `data/ocr/<image id>.json`.
7. **Questions and writing areas**: split by question number; blanks are located by brackets and underscores; for free-response questions white space is reserved according to the paper proportions.
8. **Picture questions**: questions that match keywords (e.g. "as shown", "the figure below") get `has_picture=true` and their area is cropped to `data/crops/<image id>/q<n>.png`. **The picture content is not analysed.**
9. **Box editing + saving**: add, delete, move and resize question boxes and writing areas, edit question text, change which question a writing area belongs to, then write everything to the `assignment` and `item` tables of `data/round1.db`.

## 2. Requirements and installation

Python 3.11 is recommended. In PowerShell, inside the project directory:

```powershell
cd D:\3dprinthomework\homework-writer
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If you cannot activate the virtual environment, call its interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3. Configuring .env

Two files are provided:

- `.env`: your real local configuration, ignored by Git, **never commit it**.
- `.env.example`: the full list of settings with comments, safe to commit.

On a new machine:

```powershell
Copy-Item .env.example .env
```

| Variable | Purpose |
| --- | --- |
| `HOMEWORK_WRITER_HOST` | Listen address; use `0.0.0.0` for access from a phone on the LAN |
| `HOMEWORK_WRITER_PORT` | Website port, default `8000` |
| `HOMEWORK_WRITER_DATA_DIR` | Runtime data directory; relative paths are based on the project root |
| `HOMEWORK_WRITER_UPLOAD_MAX_MB` | Maximum size of one image in MB, must be greater than 0 |
| `HOMEWORK_WRITER_OCR_MODE` | `api` (cloud, default) / `mock` (offline test data) / `local` (reserved, not wired in) |
| `HOMEWORK_WRITER_OCR_API_URL` | Cloud document-parsing endpoint |
| `HOMEWORK_WRITER_OCR_API_KEY` | Cloud access token; keep it in your local `.env` only, without a `token ` prefix |
| `HOMEWORK_WRITER_OCR_API_TIMEOUT` | Per-request timeout in seconds |
| `HOMEWORK_WRITER_OCR_MAX_SIDE` | Longest side in pixels before sending; larger images are scaled down proportionally, `0` disables scaling |
| `HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY` | JPEG quality (1–95) of the sent copy, `0` sends lossless PNG |
| `HOMEWORK_WRITER_OCR_PREPROCESS` | Pre-processing before sending (flatten lighting, wipe out show-through): `1` on (default) / `0` off |
| `HOMEWORK_WRITER_OCR_PREPROCESS_LOW` / `_HIGH` | Levels range of the pre-processing, default `0.40` / `0.68`, see 3.3 |
| `HOMEWORK_WRITER_OCR_MIN_CONFIDENCE` | Text lines below this confidence are dropped as noise (brackets and underscores excepted), default `0.5`, `0` disables |
| `HOMEWORK_WRITER_OCR_LOCAL_ENGINE` / `_MODEL_PATH` | Reserved for local OCR |
| `HOMEWORK_WRITER_MAX_ANSWER_BOX_RATIO` | Maximum height of an auto-generated writing area, as a fraction of paper height |
| `HOMEWORK_WRITER_PICTURE_KEYWORDS` | Picture-question keywords, comma separated |

The `HOMEWORK_WRITER_LLM_*` entries at the end of `.env.example` are placeholders for the future; the program does not read them.

**A missing key does not crash the site**: clicking "Recognize questions" shows "the cloud OCR key is not configured". To try the flow first, set `HOMEWORK_WRITER_OCR_MODE` to `mock`, which uses fixed test text.

### 3.1 How the request size is kept down

**Uploads are not compressed**: `/api/upload` writes the received bytes to `data/uploads/<image id>/original.<ext>` untouched, with no re-encoding or scaling.

**The corrected image gets big**: OCR reads `data/pages/<image id>/corrected.png`, saved losslessly as PNG. A 4.9 MB phone photo becomes 3333×4439 and about 14 MB after correction; base64 pushes the request body close to 19 MB, which is slow and may hit the API's size limit or time out.

**So a separate copy is compressed before sending** (the copy only; `corrected.png` stays as is):

1. If the longest side exceeds `HOMEWORK_WRITER_OCR_MAX_SIDE` it is scaled down proportionally (an A4 long side of 3500 px is roughly 300 DPI);
2. it is encoded as JPEG at `HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY` (`fileType` stays 1);
3. on the same image this took 14 MB down to about 1 MB, a request body of about 1.4 MB, with almost no loss of stroke detail.

To compare "send the original" with "send compressed": set `SEND_JPEG_QUALITY` and `MAX_SIDE` to 0, restart, rerun the same image and compare the lines in `data/ocr/<image id>.json`.

**The program never lowers the resolution itself**: the corrected image's pixel count only depends on how many pixels the paper occupies in your photo. A 1600×2000 photo of a whole A4 page becomes 847×1387 (about 100 DPI) and the handwriting is blurry; the paper has to fill the frame to reach 300 DPI or more.

### 3.2 How questions are split

The coordinates returned by the cloud service refer to **the image that was actually sent**. If it was scaled before sending, the coordinates must be scaled back up to the corrected image's size, otherwise the question boxes end up too small and shifted to the top-left (`source_width/source_height` in `ocr_base.normalize_payload` handle this).

The layout blocks `parsing_res_list` returned by the service are preferred:

1. each text line is assigned to the layout block containing its centre point, then lines inside a block are merged;
2. a narrow block hugging the right side of the page is treated as a material column (e.g. a notice box); its text is attached to the overlapping question and it does not take part in splitting;
3. the remaining blocks are scanned top to bottom, and only a line that starts with a pattern like `23.（2024夏学考）` ("number + dot + bracket") begins a new question; section headings such as "一、二、" are no longer taken as question numbers;
4. when a multiple-choice question has no recognisable "（ ）", a writing area is added at the right of the last line of the stem so a question never ends up with zero writing areas.

Without layout blocks it falls back to the older logic that splits columns by vertical white bands. To check splitting offline, run the raw response in `data/raw_sample.json` through the code, no need to call the API again.

### 3.3 Poor recognition: is it the image or the API?

Look at `data/ocr/<image id>.json` first: a low average confidence mixed with gibberish such as `ro dod aw sH` usually points to **the image itself**, not a broken API.

Measured on one English homework page (thin paper + strong light: the text on the back shows through, plus a hand shadow):

| What was sent | Avg. confidence | Result |
| --- | --- | --- |
| Original phone photo, as is | 0.71 | Gibberish everywhere, items 43–45 polluted by show-through |
| Corrected image (old flow: scale + JPEG) | 0.71 | Same gibberish |
| Corrected image + pre-processing (current flow) | 0.96 | Clean text, confidence 0.99–1.00 |

The original and the old flow fail identically and the pre-processed image is read correctly straight away, so the cloud API itself is fine: it simply reads the show-through as body text. Two things were added:

1. **Pre-processing** (`app/services/preprocess.py`): a large-scale background estimate removes shadows and uneven lighting, then a levels step maps brightness: printed text is darkest (normalised brightness about 0.15–0.35) while show-through is clearly lighter (about 0.6–0.85), so everything above `HIGH` is turned white. Only the copy that is sent is processed; `corrected.png` is unchanged. If strokes get faint raise `HIGH` (e.g. 0.75); if show-through remains lower it (e.g. 0.62).
2. **Dropping low-confidence noise lines**: single characters misread from margins or rules are discarded; lone "（", "）" and underscores, which locate writing areas, are kept.

One real code bug was fixed as well: when no page outline was found, the fallback frame used to be inset by 2%, which cut off the page margin for photos where the paper fills the frame (for example the "2" of "24." was cut off and OCR read "4."). The fallback is now the whole image. **Existing corrected images must be re-corrected ("Confirm correction") to benefit.**

Photo tips: put a sheet of white paper or a dark board behind the page to block show-through, avoid raking light, fill the frame with the paper, and keep hands and phone from casting shadows.

## 4. Starting the website

Double-click **`start.cmd`** in the project root (it runs `run.ps1`). The script switches to the project directory, starts the service with the interpreter from `.venv` and prints the address.

You can also start it manually from PowerShell (it must be run from the project directory, otherwise you get `ModuleNotFoundError: No module named 'app'`):

```powershell
cd D:\3dprinthomework\homework-writer
.\.venv\Scripts\python.exe -m app.main
```

**This window is the service**: closing it or pressing `Ctrl+C` stops the service immediately and frees port 8000; nothing stays in the background. `Uvicorn running on http://0.0.0.0:8000` means it started.

Do not hide the service in the background with something like `Start-Process ... -WindowStyle Hidden`: closing the window would leave it running, and repeated starts pile up processes listening on the same port.

Check whether the port is in use:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen
```

If there is output, a service is still running; stop it with the returned `OwningProcess`:

```powershell
Stop-Process -Id <OwningProcess> -Force
```

After editing `.env` you must restart the process (`Ctrl+C`, then run it again); refreshing the browser has no effect.

## 5. Using the site

- Home page on the PC: <http://127.0.0.1:8000>
- Health check: <http://127.0.0.1:8000/api/health>
- API docs: <http://127.0.0.1:8000/api/docs>

Steps:

1. Take or upload a homework photo.
2. In section 02 check the four blue dots, drag them to the paper corners, click "Confirm correction".
3. In section 03 enter the paper width and height (cm) and click "Save size".
4. Click "Recognize questions" and wait for the blue question boxes and red writing areas in section 04.
5. Fix things in section 04: drag boxes to move them, drag corner dots to resize, add or delete boxes, edit question text, change which question a writing area belongs to.
6. Click "Save to database"; the page shows the assignment number and the number of questions.

**Interface language**: the switch at the top right toggles between "中文" and "English" and the choice is remembered in the browser. You can also force it with `http://127.0.0.1:8000/?lang=en` or `?lang=zh`. The page's `<html lang>` becomes `zh-CN` or `en` accordingly. On the first visit the browser language decides (a Chinese browser gets Chinese, anything else English). All texts live in `web/i18n.js`; to add a language, add one more dictionary there. Error messages from the backend are currently written in Chinese; the English interface translates the known ones and shows the rest unchanged.

## 6. Access from a phone on the LAN

1. Connect the PC and the phone to the same Wi-Fi and keep `HOMEWORK_WRITER_HOST=0.0.0.0` in `.env`.
2. Run `ipconfig` and read the WLAN IPv4 address, e.g. `192.168.1.208`.
3. Open `http://192.168.1.208:8000` (use your real address) in the phone browser.
4. Tap "Take photo" and allow camera access.

If the PC works but the phone does not, check that Windows Firewall allows Python on private networks and that the router has no device isolation. Do not expose the service to the internet.

## 7. Responsive testing

1. Press `F12`, then `Ctrl+Shift+M` for the device toolbar.
2. Test `360×800`, `390×844` and `1440×900`.
3. Check there is no horizontal scrollbar, touch targets are ≥44 px and body text is ≥16 px.
4. In section 04 the canvas and the panel stack vertically on phones; they sit side by side only on wide screens (≥900 px).

## 8. API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Home page |
| GET | `/api/health` | Connectivity check, returns the upload size limit |
| POST | `/api/upload` | Upload and validate an image, file it automatically |
| GET | `/api/upload/{image_id}/source` | Original image |
| GET | `/api/upload/{image_id}/corrected` | Corrected image |
| GET | `/api/upload/{image_id}/corners` | Automatically detected paper corners |
| POST | `/api/upload/{image_id}/warp` | Four-point perspective correction, creates corrected.png |
| POST | `/api/upload/{image_id}/paper-size` | Save the real paper size (cm → mm) |
| POST | `/api/analyze/{image_id}` | OCR + question splitting + picture-question cropping |
| POST | `/api/save/{image_id}` | Save the edited question boxes and writing areas |
| GET | `/api/assignment/{id}` | Read one saved assignment |

## 9. Data layout

```text
data/
├── uploads/<image id>/original.jpg      # original image
├── pages/<image id>/corrected.png       # corrected image
├── pages/<image id>/paper_size.json     # real size (mm)
├── crops/<image id>/q2.png              # crop of a picture question
├── ocr/<image id>.json                  # raw OCR text lines
└── round1.db                            # assignment + item tables
```

Key database fields:

- `assignment`: original image path, corrected image path, paper width/height (mm), image pixel width/height, creation time.
- `item`: owning assignment, question text, question box JSON, writing-area JSON (several per question), `has_picture`, crop path; primary key `(id, assignment_id)`, deleting an assignment cascades.

All coordinates are **raw pixels of the corrected image**, not screen coordinates.

## 10. Project layout

```text
homework-writer/
├── README.md                # English
├── README.zh-CN.md          # 简体中文
├── requirements.txt
├── start.cmd                # double-click to start
├── run.ps1                  # start script, the window is the service
├── .gitignore
├── .env                     # local settings, not committed
├── .env.example             # settings with documentation
├── app/
│   ├── main.py              # FastAPI entry point
│   ├── api/
│   │   ├── upload.py        # upload, corners, correction, size
│   │   ├── detect.py        # OCR, splitting, picture-question cropping
│   │   └── save.py          # save and read back
│   ├── core/
│   │   ├── config.py        # reads .env
│   │   ├── db.py            # SQLite setup and access
│   │   └── units.py         # cm/mm conversion
│   ├── services/
│   │   ├── warp.py          # corner detection and perspective correction
│   │   ├── ocr_base.py      # OCR result normalisation
│   │   ├── ocr_api.py       # cloud OCR
│   │   ├── ocr_mock.py      # offline test data
│   │   ├── ocr_local.py     # local OCR placeholder
│   │   ├── preprocess.py    # pre-send cleanup: flatten lighting, wipe out show-through
│   │   ├── segment.py       # question splitting and writing areas
│   │   ├── picture_flag.py  # picture-question detection
│   │   └── llm_client.py    # future placeholder, unused
│   └── prompts/
├── web/
│   ├── index.html           # the four work areas
│   ├── style.css            # blue primary colour + soft red accent
│   ├── i18n.js              # Chinese / English texts and switching
│   ├── crop.js              # four-corner drag editor
│   ├── boxes.js             # question/writing-area box editor
│   └── app.js               # the whole interaction flow
├── data/
└── tests/
```

## 11. FAQ

- **"No key" message when recognizing**: `HOMEWORK_WRITER_OCR_API_KEY` in `.env` is still empty; fill in the real token and restart.
- **Recognition returns 502**: one of API URL, token or network is wrong; the message says whether it was a timeout, a 401 or an unparsable response.
- **Occasional SSL EOF or timeout**: usually a network switch or proxy hiccup; retry once as is, and if it keeps failing check the proxy/VPN and restart the service.
- **Gibberish and low confidence everywhere**: most likely show-through from the back of the paper or a shadow, see 3.3; make sure `HOMEWORK_WRITER_OCR_PREPROCESS=1` and tune `_HIGH` if needed.
- **No questions recognized**: the image is too blurry or the question numbers are cropped; add a question box by hand and save.
- **Saving returns 409**: the paper size has not been saved yet; go back to section 03 and save it first.
- **No writing area was generated**: they are only generated at brackets, underscores and rules; free-response questions get proportional white space, and you can add boxes by hand.

## 12. Git and data safety

`.env`, `config.yaml`, `data/` and `.venv/` are in `.gitignore`. `.env.example` contains no real key and can be committed. Do not put ID numbers, real names or other private data in committed files.
