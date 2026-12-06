
import pyarrow.parquet as pq
from collections import Counter

file = pq.ParquetFile("data/raw/food.parquet")

counts = Counter()

for batch in file.iter_batches(
    batch_size=10000,
    columns=["categories_tags"]
):
    for tags in batch.column(0).to_pylist():
        if tags:
            counts.update(set(tags))

targets = [
    "en:rice",
    "en:cheeses",
    "en:breads",
    "en:coffees",
    "en:dark-chocolates"
]

print("Selected category counts:\n")

for category in targets:
    print(category, ":", counts[category])

print("\nTop 40 categories:\n")

for category, count in counts.most_common(40):
    print(category, ":", count)
