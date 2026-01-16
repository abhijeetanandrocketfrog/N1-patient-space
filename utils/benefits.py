from utils.helpers import EB_FIELD_MAP


def rebuild_eligibility_benefits(raw_benefit_blocks):
    """
    Build EB01-grouped, LLM-friendly eligibility benefits.
    """
    grouped = {}

    for block in raw_benefit_blocks:
        eb01 = block.get("EB01")
        if not eb01:
            continue

        entry = {}

        for eb_code, json_key in EB_FIELD_MAP.items():
            if eb_code in block:
                entry[json_key] = block[eb_code]

        dynamic_values = {}

        if "EB06" in block and "EB07" in block:
            key = block["EB06"]
            val = block["EB07"]
            try:
                dynamic_values[key] = int(val)
            except (ValueError, TypeError):
                dynamic_values[key] = val

        if "EB09" in block and "EB10" in block:
            key = block["EB09"]
            val = block["EB10"]
            try:
                dynamic_values[key] = int(val)
            except (ValueError, TypeError):
                dynamic_values[key] = val

        notes = []
        if "MSG" in block:
            msg = block["MSG"]
            notes.extend(msg if isinstance(msg, list) else [msg])

        merged_list = grouped.setdefault(eb01, [])

        def make_merge_key(obj):
            return tuple(
                (k, obj.get(k))
                for k in sorted(EB_FIELD_MAP.values())
                if k in obj
            )

        incoming_key = make_merge_key(entry)

        target = None
        for existing in merged_list:
            if make_merge_key(existing) == incoming_key:
                target = existing
                break

        if target is None:
            target = entry.copy()
            merged_list.append(target)

        for k, v in dynamic_values.items():
            target[k] = v

        if notes:
            target.setdefault("note", [])
            for n in notes:
                if n not in target["note"]:
                    target["note"].append(n)

    return grouped
