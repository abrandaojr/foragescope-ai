"""Conservative matching to documented envelopes, without yield predictions."""
import csv
import io
import math

DRAINAGE = {"well": "Well drained", "imperfect": "Imperfect drainage", "poor": "Poor drainage", "flooded": "Permanent waterlogging", "unknown": "Not provided"}
FERTILITY = {"low": "Low", "medium": "Medium", "high": "High", "unknown": "Not provided"}
LABELS = {2: "Within main envelopes", 1: "With caveats", 0: "Partial overlap", -1: "Outside documented envelope"}


# Below this rainfall, a dry season longer than six months reduces the vigor of Koronivia grass.
VIGOR_RAIN_MM = 1600


def breakpoints(catalog, factor):
    """Every value of a factor at which a profile can change class."""
    values = {VIGOR_RAIN_MM} if factor == "rain" else set()
    for profile in catalog["profiles"]:
        rule = profile[factor] or {}
        values.update(rule.get("range") or [], rule.get("preferred") or [])
    return sorted(values)


def number(value, name, low, high):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name}: enter a number.")
    try:
        n = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{name}: enter a number using a decimal point.") from None
    if not math.isfinite(n) or not low <= n <= high:
        raise ValueError(f"{name}: value must be between {low} and {high}.")
    return n


def validate(raw):
    if not isinstance(raw, dict):
        raise ValueError("The scenario must be an object.")
    out = {}
    for key, label, lo, hi in [("rain_min_mm", "Minimum rainfall", 0, 12000), ("rain_max_mm", "Maximum rainfall", 0, 12000), ("ph_min", "Minimum pH", 0, 14), ("ph_max", "Maximum pH", 0, 14), ("dry_months", "Dry months", 0, 12)]:
        out[key] = number(raw.get(key), label, lo, hi)
    for a, b in [("rain_min_mm", "rain_max_mm"), ("ph_min", "ph_max")]:
        if out[a] is not None and out[b] is not None and out[a] > out[b]:
            raise ValueError("The minimum must not exceed the maximum.")
    for key, choices in [("drainage", DRAINAGE), ("fertility", FERTILITY)]:
        out[key] = raw.get(key) or "unknown"
        if out[key] not in choices:
            raise ValueError(f"{key}: unknown category.")
    for key in ["name", "source", "period"]:
        out[key] = str(raw.get(key) or "").strip()[:240]
    out["name"] = out["name"] or "Unnamed scenario"
    return out


def interval(label, lo, hi, rule, unit):
    if lo is None or hi is None:
        return {"factor": label, "grade": None, "reason": "Environmental value not provided."}
    if rule is None:
        return {"factor": label, "grade": None, "reason": "No documented envelope has been adopted for this profile."}
    a, b = rule["range"]
    text = f"Adopted envelope {a:,g}–{b:,g} {unit}".rstrip() + ". "
    if hi < a or lo > b:
        grade, msg = -1, "No overlap."
    elif lo < a or hi > b:
        grade, msg = 0, "Only part of the supplied interval is within the envelope."
    elif rule.get("preferred") and not (rule["preferred"][0] <= lo <= hi <= rule["preferred"][1]):
        grade, msg = 1, "Within the broader envelope; partly or entirely outside the main envelope."
    else:
        grade, msg = 2, "The entire interval is within the adopted envelope."
    return {"factor": label, "grade": grade, "reason": text + msg, "basis": rule["basis"]}


def evaluate(raw, catalog):
    env = validate(raw)
    results = []
    for profile in catalog["profiles"]:
        factors = [interval("Annual rainfall", env["rain_min_mm"], env["rain_max_mm"], profile["rain"], "mm/year"), interval("pH", env["ph_min"], env["ph_max"], profile["ph"], "")]
        for key, label in [("drainage", "Drainage"), ("fertility", "Fertility")]:
            value = env[key]
            grade = None if value == "unknown" else 2 if value in profile[key] else -1 if key == "drainage" else 1
            reason = "Not provided." if grade is None else "Matches the adopted profile." if grade == 2 else "Requires a management and fertility assessment." if key == "fertility" else "Outside the adopted drainage condition; verify cultivar-specific evidence."
            factors.append({"factor": label, "grade": grade, "reason": reason})
        dry = env["dry_months"]
        if dry is None:
            grade, reason = None, "Dry-season length not provided."
        elif profile["dry_max"] is not None:
            grade = 2 if dry <= profile["dry_max"] else -1
            reason = f"Adopted screening limit: {profile['dry_max']} dry months. This is not a physiological limit."
        elif profile["id"] == "humidicola":
            if env["rain_min_mm"] is None:
                grade, reason = None, "Rainfall is needed to assess this dry-season caveat."
            else:
                grade = 1 if dry > 6 and env["rain_min_mm"] < VIGOR_RAIN_MM else 2
                reason = "Reduced vigor when the dry season exceeds 6 months and rainfall is below 1,600 mm. No general survival limit is adopted."
        else:
            grade, reason = None, "No numerical dry-season limit has been adopted."
        factors.append({"factor": "Dry season", "grade": grade, "reason": reason, "supplementary": True})
        known = [x["grade"] for x in factors if x["grade"] is not None]
        complete = all(x["grade"] is not None for x in factors if not x.get("supplementary"))
        worst = min(known) if known else None
        if worst is not None and worst < 0:
            label, rank = LABELS[-1], -1
        elif not complete:
            label, rank = "Insufficient evidence", None
        else:
            label, rank = LABELS[worst], worst
        results.append({**profile, "factors": factors, "status": label, "rank": rank, "complete": complete, "coverage": len(known), "winner": False})
    candidates = [x for x in results if x["complete"] and x["rank"] is not None and x["rank"] >= 1]
    best = max((x["rank"] for x in candidates), default=None)
    for item in candidates:
        item["winner"] = item["rank"] == best
    results.sort(key=lambda x: (-(x["rank"] if x["rank"] is not None else -0.5), x["name"]))
    return {"environment": env, "profiles": results, "winners": [x["name"] for x in results if x["winner"]], "catalog_version": catalog["version"], "method": "weakest_documented_factor_v1", "limitation": "Provisional screening. Yield, profit and success probabilities are not estimated. Temperature, soil texture, pests, seed availability and local restrictions are not assessed."}


CSV_FIELDS = ["name", "rain_min_mm", "rain_max_mm", "ph_min", "ph_max", "dry_months", "drainage", "fertility", "source", "period"]


def evaluate_csv(text, catalog):
    if not isinstance(text, str):
        raise ValueError("Submit CSV content as text.")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    required = set(CSV_FIELDS) - {"source", "period"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError("Invalid header. Download the CSV template and retain its columns.")
    rows = []
    for i, row in enumerate(reader, 2):
        if len(rows) >= 500:
            raise ValueError("A file may contain up to 500 areas.")
        if None in row:
            raise ValueError(f"Row {i}: more fields than the header.")
        try:
            result = evaluate(row, catalog)
        except ValueError as e:
            raise ValueError(f"Row {i}: {e}") from None
        rows.append(result)
    if not rows:
        raise ValueError("The CSV contains no areas.")
    return rows
