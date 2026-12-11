# Handoff to the bench session

New folder `ml/` (read `ml/README.md`). It does not change `wsort.py`, `benchmac.py` or anything on the Jetson.

## What it adds

A second-stage pill namer: keep `benchmac.find_pills` as the region proposer, then name each blob with a fine-tuned
YOLOv8n classifier instead of `kind_of`. On held-out thinned-board batches (b3-b7) it scores 99.6% against 92.3% for the rules.
It mostly recovers real pills the rules reject as "unknown" (touching rounds, reds at the edge) and softgels the rules call tan.

## How to wire it in (suggested)

1. `pip install ultralytics` on the Mac.
2. In `wsort.py`, load once at start-up: `from ml.pill_cnn import PillNamer; NAMER = PillNamer()`.
3. Wherever a Z200 survey or second-look picture is named (`survey`, `name_pill`), call `NAMER.name(img, pills)` after
   `bm.find_pills(img)` and use `p["kind_cnn"]` instead of `p["kind"]`. Treat `bg` as not a pill.
   Suggested: if `cnn_conf < 0.8`, skip the pill and log it.
4. Add a `--namer rules|cnn` switch and write it into the `setup` column of batches.csv, so batches compare one variable at a time.
5. Keep `kind_of` available as the baseline. Log both names in pills.csv (`named_survey` = rules, new `named_cnn`).

## Do not

- Use it on close-ups (Z125/Z110/pick height): it was trained on Z200 pictures only.
- Rely on the deblurring autoencoder on the bench: it does not recover the real close-ups.
