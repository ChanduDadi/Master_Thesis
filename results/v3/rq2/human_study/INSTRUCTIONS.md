# RQ2 human study - what is in this folder

- `rating_tool.html` - **the file to send** to each rater (2-3 developers). One offline HTML file (Chrome/Firefox/Edge) with
  the 60 items, the instructions (? button, shown on first start), autosave, Undo, Export/Import JSON, full screen.
  Each rater returns the exported `rq2_ratings_<name>_<date>.json`.
- `key.jsonl` - which model is A / B per item. Never send.
- `sheet.html`, `ratings_template.csv` - the older text version of the same 60 items (not needed any more).

For every returned file:
    python scripts/rq2/build_human_study.py --import <rq2_ratings_<name>_<date>.json>   # -> ratings_<name>.csv
Then, with all raters in:
    python scripts/rq2/build_human_study.py --analyze   # means per model, Wilcoxon, preference sign test, weighted kappa
