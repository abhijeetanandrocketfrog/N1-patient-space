import os
import json
import traceback

from utils.db import fetch_eb_blocks
from utils.eligibility import (
    EB03_VALUE,
    split_by_eb01,
    transform_271_blocks,
    attach_eb_blocks_to_plans,
    attach_address_to_plans,
    process_single_member,
)
from utils.benefits import rebuild_eligibility_benefits
from utils.helpers import print_output_folder_stats


INPUT_DIR = "/home/abhijeet_anand/Workspace/data"
OUTPUT_DIR = "/home/abhijeet_anand/Workspace/Patient Space/output"

os.makedirs(OUTPUT_DIR, exist_ok=True)

if __name__ == "__main__":
    # process_single_member("FAKE-1626689127_HILARY_ALICE_STEELHEAD")

    for filename in os.listdir(INPUT_DIR):
        if not filename.endswith(".json"):
            continue

        member_id = filename.replace(".json", "")
        output_path = os.path.join(OUTPUT_DIR, f"{member_id}_ps.json")

        try:
            raw_blocks = fetch_eb_blocks(member_id, EB03_VALUE)

            if not raw_blocks:
                print(f"[INFO] {member_id}: No EB03 blocks found")
                with open(output_path, "w") as f:
                    json.dump([], f, indent=2)
                continue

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

            for plan in normalized["plans"]:
                plan["eligibility_benefits"] = rebuild_eligibility_benefits(
                    plan["raw_eligibility_benefit"]
                )

            with open(output_path, "w") as f:
                json.dump(normalized["plans"], f, indent=2)

            print(f"[OK] {member_id}")

        except Exception:
            print(f"[ERROR] {member_id}")
            traceback.print_exc()
    print_output_folder_stats(OUTPUT_DIR)