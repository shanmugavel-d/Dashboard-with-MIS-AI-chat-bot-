import os
import json
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv(override=True)

mcp = FastMCP("private-erp-csv-analytics")

CSV_PATH = Path(
    os.environ.get("ERP_CLEAN_CSV")
    or os.environ.get("ERP_CSV_PATH", "Test_data.csv")
).resolve()
MIN_GROUP_ROWS = int(os.environ.get("ERP_MIN_GROUP_ROWS", "5"))
MAX_GROUPS = min(int(os.environ.get("ERP_MAX_GROUPS", "100")), 500)

# Explicit allowlists: edit these to match your CSV headers.
DIMENSIONS = {
    "FY", "DISTRICT", "Brand", "Product", "Month_1",
    "TN_Zone", "DB Type", "Size Bucket", "SR NAME",
    "TN_GT ASM", "Month"
}
METRICS = {"Total MTS"}

# Optional extra protection: never expose these as dimensions or metrics.
BLOCKED_NAMES = {
    "password", "phone", "mobile", "email", "address",
    "user_id", "employee_id", "account_number"
}


def is_blocked(name: str) -> bool:
    return name.strip().lower() in BLOCKED_NAMES


def clean(text: Any) -> str:
    """Lower-case and drop spaces, hyphens and underscores for matching."""
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def match(name: str, allowed: set[str]) -> str:
    """Map 'district' or 'sr_name' to the real column name."""
    return next((c for c in allowed if clean(c) == clean(name)), name)


if not CSV_PATH.is_file():
    raise FileNotFoundError(
        f"CSV not found: {CSV_PATH}. Set ERP_CSV_PATH to your CSV file."
    )

# Load once at server startup. No raw-row tool is exposed.
try:
    df = pd.read_csv(CSV_PATH, low_memory=False, encoding="utf-8-sig")
except UnicodeDecodeError:
    df = pd.read_csv(CSV_PATH, low_memory=False, encoding="cp1252")

df.columns = df.columns.str.strip()

ALLOWED_DIMENSIONS = {
    c for c in DIMENSIONS if c in df.columns and not is_blocked(c)
}
ALLOWED_METRICS = {
    c for c in METRICS if c in df.columns and not is_blocked(c)
}

if not ALLOWED_DIMENSIONS:
    raise ValueError(
        "No configured dimension columns found. Edit DIMENSIONS in csv_mcp_server.py."
    )
if not ALLOWED_METRICS:
    raise ValueError(
        "No configured metric columns found. Edit METRICS in csv_mcp_server.py."
    )

# Convert approved measures to numeric once (handles "1,234.5").
for col in ALLOWED_METRICS:
    df[col] = pd.to_numeric(
        df[col].astype("string").str.replace(",", "", regex=False),
        errors="coerce",
    )


@mcp.tool()
def get_data_dictionary() -> dict[str, Any]:
    """Return approved column names and metric descriptions. Does not return data rows."""
    return {
        "dimensions": sorted(ALLOWED_DIMENSIONS),
        "metrics": sorted(ALLOWED_METRICS),
        "available_filters": sorted(ALLOWED_DIMENSIONS),
        "privacy": {
            "raw_rows_returned": False,
            "minimum_rows_per_group": MIN_GROUP_ROWS,
            "maximum_groups_returned": MAX_GROUPS
        }
    }


@mcp.tool()
def summarize_sales(
    group_by: str,
    metric: str = "Total MTS",
    filters: dict[str, str] | None = None,
    top_n: int = 100
) -> dict[str, Any]:
    """
    Total the metric 'Total MTS', grouped by one column.
    group_by: one of FY, DISTRICT, Brand, Product, Month_1, TN_Zone,
    DB Type, Size Bucket, SR NAME, TN_GT ASM, Month.
    filters: optional, e.g. {"FY": "FY 25-26"}. Omit if not asked.
    """
    group_by = match(group_by, ALLOWED_DIMENSIONS)
    metric = match(metric, ALLOWED_METRICS)

    if group_by not in ALLOWED_DIMENSIONS:
        return {"error": f"group_by must be one of {sorted(ALLOWED_DIMENSIONS)}"}
    if metric not in ALLOWED_METRICS:
        return {"error": f"metric must be one of {sorted(ALLOWED_METRICS)}"}
    if top_n < 1:
        return {"error": "top_n must be a positive integer."}
    top_n = min(top_n, MAX_GROUPS)

    # Ignore blank filters and match column names loosely.
    filters = {
        match(k, ALLOWED_DIMENSIONS): v.strip()
        for k, v in (filters or {}).items() if v and v.strip()
    }
    if len(filters) > 5:
        return {"error": "A maximum of 5 filters is permitted."}

    data = df
    for column, value in filters.items():
        if column not in ALLOWED_DIMENSIONS:
            return {"error": f"Filter field '{column}' is not permitted."}
        if len(value) > 100:
            return {"error": "Filter values must be at most 100 characters."}
        values = data[column].astype("string").str.strip().str.casefold()
        data = data[(values == value.casefold()).fillna(False)]

    # Aggregate internally; do not return row-level data.
    grouped = (
        data.groupby(group_by, dropna=False)[metric]
        .agg(total="sum", source_rows="count")
        .reset_index()
    )

    # Suppress groups with too few contributing records.
    publishable = grouped[grouped["source_rows"] >= MIN_GROUP_ROWS]
    suppressed = int(len(grouped) - len(publishable))
    if publishable.empty:
        return {
            "status": "no_publishable_groups",
            "message": "No matching rows, or all groups are too small. Check filter values.",
            "data": []
        }

    result = publishable.sort_values("total", ascending=False).head(top_n).copy()
    result["total"] = result["total"].round(2)
    result = result.drop(columns=["source_rows"])

    return {
        "status": "success",
        "group_by": group_by,
        "metric": metric,
        "filters_applied": filters,
        "groups_returned": int(len(result)),
        "groups_suppressed": suppressed,
        "data": json.loads(result.to_json(orient="records", date_format="iso"))
    }


if __name__ == "__main__":
    # stdio is local process communication; do not expose a public network port.
    mcp.run(transport="stdio")
