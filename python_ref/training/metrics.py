"""Report held-out accuracy and errors by class."""

import numpy as np


def print_evaluation(labels: np.ndarray, predictions: np.ndarray, *, unit: str = "windows") -> float:
    tn = np.count_nonzero((labels == 0) & (predictions == 0))
    fp = np.count_nonzero((labels == 0) & (predictions == 1))
    fn = np.count_nonzero((labels == 1) & (predictions == 0))
    tp = np.count_nonzero((labels == 1) & (predictions == 1))
    total = len(labels)
    accuracy = (tn + tp) / total
    benign_total = tn + fp
    ransomware_total = fn + tp
    benign_rate = f"{fp / benign_total:.2%}" if benign_total else "n/a"
    ransomware_rate = f"{fn / ransomware_total:.2%}" if ransomware_total else "n/a"

    print(f"Test accuracy: {accuracy:.2%} ({total:,} {unit})")
    print()
    print("Confusion matrix (rows = actual, columns = predicted)")
    print(f"{'':28}{'Predicted 0':>14}{'Predicted 1':>14}{'Mispredict rate':>18}")
    print(f"{'Actual 0 (benign)':28}{tn:>14,}{fp:>14,}{benign_rate:>18}")
    positive_label = "Actual 1 (ransomware run)" if unit == "windows" else "Actual 1 (ransomware)"
    print(f"{positive_label:28}{fn:>14,}{tp:>14,}{ransomware_rate:>18}")
    print(f"Overall mispredict rate: {(fp + fn) / total:.2%}")
    return float(accuracy)
