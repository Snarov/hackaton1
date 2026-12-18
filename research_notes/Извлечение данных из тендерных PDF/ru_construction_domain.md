# Извлечение данных из строительной РД (PDF) в практике России и Беларуси: стандарты, нормы, продукты, датасеты

Research date: 2026-12-18. About 35 searches and fetches. Many sources are vendor pages, so their claims are marked as unverified. Where a fact comes from my own background knowledge and not from a fetched source, it is placed under Inferences or Gaps.

## 1. Стандарты, определяющие формы (СПДС, ВОР), и что из них следует для парсинга

### Takeaway
ГОСТ 21.110-2013 sets the equipment specification (СО). It has a fixed 9-column grid, and the columns can be detected geometrically. No current GOST sets the ВОР (bill of quantities) form. ГОСТ 21.111-84 was cancelled in 1995. In Russia the ВОР is now governed by Методика 421/пр and, since 11.01.2025, a Minstroy XML schema. In Belarus it is governed by Постановление Минстройархитектуры № 116 of 13.10.2025 («ведомость объемов работ и расхода ресурсов»). Cable lengths in the specification and the cable journal (ГОСТ 21.613-2014) should already include allowances for bends and waste, so a parser must not add a second allowance.

### Cited Findings
- **ГОСТ 21.110-2013 «СПДС. Спецификация оборудования, изделий и материалов»** is marked "Действует" (in force) on a 2026 reference page. That page lists 9 columns:
  1. Позиция
  2. Наименование и техническая характеристика
  3. Тип, марка
  4. Код оборудования
  5. Завод-изготовитель
  6. Единица измерения
  7. Количество
  8. Масса единицы, кг
  9. Примечание

  The specification «подразделяется на разделы по видам оборудования и систем» (for example Оборудование, Трубопроводы, Арматура, Материалы), and blank rows are allowed at the end of each section. The page says cable and pipe counts include an allowance for bends, cutting and waste, «обычно +2-6%». It also says the specification is a mandatory source for local estimates (ЛСР) and may be issued as Excel. — [gostam.ru](https://gostam.ru/spds/gost-21-110-2013/); official text at [docs.cntd.ru](http://docs.cntd.ru/document/1200107995) and [stroystandart PDF](https://stroystandart.info/uploads/pdf/gost-21.110-2013-stroystandart.info.pdf)
- **Open-source table detector for this form.** An open GitHub project finds the ГОСТ 21.110 table by the proportions of its 9 columns. It uses OpenCV to find vertical lines, with a 2 % width tolerance, and requires 6 of the 8 inner borders to match. It then confirms the header by words from the blank form. It merges several PDF specifications into one table: шифр, лист, позиция, наименование, марка, количество, масса. — search-result snippet for [GorInKot/ai_assistant](https://github.com/GorInKot/ai_assistant). The repository returned 404 when fetched, so it may be private or removed.
- **ГОСТ 21.111-84 «Ведомости объемов строительных и монтажных работ»** lost force on 01.06.1995 (Постановление Минстроя РФ 05.06.1995 № 18-55). Its columns were:
  - Наименование вида работ (by ОКРУС)
  - Код вида работ
  - Ед. изм. (by СН 528-80)
  - Код ед. изм. (СОЕИ)
  - Количество

  It also had forms 1, 1а and 2 (title sheet). — [meganorm](https://meganorm.ru/mega_doc/norm/gost_gosudarstvennyj-standart/12/gost_21_111-84_gosudarstvennyy_standart_soyuza_ssr_sistema.html)
- **No current standard sets the ВОР form.** «форма ведомости объемов работ не установлена в действующих стандартах». The cancelled ГОСТ 21.111-84 is still used as a sample. — [buildingclub.ru](https://buildingclub.ru/vedomost-obemov-rabot-obrazecz-formy-gost/); [rccsykt.ru recommendations](https://rccsykt.ru/wp-content/uploads/2022/10/Rekomendacii-k-VOR.pdf)
- **Russia: Методика 421/пр and the XML schema.**
  - Requirements for the ВОР are in пп. 27 and 35 of Методика 421/пр. Estimates are built «на основании … ведомостей объемов работ с указанием наименований работ, их единиц измерения и количества».
  - The Minstroy XML schema for the ВОР (published 11.10.2024) has been in force since 11.01.2025.
  - Since 15.02.2025 the ГИС ЕГРЗ system checks uploaded ВОР files against this schema.
  - Typical errors: exporting the ВОР from estimating software, negative volumes, and units taken from the norm's multiplier.
  
  — [consultant.ru selection](https://www.consultant.ru/law/podborki/vedomost_obemov_rabot/), [СПб экспертиза seminar 27.02.2025](https://spbexp.ru/upload/iblock/6cb/fp6alf99xr82fug7ic1x2qxdbt0014ix/Seminar-27.02.2025.pdf), [tgstat @sDaver](https://tgstat.ru/channel/@sDaver/2948) (search snippets; the 3672 post returned 403)
- **ГРАНД-Смета 2025.1** implements the new ВОР requirements for экспертиза per the XML schema in force from 11.01.2025. Each ВОР line must have a «Тип позиции»: работа, машина, материал, оборудование, перевозка or прочее. ВОР can be imported from Excel, including the «Идентификатор» and «Тип позиции» columns (Обновление 2, 05.02.2025). ВОР volumes link to local estimates. — [i-tat.ru](https://its.i-tat.ru/articles/vypushchena-novaya-versiya-grand-smety-20251-obnovlenie-2-chto-izmenilos), [cad.ru](https://cad.ru/company/news/novaya_versiya_programmy_grand_smeta_2025/)
- **No multiplier units in the ВОР.** «В ведомости объемов работ не должны быть указаны единицы кратности измерителя, например 100 м3, 1000 м2». The volume column holds the project or calculated volume. — search snippet from a ВОР-errors article (tgstat @sDaver/3672, via search)
- **ГОСТ Р 21.101-2020 «Основные требования к проектной и рабочей документации»** replaced ГОСТ Р 21.1101-2013 and was approved by приказ Росстандарта 23.06.2020 № 282-ст. A meganorm catalogue card says it was replaced by ГОСТ Р 21.101-2026, approved by приказ № 129-ст of 12.02.2026. This comes from a single source and is unverified. — [meganorm](https://meganorm.ru/Data2/1/4293720/4293720404.htm) (search snippet)
- **ГОСТ 21.613-2014 (силовое электрооборудование).** Per a Нанософт expert on normacs, пп. 6.5.6 and 6.7.2 require the «Длина» column in the cable and cable-pipe journals to already include allowances for bends, turns and waste. That length must match the specification. Estimators sometimes argue that waste should be added in the estimate; the expert calls this unfounded. Also cited: М788-1077 «Рекомендации и примеры выполнения спецификаций» п. 2.8.8 and ФЕРм 81-03-08-2001 прил. 8.4 / п. 1.8.5 (waste norms). — [normacs.info/answers/4744](https://www.normacs.info/answers/4744)
- **ГОСТ 21.613-88** (old edition): the cable journal includes a «таблица потребности кабелей и проводов» (form 4), and the cable-pipe journal adds pipe demand (form 5). — search snippet, [dnaop](https://dnaop.com/html/29786_2.html)
- **Belarus: legal basis for ВОР.**
  - Указ № 361 of 11.08.2011 sets the methods for preparing estimate documentation. It refers to a «ведомость объемов работ и расхода ресурсов» in the form of прил. 1 to Положение № 1553. — [forumpravo.by / search snippet](https://forumpravo.by/upload/iblock/9ee/d6rokrp7xcy5oa3c3qj93r5j6ma1a9mj.pdf)
  - Постановление Минстройархитектуры РБ № 116 of 13.10.2025 approved the «Инструкцию о порядке определения сметной стоимости строительства … на основании нормативов расхода ресурсов в натуральном выражении» and a separate instruction for commissioning work. It repealed постановление № 39 of 19.04.2023. It was amended by № 149 of 20.12.2025.
  - Under п. 3.3 of that instruction, estimate documentation includes the «ведомость объемов работ и расхода ресурсов».
  - Machines, mechanisms and materials appear as separate lines (прил. 1).
  
  — [ilex.by](https://ilex.by/news/novaya-instruktsiya-po-opredeleniyu-smetnoj-stoimosti-stroitelstva/), [etalonline.by W22544198](https://etalonline.by/document/?regnum=W22544198)

### Inferences
- **СО parsing should be geometry-first.** The 9-column grid of ГОСТ 21.110 (the standard's own column titles are slightly different from gostam's list: «Тип, марка оборудования. Обозначение документа, опросного листа», «Код продукции», «Поставщик», «Ед. измерения», «Кол.», «Масса 1 ед., кг») makes vector-PDF line detection plus header-word matching reliable. Section headings («Оборудование», «Кабельные изделия», «Материалы») appear as rows that span all columns, with no quantity. They should be stored as a category, not as items.
- **ВОР must be handled as layout-free.** Because no current GOST fixes the form, each customer's ВОР layout differs. In Russia, for state expertise, the XML schema in force since 2025 is the normative target. A program can emit ВОР rows in that shape: наименование, ед. изм., количество, тип позиции, ссылка на лист/обоснование.
- **Do not double-count cable allowances.** The specification or cable journal already includes them per ГОСТ 21.613. The output should keep "spec length" and "estimating waste norm" apart.
- **Belarus uses the interstate СПДС ГОСТы.** Belarus applies interstate СПДС standards (ГОСТ 21.xxx), including 21.110-2013, which is a ГОСТ, not a ГОСТ Р. Russian national ГОСТ Р 21.101 does not apply there formally. This is background knowledge; I did not find a fetched Belarusian source confirming which ГОСТ 21.xxx are adopted.

### Gaps
- Exact column widths and continuation rules of ГОСТ 21.110-2013. The official text was not fetched.
- Status and changes of ГОСТ Р 21.101-2026 (single unverified mention).
- ГОСТ 21.501 (architectural and structural working drawings) was not researched.
- No Belarusian equivalent (СН / ТКП) for the composition of design documentation was confirmed. The search for СН 1.02.03-2019 returned nothing.
- The Belarusian ВОР form from прил. 1 to Положение № 1553 / Инструкция № 116 was not seen; full text is only on pravo.by / ЭТАЛОН.
- The text of the Minstroy ВОР XML schema itself was not fetched.

## 2. Нормы трудозатрат: ЕНиР, ГЭСН/ФСНБ (РФ), НРР (РБ) и машиночитаемость

### Takeaway
- **Russia.** Current labor content is in ГЭСН within ФСНБ-2020/2022. The ГЭСН tables carry «затраты труда рабочих, чел.-ч» per unit, for example per 100 m of cable. ФСНБ is published free as structured XML on ФГИС ЦС (fgiscs.minstroyrf.ru/frsn/fsnb), and at least one open-source project uses it.
- **ЕНиР Е23** (Soviet 1987 «Н.вр.» in чел.-ч) is still online as text but is outdated reference material.
- **Belarus.** The normative base is the НРР-2022 collections (НРР 8.03.xxx-2022, in force from 01.05.2022), distributed through РУП «Стройтехнорм» (СтройДОК Online, paid). I found no open machine-readable dump.

### Cited Findings
- **ФГИС ЦС: free XML.** ФРСН estimate norms are «открытыми в машиночитаемом формате на сайте Минстроя России, а также в ФГИС ЦС». ФСНБ-2020 can be downloaded free («безвозмездного скачивания») in structured XML. Additions (for example дополнение № 9, and ФСНБ-2020 with дополнение № 5) were also released in XML for software developers. — [all-smety.ru](https://www.all-smety.ru/company/news/o-statuse-fgis-tss-pravakh-na-bazu-gesn-i-fer-2020-format-xml-smetnoy-dokumentatsii/), [Minstroy letter PDF](https://www.all-smety.ru/upload/fgis-cs-baza2020-xml-4350-it_09-08_02_2021.pdf), [smeta-na.ru](https://smeta-na.ru/novosti/fsnb-2020-s-dopolneniem-5-dostupna-v-formate-xml/)
- **gesn-search (open source).** It uses ФСНБ-2022 "в формате открытых данных (XML)" from https://fgiscs.minstroyrf.ru/frsn/fsnb.
  - Data: collections 06, 08, 10, 11, 12 and 15, with 2,940 norms in 625 tables. ГЭСН is built from separate XML files (ГЭСН, ГЭСНр, ГЭСНм, ГЭСНп).
  - Task: map a free-text work description to a ГЭСН code, e.g. «покрасить стены» → 15-04-005-01.
  - Results on 138 answerable manual queries:

    | Method | R@1 | R@10 | MRR@10 |
    |---|---|---|---|
    | BM25 | 0.225 | – | 0.294 |
    | multilingual-e5-base | 0.370 | – | 0.456 |
    | e5 fine-tuned on ~10k Qwen2.5-7B synthetic pairs | 0.514 | 0.768 | 0.589 |

    At table level the fine-tuned model reaches R@1 0.565 and R@10 0.906. The model `malma0/e5-gesn` and an HF Space demo are published. No license is stated.
  
  — [github.com/malma0/gesn-search](https://github.com/malma0/gesn-search)
- **fsnb-search.** Another ФСНБ search repository, Smethik38/fsnb-search, appeared in results but returned 404 on fetch. — [github](https://github.com/Smethik38/fsnb-search)
- **ГЭСНм 81-03-08-2017 «Электротехнические установки»** (сборник 8) sets norms for electrical installation. Cable laying norms are grouped by laying method, with the unit usually «100 м кабеля». Rows read «Затраты труда рабочих-монтажников» in чел.-ч. One group-148 table (cables in pipes, blocks, ducts) shows 60.8–97.6 чел.-ч per 100 m for norms 6–9. That figure is from a search snippet of an older ГЭСНм edition. — [dnaop.com table 125](https://dnaop.com/html/56267_43.html), [ohranatruda PDF ГЭСНм 81-03-08-2017](https://ohranatruda.ru/upload/iblock/8e8/4293747796.pdf), [dnaop group 148](https://dnaop.com/html/29989_48.html)
- **ЕНиР Е23 «Электромонтажные работы».**
  - Issue 4 covers cable laying. §Е23-4-4 covers laying in trenches, channels, on structures, trays, walls and ceilings with hand winches. §Е23-4-14 covers associated work, which is not included in §§4-4…4-6.
  - Tables give «Н.вр.» (чел.-ч) and «Расц.», with coefficients such as ×1.15 for armored control cables.
  - The Soviet-era texts are hosted on meganorm and dnaop.
  
  — [meganorm ЕНиР](https://meganorm.ru/Data1/2/2592/index.htm), [dnaop Е23-1-3](https://dnaop.com/html/31101_2.html)
- **Belarus НРР-2022.**
  - НРР 8.03.208-2022 «Нормативы расхода ресурсов в натуральном выражении на монтаж оборудования. Сборник 8 "Электротехнические установки"» was approved by постановление Минстройархитектуры 10.02.2022 № 19.
  - НРР 8.03.367-2022, Сборник 67 «Электромонтажные работы», covers repair. Labor norms are in человеко-часах.
  - НРР 8.03.223-2022, сб. 23, covers electrotechnical-industry equipment.
  - НРР 8.03.401-2022 covers commissioning (пусконаладка).
  - The 2022 collections took effect on 01.05.2022.
  
  — [energodoc.by сб. 8](https://energodoc.by/document/view?id=4321), [energodoc.by сб. 67](https://energodoc.by/document/view?id=4351), [energodoc.by сб. 23](https://energodoc.by/document/view?id=4335), [rstc.by pn1.pdf](https://rstc.by/wp-content/uploads/fond-nrr/pn1.pdf)
- **Distribution of НРР.** Full packages («НРР Монтаж оборудования», «НРР Полный пакет») are sold in the ИПС «СтройДОК Online» from stn.by / stn.normy.by. РНЦ «Стройтехнорм» hosts some collection PDFs under rstc.by/wp-content/uploads/fond-nrr/ (e.g. sq67.pdf). The rstc.by root redirects to a login portal (ndostup.rstc.by). — [stn.by НРР Монтаж оборудования](https://stn.by/info/stroydoc_online/perechni-tnpa-v-sostave-strojdok-online/nrr-montazh-oborudovaniya) (search; 404 on fetch), [stn.normy.by НРР Полный пакет](https://stn.normy.by/info/stroydoc_online/perechni-tnpa-v-sostave-strojdok-online/nrr-polnyj-paket), [rstc.by sq67.pdf](https://rstc.by/wp-content/uploads/fond-nrr/sq67.pdf)
- **Belarusian estimating method.** The resource-estimating method rests on resource norms approved by Минстройархитектуры. Physical work volumes drive the labor, material and machine costs. — [BNTU repository](https://rep.bntu.by/bitstream/data/155545/1/728-741.pdf) (search snippet)
- **Belarusian teaching materials.** BSTU (Brest) methodical materials on НРР-2022 and on composing estimates exist as PDFs. A fetch of eos_NRR-2022.pdf failed. — [bstu.by eos_NRR-2022](https://bstu.by/uploads/attachments/metodichki/kafedri/eos_NRR-2022.pdf), [bstu.by workbook](https://www.bstu.by/uploads/attachments/metodichki/kafedri/eos_raboch_tetr_Sostavl_smetn_dok.pdf)
- **Belarus modernization plan.** A draft Совмин resolution on a «Концепция модернизации системы ценообразования в строительстве» names Минстройархитектуры as responsible for digitizing pricing. This is a draft, not an act in force. — [etalonline / search snippet](https://etalonline.by/document/?regnum=W22544198)

### Inferences
- **Labor range method.** A defensible "labor hours as a range" can come from the same work item under several bases:
  - ГЭСН-2022 (RF, machine-readable XML)
  - НРР-2022 (RB, legally binding for Belarusian estimates; PDF/paid)
  - ЕНиР Е23 / Е2 (Soviet time norms, a lower bound on direct labor because they exclude associated work per §Е23-4-14)
  
  Cite the norm code (for example ГЭСНм 08-02-147-xx, НРР 8.03.208-2022 table, §Е23-4-4) and the unit (100 m, 1 шт).
- **Unit conversion is mandatory.** Norms are per 100 m or 1 km, while specifications give m. The ВОР must state the natural unit and not the multiplier.
- **Belarusian legal weight.** For a Minsk tender, the НРР-2022 numbering (8.03.2xx = монтаж оборудования; 8.03.3xx = ремонт; 8.03.4xx = пусконаладка) is the legally relevant citation. ГЭСН is a reference only. This mapping is partly inferred from the collection names above.

### Gaps
- Exact ГЭСН-2022 values for cable laying (e.g. 08-02-147, 08-02-148) were not extracted from primary XML.
- I could not verify whether rstc.by/fond-nrr PDFs are a complete, free set, or the license terms.
- No open machine-readable НРР dataset was found.
- The licensing terms of ФСНБ XML reuse were not checked (it is stated as open data).
- ЕНиР Е2 (earthworks) was not specifically researched.

## 3. Продукты и сервисы, автоматизирующие разбор РД, ВОР и смет

### Takeaway
A wave of 2025–2026 Russian "ИИ-сметчик" SaaS products takes project PDFs and outputs a draft ВОР or estimate:

| Product | Normative base | Output |
|---|---|---|
| ПростоСмета | own catalog of >500k items | ВОР in Excel and XML/GGE |
| Solar ИИ-Сметчик | ФСНБ-2022 / ГЭСН-2022 only | resource estimate, in Bitrix24 |
| КАСК | ФСНБ / ТСН-2001 | ВОР with formulas and sheet references, cross-document reconciliation |
| AIrassvet | – | specification/ВОР recognition with source links |
| SADI.KZ (Kazakhstan) | ЭСН РК | takeoff from drawings |

All are vendor claims with no independent accuracy benchmarks, and all keep a human estimator in the loop. Classic estimating software (ГРАНД-Смета, Smeta.ru) imports ВОР from Excel/XML but does not itself OCR PDFs. Tender platforms (Контур.Закупки, Seldon) advertise AI summarization of tender documentation, not quantity extraction.

### Cited Findings
- **ПростоСмета (simplysmeta.ru).**
  - Extracts ВОР, equipment specifications, explanatory notes, and tables in scanned PDFs: work lists, quantities, units, material brands.
  - Matches against a built-in catalog of more than 500,000 items and market prices. ГЭСН/ФЕР are not mentioned on the blog page.
  - Claims a draft in 3–5 minutes versus 2–6 hours manually for 50–100 items.
  - Pricing: 2 points per document analysis, 1 point per 100 items in steps of 25.
  - Release history: smeta from PDF drawings and specifications, ВОР export to Excel and XML/GGE, version 2.2 in May 2026. Imports ЛСР/ВОР from ГРАНД-Смета.
  
  — [simplysmeta.ru/blog/?id=54](https://simplysmeta.ru/blog/?id=54), [simplysmeta.ru/releases](https://simplysmeta.ru/releases), [simplysmeta.ru](https://simplysmeta.ru/)
- **Solar ИИ-Сметчик (solar.bi; article 25.03.2026).**
  - Input: project-documentation PDF, plus optional ТЗ, specifications and ВОР for cross-check.
  - Pipeline: read text, tables, dimensions and sheet links → map design decisions to work types → «детерминированные инструменты» compute quantities → assign a ГЭСН-2022 code from ФСНБ-2022 with resource composition → price from Minstroy split-form regional prices, or the 01.01.2022 base price × group index → estimator approval.
  - Supports only ФСНБ-2022; ФЕР/ТЕР are not supported.
  - Output: XLSX/DOCX where each line has volume and source, ГЭСН code, norms and price origin. It runs inside Bitrix24.
  - The article gives no accuracy figure, despite "90%" in the URL slug.
  
  — [solar.bi blog](https://solar.bi/blog/ai/kak-ii-smetchik-schitaet-smety-primer-rascheta-za-20-minut-s-tochnostyu-90/), [solar.bi/ai/smeta-ai](https://solar.bi/ai/smeta-ai/)
- **КАСК (kask-ai.ru; ИП Ткаченко Д. А.).**
  - Inputs: PDF РД/ПД and drawings, Excel estimates, scans via OCR.
  - Outputs: ВОР «с формулами расчёта и ссылками на листы», ЛСР with rate codes, and reconciliation reports across drawings, specification, ВОР and estimate. Examples: cable 1,260 m in spec vs 1,365 m in estimate; 3×2.5 cable changed 633 → 798 m between versions.
  - Normative sources: СП, ГОСТ, ФСНБ-2020/2022, ТСН-2001.
  - Claims 5–15 minutes per result and a ×5 speedup. Pricing on request.
  
  — [kask-ai.ru](https://kask-ai.ru/)
- **AIrassvet.** Describes CV recognition of specifications and ВОР from PDF and scans into a table (позиция, наименование, марка, ед., количество) with a link from each volume to its source. — [airassvet.ru](https://airassvet.ru/articles/raspoznavanie-chertezhej-i-specifikacij-s-ii), [airassvet ИИ для смет](https://airassvet.ru/articles/ii-dlya-smet-v-stroitelstve)
- **Aether Lab.** Extracts specifications from PDF drawings, computes volume changes in Excel, and adds a source-sheet column (сопоставительная ведомость). — [aether-lab.ru](https://aether-lab.ru/guides/ii-dlya-smet-i-pto/sopostavitelnaya-vedomost-obemov-rabot-vor-ii/)
- **SADI.KZ «AI смета» (Kazakhstan).** AI takeoff from PDF/DWG tied to ЭСН РК. Claims 98.4 % recognition accuracy (marketing figure). — [sadi.kz](https://sadi.kz/uslugi/ai-smeta)
- **IntraTable (КБ-78).** Local, offline recognizer of drawings and specifications, aimed at mechanical engineering. — [kb-78.ru](https://kb-78.ru/projects-all/intratable-raspoznavatel-chertezhey-i-spetsifikatsiy/)
- **Workspace case.** A Telegram bot computes a ВОР from a vector PDF floor plan (АР section) and the customer's rate table. — [workspace.ru](https://workspace.ru/cases/telegram-bot-schitaet-vedomost-obemov-rabot-po-pdf-plana-etazha/)
- **ГРАНД-Смета 2025.1.** Supports the ВОР XML schema, Excel ВОР import with position types, links from ВОР to ЛСР, and GGE export. No PDF/AI recognition was found in release notes. — [i-tat.ru](https://its.i-tat.ru/articles/vypushchena-novaya-versiya-grand-smety-20251-chto-poyavilos-poleznogo), [cad.ru](https://cad.ru/company/news/novaya_versiya_programmy_grand_smeta_2025/)
- **Smeta.ru.** Has ВОР/GGE XML export help documents. No PDF recognition was found. — [help11.smeta.ru export_gge](https://help11.smeta.ru/export_gge/export_gge.pdf)
- **AI assistants feeding ГРАНД-Смета.** Assistants that output a draft ВОР as XML/Excel for import into ГРАНД-Смета are described (Digital Bridge 2025, Astana Hub). — [astanahub.com](https://astanahub.com/ru/blog/ai-assistent-smetchika-ot-ruchnogo-podscheta-k-upravliaemoi-avtomatizatsii)
- **Контур.Закупки.** Advertises an AI agent that «разберется в документации и оценит закупку», plus AI tender analytics and smart search. No claim of extracting ВОР or specification tables was found. — [zakupki.kontur.ru/site/new-features/ai](https://zakupki.kontur.ru/site/new-features/ai), [kontur.ru press](https://kontur.ru/press/news/89042-podbirat_tendery_dlya_sdelok_stalo_proshhe)
- **Seldon / Seldon.Pro.** SaaS procurement analytics platform. No document-table extraction was found. — [soware.ru/products/seldon](https://soware.ru/products/seldon)
- **BIM-based takeoff.**
  - nanoCAD BIM Конструкции generates specifications automatically from parametric objects. — [habr 866880](https://habr.com/ru/articles/866880)
  - nanoCAD BIM Электро 25.0 supports cable routes, including inclined routes. — [habr 914580](https://habr.com/ru/post/914580)
  - Model Studio CS Кабельное хозяйство runs on nanoCAD. — [habr 581434](https://habr.com/ru/post/581434)
  
  These work from the BIM model, not from PDF.

### Inferences
- **Converging architecture.** The market pattern is: extract tables (CV/OCR + LLM) → compute deterministically → match norms by retrieval → human approves. No vendor publishes accuracy on a public benchmark. This leaves room for a transparent tool that shows the source sheet and cell for every number.
- **Belarus is uncovered.** None of the RU products advertise Belarusian НРР-2022 support. Solar explicitly supports only ФСНБ-2022.
- **Cable-length reconciliation is a real need.** КАСК's examples (spec vs estimate, version-to-version) show that summing cable lengths by brand across specification, cable journal and estimate is a recognized pain point.

### Gaps
- No information found on РИК, Тендерплан, or Сбер/Яндекс document-AI products applied to construction specifications.
- Renga's cable-route quantity features are unconfirmed.
- Revit + Russian plugin QTO was not researched.
- Independent accuracy evaluations of any product were not found.
- No Belarusian vendor was found (e.g. a "Смета-РБ"-type product with AI).

## 4. Публикации и форумы (Habr, vc.ru, dwg.ru, sf.ru) и известные подводные камни

### Takeaway
Little was found on dwg.ru or sf.ru specifically. The richest practitioner material is:
- a Habr piece on vision+LLM+rules for metal-product specifications
- Habr Q&A on extracting specification tables (tabula/camelot, PDF quality)
- the Мосстройнадзор hackathon repository

Reported pitfalls:
- stamps over text, skew, and blurry scans
- LLMs inventing weights and units
- cable allowance conventions
- multiplier units in the ВОР
- slow OCR of large sets

### Cited Findings
- **Habr «Сметчик завода считал КП целый рабочий день…» (А. Самарцев).**
  - Inputs: blurry scans of project specifications with tilted lines and stamps over text, phone photos of КМ/КМД, Excel without article codes, messenger slang («швеллер шестнашка П»).
  - Pipeline: OpenCV deskew + stamp suppression → multimodal LLM to JSON → deterministic Python (ГОСТ registry, weight-per-meter tables) → engineer approval with green/yellow confidence.
  - GPT-4o gave 2.50 t for 300 m of channel 16П against 4.26 t by ГОСТ 8240-97, a −41.3 % error.
  - Other numbers: 4–8 h manual vs 20–30 s plus 2 min validation; manual tonnage error 8–12 %; sample of 350 specifications.
  
  — [habr.com/ru/articles/1107610](https://habr.com/ru/articles/1107610/)
- **Habr Q&A on specification tables.** Extracting specification tables from PDF drawings of steel structures, advice: «Качество pdf очень важная история», use tabula/camelot with tuning, two-stage OCR. — [qna.habr.com/q/1399150](https://qna.habr.com/q/1399150) (search snippet)
- **Habr Q&A on cable lengths from plans.** Rough cable lengths from a floor plan must be multiplied «на 2, а может быть и на 3». This is a user opinion. — [qna.habr.com/q/625549](https://qna.habr.com/q/625549) (search snippet)
- **Waste allowance dispute.** Estimators and designers disagree on whether the cable journal includes waste. ГОСТ 21.613-2014 п. 6.5.6 says it does. — [normacs.info/answers/4744](https://www.normacs.info/answers/4744)
- **2 % losses rule.** «Масса стальных траверс и болтов, количество крюков, штырей и изоляторов определяются по проектным данным с учетом потерь в размере 2%». This applies to power line hardware, not cable. — [dnaop 59993_4](https://dnaop.com/html/59993_4.html) (search snippet)
- **ВОР errors.** Units given as multiples (100 м3), negative volumes, and ВОР exported from estimate software. — [tgstat @sDaver](https://tgstat.ru/channel/@sDaver/3672) (search snippets)
- **Generic PDF→Excel advice.** Power Query «Из PDF» works for text-layer PDFs; OCR converters are needed for scans. A dwg.ru thread (t=2265) is referenced for exporting tables from AutoCAD. — [qna.habr.com/q/237952](https://qna.habr.com/q/237952), [qna.habr.com/q/485391](https://qna.habr.com/q/485391)

### Inferences
- **Pitfalls to design for** (partly beyond the cited sources, from domain knowledge; treat as hypotheses to test):
  - rotated A3/A1 sheets inside A4 sets
  - основная надпись (title block) text bleeding into tables
  - specification rows continuing across sheets («Продолжение»)
  - quantities with units in different forms: м vs км vs «100 м»; шт; компл.; м² with fractions
  - quantity column holding values such as «по месту» or «см. прим.»
  - handwritten or cloud revision marks (изменения, облака)
- **Validate everything outside the LLM.** The Habr metal case gives strong evidence for keeping arithmetic and unit conversion deterministic, and for flagging low-confidence rows.

### Gaps
- No sf.ru («Сметное дело») or dwg.ru thread was retrieved on PDF specification parsing.
- No vc.ru case study was found.
- Specific discussions of «км.тр / км.каб» units or «потребное количество» were not found.

## 5. Датасеты и соревнования на русском языке

### Takeaway
The main relevant competition is **ЛЦТ 2026 (Лидеры цифровой трансформации), task №10 from Мосстройнадзор**: AI comparison of ПД/РД/ИД against a 132-parameter matrix on multi-thousand-page PDF sets. Several team repositories are public, but the dataset itself does not appear to be openly published. The gesn-search synthetic query→ГЭСН dataset and model are the only open NLP resources found for norm matching.

### Cited Findings
- **«Инспектор ИИ» (task №10, Мосстройнадзор).** Checks ПД/РД/ИД against 132 parameters and outputs a protocol per Приложение 2 to the ТЗ.
  - Data scale: one object set is about 2.8 GB (142 PDFs). One run covered 145 PDFs and 4,279 pages. The hidden test object has 15,678 pages, and processing stopped at 4,476.
  - Pipeline: text layer if present, otherwise ONNX OCR (PP-OCRv6-small detector + PP-OCRv5 Cyrillic recognizer) with a cache by sha256 of each page → layout → tables (stamps, QR, room schedules, ТЭП, specifications, АОСР) → comparison.
  - Speed: 107.5 pages/min overall, 66.2 pages/min for OCR pages, cold OCR 20–40 pages/min on 10 processes.
  - Only 75 of 132 parameters have real comparison.
  - 100/100 on the training object (Tyumen). On Novoslobodskaya, 124 of 133 lines were «сравнение невозможно».
  
  — [github.com/Evgen74/inspector-ai-public](https://github.com/Evgen74/inspector-ai-public)
- **Other ЛЦТ 2026 team repositories** on the same or similar task: ctrl_z_hackathon («отслеживание изменений между стадиями проектирования, контроль исполнительной документации»), RenFall/Hakaton-LDT, Ivanqo/LCT-2026-10case, AndreyStartsev/LCT2026. One uses OCR plus a separate CV module, with scope covering specifications and drawings. — [midudar/ctrl_z_hackathon](https://github.com/midudar/ctrl_z_hackathon), [RenFall/Hakaton-LDT](https://github.com/RenFall/Hakaton-LDT), [Ivanqo/LCT-2026-10case](https://github.com/Ivanqo/LCT-2026-10case), [AndreyStartsev/LCT2026](https://github.com/AndreyStartsev/LCT2026)
- **ЛЦТ heat-network task.** An ЛЦТ task on routing heat networks for building connections is tangential (route lengths). — [Zhaba1337228/hackathon-lct](https://github.com/Zhaba1337228/hackathon-lct)
- **gesn-search open data.** 2,940 ГЭСН norms, 150 manual queries, about 10k synthetic pairs, 532 dev queries, fine-tuned e5 model `malma0/e5-gesn`. — [github.com/malma0/gesn-search](https://github.com/malma0/gesn-search)

### Inferences
- **Do not count on a ground-truth dataset.** No public RU dataset pairs a PDF specification with an extracted table. A program will likely need its own hand-labeled set.
- **Benchmarks the program can meet.** The ЛЦТ repositories give realistic throughput (about 100 pages/min with text layer and cache) and a proven OCR stack for Cyrillic drawings (PaddleOCR PP-OCRv5 Cyrillic).

### Gaps
- Whether the ЛЦТ 2026 task №10 data is downloadable, and its license.
- No AI Journey or Belarusian (e.g. Минск, ПВТ) competitions on construction documents were found.
- No dataset of labeled ГОСТ 21.110 specification tables was found.
