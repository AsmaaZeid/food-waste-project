
import pyarrow.parquet as pq
import json
import random
import math

file = pq.ParquetFile("data/raw/food.parquet")

targets = {
    "en:dark-chocolates": 3750,
    "en:coffees": 3750,
    "en:breads": 3750,
    "en:cheeses": 3750
}

counts = {category: 0 for category in targets}

row_groups = list(range(file.num_row_groups))
random.Random(42).shuffle(row_groups)

def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value

output = "data/raw/off_products_raw.jsonl"

with open(output, "w", encoding="utf-8") as f:
    for group in row_groups:
        tags_column = file.read_row_group(
            group, columns=["categories_tags"]
        ).column(0).to_pylist()

        selected = []

        for index, tags in enumerate(tags_column):
            if not tags:
                continue

            for category, target in targets.items():
                if category in tags and counts[category] < target:
                    selected.append(index)
                    counts[category] += 1
                    break

        if selected:
            table = file.read_row_group(group).take(selected)

            for product in table.to_pylist():
                f.write(json.dumps(
                    json_safe(product),
                    ensure_ascii=False,
                    allow_nan=False
                ) + "\n")

        if all(counts[c] >= targets[c] for c in targets):
            break

print("\nExtraction results:\n")

for category, count in counts.items():
    print(category, ":", count)

print("\nTotal products:", sum(counts.values()))
print("Output file:", output)

if counts == targets:
    print("Extraction completed successfully.")
else:
    print("Warning: Some category targets were not reached.")
