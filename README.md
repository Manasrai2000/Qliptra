# Qliptra

Qliptra extracts printed questions, options and answer keys from PDFs and page images. Compare the results with the original pages, attach figure crops and export a reviewed chapter as Excel and JSON.

**Pilot status** • English and Hindi • Local processing • Manual review required

The browser interface currently uses the name **Chapter Desk**. Extraction runs locally after dependencies are installed. Qliptra reads printed answers and does not generate solutions.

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

### 3. Start the local app

```sh
waitress-serve --threads=1 --listen=127.0.0.1:8080 app:app
```

Open [Qliptra in your browser](http://localhost:8080/). Keep the terminal open. Press Ctrl+C to stop. The app has no built-in login. Keep it on loopback and use trusted documents only.

## Extract a chapter

1. Select a PDF, PNG or JPEG. Use one chapter per run.
2. Enter physical page numbers starting at 1. For example, `3-8,10` selects seven pages. Leaving this field empty selects the entire document.
3. Enter separate answer-key pages if available. These pages are included automatically and parsed as keys.
4. Choose one column or two equal-width columns. Enable **Force Hindi + English OCR** if selectable text is corrupted.
5. Click **Extract & review**. Reopen previous runs from **Saved runs**.

The input limit is 50 MB, including form overhead for browser uploads. Documents may contain up to 3,000 pages. Each run can process up to 100 distinct pages including keys. Password-protected files must be unlocked before import.

## Review and correct

The left pane shows rendered pages and source lines. The right pane contains pending checks and an editable JSON list.

- Compare every question, number, option and printed answer with the page. Record genuine numbering gaps in review notes.
- Use **+ Question** for missed items. Leave the new ID empty and copy relevant source IDs from the page dropdown. Preserve existing IDs when correcting a record.
- For each unused line, assign it to a question or enter an exclusion reason.
- To crop a diagram, click its top-left and bottom-right corners. Save, then copy the new figure ID into the relevant question or option's `asset_ids` array.
- Save corrections before approving. Editing question content resets approvals. Recheck all pages, approve the compared questions and save again.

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
