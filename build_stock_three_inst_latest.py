"""Build the public snapshot from the most recent valid day in each exported series."""
from datetime import date
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile


RATIOS = ("foreign_ratio", "trust_ratio", "dealer_ratio", "three_inst_ratio")


def build_snapshot(directory=Path("docs/data")):
    directory = Path(directory)
    rows = []
    for path in sorted((directory / "timeseries").glob("*.json")):
        series = json.loads(path.read_text(encoding="utf-8"))
        if not series:
            raise ValueError(f"{path}: empty series")
        last = max(series, key=lambda row: date.fromisoformat(row["date"]))
        if str(last.get("code", path.stem)) != path.stem:
            raise ValueError(f"{path}: stock code mismatch")
        record = {"code": path.stem, "name": last.get("name", ""),
                  "market": last.get("market", ""), "date": last["date"]}
        for key in RATIOS:
            value = last.get(key)
            if type(value) not in (float, int) or not math.isfinite(value):
                raise ValueError(f"{path}: missing or nonfinite {key}")
            record[key] = value
        # A cumulative net flow can be negative without an initial balance.
        # Preserve the estimates so downstream checks can compare to the series.
        record["out_of_range"] = [key for key in RATIOS if not 0 <= record[key] <= 100]
        rows.append(record)
    if not rows:
        raise ValueError(f"No timeseries found under {directory}")
    # Failures must leave the previous public snapshot intact.
    output = directory / "stock_three_inst_latest.json"
    with NamedTemporaryFile(mode="w", dir=directory, encoding="utf-8", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            json.dump(rows, tmp, ensure_ascii=False, indent=2, allow_nan=False)
            tmp.close()
            pending.chmod(0o644)
            pending.replace(output)
        finally:
            pending.unlink(missing_ok=True)
    print(f"[INFO] wrote {len(rows)} stocks to {output}")


if __name__ == "__main__":
    build_snapshot()
