
import pyarrow.parquet as pq

file = pq.ParquetFile("data/raw/food.parquet")

print("Total records:", file.metadata.num_rows)
print("Total columns:", len(file.schema_arrow))
print("Row groups:", file.num_row_groups)

print("\nColumn names and types:")

for field in file.schema_arrow:
    print(field.name, "-", field.type)
