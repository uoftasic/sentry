# Sentry Python reference model

The default TinyTapeout model uses only operation type, starting LBA and elapsed time. The full LightGBM model also uses request sizes and write entropy. Both use the same 128-event windows.

## Run

Use Python 3.12 from this directory. The archive includes trained models and 94 processed [RanSMAP](https://github.com/manabu-hirano/RanSMAP) recordings in the Git-ignored directory `build/windows`. No additional downloads are needed for evaluation after installing dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest test_profiles
python -m training.evaluate --csv build/test.csv
```

On Windows PowerShell, use `python` and activate with `.venv\Scripts\Activate.ps1`. On Linux install `libgomp1` if LightGBM reports a missing OpenMP runtime.

Replay one recording with either model. Each output row contains the window number, score, prediction, evidence counter, advisory block request, elapsed seconds and cumulative MiB written.

```bash
python main.py --windows build/windows/2_0_Conti.npz > build/tiny.csv
python main.py --full --windows build/windows/2_0_Conti.npz > build/full.csv
python main.py path/to/ata_read.csv path/to/ata_write.csv --max-lba 500000000
```

Raw RanSMAP replay uses the original six-column CSV format. Use -1 for unavailable entropy in TinyTapeout mode. Request size is used for reporting bytes written. The full model requires normalized write entropy in [0, 1] or samples supplied through the Python Event API. The estimator divides bits per byte by eight. The supplied recordings contain precomputed entropy only.

## TinyTapeout ANN

For each complete window, count writes, read/write transitions, the longest write streak, distinct LBA regions touched and writes into recently read regions. The sixth measurement is the elapsed time from first to last event, encoded as round(4 × log2(1 + microseconds)). Use the original capture timestamps. Equal timestamps place writes first and preserve order within each stream.

Both address trackers use 32 equal regions based on starting LBA. Set the exclusive upper address bound to match the device. Multiply the distinct region count by four. Two read bitmaps rotate every 32 events and persist across window boundaries.

Initialize each running mean to its first observation and each deviation to zero. On later windows move the mean 1/64 of the distance toward the current observation. Move the deviation 1/64 of the distance toward the absolute difference between the observation and the updated mean. Keep eight fractional bits and round each step toward its target. Reset history between independent recordings.

The network receives the six running means in the order above, followed by deviations for the first three. Four hidden neurons clamp negative outputs to zero. A positive final score marks a suspicious window. See `models/config.json` for exact column order and trained parameters. The full model uses 25 inputs, including current measurements, entropy statistics, variation in average request size and the fraction of window time spent in the slowest of eight consecutive 16-event groups. It uses 100 trees of depth at most five.

Run `python -m training.pack` to print 46 hexadecimal 16-bit words. The first 36 hold signed six-bit weights in their low bits, ordered by hidden neuron. The last ten contain four 16-bit bias and 8-bit output weight pairs, the 24-bit output bias, 24-bit vote cutoff and 8-bit evidence limit, least significant word first.

## Evaluation

The benchmark uses every complete window from 24 test recordings on two hardware configurations separate from the 60 training recordings. All windows, including startup, inherit their recording label. Development used these recordings repeatedly. Timing starts at recording start because the actual onset is unknown.

| Model | Window accuracy | False positive rate | Recall | Accuracy on held-out workloads |
| --- | ---: | ---: | ---: | ---: |
| TinyTapeout | 92.14% | 1.88% | 85.60% | 74.36% |
| Full | 96.77% | 1.51% | 94.88% | 76.98% |

The advisory policy increments evidence on windows containing writes whose score exceeds the calibrated cutoff. Otherwise it decrements toward zero. A request latches at the configured limit. Calibration uses the 99th percentile of benign training-validation scores, bounded below by zero, and a limit one above the largest benign validation peak. The shipped ANN uses 4645 and 126. Both models requested blocks on 12/12 attack runs and 0/12 benign runs in the standard evaluation. Each also requested blocks on 3/12 benign runs in the stricter unseen-workload test. Replay never blocks real storage operations.

```bash
python -m training.evaluate --split unseen --csv build/unseen.csv
python -m training.evaluate --split mixed
python -m training.train
python -m training.evaluate --models build/models
```

The unseen test retrains on three folds, excluding two benign applications and two ransomware families per fold. The mixed split contains ten attack recordings with concurrent benign activity. Retraining writes to `build/models` and preserves the supplied models. Training samples 512 positions per recording for the ANN and up to 1,024 for LightGBM. It varies log duration during training to reduce sensitivity to device speed.

## Rebuild measurements

After editing trackers or cloning without the cache, supply the RanSMAP dataset root containing the paths in `training/recordings.csv`. Raw extraction holds one recording in memory. The cached rows are shared by both profiles. TinyTapeout inference ignores the full-model-only columns.

```bash
python -m training.recordings /path/to/RanSMAP/dataset --refresh
python -m training.stress slow
python -m training.stress span --dataset /path/to/RanSMAP/dataset
```

The original 16-feature experiments remain available in the [baseline training guide](training/README.md).
