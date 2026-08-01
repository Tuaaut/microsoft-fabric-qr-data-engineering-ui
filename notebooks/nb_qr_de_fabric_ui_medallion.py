# Fabric notebook source: nb_qr_de_fabric_ui_medallion
# Runtime: PySpark (Python), attached to lakehouse lh_qr_de_fabric_ui.

from pyspark.sql import functions as F
from pyspark.sql.window import Window
from delta.tables import DeltaTable

spark.conf.set("spark.sql.session.timeZone", "UTC")

# Read timestamp-folder JSON files only; the old root-level JSON is excluded.
RAW_PATH = "Files/sc_source_machine_api_json/*/machine_api_response.json"
BRONZE_TABLE = "dbo.bronze_print_events"
SILVER_TABLE = "dbo.silver_print_events"
GOLD_TABLE = "dbo.gold_print_event_kpis_daily"
PROCESSED_FILES_TABLE = "dbo.ingestion_processed_files"

# -----------------------------------------------------------------------------
# 1. Discover files and read only files not already recorded as processed.
# -----------------------------------------------------------------------------
all_raw_df = (
    spark.read.option("multiLine", "true").json(RAW_PATH)
    .withColumn("source_file", F.input_file_name())
)

if spark.catalog.tableExists(PROCESSED_FILES_TABLE):
    processed_files_df = spark.table(PROCESSED_FILES_TABLE).select("source_file")
elif spark.catalog.tableExists(BRONZE_TABLE):
    processed_files_df = spark.table(BRONZE_TABLE).select("source_file").distinct()
else:
    processed_files_df = spark.createDataFrame([], "source_file string")

raw_df = all_raw_df.join(processed_files_df, "source_file", "left_anti")
discovered_file_count = all_raw_df.select("source_file").distinct().count()
new_file_count = raw_df.select("source_file").distinct().count()
print(f"Discovered source files: {discovered_file_count:,}")
print(f"New source files: {new_file_count:,}")

# -----------------------------------------------------------------------------
# 2. Bronze - retain raw print-event attributes plus source lineage.
# -----------------------------------------------------------------------------
bronze_increment_df = (
    raw_df.select(
        "source_file", "batch_id", "line_id", F.explode("print_events").alias("e")
    )
    .select(
        "source_file",
        F.col("batch_id").cast("string").alias("batch_id"),
        F.col("line_id").cast("string").alias("line_id"),
        F.col("e.event_id").cast("string").alias("event_id"),
        F.to_timestamp("e.event_ts").alias("event_ts"),
        F.col("e.machine_id").cast("string").alias("machine_id"),
        F.col("e.product_id").cast("string").alias("product_id"),
        F.col("e.product_name").cast("string").alias("product_name"),
        F.col("e.qr_code").cast("string").alias("qr_code"),
        F.col("e.print_status").cast("string").alias("print_status"),
        F.col("e.qr_read_success").cast("boolean").alias("qr_read_success"),
        F.col("e.is_reject").cast("boolean").alias("is_reject"),
        F.col("e.qr_grade_score").cast("double").alias("qr_grade_score"),
        F.col("e.position_error_mm").cast("double").alias("position_error_mm"),
    )
    .dropDuplicates(["source_file", "event_id"])
    .withColumn("bronze_loaded_utc", F.current_timestamp())
)

bronze_increment_count = bronze_increment_df.count()
if bronze_increment_count > 0:
    if spark.catalog.tableExists(BRONZE_TABLE):
        (
            DeltaTable.forName(spark, BRONZE_TABLE).alias("t")
            .merge(
                bronze_increment_df.alias("s"),
                "t.source_file = s.source_file AND t.event_id = s.event_id",
            )
            .whenNotMatchedInsertAll()
            .execute()
        )
    else:
        bronze_increment_df.write.format("delta").saveAsTable(BRONZE_TABLE)

    processed_files_source_df = (
        spark.table(BRONZE_TABLE)
        .select("source_file").distinct()
        .withColumn("processed_utc", F.current_timestamp())
    )
    if spark.catalog.tableExists(PROCESSED_FILES_TABLE):
        (
            DeltaTable.forName(spark, PROCESSED_FILES_TABLE).alias("t")
            .merge(processed_files_source_df.alias("s"), "t.source_file = s.source_file")
            .whenNotMatchedInsertAll()
            .execute()
        )
    else:
        processed_files_source_df.write.format("delta").saveAsTable(PROCESSED_FILES_TABLE)

bronze_count = spark.table(BRONZE_TABLE).count()
processed_file_count = spark.table(PROCESSED_FILES_TABLE).count()
print(f"New Bronze rows: {bronze_increment_count:,}")
print(f"Bronze total rows: {bronze_count:,}")
print(f"Processed source files: {processed_file_count:,}")
assert bronze_count >= 8640
assert processed_file_count == discovered_file_count

# -----------------------------------------------------------------------------
# 3. Silver - validate data, keep latest event_id, and merge incrementally.
# -----------------------------------------------------------------------------
valid_increment_df = bronze_increment_df.filter(
    F.col("event_id").isNotNull()
    & F.col("event_ts").isNotNull()
    & F.col("machine_id").isNotNull()
    & F.col("product_id").isNotNull()
    & F.col("product_name").isNotNull()
    & F.col("qr_code").isNotNull()
    & F.col("print_status").isin("PRINTED", "FAILED")
    & F.col("qr_read_success").isNotNull()
    & F.col("is_reject").isNotNull()
    & F.col("qr_grade_score").between(0.0, 1.0)
    & F.col("position_error_mm").isNotNull()
)
invalid_increment_count = bronze_increment_count - valid_increment_df.count()

latest_increment_event = Window.partitionBy("event_id").orderBy(
    F.col("source_file").desc(), F.col("bronze_loaded_utc").desc()
)
silver_increment_df = (
    valid_increment_df.withColumn("_row_num", F.row_number().over(latest_increment_event))
    .filter(F.col("_row_num") == 1)
    .drop("_row_num")
    .withColumn("event_date", F.to_date("event_ts"))
    .withColumn("event_hour", F.hour("event_ts"))
    .withColumn("silver_loaded_utc", F.current_timestamp())
)
silver_increment_count = silver_increment_df.count()

new_dates_df = silver_increment_df.select("event_date").distinct()
if spark.catalog.tableExists(SILVER_TABLE):
    previous_dates_df = (
        spark.table(SILVER_TABLE)
        .join(silver_increment_df.select("event_id").distinct(), "event_id", "inner")
        .select("event_date").distinct()
    )
else:
    previous_dates_df = spark.createDataFrame([], "event_date date")
affected_dates_df = previous_dates_df.union(new_dates_df).distinct()

if silver_increment_count > 0:
    if spark.catalog.tableExists(SILVER_TABLE):
        (
            DeltaTable.forName(spark, SILVER_TABLE).alias("target")
            .merge(silver_increment_df.alias("source"), "target.event_id = source.event_id")
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )
    else:
        silver_increment_df.write.format("delta").mode("overwrite").saveAsTable(SILVER_TABLE)

silver_table_df = spark.table(SILVER_TABLE)
silver_count = silver_table_df.count()
distinct_count = silver_table_df.select("event_id").distinct().count()
print(f"Invalid new rows: {invalid_increment_count:,}")
print(f"New Silver events: {silver_increment_count:,}")
print(f"Silver total rows: {silver_count:,}")
assert invalid_increment_count == 0
assert silver_count == distinct_count
assert silver_count >= 5760

# -----------------------------------------------------------------------------
# 4. Gold - recalculate affected daily KPI groups and validate totals.
# -----------------------------------------------------------------------------
affected_dates_for_gold_df = (
    affected_dates_df if spark.catalog.tableExists(GOLD_TABLE)
    else silver_table_df.select("event_date").distinct()
)
affected_date_count = affected_dates_for_gold_df.count()

gold_increment_df = (
    silver_table_df.join(affected_dates_for_gold_df, "event_date", "inner")
    .groupBy("event_date", "machine_id", "product_id", "product_name")
    .agg(
        F.count("*").alias("total_events"),
        F.sum(F.when(
            (F.col("print_status") == "PRINTED")
            & (F.col("qr_read_success") == True)
            & (F.col("is_reject") == False), 1
        ).otherwise(0)).alias("successful_events"),
        F.sum(F.when(F.col("is_reject") == True, 1).otherwise(0)).alias("rejected_events"),
        F.sum(F.when(F.col("print_status") == "PRINTED", 1).otherwise(0)).alias("printed_events"),
        F.sum(F.when(F.col("print_status") == "FAILED", 1).otherwise(0)).alias("failed_events"),
        F.sum(F.when(F.col("qr_read_success") == False, 1).otherwise(0)).alias("qr_read_failures"),
        F.round(F.avg("qr_grade_score"), 4).alias("avg_qr_grade_score"),
        F.round(F.avg(F.abs("position_error_mm")), 4).alias("avg_abs_position_error_mm"),
    )
    .withColumn("success_rate_pct", F.round(F.col("successful_events") * 100.0 / F.col("total_events"), 4))
    .withColumn("reject_rate_pct", F.round(F.col("rejected_events") * 100.0 / F.col("total_events"), 4))
    .withColumn("gold_loaded_utc", F.current_timestamp())
)

if affected_date_count > 0:
    if spark.catalog.tableExists(GOLD_TABLE):
        (
            DeltaTable.forName(spark, GOLD_TABLE).alias("target")
            .merge(
                gold_increment_df.alias("source"),
                """
                target.event_date = source.event_date
                AND target.machine_id = source.machine_id
                AND target.product_id = source.product_id
                AND target.product_name = source.product_name
                """,
            )
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )
    else:
        gold_increment_df.write.format("delta").mode("overwrite").saveAsTable(GOLD_TABLE)

gold_table_df = spark.table(GOLD_TABLE)
gold_validation = (
    gold_table_df.agg(
        F.count("*").alias("gold_rows"),
        F.sum("total_events").alias("total_events"),
        F.sum("successful_events").alias("successful_events"),
        F.sum("rejected_events").alias("rejected_events"),
        F.sum("printed_events").alias("printed_events"),
        F.sum("failed_events").alias("failed_events"),
        F.sum("qr_read_failures").alias("qr_read_failures"),
    ).first().asDict()
)
print(f"Gold dates recalculated: {affected_date_count:,}")
print(gold_validation)
assert gold_validation["total_events"] >= 5760
