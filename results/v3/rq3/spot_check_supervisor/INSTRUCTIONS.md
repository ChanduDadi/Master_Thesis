# RQ3 second annotator - what is in this folder

- `review_tool.html` - **the file to send.** One offline HTML file (open in Chrome/Firefox/Edge). It contains the 40 items,
  the instructions (? button) and Export/Import. The reviewer returns the exported JSON.
- `key.jsonl` - hidden answer key (model, LLM label). Never send.
- `sheet.md`, `labels.csv` - the older text version of the same 40 items (not needed any more; labels.csv is
  overwritten by the import).

Import the returned file:
    python scripts/rq3/build_review_tool.py --import <rq3_review_<name>_<date>.json>
    python scripts/rq3/build_spot_check.py --analyze --out spot_check_supervisor
