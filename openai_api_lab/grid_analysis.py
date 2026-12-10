"""Reproducible analysis for a CSV with temperature, soft_weight and accuracy."""
import argparse
import csv
import json
import math
from pathlib import Path


def analyze(source, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"temperature", "soft_weight", "accuracy"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Expected CSV columns: {', '.join(sorted(required))}.")
        cells = {}
        for row in reader:
            temperature, weight, accuracy = (float(row[key]) for key in ("temperature", "soft_weight", "accuracy"))
            if not all(map(math.isfinite, (temperature, weight, accuracy))) or temperature <= 0 or not 0 <= weight <= 1:
                raise ValueError("Grid values must be finite, with positive temperature and soft_weight in [0,1].")
            cells.setdefault((temperature, weight), []).append(accuracy)
    if not cells:
        raise ValueError("The grid has no observations.")
    scores = {key: sum(values) / len(values) for key, values in cells.items()}
    ranking = [
        {"temperature": t, "soft_weight": w, "mean_accuracy": accuracy, "runs": len(cells[t, w])}
        for (t, w), accuracy in sorted(scores.items(), key=lambda item: (-item[1], *item[0]))
    ]
    output.mkdir(parents=True, exist_ok=True)
    (output / "ranking.json").write_text(json.dumps(ranking, indent=2) + "\n", encoding="utf-8")
    temperatures = sorted({t for t, _ in scores})
    weights = sorted({w for _, w in scores})
    figure, axes = plt.subplots(figsize=(7, 4), layout="constrained")
    heatmap = axes.imshow([[scores.get((t, w), math.nan) for w in weights] for t in temperatures],
                          cmap="viridis", aspect="auto")
    axes.set(xticks=range(len(weights)), xticklabels=weights, xlabel="Soft-label weight",
             yticks=range(len(temperatures)), yticklabels=temperatures, ylabel="Temperature")
    figure.colorbar(heatmap, ax=axes, label="Mean accuracy (CSV units)")
    figure.savefig(output / "heatmap.png", dpi=150)
    plt.close(figure)
    return ranking


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    analyze(args.source, args.output)
