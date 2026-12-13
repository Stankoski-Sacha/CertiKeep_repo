# ID documents experiment (MIDV-2020)

Measures the app's extraction on identity documents whose correct answers come from the dataset's
own labels, before and after the ID changes to the prompt, against Tesseract (no AI).
Results: [`RESULTS.md`](RESULTS.md).

| File | What |
|---|---|
| `download.sh` | Streams the MIDV-2020 archives from the authors' FTP server and keeps only the labels and the sampled images (`data/`, git-ignored, ~0.6 GB) |
| `sample.py` | Builds `ground_truth.csv` from the labels and links the sampled images into `data/sample/` and `data/srb100/` |
| `ground_truth.csv` | Correct answer for every field, generated from the labels (committed) |
| `evaluate.py` | Scores every run, writes `RESULTS.md` and `summary.json` |
| `results/<run>/` | Raw output for every document: extracted values, model's raw answer, token counts (committed) |

## Re-run

```bash
bash experiments/midv/download.sh
python experiments/midv/sample.py

# after: the app as it is now
python experiments/run_app.py --track-usage --scans experiments/midv/data/sample --out experiments/midv/results/app-v3
# before: the app at e15742a (prompt-v2), in a separate worktree
git worktree add --detach ../certikeep-e15742a e15742a
(cd ../certikeep-e15742a && python experiments/run_app.py --scans "$OLDPWD/experiments/midv/data/sample" \
   && cp experiments/results/app/*.json "$OLDPWD/experiments/midv/results/app-v2/")
# baseline without AI
python experiments/run_tesseract.py --scans experiments/midv/data/sample --out experiments/midv/results/tesseract

python experiments/midv/evaluate.py
```

The sample (100 documents) is all 10 document types × 5 phone photos (projective distortion, text background,
outdoors, highlight, low light) + 5 flatbed scans, each a different person. `srb100` is the 100 Serbian passport
photos of the first ID run (`ID_SCAN_ANALYSIS.md`), scored here against the labels.

MIDV-2020: K. Bulatov et al., *MIDV-2020: A Comprehensive Benchmark Dataset for Identity Document Analysis*,
[arXiv:2107.00396](https://arxiv.org/abs/2107.00396). CC BY-SA 2.5; the faces were generated with Generated Photos.
