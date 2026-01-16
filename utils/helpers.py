import os
import json
from datetime import datetime, date
from typing import Dict

def as_dict(val):
    """
    Safely extract a dict from dict | list | None
    """
    if isinstance(val, dict):
        return val
    if isinstance(val, list):
        for item in val:
            if isinstance(item, dict):
                return item
    return {}


# -------------------------------------------------
# DTP helpers
# -------------------------------------------------
def extract_dtp_range(block):
    """
    Safely extract DTP03 from DTP segment.
    Handles dict | list | missing cases.
    """
    dtp = block.get("DTP")

    if not dtp:
        return None

    if isinstance(dtp, dict):
        return dtp.get("DTP03")

    if isinstance(dtp, list):
        for d in dtp:
            if isinstance(d, dict) and "DTP03" in d:
                return d["DTP03"]

    return None


# -------------------------------------------------
# Date helpers
# -------------------------------------------------
def parse_yyyymmdd(value: str) -> date:
    return datetime.strptime(value, "%Y%m%d").date()


def derive_status(start: str, end: str) -> str:
    today = date.today()
    start_date = parse_yyyymmdd(start)
    end_date = date.max if end == "99991231" else parse_yyyymmdd(end)
    return "ACTIVE" if start_date <= today <= end_date else "EXPIRED"


# -------------------------------------------------
# EB fields
# -------------------------------------------------
EB_FIELD_MAP = {
    "EB02": "coverage_level",
    "EB04": "insurance_type",
    "EB05": "plan_name",
    "EB08": "percentage",
    "EB11": "authorization",
    "EB12": "network",
}


def extract_eb_fields(block: Dict) -> Dict:
    fields = {}

    for eb_code, json_key in EB_FIELD_MAP.items():
        if eb_code not in block:
            continue

        raw_value = block[eb_code]

        if eb_code == "EB11":
            fields[json_key] = (
                "required"
                if "required" in raw_value.lower()
                else "not required"
            )
        else:
            fields[json_key] = raw_value.strip()

    return fields


# -------------------------------------------------
# Address helpers
# -------------------------------------------------
def extract_address(block):
    """
    Extract address safely from LS/N3/N4.
    Handles dict OR list shapes.
    """
    ls = as_dict(block.get("LS"))
    n3 = as_dict(ls.get("N3"))
    n4 = as_dict(ls.get("N4"))

    address = {}

    n3_values = [
        v for k, v in sorted(n3.items())
        if k.startswith("N3") and v
    ]

    if len(n3_values) >= 1:
        address["line1"] = n3_values[0]

    if len(n3_values) >= 2:
        address["line2"] = n3_values[1]

    if "N401" in n4:
        address["city"] = n4["N401"]
    if "N402" in n4:
        address["state"] = n4["N402"]
    if "N403" in n4:
        address["zip"] = n4["N403"]

    return address if address else None


def print_output_folder_stats(output_dir: str, insights_dir: str = "insights"):
    """
    Prints and records:
    1. Completely empty files ([]).
    2. Non-empty files where ALL plans have empty or missing
       raw_eligibility_benefit.
    3. Files with MORE THAN ONE plan.

    Additionally records files by plan status:
    - ACTIVE
    - EXPIRED
    - INACTIVE
    - NON-COVERED
    """
    total_files = 0
    completely_empty_files = []
    no_raw_benefit_files = []
    multi_plan_files = []

    # Status buckets (non-exclusive)
    status_files = {
        "ACTIVE": [],
        "EXPIRED": [],
        "INACTIVE": [],
        "NON-COVERED": [],
    }

    os.makedirs(insights_dir, exist_ok=True)

    if not os.path.exists(output_dir):
        print(f"[WARN] Output directory does not exist: {output_dir}")
        return

    for filename in os.listdir(output_dir):
        if not filename.endswith(".json"):
            continue

        total_files += 1
        path = os.path.join(output_dir, filename)

        try:
            with open(path, "r") as f:
                data = json.load(f)

            # -----------------------------
            # Case 1: Completely empty file
            # -----------------------------
            if data == []:
                completely_empty_files.append(filename)
                continue

            if not isinstance(data, list):
                continue

            # -----------------------------
            # Multi-plan check
            # -----------------------------
            if len(data) > 1:
                multi_plan_files.append(filename)

            # -----------------------------
            # raw_eligibility_benefit + status checks
            # -----------------------------
            all_plans_raw_empty = True

            for plan in data:
                raw = plan.get("raw_eligibility_benefit")
                if raw:
                    all_plans_raw_empty = False

                status = plan.get("status")
                if status in status_files:
                    if filename not in status_files[status]:
                        status_files[status].append(filename)

            if all_plans_raw_empty:
                no_raw_benefit_files.append(filename)

        except Exception as e:
            print(f"[ERROR] Failed to read {filename}: {e}")

    # -----------------------------
    # Write insights files
    # -----------------------------
    def write_list(fname, items):
        with open(os.path.join(insights_dir, fname), "w") as f:
            for name in items:
                f.write(name + "\n")

    write_list("empty_files.txt", completely_empty_files)
    write_list("no_eligibility_benefit_files.txt", no_raw_benefit_files)
    write_list("multiple_plans_files.txt", multi_plan_files)
    write_list("active_files.txt", status_files["ACTIVE"])
    write_list("expired_files.txt", status_files["EXPIRED"])
    write_list("inactive_files.txt", status_files["INACTIVE"])
    write_list("non_covered_files.txt", status_files["NON-COVERED"])

    # -----------------------------
    # Print summary
    # -----------------------------
    print("----- Output Folder Stats -----")
    print(f"Total JSON files: {total_files}")
    print(f"Completely empty files ([]): {len(completely_empty_files)}")
    print(
        "Files with NO raw_eligibility_benefit "
        f"in ANY plan: {len(no_raw_benefit_files)}"
    )
    print(f"Files with MULTIPLE plans: {len(multi_plan_files)}")
    print("Status distribution (file-level):")
    print(f"  ACTIVE: {len(status_files['ACTIVE'])}")
    print(f"  EXPIRED: {len(status_files['EXPIRED'])}")
    print(f"  INACTIVE: {len(status_files['INACTIVE'])}")
    print(f"  NON-COVERED: {len(status_files['NON-COVERED'])}")
    print(f"[INFO] Insights written to: {insights_dir}/")