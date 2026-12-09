"""
run_all.py - rebuild the whole project with one command, from the repository root.

    py run_all.py            # databases + queries + integration, from the cleaned data in data/clean
    py run_all.py --clean    # first re-run the 6 cleaning scripts (needs the raw Open Food Facts
                             # subset in data/raw, see data/raw/README.md)

Steps (each one is checked before the next starts):
  1. (--clean only) cleaning scripts -> data/clean
  2. unzip data/clean/off_products_clean.zip if the .jsonl is missing
  3. PostgreSQL: create database food_loss if needed, run schema.sql, load.sql, queries.sql
  4. MongoDB: import the products and run queries.js (skipped with a warning if mongosh is not installed)
  5. integration/integrate.py
Full output of every step is saved in logs/ so the console stays readable.

Needs: PostgreSQL running on localhost:5432 and MongoDB on localhost:27017 (see README.md, step 0).
The PostgreSQL password is read from $env:PGPASSWORD, or asked once if it is not set.
"""
import argparse
import getpass
import glob
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(ROOT, "logs")
DB = "food_loss"
PG_USER = "postgres"
CLEANING_SCRIPTS = ["data_profile.py", "cleaning_script.py", "cleaning_script_part2.py",
                    "cleaning_script_part3.py", "final_validation.py", "cleaning_charts.py"]
EXPECTED_LOSS_RECORDS = 31281
EXPECTED_PRODUCTS = 14999

results = []  # (step, ok, detail) for the summary at the end


def say(msg):
    print(msg, flush=True)


def run(step, cmd, log_name):
    """Run one command from the repo root, save its output to logs/, stop the build if it fails."""
    say(f"  -> {step} ...")
    with open(os.path.join(LOGS, log_name), "w", encoding="utf-8") as log:
        p = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
    if p.returncode != 0:
        results.append((step, False, f"failed, see logs/{log_name}"))
        summary()
        sys.exit(f"\nStopped: '{step}' failed. Open logs/{log_name} for the error.")
    return os.path.join(LOGS, log_name)


def find_tool(name):
    """Find psql/createdb/mongosh on PATH, or in the default Windows PostgreSQL install folder."""
    exe = shutil.which(name)
    if exe:
        return exe
    hits = sorted(glob.glob(rf"C:\Program Files\PostgreSQL\*\bin\{name}.exe"),
                  key=lambda p: int(p.split("\\")[-3]) if p.split("\\")[-3].isdigit() else 0)
    return hits[-1] if hits else None


def psql_value(psql, sql, db=DB):
    out = subprocess.run([psql, "-U", PG_USER, "-h", "localhost", "-d", db, "-tAc", sql],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"\nPostgreSQL error: {out.stderr.strip()}\n"
                 "Check that PostgreSQL is running and that the password is correct.")
    return out.stdout.strip()


def step_cleaning():
    say("\n[1/5] Cleaning")
    for script in CLEANING_SCRIPTS:
        run(f"cleaning/{script}", [sys.executable, os.path.join("cleaning", script)],
            f"1_{script.replace('.py', '')}.log")
    results.append(("Cleaning (6 scripts)", True, "data/clean rebuilt"))


def step_unzip():
    say("\n[2/5] Products file")
    jsonl = os.path.join(ROOT, "data", "clean", "off_products_clean.jsonl")
    if os.path.exists(jsonl):
        results.append(("Products file", True, "already unzipped"))
        say("  -> already unzipped")
        return
    with zipfile.ZipFile(os.path.join(ROOT, "data", "clean", "off_products_clean.zip")) as z:
        z.extractall(os.path.join(ROOT, "data", "clean"))
    results.append(("Products file", True, "unzipped"))
    say("  -> unzipped off_products_clean.jsonl")


def step_postgres():
    say("\n[3/5] PostgreSQL")
    psql, createdb = find_tool("psql"), find_tool("createdb")
    if not psql or not createdb:
        sys.exit("psql/createdb not found. Install PostgreSQL (README step 0).")
    exists = psql_value(psql, f"SELECT 1 FROM pg_database WHERE datname = '{DB}'", db="postgres")
    if exists != "1":
        run("create database", [createdb, "-U", PG_USER, "-h", "localhost", DB], "3_createdb.log")
    base = [psql, "-U", PG_USER, "-h", "localhost", "-d", DB, "-v", "ON_ERROR_STOP=1", "-P", "pager=off"]
    run("schema.sql", base + ["-f", "sql/schema.sql"], "3_schema.log")
    run("load.sql", base + ["-f", "sql/load.sql"], "3_load.log")
    run("queries.sql", base + ["-f", "sql/queries.sql"], "3_queries.log")
    n = int(psql_value(psql, "SELECT COUNT(*) FROM food_loss.loss_record"))
    views = int(psql_value(psql, "SELECT COUNT(*) FROM information_schema.views WHERE table_schema = 'food_loss'"))
    ok = n == EXPECTED_LOSS_RECORDS and views >= 7
    results.append(("PostgreSQL", ok, f"{n} loss records (expected {EXPECTED_LOSS_RECORDS}), {views} views"))
    if not ok:
        summary()
        sys.exit("\nStopped: PostgreSQL counts are not as expected. See logs/3_load.log.")


def step_mongo():
    say("\n[4/5] MongoDB")
    run("import_to_mongo.py", [sys.executable, os.path.join("mongodb", "import_to_mongo.py"),
                               "--data", os.path.join("data", "clean")], "4_import.log")
    from pymongo import MongoClient
    n = MongoClient("mongodb://localhost:27017", serverSelectionTimeoutMS=5000)["food_waste"].products.count_documents({})
    ok = n == EXPECTED_PRODUCTS
    results.append(("MongoDB import", ok, f"{n} products (expected {EXPECTED_PRODUCTS})"))
    if not ok:
        summary()
        sys.exit("\nStopped: MongoDB product count is not as expected. See logs/4_import.log.")
    mongosh = shutil.which("mongosh")
    if mongosh:
        run("queries.js", [mongosh, "food_waste", os.path.join("mongodb", "queries.js"), "--quiet"], "4_queries.log")
        results.append(("MongoDB queries", True, "output in logs/4_queries.log"))
    else:
        results.append(("MongoDB queries", True, "skipped: mongosh not installed (saved output: mongodb/queries_output.txt)"))


def step_integration():
    say("\n[5/5] Integration")
    log = run("integrate.py", [sys.executable, os.path.join("integration", "integrate.py")], "5_integrate.log")
    with open(log, encoding="utf-8") as f:
        text = f.read()
    ok = "linked to PostgreSQL: 4" in text
    results.append(("Integration", ok, "4 categories linked; CSV + chart in integration/" if ok
                    else "fewer than 4 links, see logs/5_integrate.log"))


def summary():
    say("\nSummary")
    width = max(len(s) for s, _, _ in results) if results else 10
    for step, ok, detail in results:
        say(f"  [{'OK' if ok else 'FAIL'}] {step:<{width}}  {detail}")


def main():
    ap = argparse.ArgumentParser(description="Rebuild the food waste project with one command.")
    ap.add_argument("--clean", action="store_true", help="re-run the cleaning scripts first")
    a = ap.parse_args()
    os.makedirs(LOGS, exist_ok=True)
    if not os.environ.get("PGPASSWORD"):
        os.environ["PGPASSWORD"] = getpass.getpass("PostgreSQL password for user postgres: ")

    say("Rebuilding the project from " + ROOT)
    if a.clean:
        step_cleaning()
    else:
        say("\n[1/5] Cleaning: skipped (using data/clean; add --clean to re-run)")
        results.append(("Cleaning", True, "skipped, cleaned data already in data/clean"))
    step_unzip()
    step_postgres()
    step_mongo()
    step_integration()
    summary()
    if all(ok for _, ok, _ in results):
        say("\nAll steps passed.")
    else:
        sys.exit("\nSome checks failed, see the summary above.")


if __name__ == "__main__":
    main()
