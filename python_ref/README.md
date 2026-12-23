# Sentry Python reference model

Run commands from `python_ref`. Python 3.12 was used for the reference results. On Ubuntu or WSL, install `libgomp1` if LightGBM reports a missing OpenMP runtime.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest test_profiles
python -m training.evaluate
```

The distribution includes 94 processed [RanSMAP](https://github.com/manabu-hirano/RanSMAP) recordings in `build/windows/`. Git ignores these files. For a fresh Git clone or after changing the trackers, rebuild the windows as described below.

## Replay one recording

`main.py` uses the programmable TinyTapeout ANN by default. Add `--full` for the boosted trees with ANN confirmation. Either profile accepts cached windows or an original read/write CSV pair.

```bash
python main.py --windows build/windows/2_0_Conti.npz > build/tiny.csv
python main.py --full --windows build/windows/2_0_Conti.npz > build/full.csv
python main.py path/to/ata_read.csv path/to/ata_write.csv
```

Each CSV output row represents one complete, non-overlapping window of 128 events. The window index starts at zero. The prediction is the current window classification. The evidence counter increments on a qualifying window containing writes and otherwise decreases by one to a minimum of zero. A block request latches until the next recording. Replay continues and never modifies storage.

## Train and evaluate

```bash
python -m training.train
python -m training.evaluate --models build/models --csv build/test.csv
python -m training.evaluate --models build/models --split mixed
python -m training.evaluate --models build/models --split unseen
python main.py --models build/models --windows build/windows/2_0_Office.npz
```

Training uses 60 recordings. Calibration holds out one training hardware group at a time, then uses benign scores to set the decision and voting cutoffs. The counter limit is one above the maximum benign calibration value. The output directory defaults to `build/models/`, so retraining leaves the shipped parameters in `models/` intact.

- **TinyTapeout** scores 15 integer running averages with three hidden neurons and one output. The first window initializes the averages. Each later update uses `(7 * previous + current + 4) // 8`. Quantization during training targets signed 6-bit hidden weights and signed 8-bit output weights.
- **Full** scores the 15 current features and their histories, plus write entropy mean, population variance, maximum, minimum and histories of the mean and variance. The 140 depth-limited trees determine the prediction. Both the tree and ANN must support a vote for enforcement.

The 24 hardware-test recordings yielded 90.92% accuracy and 6.42% window false positives for TinyTapeout, and 96.60% and 2.58% for the full profile. Both issued requests on 12 of 12 attack runs and zero of 12 benign runs. The mixed split contains ten additional attack runs with concurrent applications. The unseen split retrains without selected workload groups while reusing the original calibration policy. It reuses the test recordings.

Accuracy uses recording labels, including startup windows. Timing starts at the first recorded event. Written MiB counts all writes. The evaluation CSV reports the number of completed windows at the first request, starting at one. Missing request fields indicate no request.

## Rebuild cached windows

Point the extractor at the RanSMAP `dataset` directory containing `original/`, `extra/` and `mix/`. The exact recording paths and splits are in `training/recordings.csv`. The extractor accepts CSVs and their individual ZIP archives.

```bash
python -m training.recordings /path/to/RanSMAP/dataset --refresh
```

Omit `--refresh` to resume interrupted extraction. Use `--split train`, `--split test` or `--split mixed` to restrict it to one split. Each cache file stores feature names, feature rows, elapsed seconds and cumulative written MiB. The parser retains exact byte sizes and merges equal timestamps with writes first. The full model uses normalized entropy from the trace. Timing features use microseconds capped at 65,535 per gap.

## Export programmable parameters

Training writes `config.json`, `full.txt` and `tiny.hex`. To regenerate the TinyTapeout image after editing the model parameters, run the following command.

```bash
python -m training.pack --models build/models > build/updated.hex
```

The packer validates the field widths and emits 53 consecutive 16-bit words. The first 45 store one signed weight each in the low six bits, grouped by hidden neuron. The final eight contain the packed biases, output weights, vote cutoff and evidence limit, least significant word first.

The earlier 16-feature experiments remain available in the [baseline training guide](training/README.md).
