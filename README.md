# Qliptra

Qliptra extracts printed questions, options and answer keys from PDFs and page images. Compare the results with the original pages, attach figure crops and export a reviewed chapter as Excel and JSON.

**Pilot status** • English and Hindi • Local processing • Manual review required

Extraction runs locally after dependencies are installed. Printed keys and generated suggestions are stored separately.

## Quick start

Use Python 3.11, a virtual environment and Tesseract with English and Hindi language data. Run all project commands from the repository root so the CLI and browser use the same data directory.

### 1. Install OCR

On Ubuntu or Debian, run the following commands.

```sh
sudo apt-get update
sudo apt-get install python3-venv tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
```

On macOS with Homebrew, use the following command.

```sh
brew install tesseract tesseract-lang
```

Run `tesseract --list-langs` and confirm that both `eng` and `hin` appear.

### 2. Install Python dependencies

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For reproducibility, `requirements.lock` records one tested set of package versions. Use `python -m pip install -r requirements.lock` in a compatible environment to reproduce it.

### 3. Install the vision model

Install Ollama, start its local service and run `ollama pull qwen3-vl:2b` once. Set `QLIPTRA_VISION_MODEL` to change the installed image-capable model and `QLIPTRA_MODEL_PORT` to change the loopback port. Documents stay on the machine when local models are used. The model must support image inputs and structured responses.

### 4. Start the local app

```sh
waitress-serve --threads=1 --listen=127.0.0.1:8080 wsgi:app
```

Open [Qliptra in your browser](http://localhost:8080/). Keep the terminal open. Press Ctrl+C to stop. The app has no built-in login. Keep it on loopback and use trusted documents only.

## Extract a chapter

1. Select a PDF, PNG or JPEG. Use one chapter per run.
2. Enter physical page numbers starting at 1. For example, `3-8,10` selects seven pages. Leaving this field empty selects the entire document.
3. Enter separate answer-key pages if available. These pages are included automatically and parsed as keys.
4. Choose automatic detection, one column or two equal-width columns. Enable **Force Hindi + English OCR** if selectable text is corrupted.
5. Click **Extract questions**. Bookmark the run URL. Browser uploads are unlisted. Anyone with that URL can open the run, so protect the deployment with authentication.

The input limit is 50 MB, including form overhead for browser uploads. Documents may contain up to 3,000 pages. Each run can process up to 100 distinct pages including keys. Password-protected files must be unlocked before import.

## Review and correct

The left pane shows rendered pages and source lines. The right pane contains pending checks and an editable JSON list.

- Compare every question, number, option and printed answer with the page. Record genuine numbering gaps with **Source gap** on the affected question.
- Use **+ Question** for missed items. Leave the new ID empty and copy relevant source IDs from the page dropdown. Preserve existing IDs when correcting a record.
- For each unused line, assign it to a question or enter an exclusion reason.
- To crop a diagram, click its top-left and bottom-right corners. Save, then copy the new figure ID into the relevant question or option's `asset_ids` array.
- Save corrections before approving. Editing a question resets its approval and its page check. Recheck all pages, approve the compared questions and save again.

| Printed answer | `answer_state` | `answer` | `key_source` |
| --- | --- | --- | --- |
| Choice B | `printed` | `["B"]` | Source line ID |
| Descriptive text | `printed` | `"Water"` | Source line ID |
| No answer printed | `absent` | `null` | `null` |
| Ambiguous or missing option | `conflict` | `null` | Relevant line ID if available |

Resolve conflicts against the original. Preserve printed option labels and list multiple answers in option order.

## Command line

Run the following in a second terminal with the virtual environment activated. Replace the example input path with a local document.

```sh
RUN_ID=$(python qextract run book.pdf --pages 3-8 --key-pages 25 --columns 1)
python qextract review "$RUN_ID"
python qextract export "$RUN_ID" --mode review
python qextract verify "$RUN_ID"
```

The review command prints a link to the running app. Set `QLIPTRA_URL` if using a different local URL. Add `--force` to the run command to request OCR on every selected page.

Verification checks pending issues and the original file checksum. It exits with a nonzero status while checks remain. After completing review, run the following command.

```sh
python qextract export "$RUN_ID" --mode final
```

## Exports and storage

**Review ZIP** includes pending issues. **Final ZIP** becomes available when all pages and questions are approved and validation finds no open issues. Both use the last saved revision.

| File | Contents |
| --- | --- |
| `chapter.json` | Document metadata, snapshot ID, questions, source regions, assets and review issues |
| `chapter.xlsx` | Questions, Options, Sources, Assets, Review, Pages, Metadata and TextParts sheets |
| `assets/*.png` | Manually cropped figures referenced by ID, when present |

The exporter reads back the workbook, checks embedded image hashes and checks JSON serialization. Make corrections in the review interface and regenerate both files. Workbook edits do not update the saved revision.

Original documents, page renders, SQLite revision history and exports remain in `runs/<run_id>/`. Git ignores this directory. Back it up separately if needed. Exported files can contain sensitive source text.

## Tests and troubleshooting

Run `python test.py` to exercise a synthetic PDF, answer matching, stale edits, approval checks, cropping and export round trips. The scan test runs only when Tesseract is available.

| Symptom | Action |
| --- | --- |
| Missing or garbled text | Check OCR language packs, try forced OCR and inspect the page manually. |
| Questions appear out of order | Check the column setting. Unequal columns and complex layouts may require manual correction. |
| Page processing failed | Check the page size and OCR installation, then start a new run. |
| Save returns HTTP 409 | Another revision was saved. Preserve your edits separately, reload and reapply them. |
| Final ZIP unavailable | Save changes and resolve all pending checks, including unassigned lines. |

**Known limits** include rule-based parsing, manual figure linking and a JSON-based editor. Formula recognition, mixed layouts and cross-page continuations require careful review. Synthetic tests do not establish accuracy on real textbooks.

## Fresh extraction, vision and teacher guides

**Fresh** is the default for uploads and CLI runs. It skips all reviewed editions and starts from the uploaded bytes. The background worker renders pages, reads native text or OCR, segments exercises, computes supported arithmetic and sends remaining prompts to a local model with images for visual tasks. Fresh jobs run one at a time. Standard jobs have a separate queue and share the renderer. You can download the preliminary review during inference. Reloading the page shows progress. Starting the single-process service through wsgi:app recovers pending jobs created by this version.

Each answer draft carries a method. The vision path includes the image and usually asks for a short justification. A justification is model output, not proof of accuracy. Visually dependent drafts require review. Missing text, small labels, overlapping diagrams, long passages, multiple columns and incorrect segmentation may cause errors. Blank drafts and failed batches require a manual check. A page with no detected question can still contain exercises.

Use **All types** to filter question cards. Select a type in a card to override it and save. The format is independent of the visual flag. The TeacherGuide sheet and JSON teacher_guide include the prompt, expected answer, draft status, activity suggestion, Bloom level and assessment cue. These are editable classifications with template-based teaching suggestions.

| Category family | Question types |
| --- | --- |
| Objective | MCQ, True / false, Fill blanks, Matching |
| Numeracy | Calculation, Word problem, Comparison, Sequencing |
| Literacy | Reading, Language, Oral, Short answer, Extended answer |
| Exploration | Diagram, Experiment, Creative, Reflection |

Run `python test_automatic.py` for the upload and teacher guide workflow with mocked inference. Run `python qextract run example.pdf --pages 1-2` to exercise the real model. Use `--standard` only when you want the older parser and optional private edition lookup.

## Standard mode text suggestions

For text suggestions, install Ollama locally and start its loopback service. Download the model once with `ollama pull qwen2.5:1.5b`. Set `QLIPTRA_MODEL_PORT` if the local service uses a different port. The default is 11434. Use a locally installed model supporting structured JSON output. Arithmetic works without a model.

1. Choose Standard mode on upload. Select forced OCR for legacy-font Hindi. Existing runs can use **Generate answers** after saving edits.
2. Wait for extraction and refresh progress in the review panel. One generation job runs at a time. Retry partial jobs if the local model was unavailable.
3. Compare the page and draft, edit the text if necessary, tick **Approve answer**, then save. Approval of generated answers is independent of question approval.
4. Review ZIPs include unverified drafts in Suggestions. Approved answers appear in Generated and JSON `generated`, linked by page and source ID. Final exports omit unapproved drafts. Original printed answers are unchanged.

The engine detects short questions and blanks by line, plus integer addition and subtraction in horizontal and aligned tens/ones layouts. Diagrams, split lines, ambiguous OCR and personal responses need manual review. A proposal can be incomplete or incorrect. Never use unreviewed output for grading. Source-based proposals refer to the original page even after question edits.

Run `python test_answers.py` for offline regression checks. The tests mock model responses and exercise approval and export. The web app requires separate access control before sharing it with others.

Hindi safeguards require supporting text from previous pages. For shapes, directions, colours and times the engine checks for a unique matching term near related words. Other Hindi model responses must occur in the preceding text. Empty responses mean manual review is needed. This conservative check can miss valid paraphrases. A matching phrase alone cannot prove correctness.

## Visual review and Hindi text

Qliptra detects legacy Chanakya, Walkman, DevLys and Kruti font names on each PDF page and routes those pages through Hindi OCR. Original OCR words are retained. The parser separates lettered Hindi questions ending in a question mark. This is heuristic and should be checked on a new publisher's layouts.

Use the status and page filters to narrow the question cards. Search matches prompts, options and reviewed answers. Select a page badge to move to the source, or zoom to inspect details. **Crop for this question** links the next two corner clicks to that card on save. Check linked regions, edit the answer, save, then approve the corrected record and recheck its page. The advanced editor remains available for source IDs and structural edits.

A visual prompt can attach a broad region from its page automatically. A human must inspect the crop and verify any picture-dependent answer. The text model cannot reliably interpret arbitrary illustrations.

### Private reviewed editions

A trusted operator can store reviewed exercise data in a private directory specified by QLIPTRA_PROFILES (default profiles/). Use the full lowercase SHA-256 of the original file as the JSON filename stem. The object contains title, sha256, and records. Each record has id, subject, page (one-based PDF index), book_page, number, prompt, solution and status. Optional choices are strings in reading order. Optional crop coordinates are [left, top, right, bottom] on a page scaled to 420 units wide. See test_workbook.py for a synthetic example.

Only an exact fingerprint can activate a reviewed edition. Selecting forced OCR or separate key pages bypasses it. Reviewed editions use the supplied transcription and solutions instead of fresh OCR and inference. They are excluded from the library listing. Anyone with the run URL can still access it. Use authentication at the deployment boundary for sensitive data.

In Questions, **solution** contains the study answer and **verification** records its status. The answer field remains reserved for extracted printed keys. Calculated and checked items are distinct from samples, activities and unresolved review flags. A source ambiguity blocks final export. Run python test_workbook.py for regression checks.

### Vision review notes

The fresh workflow uses a local multimodal model for visual tasks, including count prompts, charts, diagrams and illustrated matching. Multi-row counting uses a crop spanning the exercise rows. For the remaining text questions, the same local model can work without an image. Most model drafts include a brief evidence field. Numeric count drafts have a source image and no verbal justification. A plausible answer or explanation is not a guarantee of correctness.

The renderer runs in an isolated process. Each run URL reports progress and allows a preliminary download after extraction. Completed batches are committed at the next progress checkpoint and at completion. On CPU, a long chapter may take hours. Start with a short page range. The interface limits the number of waiting or running jobs to five. The queue stores settings and progress in each run directory. Keep these files with the original and SQLite database.

Use the status filter and the source page to verify claims, especially tiny symbols, word grids, counts, and Hindi text. Do not grade directly from draft suggestions. Activity and assessment cues are generic prompts by category, not finished lesson plans.

### Checking visual answers in Fresh mode

The PDF layout pass works on the current upload. For a count question it looks for separate, non-overlapping copies of an illustration beside the prompt. For a single illustration the worker enlarges the object and asks the local model to locate items. A flame detector can count distinct yellow tips in a row. Partial occlusion, mixed objects, decorative marks and image reuse can all affect the count.

Hindi word searches use cell positions and a small vocabulary for birds, fruit and animals. A match includes its start and end coordinates in (row, column) order, starting at 1. The decoder handles a subset of legacy Hindi glyphs. Scanned pages, missing cells or unsupported categories can require vision inference. For picture naming, simple outline shapes with a round body and a short or long neck can suggest vessel names. These shape rules are narrow and can confuse similar outlines. The model handles other crops. Numeric-only replies to Hindi picture naming and word search tasks are discarded.

All such answers need review. Check the original page and the Evidence field before approval. Run `python test_layout.py` and `python test_automatic.py` to exercise synthetic fixtures. No textbook, previous review or answer file is required.

## Standard processing and verification

**Standard** reads the document and links printed answers. The upload indicator measures bytes sent. The processing screen refreshes every four seconds and shows completed pages, including pages with errors. After extraction, review opens automatically. Optional answer suggestions have their own prompt counter. A selected layout preset bypasses saved editions. To keep a run independent of all reviewed editions, select Fresh.

Run one WSGI process with the command above. A second process pointed at the same run directory may duplicate work. Settings, original files, render checksums and OCR results remain on disk. Restart recovery checks the original fingerprint, settings and reader version before reusing in-run page checkpoints. Completed OCR regions on interrupted pages are reused only when the image pixels, region, language, document, reader, engine version and layout configuration match. It does not import other runs. If an extraction stops, use **Retry from checkpoint**. A failed individual page can be read again from review. Check continuation boundaries and key links manually after an isolated retry. Older runs without settings files are available for review but cannot automatically restart.

### Layout and OCR

Automatic layout estimates a gutter from aligned words on each page. For irregular layouts, compare 3–5 representative pages and set columns explicitly. Local operators can create versioned JSON presets in layouts/ or QLIPTRA_LAYOUTS. Copy the worksheet example and change its trusted regular expressions for headings, ignored lines, item labels and option labels. Always increment version on changes. Only explicitly selected profiles apply. The original text is retained. Printed answers are independent from suggested solutions.

OCR uses Tesseract for scans and raster regions, retains native text where possible and retries low-confidence reads with alternate language order, skew correction and higher resolution. Confirm the highlighted text visually, particularly near notation, Hindi vowel marks and incomplete figures. Orientation correction is heuristic. The file ocr.lock records language pack checksums used for the pilot. Run sha256sum -c /path/to/ocr.lock from the corresponding tessdata directory. Use TESSDATA_PREFIX to point at matching packs.

### Review workflow

- Click the page button on a question to highlight linked regions. Check Page coverage and open source lines to recover missed questions.
- In Structure, choices & printed key, split at the cursor or merge with the next record. Save before another structural operation. Both actions create new IDs with derived_from links. They clear proposed and printed answers for rechecking. Reassign options, links and printed answers as necessary.
- A source gap explanation applies only to the selected item. Inspect possible shared figures and confirm ownership on the original page.
- Coverage, Contexts and TextParts are exported with the main sheets. Review time counts active foreground seconds up to one minute after the last interaction and is recorded when you save.
- Use the generated run ID for browser review. For CLI-only exports, --out accepts a new directory. Example commands follow.

```sh
python qextract run book.pdf --standard --columns 0 --lang hin+eng --pages 1-4 --out run01
python qextract export run01 --mode review --format both
python qextract verify run01
python test_pilot.py
python benchmark.py
```

The benchmark creates 30 synthetic pages with 240 English arithmetic prompts across native, raster, mixed and two-column layouts. It reports exact prompt matches, first-page time, median and p95 in seconds, and separate peak memory observations. This is a regression fixture. Accuracy on unseen textbooks and review effort require separately labelled material. Always inspect the original source before release.
