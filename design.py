"""Screen candidate geo-control pairs using historical weekly observations."""

import argparse
import csv
from datetime import date
import json
from math import sqrt
from pathlib import Path
import random
import re
from statistics import fmean, median
import sys

MARKET = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
OUTCOME = r"[0-9]{1,12}(?:\.[0-9]{1,6})?"
CONFIG_KEYS = {
    "schema_version", "candidates", "donors", "exclusions", "train_start",
    "holdout_start", "pre_period_end", "max_train_nrmse", "max_holdout_nrmse", "permutation",
}


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"design repeats field {key!r}")
        result[key] = value
    return result


def week(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("week dates must use YYYY-MM-DD")
    parsed = date.fromisoformat(value)
    if parsed.weekday() != 0:
        raise ValueError("week dates must be Mondays")
    return parsed.toordinal()


def iso(ordinal):
    return date.fromordinal(ordinal).isoformat()


def market_list(design, field):
    values = design[field]
    if (not isinstance(values, list) or not 1 <= len(values) <= 30
            or any(not isinstance(value, str) or not re.fullmatch(MARKET, value) for value in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{field} must have 1–30 distinct market IDs")
    return values


def integer(value, bottom, top, label):
    if type(value) is not int or not bottom <= value <= top:
        raise ValueError(f"{label} must be an integer from {bottom} to {top}")
    return value


def exclusions(items, candidates, donors):
    if not isinstance(items, list):
        raise ValueError("exclusions must be an array of candidate/donor/reason objects")
    result = {}
    for item in items:
        if (not isinstance(item, dict) or set(item) != {"candidate", "donor", "reason"}
                or item["candidate"] not in candidates or item["donor"] not in donors
                or not isinstance(item["reason"], str) or not item["reason"].strip()):
            raise ValueError("invalid exclusion: use a configured candidate, donor and reason")
        key = item["candidate"], item["donor"]
        if key in result:
            raise ValueError("design repeats an excluded pair")
        result[key] = item["reason"]
    return result


def load_config(path):
    design = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(design, dict) or set(design) != CONFIG_KEYS:
        raise ValueError("design keys must match the documented schema_version 1")
    integer(design["schema_version"], 1, 1, "schema_version")
    candidates = market_list(design, "candidates")
    donors = market_list(design, "donors")
    if set(candidates) & set(donors):
        raise ValueError("candidate and donor lists must be disjoint")
    blocked = exclusions(design["exclusions"], candidates, donors)
    start, split, end = (week(design[field]) for field in
                         ("train_start", "holdout_start", "pre_period_end"))
    if not start < split < end or (end - start) // 7 >= 260:
        raise ValueError("design needs ordered training and holdout dates spanning at most 260 weeks")
    training = list(range(start, split, 7))
    holdout = list(range(split, end + 1, 7))
    for field in ("max_train_nrmse", "max_holdout_nrmse"):
        if type(design[field]) not in (int, float) or not 0 <= design[field] <= 10:
            raise ValueError(f"{field} must be a fractional NRMSE threshold from 0 to 10")
    options = design["permutation"]
    if not isinstance(options, dict) or set(options) != {"draws", "seed", "block_weeks"}:
        raise ValueError("permutation must contain draws, seed and block_weeks")
    integer(options["draws"], 19, 999, "draws")
    integer(options["seed"], 0, 2**32 - 1, "seed")
    block = integer(options["block_weeks"], 2, 52, "block_weeks")
    if len(training) < 3 * block or len(training) % block:
        raise ValueError("training must contain at least three complete, equal-length blocks")
    return design, blocked, training, holdout


def load_panel(path, markets, weeks):
    values = {market: {} for market in markets}
    selected_weeks = set(weeks)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != ["geo", "week_start", "outcome"]:
            raise ValueError("expected CSV header geo,week_start,outcome")
        for index, row in enumerate(reader, 2):
            if len(row) != 3:
                raise ValueError(f"CSV record {index}: expected three fields")
            market, raw_week, outcome = row
            if market not in values:
                continue
            current = week(raw_week)
            if current not in selected_weeks:
                continue
            if current in values[market]:
                raise ValueError(f"duplicate week {raw_week} for {market}")
            if not re.fullmatch(OUTCOME, outcome):
                raise ValueError(f"invalid or missing outcome for {market} on {raw_week}")
            values[market][current] = float(outcome)
    for market, measurements in values.items():
        missing = selected_weeks - measurements.keys()
        if missing:
            raise ValueError(f"missing week {iso(min(missing))} for {market}")
    return values


def rmse(actual, expected):
    return sqrt(fmean((left - right) ** 2 for left, right in zip(actual, expected, strict=True)))


def sensitivity(treated, control, scale, baseline, options):
    rng = random.Random(options["seed"])
    size = options["block_weeks"]
    blocks = [control[index:index + size] for index in range(0, len(control), size)]
    simulated = []
    for _ in range(options["draws"]):
        reordered = sorted(blocks, key=lambda _: rng.random())
        predicted = [value * scale for block in reordered for value in block]
        simulated.append(rmse(treated, predicted))
    return {
        **options,
        "permuted_rmse_median": median(simulated),
        "permuted_as_good_or_better": sum(value <= baseline for value in simulated),
    }


def evaluate_candidate(candidate, panel, design, blocked, training, holdout):
    treated = [panel[candidate][current] for current in training]
    mean = fmean(treated)
    response = {"candidate": candidate, "status": "pair_rejected"}
    if mean <= 0:
        return {**response, "reasons": ["zero_candidate_training_mean"]}
    fits = []
    for donor in design["donors"]:
        if (candidate, donor) in blocked:
            continue
        control = [panel[donor][current] for current in training]
        control_mean = fmean(control)
        if control_mean <= 0:
            continue
        scale = mean / control_mean
        error = rmse(treated, [value * scale for value in control])
        fits.append((error, donor, scale, control))
    if not fits:
        return {**response, "reasons": ["no_eligible_donor_with_positive_training_mean"]}
    train_error, donor, scale, control = min(fits)
    actual = [panel[candidate][current] for current in holdout]
    forecast = [panel[donor][current] * scale for current in holdout]
    holdout_error = rmse(actual, forecast)
    reasons = []
    if train_error / mean > design["max_train_nrmse"]:
        reasons.append("training_nrmse_above_threshold")
    if holdout_error / mean > design["max_holdout_nrmse"]:
        reasons.append("holdout_nrmse_above_threshold")
    return {
        "candidate": candidate,
        "status": "pair_rejected" if reasons else "pair_passed",
        "reasons": reasons,
        "donor": donor,
        "donor_multiplier": scale,
        "candidate_training_mean": mean,
        "training_rmse": train_error,
        "training_nrmse": train_error / mean,
        "holdout_rmse": holdout_error,
        "holdout_nrmse": holdout_error / mean,
        "holdout": [{"week_start": iso(day), "actual": value, "predicted": predicted}
                    for day, value, predicted in zip(holdout, actual, forecast, strict=True)],
        "permutation": sensitivity(treated, control, scale, train_error, design["permutation"]),
    }


def run(config_path, panel_path):
    design, blocked, training, holdout = load_config(config_path)
    panel = load_panel(panel_path, design["candidates"] + design["donors"], training + holdout)
    pairs = [evaluate_candidate(candidate, panel, design, blocked, training, holdout)
             for candidate in design["candidates"]]
    return {
        "method_version": "single-donor-mean-scale-v1",
        "status": "design_passed" if any(row["status"] == "pair_passed" for row in pairs)
        else "design_rejected",
        "training_weeks": [iso(x) for x in training],
        "holdout_weeks": [iso(x) for x in holdout],
        "max_train_nrmse": design["max_train_nrmse"],
        "max_holdout_nrmse": design["max_holdout_nrmse"],
        "excluded_pairs": design["exclusions"],
        "candidates": pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", required=True, type=Path)
    parser.add_argument("--design", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = run(args.design, args.panel)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        print(f"Design input error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, allow_nan=False))
    return 2 if report["status"] == "design_rejected" else 0


if __name__ == "__main__":
    sys.exit(main())
