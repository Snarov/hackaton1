# Deterministic-first OCR, layout and table extraction for Russian engineering PDFs (state as of Dec 2026)

Scope: tools and techniques for parsing equipment specifications (GOST 21.110: Поз., Наименование, Тип/марка, Код, Поставщик, Ед. изм., Кол-во, Масса, Примечание) and bills of quantities (ведомость объёмов работ) from scanned and vector PDFs, with Cyrillic emphasis. Research budget was limited (about 20 searches and fetches), so some items are flagged as unverified or as gaps.

## 1. OCR engines for Russian scans: accuracy, CPU/GPU, licensing, and which are neural

### Takeaway
For Russian printed scans, the realistic open-source options are Tesseract 5 (LSTM, `rus` tessdata_best, Apache-2.0, CPU only) and PaddleOCR PP-OCRv5 with the East Slavic model (`eslav_PP-OCRv5_mobile_rec`, about 81.6% accuracy on PaddleOCR's own East Slavic set, Apache-2.0, works on CPU via ONNX). EasyOCR, docTR and Surya are heavier and (for Surya) carry license conditions. Every modern "classic" OCR engine is already neural: Tesseract 4+ uses LSTM and PP-OCR uses CNN detection plus a CTC recognizer. The line the project's "algorithm first, LLM only as fallback" rule should draw is between **small task-specific recognizers** (deterministic at inference, output only the characters they see, cannot invent rows) and **generative VLMs/LLMs** (PaddleOCR-VL, MinerU2.5, Qwen-VL, olmOCR, Chandra, DeepSeek-OCR), which decode tokens autoregressively and can hallucinate or "normalize" content.

### Cited Findings
**Tesseract 5**
- Tesseract is Apache-2.0, and the `rus` tessdata_best model is Apache-2.0 too — [HF model card (Tatar fine-tune notes base license)](https://huggingface.co/yasalma/tatar-ocr-tesseract); [AUR tesseract-data-best-rus](https://aur.archlinux.org/packages/tesseract-data-best-rus)
- tessdata_fast and tessdata_best support only the LSTM engine (so Tesseract 4/5 recognition is a neural LSTM model) — [tesseract(1) man page](https://man.archlinux.org/man/extra/tesseract/tesseract.1.en)
- `--psm 0` does orientation and script detection (OSD) only and needs `osd.traineddata`. OSD needs the **legacy** engine model: with LSTM-only data you get "OSD requires a model for the legacy engine". The suggested setup is to run OSD with the legacy model and recognition with tessdata_best — [tesseract-ocr Google group](https://groups.google.com/g/tesseract-ocr/c/CPTtW5bPqYc); [tessdoc Command-Line-Usage](https://www.github.com/tesseract-ocr/tessdoc/blob/main/Command-Line-Usage.md); [PyImageSearch on PSMs](https://pyimagesearch.com/2021/11/15/tesseract-page-segmentation-modes-psms-explained-how-to-improve-your-ocr-accuracy/)
- One user reports tessdata_best working on 5.5.1 with `--oem 1 --psm 6 --tessdata-dir tessdata_best` — [tesseract-ocr group](https://groups.google.com/g/tesseract-ocr/c/vG0eWc_Uk_I)
- Habr practitioners: Tesseract has no GPU support, and it "sees nothing" on rotated text unless orientation is fixed first. For Russian, people install `tesseract-ocr-rus` and use OCRmyPDF for scanned PDFs. A common table recipe is to find cells with OpenCV and OCR each cell separately with Tesseract — [Habr search summary: 966846, 1037868, 546824, trim89 "Tesseract vs таблицы"](https://habr.com/en/users/trim89/articles)

**PaddleOCR (PP-OCRv5)**
- `eslav_PP-OCRv5_mobile_rec` (Russian, Belarusian, Ukrainian) scores **81.6%** accuracy in the current multilingual docs, +31.4 points over the previous generation — [PaddleOCR PP-OCRv5 multilingual docs](https://www.paddleocr.ai/main/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html)
- Conflict: an older README table gives **85.8%** for the same model, vs 50.2 for the PP-OCRv3 Cyrillic model. The gap is unexplained, so treat 81.6 as current — [PaddleOCR commit/README](https://www.github.com/PaddlePaddle/PaddleOCR/commit/9bb0f2149a9eb78d5e0d222dba8df7cbec2419f2)
- The East Slavic eval set is 7,031 text-line images. The separate `cyrillic_PP-OCRv5_mobile_rec` scores 80.27% — [PaddleOCR multilingual docs](https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html)
- A community ONNX repack lists the eslav model at 81.6% and 7.5 MB — [monkt/paddleocr-onnx](https://huggingface.co/monkt/paddleocr-onnx)
- PaddleOCR is Apache-2.0, and so is PaddleOCR-VL-1.6 — [wikidocs license appendix, checked 2026-10-03](https://wikidocs.net/441164); [PaddleOCR 3.0 tech report](https://arxiv.org/html/2507.05595v1)
- Habr (A. Alexandrova, "Быстрый OCR на основе Paddle", May, probably 2026), on Russian+English text, PaddleOCR vs EasyOCR: **CER 0.016 vs 0.03, WER 0.056 vs 0.12**. Speed: about 1.5 s/image on a 16-core CPU, about 0.2 s/image on an RTX 3090. An ONNX + onnxruntime pipeline was about 4x faster than stock PaddleOCR. Tesseract was dropped for lack of GPU support, and EasyOCR (PyTorch) was judged heavy on CPU — [Habr 1037868](https://habr.com/ru/articles/1037868/)
- Habr commenters note PaddleOCR can be fine-tuned on your own data, unlike large LLMs — [Habr search summary](https://habr.com/ru/articles/966846/)

**Surya / EasyOCR / docTR**
- Surya: 90+ languages, including Cyrillic. The current Datalab README cites 87.2% on an internal 91-language benchmark (no Russian breakdown). An older README showed better line detection than Tesseract (precision 0.84 vs 0.63). Code is GPL. Weights use a modified AI Pubs Open Rail-M license, free below a revenue threshold that is $2M in one version and $5M in the newer README; above it you need a paid Datalab license — [Surya README (datalab-to)](https://raw.githubusercontent.com/datalab-to/surya/HEAD/README.md); [older fork](https://github.com/kielin/surya)
- In the DELTA paper (table recognition, not Russian), EasyOCR was about 3x faster than Tesseract on GPU and consistently more accurate — [DELTA/TARQA arXiv 2609.17458](https://arxiv.org/pdf/2609.17458)

**Commercial / cloud**
- Yandex Vision OCR has a dedicated **table recognition model** for Russian, English and Turkish — [Yandex Cloud docs: Распознавание таблицы](https://yandex.cloud/ru/docs/vision/operations/ocr/text-detection-table)
- Yandex pricing (dated 2024-07-02): table recognition ₽1.20 per unit incl. VAT vs ₽0.13 for printed text. USD price list (2025-05-05): $0.01 per unit for tables. Only successful requests are billed. Models were updated 2026-05-18 — [Yandex Vision pricing](https://yandex.cloud/en/docs/vision/pricing); [release notes](https://aistudio.yandex.ru/en/docs/vision/release-notes)
- ABBYY left the Russian market in 2022. The Russian successor product line is Content AI ContentReader (with the ContentReader Engine SDK). There are 2025 news items about integrations and Red OS compatibility — [CNews: Content AI ContentReader](https://www.cnews.ru/book/Content_AI_-_ContentReader_-_Abbyy_FineReader)
- The ABBYY FineReader Engine 12 docs make a vendor claim that tables keep their formatting "better than ever" — [ABBYY FRE 12 key features](https://help.abbyy.com/en-us/finereaderengine/12/user_guide/introduction_keyfeatures)
- Azure Document Intelligence: the Read model is the OCR under Layout, and it is "universal" deep learning (no language code needed). Russian **handwriting** was added in API 2023-10-31-preview. Russian is also a locale for the Invoice model since 2024-07-31-preview — [Azure DI what's new](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/whats-new)
- AWS Textract: the supported-languages page lists Russian, but in a lower-support category (English alone is Category 1). An AWS re:Post answer warns of a limited language set and character errors — [AWS Textract supported languages](https://docs.aws.amazon.com/textract/latest/dg/supported-languages.md); [re:Post](https://repost.aws/questions/QU8xLNA-DlQmeQPbme5YP4Ow/is-textract-aware-of-document-language-and-character-set-used-within-the-language)

**VLM-based OCR on Russian (for contrast)**
- Habr (aak204, 2025-11-16), 6 open models on a "nightmare" Russian engineering document (tables, italics, handwritten inserts), qualitative only:
  - PaddleOCR-VL 0.9B rebuilt the complex table "almost perfectly" but swapped Cyrillic for look-alike Latin letters ("МОСКВА" → "MOCKBA").
  - On handwriting, LightOnOCR, PaddleOCR-VL and DeepSeek-OCR mixed Cyrillic and Latin.
  - Qwen3-VL 30B-A3B gave the best balance.
  - The author's production setup: Qwen3-VL as primary, PaddleOCR-VL as table backup, LightOnOCR for simple pages.
  - Apache Tika lost the table structure — [Habr 966846](https://habr.com/ru/articles/966846/)

### Inferences
- Homoglyph substitution (Latin А/В/Е/К/М/Н/О/Р/С/Т/Х/у in Cyrillic words) is a known Russian failure mode of multilingual models. A deterministic post-pass should map Latin look-alikes to Cyrillic in tokens that are mostly Cyrillic, and the reverse inside type/brand codes (e.g. "ВВГнг-LS", "SIEMENS 3RV"), because Тип/марка columns legitimately mix scripts.
- Recommended deterministic-first stack: PP-OCRv5 eslav (ONNX, CPU) or Tesseract 5 `rus+eng` tessdata_best as the main recognizer. A VLM (PaddleOCR-VL, Qwen-VL or a cloud LLM) should only be a fallback for low-confidence cells or handwriting, and its output should be checked against the deterministic grid.
- Both Tesseract and PP-OCR output per-word or per-line confidences, which is the natural trigger for the fallback.

### Gaps
- No independent, Russian-specific CER benchmark comparing Tesseract 5, PP-OCRv5, Surya, docTR and EasyOCR on 200–300 dpi engineering scans was found. All PaddleOCR figures are self-reported.
- No numbers were found for docTR or Kraken on Russian. Kraken is primarily a historical/handwriting toolkit, which is not verified here.
- Google Document AI / Vision Russian support was not verified in this pass. The Google Vision languages page exists, but its contents were not read.
- Accuracy figures for ABBYY FRE and Content AI on Russian tables are not public. The figures above are vendor claims only.
- Whether Western clouds (Azure, Google, AWS) are usable at all from Russia/Belarus in 2026 (sanctions, payment) was not researched.

## 2. Table detection and structure recognition (ruled engineering tables, merged cells, multi-line rows)

### Takeaway
For vector PDFs with real ruling lines, geometry-based tools are deterministic and near-exact for structure: Camelot lattice or vector engine, PyMuPDF `find_tables(strategy="lines")`, and pdfplumber lines strategy. For scanned ruled tables, OpenCV morphological line extraction, or img2table, which wraps it, gives a cell grid that you then OCR cell by cell. Neural structure recognizers (TableFormer in Docling, TATR, PP-Structure SLANet, and end-to-end VLMs like PaddleOCR-VL and MinerU2.5) are mainly needed for borderless or partly ruled tables. The VLMs top OmniDocBench but are generative. No tool solves the GOST-specific problems out of the box: wrapped Наименование cells, indented sub-items "- в стойке портала км 0,01", and repeated headers across sheets. Those need a rule-based row-merging post-processor.

### Cited Findings
- Camelot docs: on 67 born-digital, ruling-heavy PDFs, the lattice parser beats `tablers` on every quality metric (self-reported). `engine='vector'` detects tables purely from the PDF's vector ruling lines with no rasterization, and is the fastest engine. A page with no vector ruling lines yields no tables — [Camelot: comparison](https://camelot-py.readthedocs.io/en/latest/user/comparison.html)
- Camelot calls PyMuPDF's table finder "geometry-only": strategies are `lines` (strict ruled) and `text` (lenient), with no stream, network or hybrid modes — [Camelot: comparison](https://camelot-py.readthedocs.io/en/latest/user/comparison.html)
- pdfplumber's default strategy takes cell boundaries from ruling lines and rect edges. Broken lines or closely spaced edges need tuning (snap/join tolerances) — [Nutrient pdfplumber guide](https://www.nutrient.io/blog/pdfplumber-python-guide/)
- A 2025 arXiv benchmark on heterogeneous scientific PDFs includes Camelot and PyMuPDF. Column headers for its table were not seen, so no ranking is claimed here — [arXiv 2511.16134](https://arxiv.org/pdf/2511.16134)
- img2table (OpenCV-based) handles bordered and borderless tables and merged cells. It supports OCR backends Tesseract, PaddleOCR, EasyOCR, docTR, RapidOCR, Surya and cloud services. Borderless extraction "heavily relies on OCR quality", and PaddleOCR or a commercial OCR is recommended. The `implicit_rows` default changed between versions (True in 0.0.24, False in 1.0.10), so pin your version — [img2table GitHub](https://github.com/xavctn/img2table); [PyPI 1.0.10](https://pypi.org/project/img2table/1.0.10); [detection algorithms doc](https://raw.githubusercontent.com/xavctn/img2table/main/docs/table-detection-algorithms.md)
- Docling/TableFormer: TEDS **93.6** overall, 95.4 on simple and 90.1 on complex tables, vs EDD 88.3 and Camelot 73.0 (PubTabNet-type data, from the Docling report) — [docling-models card](https://huggingface.co/adapan/docling-models); [TableFormer arXiv 2203.01017](https://arxiv.org/pdf/2203.01017)
- Docling matches TableFormer's predicted structure back to the PDF's own text cells, so on vector PDFs the table text is not re-OCRed. On scans, the cell text comes from the plugged-in OCR: EasyOCR, Tesseract/TesserOCR or RapidOCR (PP-OCR models; there is a Cyrillic family). The Docling report calls EasyOCR slow on CPU — [Docling arXiv 2408.09869](https://arxiv.org/pdf/2408.09869); [Docling OCR concepts](https://docling-project.github.io/docling/concepts/OCR/)
- Docling is MIT, with default weights under Apache-2.0, CDLA-permissive-2.0 and MIT — [wikidocs license appendix](https://wikidocs.net/441164)
- Microsoft Table Transformer (TATR): v1.1 weights are trained on PubTables-1M, FinTabNet.c and both combined. It works best on **tightly cropped** table images. PubTables-1M annotates rows, columns, all cells (including blank) and projected row headers — [TATR README](https://github.com/microsoft/table-transformer/blob/main/README.md); [TATR-v1.1-Pub card](https://huggingface.co/bsmock/TATR-v1.1-Pub); [PubTables-1M](https://ar5iv.arxiv.org/html/2110.00061)
- Merged cells are still called an open challenge in 2025. In one reported case TATR predicted 16 rows against 26 in the ground truth because spans were read as separate rows — [ACL XLLM 2025](https://preview.aclanthology.org/landing_page/2025.xllm-1.2.pdf); [RaV-IDP arXiv 2604.23644](https://arxiv.org/pdf/2604.23644)
- MinerU license: it moved off AGPL-3.0 on 2026-04-18 to an Apache-2.0-based custom license, with a commercial license required only above 100M MAU or $20M monthly revenue. The older MinerU2.5-2509-1.2B weights were AGPL-3.0 — [wikidocs license appendix](https://wikidocs.net/441164); [particula.tech comparison](https://particula.tech/blog/docling-vs-mineru-vs-marker-pdf-parser)
- Marker license is **conflicting**: one 2026 comparison lists "Apache-2.0 code, restricted weights". Surya, its OCR backbone from the same vendor, is GPL code with Open Rail-M-based weights. Check the LICENSE file — [particula.tech](https://particula.tech/blog/docling-vs-mineru-vs-marker-pdf-parser); [Surya README](https://raw.githubusercontent.com/datalab-to/surya/HEAD/README.md)
- Habr Q&A has an unresolved question on extracting specification tables from PDF drawings, which signals no turnkey Russian solution — [qna.habr.com OCR tag](https://qna.habr.com/tag/ocr/questions?page=1)

### Inferences
- GOST 21.110 specs are fully ruled grids. In vector PDFs (exported from AutoCAD, nanoCAD or Revit), the vector route is best: read lines and rects with PyMuPDF `page.get_drawings()` or pdfplumber `.lines/.rects`, cluster x/y coordinates into column and row boundaries, then assign words (`page.get_text("words")`) to cells. This is fully deterministic and exact.
- In GOST forms, a logical row ("Поз." entry) often spans several physical grid rows with no horizontal rule between them, and sometimes the rules are drawn per line. A robust row-merge rule: start a new logical record when Поз./№ п/п or Кол-во/Ед. изм. is non-empty; otherwise append the text to the previous record's Наименование. Lines starting with "-" or "–", or with a larger left indent within the Наименование column, are sub-items of the previous record and should keep a parent link.
- Repeated header rows on continuation sheets ("Лист 2"), the title block (штамп/основная надпись) and the column-number row ("1 2 3 4 5 6 7 8 9") must be filtered by pattern.
- On scans, img2table or custom OpenCV gives the grid and Tesseract/PP-OCR reads each cell. Docling or PP-Structure is a second opinion for pages where line detection fails (faint or broken rules).

### Gaps
- No benchmark specific to ruled engineering or construction tables with Cyrillic was found. All TEDS/GriTS numbers come from scientific or financial tables (PubTabNet, FinTabNet, PubTables-1M).
- Unstructured, Tabula and GROBID were not researched in this pass. GROBID targets scholarly papers and is likely irrelevant.
- PP-Structure v3 (SLANet/SLANeXt) table-structure accuracy numbers were not collected.
- No head-to-head was found between PyMuPDF, pdfplumber and Camelot lattice on the same dataset.

## 3. Preprocessing scans: deskew, orientation, binarization, stamp/signature removal, handwriting detection

### Takeaway
Orientation can be handled deterministically with Tesseract OSD (`--psm 0`, legacy `osd.traineddata`) or PaddleOCR's orientation classifiers. Deskew uses the angle of detected table lines, which is especially reliable for ruled specs. Blue stamps and signatures can be removed by HSV color segmentation (PCA plus Otsu in the literature). Handwritten corrections have no turnkey deterministic detector. Practical cues are color (blue ink vs black CAD print), stroke irregularity and low OCR confidence, and those regions should be routed to a VLM or a human.

### Cited Findings
- Tesseract OSD (`--psm 0`) returns rotation angle and script with confidence. It requires `osd.traineddata` (legacy engine) — [PyImageSearch](https://pyimagesearch.com/2021/11/15/tesseract-page-segmentation-modes-psms-explained-how-to-improve-your-ocr-accuracy/); [tesseract-ocr group](https://groups.google.com/g/tesseract-ocr/c/CPTtW5bPqYc)
- Tesseract fails on rotated text unless it is rotated first — [Habr search summary](https://habr.com/ru/articles/966846/)
- Dey et al. 2013, "Colored Rubber Stamp Removal from Document Images": convert to HSV, project foreground pixels onto the first principal component, apply an Otsu threshold to separate stamp from text, then morphological closing to repair broken characters. OCR accuracy drops drastically when stamps overlap text and improves after removal — [Springer](https://link.springer.com/chapter/10.1007/978-3-642-45062-4_75)
- Patents describe similar ideas: HSV-histogram "multi-color dropout" of form colors before OCR, and blue stamp hue around H≈76–108 on OpenCV's 0–180 scale (must be calibrated) — [USPTO 7853074](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7853074); [USPTO 12657937](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12657937)

### Inferences
- For 1-bit scans, color segmentation is impossible. Stamps then have to be found by shape (Hough circles or large-ellipse contours) and masked, or tolerated, with OCR confidence flagging the affected cells.
- Binarization: Otsu or adaptive thresholds (Sauvola) in OpenCV/scikit-image are the standard deterministic options. Literature support was not collected here.
- 90° rotated spec sheets (landscape A3 scanned in portrait) can be detected cheaply by comparing horizontal and vertical line energy from morphological opening before any OCR.

### Gaps
- No open-source stamp-removal or handwriting-vs-print classifier with Russian results was found.
- PaddleOCR's document orientation classifier (PP-LCNet doc_ori) and unwarping (UVDoc) were not verified in this pass.

## 4. Vector PDFs: text with coordinates and drawing vectors to rebuild grids

### Takeaway
PyMuPDF (`get_text("words"/"dict")`, `get_drawings()`, `find_tables()`) and pdfminer/pdfplumber (`.chars`, `.lines`, `.rects`, `.extract_table`) expose exact glyph boxes and line segments, which is enough to rebuild GOST grids deterministically. Camelot's `engine='vector'` does the same from ruling lines alone.

### Cited Findings
- PyMuPDF `Page.find_tables(vertical_strategy="lines", horizontal_strategy="lines")` is the strict ruled-line mode — [Camelot comparison page](https://camelot-py.readthedocs.io/en/latest/user/comparison.html)
- pdfplumber uses ruling lines and rect edges as cell boundaries — [Nutrient guide](https://www.nutrient.io/blog/pdfplumber-python-guide/)
- Camelot vector engine: ruling lines only, no rasterization — [Camelot comparison](https://camelot-py.readthedocs.io/en/latest/user/comparison.html)
- In Docling's vector-PDF path, cell text comes from the PDF's own text cells, not OCR — [Docling arXiv 2408.09869](https://arxiv.org/pdf/2408.09869)

### Inferences
- CAD-exported PDFs often draw text as vector outlines (SHX fonts) with no text layer. The "vector" PDF then has lines but no extractable text and needs rasterize-and-OCR, while the grid can still be taken from vectors. Check for this by comparing `len(page.get_text())` against the number of drawings.
- Other CAD-export pitfalls: broken Cyrillic encodings (missing ToUnicode CMap leading to mojibake), characters emitted one by one with odd spacing, and double-stroked lines. Validate the text layer by checking the share of Cyrillic characters and dictionary hits before trusting it.

### Gaps
- No source was found quantifying how often Russian CAD PDFs have SHX-as-geometry text or broken ToUnicode maps. This is practitioner knowledge, unverified here.

## 5. Benchmarks and metrics, and how tools rank

### Takeaway
TEDS (tree-edit-distance on HTML; PubTabNet, FinTabNet) and GriTS (grid-cell similarity on topology, location and content; PubTables-1M) are the standard table metrics. OmniDocBench (v1.6 in 2026) and olmOCR-bench are the standard end-to-end document parsing leaderboards. In 2026 both are topped by small VLMs: PaddleOCR-VL-1.8 at table TEDS 96.56 and Chandra OCR 2 at 85.9 on olmOCR-bench. These benchmarks are mostly English/Chinese scientific or financial documents and are partly saturated, so they say little about Cyrillic engineering scans.

### Cited Findings
- OmniDocBench v1.6: PaddleOCR-VL-1.6 scores overall 96.33 with table TEDS 94.76, vs MinerU2.5-Pro 93.42 and the original PaddleOCR-VL 90.65 (per the official leaderboard as cited in the paper) — [PaddleOCR-VL-1.6 arXiv 2606.03264](https://arxiv.org/pdf/2606.03264)
- PaddleOCR-VL-1.8 (Dec 2026): overall **97.44**, table TEDS **96.56** — [arXiv 2612.04209](https://arxiv.org/pdf/2612.04209)
- MinerU2.5-Pro improved from 92.98 to 95.69 on OmniDocBench v1.6 through data engineering alone — [arXiv 2604.04771](https://arxiv.org/pdf/2604.04771)
- Docling's latest listed OmniDocBench addition in the README dates from Jan 2025, and it is absent from 2026 v1.6 tables — [OmniDocBench README](https://raw.githubusercontent.com/opendatalab/OmniDocBench/HEAD/README.md)
- OmniDocBench data has been public since late 2024, so leaderboard credibility is said to diminish over time. PureDocBench (2026, clean/degraded/real-world) shows much lower scores for the same model families — [PureDocBench arXiv 2605.07492](https://arxiv.org/pdf/2605.07492)
- olmOCR-bench:
  - Chandra OCR 2 scores 85.9 and Chandra 0.1 scores 83.1±0.9 — [Codesota olmOCR-bench](https://www.codesota.com/ocr/benchmark/olmocr-bench); [olmOCR 2 paper](https://arxiv.org/html/2510.19817v1)
  - Marker 1.10.1 scores 76.1±1.1 — [olmOCR 2 paper](https://arxiv.org/html/2510.19817v1)
  - MinerU 2.5.4 scores 75.2±1.1 (75.2 in the paper; an aggregator lists 78%), and MinerU 1.3.10 scores 61.5 — [olmOCR 2 paper](https://arxiv.org/html/2510.19817v1); [Codesota olmOCR-bench](https://www.codesota.com/ocr/benchmark/olmocr-bench)
- GriTS scores cell correctness by topology alone, topology + location, or topology + text, averaged over tables — [PubTables-1M / GriTS arXiv 2110.00061](https://arxiv.org/pdf/2110.00061)
- TATR v1.1 metrics were computed on PubTables-1M v1.1 with tightly cropped tables. Aligned benchmark results are in "Aligning benchmark datasets for TSR" — [TATR-v1.1-Pub](https://huggingface.co/bsmock/TATR-v1.1-Pub); [arXiv 2303.00716](https://www.arxiv.org/pdf/2303.00716)
- TableFormer TEDS 93.6 vs Camelot 73.0 (Docling report) — [docling-models card](https://huggingface.co/adapan/docling-models)

### Inferences
- For this project, build a small in-house gold set (20–50 spec and ведомость pages, scans and vector) and score it with GriTS-Con or cell-level exact match on key columns (Поз., Кол-во, Ед. изм., Тип/марка). Public leaderboards will not predict performance on GOST forms.
- The Camelot score of 73.0 TEDS reflects its weakness on non-ruled tables in PubTabNet-like data, not its behavior on vector-ruled GOST grids, where lattice/vector parsing is essentially exact.

### Gaps
- The live OmniDocBench and olmOCR-bench leaderboards were not opened directly. Numbers come from papers and aggregators dated April to December 2026.
- No benchmark containing Russian tables was found.

## 6. Practical reports from people parsing Russian technical scans

### Takeaway
Russian practitioner reports on Habr converge on three points. PaddleOCR (often converted to ONNX) beats EasyOCR and is preferred over Tesseract for speed. For tables, the classic recipe is OpenCV cell detection plus per-cell OCR. VLMs (Qwen3-VL, PaddleOCR-VL) handle messy engineering pages with handwriting best but bring Latin/Cyrillic confusion and slowness. Nothing turnkey exists for GOST specifications.

### Cited Findings
- Habr 966846 (2025-11-16): 6 open VLM-OCR models on a Russian engineering document. PaddleOCR-VL was best on tables but produced Latin homoglyphs. Qwen3-VL 30B-A3B was best overall, especially for handwriting — [Habr](https://habr.com/ru/articles/966846/)
- Habr 1037868: PaddleOCR in ONNX with CER 0.016 vs EasyOCR 0.03 on Russian-English text; CPU 1.5 s/image, GPU 0.2 s/image — [Habr](https://habr.com/ru/articles/1037868/)
- Habr "Tesseract vs таблицы" (trim89) and older posts: OpenCV-detected cells with per-cell Tesseract — [Habr trim89](https://habr.com/en/users/trim89/articles); [Habr 546824](https://habr.com/en/articles/546824)
- An unresolved Habr Q&A asks about extracting specification tables from PDF drawings — [qna.habr.com](https://qna.habr.com/tag/ocr/questions?page=1)

### Inferences
- The pattern that fits the "algorithm first" rule, per page:
  1. Classify the page as vector-with-text, vector-without-text, or raster.
  2. Get the grid from vectors or from OpenCV morphology.
  3. Get text from the text layer, or from PP-OCRv5 eslav / Tesseract rus per cell.
  4. Merge rows by rule: new record on Поз./№, indented "-" lines become sub-items.
  5. Validate (Ед. изм. from a closed dictionary such as шт, м, м2, м3, т, кг, компл., км; Кол-во numeric with a comma decimal; Масса numeric).
  6. Send only failed or low-confidence cells to a VLM.

### Gaps
- Specific GitHub issues about Russian GOST tables in Docling, MinerU or img2table were not searched.
- No Habr article specifically on "спецификация оборудования" or "ведомость объёмов работ" parsing was found.
