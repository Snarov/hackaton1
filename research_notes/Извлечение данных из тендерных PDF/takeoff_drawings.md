# Automated construction quantity takeoff and engineering-drawing understanding from PDFs (state of the art, Dec 2026)

Research date: 2026-12-18. About 20 tool calls. Most vendor accuracy figures are self-reported. Independent numbers come from a few 2025–2026 benchmarks (DrawingVQA, Handoff-H1, BusinessWare).

## Commercial takeoff tools: what they automate, methods, accuracy claims, limits

### Takeaway
The commercial market (Togal, STACK, PlanSwift/On-Screen Takeoff, Beam AI, Bluebeam Max, Kreo) automates three things on drawings: detecting and measuring rooms, walls and areas; counting symbols, mostly with computer-vision "find similar symbol" tools; and, since 2024–2026, chatting with plans through an LLM. Electrical-specific estimating software (Accubid, ConEst, McCormick) still depends on a human doing the takeoff. Its automation is the link from each counted item to labor units and prices. Vendors claim 90–99% accuracy on clean vector PDFs, but none publish a test methodology. Every vendor, and the one independent academic study, still requires estimator review.

### Cited Findings
- **Togal.AI** detects walls, floors, doors and windows on PDF drawings and computes areas and lengths without manual tracing. Its auto-classify feature labels elements across the whole set. Vector PDFs work best, raster scans work if resolution is good, and native CAD is not supported, so users upload PDFs. — [Togal blog](https://togal.ai/blog/ai-blueprint-reading-accuracy); [Togal accuracy blog](https://www.togal.ai/blog/how-automated-takeoff-software-can-improve-accuracy-and-efficiency)
- Togal claims "up to 98%" accuracy on floor plans and cites a University of Kansas validation. In that validation, adjusted quantities were mostly within 5% error. The study is reported only in vendor marketing and I could not find it. — [Togal blog](https://www.togal.ai/blog/construction-takeoffs-ai-speed-accuracy)
- A 2026 study by Utica University researchers (Sadeh, Geloso, Todorov) compared Togal-style AI takeoff with contractor takeoffs. It concludes that AI speeds up the workflow but "estimator oversight remains essential" for complex elements. I saw only the abstract, not the error figures. — [EasyChair paper](https://easychair.org/publications/paper/pkrRp)
- Togal's newer features are AI Search, which locates and counts elements, and Togal.CHAT, a natural-language Q&A over plans. Pricing starts at $299 per user per month. eTakeoff sells a Togal add-on for $1,800 per user per year. — [ConstructConnect 2026 guide](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026) (the publisher sells PlanSwift and OST, so it may be biased)
- **STACK**: FloorPlan AI is an add-on at $899 per user that detects doors, windows, rooms and walls into an editable takeoff. STACK Assist Plan Chat is GPT-powered, i.e. LLM Q&A over plans. Plans cost $249–299 per user per month. — [ConstructConnect](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026). STACK covers concrete, masonry, finishes, roofing, steel and MEP, has a 4.5 rating from 1,396 Capterra reviews, and starts at $2,599 per year. — [Capterra compare](https://www.capterra.com/compare/147181-10017154/STACK-Takeoff-vs-Beam-AI)
- **PlanSwift / On-Screen Takeoff (ConstructConnect)**: the "Takeoff Boost" AI suite provides Auto Takeoff, Auto Count, Auto Scale (detects the page scale automatically) and Auto Bookmark (hyperlinks callouts to detail sheets). PlanSwift starts at $2,000 per seat per year. The only speed evidence is an OST testimonial that a multi-day takeoff took 20 minutes. — [ConstructConnect](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026)
- **Beam AI (Attentive.ai)** is a "done for you" service: the user uploads plans and defines the scope, and AI does the takeoff, followed by human-in-the-loop QA. Trades include concrete, rebar, HVAC, formwork, joints and electrical. It costs about $15–25k per year per trade. In April 2026 it expanded into bid management and multi-trade BIM services, including MEP. — [Slashdot listing](https://slashdot.org/software/p/Beam-AI/); [Construction Dive PR, Apr 2026](https://www.constructiondive.com/press-release/20260417-attentiveai-expands-beam-ai-platform-delivering-completed-takeoffs-up-to-1/); [ConstructConnect](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026)
- **Bluebeam Revu / Max**: the classic automation is VisualSearch, a template-matching "find all instances of this symbol" tool that feeds the Count tool. Bluebeam Max (2025–26) adds Magic Markups (duplicate or convert takeoff markups), AI Smart Review (scope-gap checks), and a Claude integration that reads markup data and sheet text into tables. A community feature request complains that the Claude integration "can only see the text information," which makes it useless for symbol counts. — [Imaginit](https://resources.imaginit.com/building-solutions-blog/how-estimators-can-use-bluebeam-max-to-support-faster-takeoffs); [Bluebeam community](https://community.bluebeam.com/discussion/7669/feature-request-give-claude-the-ability-to-see-symbols-on-the-drawing-sets); [Bluebeam Count tool](https://support.bluebeam.com/revu/how-to/tips-and-tricks/boost-takeoff-workflows-with-count-tool.html)
- **Autodesk Takeoff** has a Symbol Detection feature: the user selects an example symbol and the software finds the others on the sheet. — [Autodesk help](https://help.autodesk.com/cloudhelp/ENU/Takeoff-Takeoff/files/Symbol_Detect.html)
- **Procore Estimating** takes off from BIM models and is not an AI plan-reading tool. — [ConstructConnect](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026)
- **Kreo** ingests plans and generates takeoff tables in real time with multi-user collaboration. I found no accuracy figure. — [ContraVault 2026 list](https://www.contravault.com/blog/10-best-ai-takeoff-software-tools-for-construction-in-2026)
- Across the market, blog roundups say AI takeoff reaches 90–95% on well-drawn plans and 95–99% on clean vector PDFs, with accuracy dropping on scans, handwriting and faint lines. They advise testing on your own drawings rather than vendor demos. — [Eano 2026 guide](https://www.eano.com/blogs/ai-takeoff-software-complete-guide); [AppIntent](https://www.appintent.com/software/construction/AI/Takeoff/)
- **Werk24** is an API that reads engineering drawings, mainly mechanical and manufacturing ones. The title-block feature returns typed JSON with designation, drawing_id, part_ids, material and general tolerances. It pairs "caption–content" fields in the title block, handles any position or orientation as well as low-quality scans, and normalizes standards (e.g. "DIN ISO 2768-1-m / 2768-2-K" becomes "DIN ISO 2768-m-K-E" with tolerance tables). The Python client offers `read_drawing_sync`, and there is a remote MCP server at `https://mcp.w24.co/mcp` usable from Claude. All of this is vendor documentation with no independent benchmark. — [Werk24 docs: title block](https://docs.werk24.io/features/title_block.html); [Werk24 blog](https://werk24.io/blog/read-title-block-intelligently); [werk24.io](https://werk24.io)
- **Apryse Server** added CAD title-block extraction, a commercial SDK route. — [Apryse blog](https://apryse.com/blog/automate-cad-title-block-extraction)
- **Electrical estimating suites**: Trimble Accubid has labor units, labor factoring, labor tracking and cost codes built in, plus integrated graphical on-screen takeoff. Its database carries national-average bid labor units and change-order units, and MCAA or PHCC units can be added. — [Trimble Accubid Classic](https://www.trimble.com/en/products/trimble-accubid-classic); [Slashdot](https://slashdot.org/software/comparison/Accubid-Classic-vs-Plumbing-Estimating-Software/). McCormick offers its own labor units plus "three levels of NECA's labor units," and the database pre-populates labor and material prices as quantities are taken off. — [McCormick blog](https://www.mccormicksys.com/blog/how-mccormicks-electrical-estimating-features-work/). ConEst sells IntelliBid (estimating) and SureCount (takeoff) as separate programs, according to competitor McCormick. — [McCormick vs ConEst](https://www.mccormicksys.com/?p=87654)
- **Cable runs in vendor tools**: Countfire lets estimators trace conduit and cable runs, including bends, and totals them. AlphaBOLD demos AI that detects devices and traces cable runs for review (vendor demo only). Vectorworks ConnectCAD calculates cable length automatically along drawn cable paths. — [Countfire](https://www.countfire.com/blog/how-to-estimate-structured-cabling); [AlphaBOLD](https://www.alphabold.com/webinars/ai-powered-cabling-estimation/); [Vectorworks ConnectCAD](https://app-help.vectorworks.net/2026/eng/VW2026_Guide/ConnectCAD/Calculating_cable_lengths.htm)

### Inferences
- The industry splits into a **CV layer** (wall, room and area segmentation; symbol template matching or detection; auto-scale) and an **LLM layer** (chat with plans, spec Q&A, scope review). The two are rarely fused: Bluebeam's Claude integration, for example, sees only text and markups, not geometry.
- "AI takeoff" products that guarantee quality (Beam AI) do it with human QA staff, which says something about pure-model accuracy.
- For electrical work, the standard pipeline is: count devices on the plan, measure conduit and cable runs with a scaled polyline tool, map each item to a database assembly that carries a labor unit, apply a condition factor, and sum the labor hours. The software automates the last three steps. The first two remain semi-manual (count tools, tracing).

### Gaps
- I found nothing primary on Downtobid, Provision or CADDi in this session. From prior knowledge, which I did not verify here: Downtobid uses AI to find scope and subcontractors in bid documents, Provision does AI spec and plan review, and CADDi Drawer does similarity search and metadata extraction for mechanical drawings. Each needs a separate check.
- No vendor publishes a reproducible accuracy test. Togal's 98% figure and the Kansas study are not independently available.
- I did not find vendor documentation on exactly how Accubid, ConEst or McCormick expose difficulty factors (per item, per breakdown or global).

## Research: drawing digitization, P&IDs, title blocks, tables, floor plans, line tracing; datasets

### Takeaway
Academic work is split by drawing type. Floor-plan CAD symbol spotting is mature: VecFormer reports PQ 91.1 on FloorPlanCAD. P&ID digitization has hybrid pipelines with line-detection F1 around 93 and a 2024–25 move to graph-level evaluation. Title-block and mechanical-drawing extraction moved in 2024–2026 to "detector + VLM" hybrids (YOLO plus GPT-4o, Donut, Florence-2 or Qwen2.5-VL). End-to-end quantity takeoff for construction now has its first agentic benchmark (Handoff-H1, Aug 2026). I found no peer-reviewed work on automatic cable or conduit run length measurement from electrical plan PDFs.

### Cited Findings
- **Handoff-H1** (arXiv 2608.15032, Aug 2026) is an orchestrated vision-agent system for material quantity takeoff. It has three layers: CV models extract primitives; tool-using agents perform image operations and CV-backed counting, detection and plan decomposition; and a hierarchical project "foundation" is grounded in a construction knowledge base. The benchmark is 10 real residential blueprint sets with expert takeoffs: 2,009 verified line items, of which 1,348 primary items are scored. An LLM judge scores coverage and quantity Precision@25%. Results:

  | System | Composite | Coverage | P@.25 |
  |---|---|---|---|
  | Seven frontier and open-weight models as agents | 35–61 | — | — |
  | Professional estimators | 77.6 | 65.5 | 87.9 |
  | Handoff-H1 | 81.6 | 86.1 | 78.8 |

  The harness is public; the blueprints are available on request. — [arXiv 2608.15032](https://arxiv.org/abs/2608.15032)
- **Title block detection and extraction** (Lombardi et al., Buro Happold and BCU, arXiv 2504.08645, EC3 2025) uses a lightweight CNN to detect the title block and GPT-4o to extract structured metadata. It works on vector CAD and hand-drawn historical drawings. The abstract claims "high accuracy" without giving numbers. — [arXiv 2504.08645](https://arxiv.org/abs/2504.08645)
- **Multi-stage hybrid framework for multi-view drawings** (arXiv 2510.21862, Oct 2025, revised Jan 2026) uses YOLOv11 to segment views, title blocks and notes, then sends the regions to Donut-based VLMs. The zero-shot title-block and notes model reached F1 0.533. The fine-tuned numerical-annotation model reached F1 0.963. Output is unified JSON. — [arXiv 2510.21862](https://arxiv.org/pdf/2510.21862)
- **Florence-2 (0.23B) fine-tuned for GD&T extraction** (Khan et al., arXiv 2411.03707, Nov 2024) improved F1 by 52.4% over baseline and was compared with GPT-4o and Claude-3.5-Sonnet. This shows a small fine-tuned VLM beating general models on narrow drawing fields. — [arXiv 2411.03707](https://arxiv.org/abs/2411.03707)
- **Qwen2.5-VL title-block workflow** (EC3 2026) works in two prompting steps: visual grounding to localize the title block, then field extraction from the crop. — [EC3 2026 paper](https://ec-3.org/wp-content/uploads/2026/08/EC32026_252.pdf)
- **P&ID digitization**:
  - Digitize-PID (TCS Research, arXiv 2109.03794, 2021) combines kernel-based classical line detection with deep symbol detection. It released Dataset-P&ID, 500 synthetic sheets with 32 symbol classes and symbol, line and text annotations, which remains the main public P&ID dataset. — [arXiv 2109.03794](https://arxiv.org/abs/2109.03794v1)
  - PandID-Net (TU Delft thesis) is a single model for symbols, lines and text, reporting F1 92.89 for line detection and 94.48 for keypoint detection. — [TU Delft repository](https://repository.tudelft.nl/file/File_2ce427a5-ca28-4b9f-ba55-3e51b6025f42)
  - "From Engineering Diagrams to Graphs" (arXiv 2411.13929) introduces a real-world benchmark annotated as full graphs of symbols and connections, and reports more than 25% better edge detection than a modular symbol/text/line baseline. — [arXiv 2411.13929](https://arxiv.org/html/2411.13929v2)
  - Microsoft published an engineering playbook for P&ID digitization combining Azure CV, OCR and graph building. — [Microsoft devblog, Feb 2024](https://devblogs.microsoft.com/frontier-engineering/engineering-document-pid-digitization/)
- **Floor-plan CAD symbol spotting**:
  - VecFormer (NeurIPS 2025, arXiv 2505.23395) uses a line-based representation and reaches PQ 91.1 on FloorPlanCAD, a new state of the art. Stuff-PQ improves by 9.6 and 21.2 points over the second-best methods, with and without priors. — [arXiv 2505.23395](https://arxiv.org/html/2505.23395v1)
  - ArchCAD-400K and DPSS (arXiv 2503.22346) claim state of the art on FloorPlanCAD and ArchCAD-400K, 3% above the second-best method. — [arXiv 2503.22346](https://arxiv.org/html/2503.22346v2)
  - CADSpotting (arXiv 2412.07377) targets large-scale drawings and introduces the LS-CAD dataset. — [arXiv 2412.07377](https://arxiv.org/html/2412.07377v3)
  - Text-aided multimodal spotting (arXiv 2607.12678, 2026) uses CubiCasa5K for robustness, with 10 "thing" classes and a 4200/400/400 split. — [arXiv 2607.12678](https://arxiv.org/pdf/2607.12678)
- **Symbol detection on industry construction drawings** (Pattern Analysis and Applications / IJDAR, 2024) compares one-stage and two-stage detectors on high-resolution real drawings for material takeoff. It flags the cost of annotation and class imbalance as the main obstacles. — [Springer s10032-024-00492-9](https://link.springer.com/article/10.1007/s10032-024-00492-9)
- **Review**: an *Artificial Intelligence Review* (2024) survey of deep learning for engineering-diagram digitization notes that the previous review (Moreno-García et al., 2018) found the literature still dominated by traditional ML. — [Springer s10462-024-10779-2](https://link.springer.com/article/10.1007/s10462-024-10779-2)
- A 2025 UIUC master's thesis evaluates ML for quantity takeoff from Issued-for-Construction drawings and releases new datasets with preliminary benchmarks. — [IDEALS](https://www.ideals.illinois.edu/items/136780)
- Togal's patent family covers "Automatic area detection," i.e. CNN segmentation of room polygons on 2D plans. — [USPTO 11410362](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11410362)

### Inferences
- Rule-based, deep-learning and VLM approaches are now layered, not competing. Detectors or segmenters localize regions (title block, table, view, symbol); OCR or a VLM reads the text in each crop; geometry such as line lengths and areas comes from vectors or CV, never from a VLM's reading of pixels.
- Lengths of cable, conduit, pipe or duct runs are not a solved research problem for 2D plans. Practice relies on manual tracing tools or on BIM (Revit circuit path lengths). A vector-PDF approach (next section) is the most practical automated route.

### Gaps
- I found no dedicated Automation in Construction review of 2D-drawing takeoff in this session. The search did not surface one.
- No public dataset covers electrical plan sheets with routed cable runs and ground-truth lengths.
- I did not find specific table-extraction-from-drawings papers apart from the BusinessWare benchmark (next sections).

## Vector PDF drawings: extracting geometry, polylines, scale, lengths by layer

### Takeaway
For vector PDFs exported from CAD, geometry is directly accessible. PyMuPDF `page.get_drawings()` returns each path's items (lines, curves, rectangles) with stroke color and width. Summing segment lengths in PDF points (1/72 inch) and multiplying by a calibrated scale gives real lengths. The hard parts are scale calibration, separating relevant geometry from hatching, dimensions and text, and stitching segments into runs. No ready-made open-source library does this end to end. One small PyPI package (planlens) appears to address scale.

### Cited Findings
- `Page.get_drawings()` returns a list of path dicts. Each has an `items` list of draw commands; line items carry start and end points, and there are curves and rects. A path can be a single line or a complex mix of lines and curves. — [PyMuPDF recipes: Drawing and Graphics](https://pymupdf.readthedocs.io/en/latest/recipes-drawing-and-graphics.html); [Artifex blog](https://artifex.com/blog/extracting-and-creating-vector-graphics-in-a-pdf-using-python-pymupdf)
- Caveat: non-uniform scaling made stroke width direction-dependent, and a PyMuPDF PR fixes the width and lineJoin values returned by `get_drawings()`. This matters if line weight is used to classify walls versus cables. — [PyMuPDF PR #4955](https://gh.r-mj.com/pymupdf/PyMuPDF/pull/4955)
- An unanswered February 2026 PyMuPDF discussion on "vector-first quantity takeoff" lists the three real hurdles: (1) scale calibration, converting PDF units to mm from reference dimensions or scale bars; (2) separating wall and opening geometry from noisy overlapping layers, dimension strings and non-standard symbols; (3) inconsistent exports across Revit and AutoCAD versions, and "Not to Scale" notes. The proposed stack is PyMuPDF or pdfminer plus Shapely or IfcOpenShell. — [PyMuPDF discussion #4883](https://github.com/pymupdf/PyMuPDF/discussions/4883)
- The `planlens` PyPI package apparently combines scale notes with real-world units per PDF point (not verified in detail). — [PyPI planlens](https://pypi.org/project/planlens/)
- PlanSwift's commercial "Auto Scale" detects the page scale automatically. — [ConstructConnect](https://www.constructconnect.com/blog/ai-powered-takeoff-and-estimating-software-a-contractors-guide-to-the-top-players-in-2026)
- Togal recommends vector PDFs over rasters for the highest accuracy. — [Togal blog](https://togal.ai/blog/ai-blueprint-reading-accuracy)
- The AutoCAD "Length Master" add-in, which totals selected line and polyline lengths, shows that in-CAD length summing is trivial. The problem exists only after export to PDF. — [Autodesk marketplace](https://marketplace.autodesk.com/apps/ad57627a-1faf-4a11-a8cd-477021536dc1)

### Inferences
These are practical recipes from my own knowledge, not sourced in this session, so verify before relying on them.
- `get_drawings()` path dicts also carry `color`, `fill`, `width`, `dashes` and, in recent versions, a `layer` key with the optional-content (OCG) name. When CAD exports layers as OCGs, this allows a "sum lengths by layer" grouping. pdfminer.six exposes `LTLine`, `LTRect` and `LTCurve` objects with `pts` and `linewidth`, but no OCG info.
- Scale detection works in three ways:
  - Regex the sheet text (`get_text("words")`) for patterns like `1:100`, `SCALE 1/8" = 1'-0"` or `М 1:100` (Russian). Prefer the viewport-specific scale near each view title over the title-block scale.
  - Cross-check against a dimension string: measure the dimension line's length in points and compare it with the numeric label.
  - A scale bar gives the same ratio from its tick spacing.
- Stitching runs: snap endpoints within a tolerance (Shapely `linemerge` / `unary_union`). Group by stroke color, width or dash pattern (the cable linetype). Exclude hatch patterns: many short parallel segments inside a closed region. Exclude dimension and leader lines, which are thin, carry arrowheads and are near numeric text.
- Electrical cable length usually needs allowances beyond plan length: vertical drops to devices, panel tails and slack. Estimators add these as factors.

### Gaps
- No found open-source tool does end-to-end "vector PDF to lengths by layer/linetype with scale".
- No benchmark of scale-detection accuracy across real drawing sets.

## Labor units: NECA, RSMeans, how difficulty factors are applied, vs range estimates

### Takeaway
Labor-unit databases give a point estimate of hours per unit for an average journeyman under defined conditions. NECA's Manual of Labor Units provides three columns per item (Normal, Difficult, Very Difficult), chosen by scoring roughly 20 job factors from 1 to 5. RSMeans derives labor hours per unit as crew labor-hours divided by daily output. Software applies factors as multipliers or column selection on top of units mapped to counted items. The result is deterministic. A range estimate in effect makes the column choice and factor uncertainty explicit.

### Cited Findings
- The NECA Manual of Labor Units (the reference since 1923) has labor-unit columns "Normal," "Difficult" and "Very Difficult" for each item. A Labor Factor Score Sheet rates about 20 factors on a 1–5 scale (1 = normal, 5 = most difficult) to choose the column. — [EC&M "Understanding Labor Units"](https://www.ecmag.com/section/your-business/understanding-labor-units); [EC&M "Laboring over columns"](https://www.ecmag.com/section/your-business/laboring-over-columns-which-should-i-use); [Simpro](https://www.simprogroup.com/blog/electrical-estimating-software)
- Sources disagree on column guidance. One says commercial work uses Normal and institutional work (schools, hospitals) uses Difficult. Another puts complex institutional and industrial work in Very Difficult. Industrial and special-process work generally falls in Very Difficult. — [EC&M](https://www.ecmag.com/section/your-business/laboring-over-columns-which-should-i-use); [ECM web "Understanding Labor"](https://www.ecmweb.com/construction/estimating/article/20903843/understanding-labor)
- NECA units assume a journeyman with average productivity, cover direct installation work only and exclude supervision. Deviations from normal conditions are grounds to adjust, usually upward, and estimators adjust for their own crews' experience. — [EC&M](https://www.ecmag.com/section/your-business/understanding-labor-units); [EC&M "Adjust accordingly"](https://www.ecmag.com/magazine/articles/article-detail/your-business-adjust-accordingly-using-database-labor); [EC&M "Just the factors"](https://www.ecmag.com/magazine/articles/article-detail/just-the-factors--ma-am--things-they-didn-t-teach-me-in-school--part-4)
- In McCormick, a counted takeoff item auto-pulls its labor unit and price, with McCormick's own units or "three levels of NECA" selectable. Accubid has "labor factoring" built in and national-average units, with MCAA or PHCC units as add-ons. — [McCormick](https://www.mccormicksys.com/blog/how-mccormicks-electrical-estimating-features-work/); [Trimble Accubid](https://www.trimble.com/en/products/trimble-accubid-classic)
- The NSCA (low-voltage) Labor Installation Standard 2022 is a comparable labor-unit publication for systems integrators. — [NSCA LIS PDF](https://assets.noviams.com/novi-file-uploads/nsca/pdfs-and-documents/Industry-Research/311-2022-LIS-Labor-Installation-Standard-100722-FNL.pdf)
- RSMeans line structure: each line has a 12-digit address, a description, a crew code, daily output, labor hours per unit, a unit (SF, LF, EA…), and bare material, labor and equipment costs, plus a separate total including overhead and profit.
  - Labor hours per unit = crew labor-hours per day ÷ daily output. For example, a 4-person crew works 32 labor-hours per day.
  - Daily output assumes an 8-hour day in daylight and moderate temperatures, and is "an average figure, which will vary with job conditions."
  - Bare costs exclude waste, overhead, payroll insurance and taxes, and profit.

  — [Wiley RSMeans excerpt](https://catalogimages.wiley.com/images/db/pdf/9781118025284.excerpt.pdf); [Penn State open textbook ch. 9](https://psu.pb.unizin.org/buildingconstructionmanagement/chapter/unit-price-cost-estimating/); [RSMeans](https://www.rsmeans.com/resources/what-is-construction-estimating)

### Inferences
- The formula is: labor hours = Σ over items (quantity × unit hours for the chosen column) × job-wide factors (height, access, schedule, crew), plus allowances. The difficulty level is a categorical choice, which suits an LLM or rules engine applying it from spec and site cues. The quantities must come from deterministic takeoff.
- A range estimate (e.g. Normal-to-Difficult column as low/high, plus ± quantity uncertainty from takeoff) is a natural, defensible output when the column choice cannot be determined from the documents. That is better than a single number with a hidden factor choice.

### Gaps
- NECA's actual unit values and the full list of score-sheet factors are paywalled. I did not access them.
- I found no published study comparing estimating-software labor totals with actual hours.

## How well do current VLMs read engineering drawings and tables

### Takeaway
As of late 2026, frontier VLMs are good at OCR-style reading of tables and titles, especially Gemini. They are poor at counting, spatial tracing and cross-sheet reasoning on construction drawings. On DrawingVQA, quantity-takeoff questions are the weakest category: Gemini-2.5-pro scores 41.7% and several models score near 0. Best overall is Gemini-3-pro at 77.2%, against 94.9% for professionals. On schedule tables, Gemini 2.5 Pro reaches 94% cell accuracy while GPT-4o reaches 38.5%. As standalone agents, frontier models score 35–61 on end-to-end takeoff, versus 81.6 for a CV-tool-augmented agent.

### Cited Findings
- **DrawingVQA** (CVPR 2026 Findings, arXiv 2607.15418) has 92 QA items over 33 real IFC structural drawings from six projects, at three reasoning depths (Perceptual 37%, Contextual 34%, Expert 29%).
  - Overall accuracy: Gemini-3-pro-preview 77.2, Gemini-2.5-pro 71.7, Gemini-2.5-flash 66.3, o3 58.7, Qwen3-VL-32B 58.7, Claude-4.5-Sonnet 57.6, Claude-4.5-Haiku 54.3, Qwen3-VL-8B 53.3, GPT-4o 48.9, LLaVA-1.6-34B 42.4, random 27.2.
  - Humans: average 68.4, undergraduates 62.8, graduates and young professionals 78.2, professionals 94.9.
  - Quantity take-off is the weakest category for all models: Gemini-2.5-pro 41.7, several near 0.0. The paper attributes this to weak spatial grounding and counting in dense drawings, and models hallucinated intersections while tracing grid lines. On expert reasoning, Gemini-2.5-pro scored 55.6 versus 93.3 for professionals.
  - Other failures: stopping at the first plausible callout when cross-referencing, misreading weld symbols and footings, and difficulty with tabular OCR and dimensional relations.
  - Text-only ablation: o3 drops from 58.7 to 29.5.

  — [arXiv 2607.15418](https://arxiv.org/html/2607.15418v1); [CVF PDF](https://openaccess.thecvf.com/content/CVPR2026F/papers/Jung_DrawingVQA_A_Real-World_Benchmark_for_Multi-Depth_Visual-Textual_Reasoning_on_Construction_CVPRF_2026_paper.pdf)
- **BusinessWare benchmark** (vendor blog, Aug 2025, informal methodology):
  - Table extraction covered 20 schedules (doors and windows) from 18 architectural drawings, scored by cell accuracy. Gemini 2.5 Pro scored 94.2% at 47 s per page and $58 per 1,000 pages. Amazon Textract scored 82.1% at 2.9 s and $15. Azure Layout scored 81.5% at $10. GPT-4o scored 38.5%, with truncated output and dropped rows. Grok 2 Vision, Pixtral and Google Layout Parser failed.
  - Mechanical-drawing dimensions covered 10 drawings with 17–58 dimensions each. Gemini 2.5 Pro scored 79.96%, Gemini 2.5 Flash 77.34%, Claude Opus 4 40.49%, o4-mini 39.59% and o3 20.38%.
  - Failures: dimensions assigned to the wrong view (Claude, Qwen), invented values (Grok, Pixtral, Gemini Flash inserting tolerances), and universal trouble with GD&T, merged or multi-line cells, small text and mixed units.
  - Majority voting over repeated runs did not help: Gemini F1 went from 0.911 to 0.912, and Claude Sonnet 4 from 0.870 to 0.845.

  — [BusinessWare blog](https://www.businesswaretech.com/blog/benchmarking-ai-on-tables-and-engineering-drawings-results-findings)
- **DesignQA** (MIT, ASME JCISE, 2024–25; older work) found GPT-4o best on dimension questions. Failures included drawings where the answer needed the sum or difference of two dimensions, and models did better on directly dimensioned drawings than on ones using a scale bar. — [DesignQA DOI](https://dx.doi.org/10.1115/1.4067333); [MIT PDF](https://decode.mit.edu/assets/papers/PRODUCTION_JCISE_DesignQA.pdf)
- **Blueprint2CAD** (arXiv 2611.02433, Nov 2026) benchmarks drawing-to-CAD-render correspondence. Claude loses 4.5 points when dimensions are added. Claude and GPT-5.6 show a response bias opposite to Gemini's. — [arXiv 2611.02433](https://arxiv.org/html/2611.02433v2)
- In **Handoff-H1** (Aug 2026), seven frontier and open-weight models used as end-to-end takeoff agents scored a composite of 35–61, against 81.6 for the CV-tool-augmented system and 77.6 for human estimators. — [arXiv 2608.15032](https://arxiv.org/abs/2608.15032)
- Fine-tuned small VLMs can beat general ones on narrow fields: Florence-2 0.23B gained 52.4% F1 on GD&T, and a fine-tuned Donut reached 0.963 F1 on numeric annotations, versus 0.533 zero-shot on title blocks. — [arXiv 2411.03707](https://arxiv.org/abs/2411.03707); [arXiv 2510.21862](https://arxiv.org/pdf/2510.21862)

### Inferences
- VLMs are reliable enough to read title blocks, schedules and legends, and to classify a sheet or the job conditions, especially Gemini-class models on cropped, high-DPI regions. They are not reliable for counting symbols, tracing lines or measuring lengths. Those should come from vector geometry or CV detectors. The VLM's role is to interpret, map and sanity-check.
- Benchmarks disagree on GPT-4o (best in DesignQA, weak in DrawingVQA and BusinessWare). Model rankings depend on the task, so a pipeline should be evaluated on its own drawings.
- Cropping helps. Running a detector on the title block or table and then sending the crop to a VLM is the pattern shared by arXiv 2504.08645, 2510.21862 and the EC3 2026 Qwen2.5-VL paper, and it addresses small-text failures.

### Gaps
- I found no benchmark specific to electrical plans: device counts, circuit homeruns, cable lengths.
- I found no systematic small-text-versus-DPI study for drawings. DrawingVQA only notes the need for "high-fidelity OCR."
- I found no published results in this session for GPT-5 or Claude Opus 4.5+ on DrawingVQA. The listed Claude models are 4.5 Sonnet and Haiku.
