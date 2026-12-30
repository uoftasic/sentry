# Sentry RTL reference

Use this model to check one ordered stream of storage requests against RTL.
TinyTapeout (default) uses a 9-input integer ANN. Full uses 25 inputs and
LightGBM. Both emit a prediction and a latched advisory block request.
Replay never stops I/O.

## Find your hardware block

Follow one window down this table. Paths are relative to `sentry/`.

| RTL responsibility | Python reference | Boundary |
| --- | --- | --- |
| Input decoder | [event.py](sentry/event.py), [ransmap.py](sentry/ransmap.py) | Op, timestamp in ns, starting LBA. Full also uses size and write entropy. CSV parsing is software only. |
| Window controller | [window.py](sentry/window.py), [pipeline.windows](sentry/pipeline.py) | Update all trackers on event 128, snapshot, then reset. No overlap or partial output. |
| Counters and scaling | [features/](sentry/features/), `pipeline.inputs` | See table below. Scale before history. |
| History registers | [history.py](sentry/history.py) | Update once per completed window, including the first. |
| Classifier wiring | [pipeline.py](sentry/pipeline.py) | `tiny_vector` and `vector` assemble the ordered inputs below. |
| Inference | [ann.py](sentry/classifiers/ann.py), [decision_tree.py](sentry/classifiers/decision_tree.py) | Use `score()`. [detector.py](sentry/detector.py) loads parameters and coordinates replay. |
| Prediction and block request | [decision.py](sentry/decision.py) | Compare score, count evidence and latch on the same window. |

## Measurements

Each row starts fresh every window except the read masks and their rotation
phase. History and evidence also persist. Start a new stream with fresh
trackers, history and evidence. Use capture timestamps. The RanSMAP merge orders
writes before reads on ties and preserves order within each stream.
Direct Event streams always keep the supplied order.

| File in `features/` | Both profiles | Full only | Software or archived |
| --- | --- | --- | --- |
| activity.py | Write count, duration = round(4 * log2(1 + ns/1000)) from first to last event | | MiB written for reporting, read bytes and write fraction for CSV |
| patterns.py | Adjacent read/write transitions, maximum write run | | |
| lba.py | 4 * distinct starting regions across all ops | | Per-region counts, LBA variances, block expansion |
| rewrite.py | Count writes hitting either read mask | | Hit fraction |
| entropy.py | | round(128 * normalized mean), round(256 * population standard deviation) over writes | Nibble and priority-log experiments |
| request_size.py | | Sum all request bytes, floor divide by 128, then round(8 * log2(1 + average/512)) | Total is an intermediate and CSV field |
| temporal.py | | round(128 * longest 16-event group time / duration), zero if duration is zero | |

Use 32 equal regions, index = starting LBA // (exclusive max LBA // 32).
The bound must be divisible by 32. Reads set bits in the current mask.
After every 32nd event replace previous with current and clear current.
A write never clears a bit. Each timestamp gap belongs to its later event.

Feature `round` uses nearest, ties to even. Logs, entropy, square root and
time ratios use floating point. RTL approximations need comparison against
these results. Keep fractional units until the indicated rounding step.

### History and exact input order

Seed means with the first scaled measurements shifted left eight bits and
deviations with zero. For each following window move each register toward
its target by `(abs(target - register) + 63) >> 6` in fixed-point units.
Update the mean first. Deviation targets the absolute difference between
the shifted input and **updated** mean. Only the classifier sees
`(register + 128) >> 8`. Keep full precision for feedback.

Positions below are zero-based. `recent_` means the updated running mean.
[config.json](models/config.json) and the tree header are checked at load time.

| Index | TinyTapeout | Full |
| ---: | --- | --- |
| 0 | `recent_num_writes` | `num_writes` |
| 1 | `recent_read_write_transition_count` | `entropy_mean` |
| 2 | `recent_max_consecutive_writes` | `entropy_std` |
| 3 | `recent_regions_touched` | `read_write_transition_count` |
| 4 | `recent_read_then_write_count` | `max_consecutive_writes` |
| 5 | `recent_log_window_duration` | `regions_touched` |
| 6 | `deviation_num_writes` | `read_then_write_count` |
| 7 | `deviation_read_write_transition_count` | `log_window_duration` |
| 8 | `deviation_max_consecutive_writes` | `time_concentration` |
| 9 |  | `deviation_time_concentration` |
| 10 |  | `recent_time_concentration` |
| 11 |  | `recent_num_writes` |
| 12 |  | `recent_entropy_mean` |
| 13 |  | `recent_entropy_std` |
| 14 |  | `recent_read_write_transition_count` |
| 15 |  | `recent_max_consecutive_writes` |
| 16 |  | `recent_regions_touched` |
| 17 |  | `recent_read_then_write_count` |
| 18 |  | `recent_log_window_duration` |
| 19 |  | `deviation_num_writes` |
| 20 |  | `deviation_entropy_mean` |
| 21 |  | `deviation_entropy_std` |
| 22 |  | `deviation_read_write_transition_count` |
| 23 |  | `deviation_max_consecutive_writes` |
| 24 |  | `deviation_log_request_size` |

Full needs the mean of log request size to calculate its deviation.
Only the deviation is an input. Full also computes unused deviations for
regions, read hits and duration in software. RTL may omit those registers.

## Scores and decisions

* **TinyTapeout** computes four ReLUs of signed dot products plus biases,
  then one linear output. Normalization is folded into the integers.
  [training/pack.py](training/pack.py) emits 46 words of 16 bits. The first
  36 store signed 6-bit weights in the low bits, hidden neuron first.
  The final ten pack four signed bias/weight pairs (16/8 bits), signed
  output bias and cutoff (24 bits each), then an unsigned 8-bit limit,
  least significant word first.
* **Full** sums one floating leaf per tree in [full.txt](models/full.txt)
  (100 trees, depth at most five). Go left when input `<=` threshold. Use the raw margin without
  sigmoid. Thresholds, leaf values and accumulation have no specified RTL
  quantization.
* Predict positive for **score > 0**. Independently, increment evidence
  only with at least one write and **score > cutoff**. Otherwise decrement
  toward zero. Saturate and latch at the limit until stream reset.
  Tiny cutoff/limit are 4645/126. Full uses 1.6339716000282374/155.

## Check RTL and run inference

Run from `python_ref/` with Python 3.12 in a virtual environment.
Install `libgomp1` on Linux if LightGBM needs its OpenMP runtime.

```sh
python -m pip install -r requirements.txt
python -m unittest test_profiles
python -m training.pack
python main.py ata_read.csv ata_write.csv --max-lba 500000000
python main.py --full --windows build/windows/2_0_Conti.npz
```

Use `--full` with either input format. Headerless RanSMAP rows contain
seconds, ns offset, LBA, size in bytes, entropy and an ignored column.
Tiny accepts -1 for unavailable entropy. Full requires normalized write
entropy in [0, 1] or an Event data sample (first 256 bytes, bits/byte / 8).
Replay preserves byte sizes using one-byte units without changing LBA.

Start with `test_window_vectors_and_scores` in [test_profiles.py](test_profiles.py).
Drive its events directly in list order (including OTHER). Compare scaled
inputs, history and vectors at each boundary, then check `replay()` results.
For raw recordings compare the zero-based CSV window, score, prediction,
evidence and block request. Elapsed seconds and cumulative MiB are reports.
Cached NPZ replay skips the trackers. Use raw events to verify them.

## Training and evaluation (software only)

```sh
# Rebuild if the ignored cache is absent or tracker behaviour changes
python -m training.recordings /path/to/RanSMAP/dataset --refresh
python -m training.evaluate --csv build/test.csv
python -m training.train
python -m training.evaluate --models build/models
```

[recordings.csv](training/recordings.csv) lists 60 training, 24 test and
10 mixed recordings. Training writes separate models under `build/models`.
The standard test labels every complete window by recording, including
startup. Its first block window is one-based. Timing starts at capture start.
Both models requested blocks on 12/12 attack and 0/12 benign test recordings.

| Model | Accuracy | FPR | Recall |
| --- | ---: | ---: | ---: |
| TinyTapeout | 92.14% | 1.88% | 85.60% |
| Full | 96.77% | 1.51% | 94.88% |

Development reused this test set. `--split unseen` retrains three folds
excluding workloads (previous accuracy 74.36% Tiny, 76.98% Full, each
with 3/12 benign blocks). `--split mixed` uses concurrent workloads.
`training.stress` perturbs recordings for sensitivity experiments.

## Archived experiments

[archive/](sentry/archive/) holds the weighted sum and Tsetlin classifiers
and the extra trackers used by the original 16-feature CSV exporters.
Neither supported model loads them. New NPZ files contain the ten raw
measurements listed in `pipeline.RAW`. The loader selects these columns by
name from older caches, so existing recordings need no conversion.

See the [baseline guide](training/README.md) for weighted sum, Tsetlin,
deep ANN, original ANN and tree experiments. Their commands, the
`*_sentry.py` wrappers and `sentry/archive/demo_tree.py` are outside the RTL path.
The current trainer uses `training/ann/quantized.py` and shares the batch
scorer in `training/ann/model.py`.
