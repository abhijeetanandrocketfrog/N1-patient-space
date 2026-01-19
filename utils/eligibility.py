import json
import traceback
from utils.helpers import (
    extract_dtp_range,
    derive_status,
    extract_eb_fields,
    extract_address,
)
from utils.db import fetch_eb_blocks
from utils.benefits import rebuild_eligibility_benefits


COVERAGE_EB01_VALUES = {
    "Active Coverage",
    "Active - Full Risk Capitation",
    "Active - Services Capitated",
    "Active - Services Capitated to Primary Care Physician",
    "Active - Pending Investigation",
    "Inactive",
    "Inactive - Pending Eligibility Update",
    "Inactive - Pending Investigation",
    "Non-Covered",
}

EB03_VALUE = "Health Benefit Plan Coverage"


def split_by_eb01(blocks):
    with_coverage = []
    without_coverage = []

    for block in blocks:
        if not isinstance(block, dict):
            continue

        eb01 = block.get("EB01")

        if eb01 in COVERAGE_EB01_VALUES:
            with_coverage.append(block)
        else:
            without_coverage.append(block)

    return with_coverage, without_coverage


def transform_271_blocks(blocks):
    plans = []

    for block in blocks:
        eb01 = block.get("EB01")
        date_range = extract_dtp_range(block)

        # -------------------------------------------------
        # 🔹 Status resolution based on EB01
        # -------------------------------------------------
        if eb01 in {
            "Inactive",
            "Inactive - Pending Eligibility Update",
            "Inactive - Pending Investigation",
        }:
            status = "INACTIVE"

        elif eb01 == "Non-Covered":
            status = "NON-COVERED"

        else:
            # Active-type EB01 → use date logic
            if date_range and "-" in date_range:
                start_raw, end_raw = date_range.split("-")
                status = derive_status(start_raw, end_raw)
            else:
                status = "ACTIVE"

        # -------------------------------------------------
        # 🔹 Start / End handling (unchanged)
        # -------------------------------------------------
        if date_range and "-" in date_range:
            start_raw, end_raw = date_range.split("-")

            plan = {
                "status": status,
                "start": f"{start_raw[:4]}-{start_raw[4:6]}-{start_raw[6:]}",
                "end": (
                    "9999-12-31"
                    if end_raw == "99991231"
                    else f"{end_raw[:4]}-{end_raw[4:6]}-{end_raw[6:]}"
                ),
            }
        else:
            plan = {
                "status": status,
                "start": None,
                "end": None,
            }

        plan.update(extract_eb_fields(block))
        plan["raw_eligibility_benefit"] = []

        plans.append(plan)

    return {"plans": plans}


def attach_eb_blocks_to_plans(plans, other_blocks):
    """
    Rules:
    1. If there is ONLY ONE plan → attach ALL benefit blocks to it
    2. Else:
       - dated plans → attach only matching DTP03 blocks
       - undated plans → attach all blocks
    """

    # -------------------------------------------------
    # 🔹 SHORT-CIRCUIT: only one plan
    # -------------------------------------------------
    if len(plans) == 1:
        plan = plans[0]

        for block in other_blocks:
            cleaned = block.copy()
            cleaned.pop("DTP", None)
            # cleaned.pop("id", None)

            plan["raw_eligibility_benefit"].append(cleaned)

        return  # ⛔ skip all other logic

    # -------------------------------------------------
    # Existing logic (UNCHANGED)
    # -------------------------------------------------
    dated_plans = []
    undated_plans = []

    for plan in plans:
        if plan.get("start") and plan.get("end"):
            dated_plans.append(plan)
        else:
            undated_plans.append(plan)

    plan_lookup = {}
    for plan in dated_plans:
        end_raw = plan["end"].replace("-", "")
        if plan["end"] == "9999-12-31":
            end_raw = "99991231"

        key = f"{plan['start'].replace('-', '')}-{end_raw}"
        plan_lookup[key] = plan

    for block in other_blocks:
        dtp_range = extract_dtp_range(block)

        cleaned = block.copy()
        cleaned.pop("DTP", None)
        # cleaned.pop("id", None)

        if dtp_range:
            dtp_range = dtp_range.strip()

        if dtp_range and dtp_range in plan_lookup:
            plan_lookup[dtp_range]["raw_eligibility_benefit"].append(cleaned)

        elif undated_plans:
            for plan in undated_plans:
                plan["raw_eligibility_benefit"].append(cleaned)



def attach_address_to_plans(plans, source_blocks):
    for plan in plans:
        if "address" in plan:
            continue

        for block in source_blocks:
            addr = extract_address(block)
            if addr:
                plan["address"] = addr
                break


def process_single_member(member_id: str):
    """
    Process a SINGLE member_id.
    Output file: <member_id>_ps.json (current directory)

    Final behavior:
    - Single plan → normal
    - Multiple plans → GLOBAL, DEDUPED raw_eligibility_benefit
                        + GLOBAL eligibility_benefits
    """
    output_file = f"{member_id}_ps.json"

    try:
        raw_blocks = fetch_eb_blocks(member_id, EB03_VALUE)

        if not raw_blocks:
            print(f"[INFO] {member_id}: No EB03 blocks found")
            with open(output_file, "w") as f:
                json.dump([], f, indent=2)
            return

        coverage_blocks, benefits_blocks = split_by_eb01(raw_blocks)

        if coverage_blocks:
            normalized = transform_271_blocks(coverage_blocks)

            attach_eb_blocks_to_plans(
                normalized["plans"],
                benefits_blocks,
            )

            attach_address_to_plans(
                normalized["plans"],
                coverage_blocks,
            )
        else:
            normalized = {
                "plans": [
                    {
                        "status": "ACTIVE",
                        "start": None,
                        "end": None,
                        "raw_eligibility_benefit": benefits_blocks.copy(),
                    }
                ]
            }

        plans = normalized["plans"]

        # -------------------------------------------------
        # SINGLE PLAN → unchanged behavior
        # -------------------------------------------------
        if len(plans) == 1:
            plans[0]["eligibility_benefits"] = rebuild_eligibility_benefits(
                plans[0]["raw_eligibility_benefit"]
            )

        # -------------------------------------------------
        # MULTIPLE PLANS → GLOBAL + DEDUPED benefits
        # -------------------------------------------------
        else:
            combined_raw_benefits = []
            seen_ids = set()

            for plan in plans:
                for block in plan.get("raw_eligibility_benefit", []):
                    block_id = block.get("id")

                    # Deduplicate by id
                    if block_id is not None:
                        if block_id in seen_ids:
                            continue
                        seen_ids.add(block_id)

                    combined_raw_benefits.append(block)

            combined_eligibility_benefits = rebuild_eligibility_benefits(
                combined_raw_benefits
            )

            for plan in plans:
                plan["raw_eligibility_benefit"] = combined_raw_benefits
                plan["eligibility_benefits"] = combined_eligibility_benefits

        with open(output_file, "w") as f:
            json.dump(plans, f, indent=2)

        print(f"[OK] {member_id}")

    except Exception:
        print(f"[ERROR] {member_id}")
        traceback.print_exc()
