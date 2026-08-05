# Microsoft Fabric QR Data Engineering UI

Portfolio implementation of a QR printing-event data pipeline in Microsoft Fabric.

## Current architecture

```text
Azure ADLS Gen2 raw JSON
  -> OneLake shortcut (Files/sc_source_machine_api_json)
  -> Fabric Notebook: nb_qr_de_fabric_ui_medallion
  -> Bronze / Silver / Gold Delta tables
  -> Semantic model: sm_qr_de_fabric_ui_gold_print_event_kpis
  -> Report: rpt_qr_de_fabric_ui_print_event_kpis
```

The Fabric Pipeline runs the notebook first and refreshes the semantic model only after the notebook succeeds.

## Current status

The solution is implemented on the active Microsoft Fabric Trial capacity. One
daily schedule runs `pl_qr_de_fabric_ui_medallion` at **12:30 Asia/Bangkok**.
The pipeline executes the notebook first and refreshes the semantic model only
after the notebook completes successfully.

The coordinated daily sequence is:

```text
11:45  Azure Function writes the shared ADLS JSON
12:00  Azure Data Factory / Synapse processes the native project
12:30  Fabric Pipeline updates Bronze, Silver, Gold, and the semantic model
```

## Repository contents

- [Notebook source](notebooks/nb_qr_de_fabric_ui_medallion.py) - the incremental PySpark medallion implementation.
- [DAX measures](semantic-model/MEASURES.dax) - measures used by the Direct Lake semantic model.
- [Business workflow](docs/business-workflow.svg) - business-facing value flow.
- [Technical workflow](docs/technical-workflow.svg) - platform/data lineage flow.

## Dashboard outcome

![Power BI report: Print Event Operations Overview](assets/report-dashboard.jpg)

The report gives Operations and Quality teams a shared daily view of print
performance by date, machine, and product. The screenshot illustrates the
report layout; live values evolve as scheduled source deliveries are processed.

### Business insights demonstrated

| Observation | What the business can do |
| --- | --- |
| Unique print events are consolidated into one trusted operational total. | Avoid reconciling raw machine files manually. |
| Success and reject rates are calculated consistently by date, machine, and product. | Compare daily quality using the same definitions. |
| QR quality and position-error indicators appear alongside output KPIs. | Identify lower-performing periods and support focused investigation. |
| Duplicate source deliveries remain traceable in Bronze but are deduplicated by `event_id` in Silver. | Preserve ingestion lineage without double-counting Gold KPIs or report totals. |

The dashboard exposes performance changes by date, machine, and product as each
new source delivery is processed.

### Print-event quality rule

The shared source marks an event as rejected when any one of these conditions
is true:

```text
print_status != "PRINTED"
OR qr_read_success != 1
OR ABS(position_error_mm) > 0.45
```

A successful event must therefore be printed, readable by the QR reader, and
within the 0.45 mm position-error tolerance. `qr_grade_score` is reported as a
quality indicator but is not part of the current reject decision. The source
currently provides only the Boolean `is_reject` result, not a separate
`reject_reason` field.

## Scheduled pipeline

| Setting | Value |
| --- | --- |
| Pipeline | `pl_qr_de_fabric_ui_medallion` |
| Schedule | Daily at 12:30 |
| Time zone | `SE Asia Standard Time` |
| Runtime state | Enabled |
| Capacity | Active Fabric Trial (`FTL64`) |

Pipeline dependency:

```text
run_nb_qr_de_fabric_ui_medallion
  -- On success --> refresh_sm_qr_de_fabric_ui_gold_print_event_kpis
```

## Failure observability

During daily source generation, the shared Azure Function validates the same
upstream payload consumed by both the Azure-native and Fabric projects. The
contract checks the expected business date, a non-empty `print_events` array
with a matching declared record count, required event fields, and valid unique
`event_id` values. Any failures are combined into one
`QR_SHARED_SOURCE_DQ_FAIL` Application Insights log entry.

Azure Monitor rule `ar-qr-shared-source-dq-failed` checks for those failure rows
over 15 minutes, evaluates every 15 minutes, and uses the existing
`ag-qr-function-email-alerts` email Action Group. The source payload is still
written for lineage, so this shared validation notifies both project paths
without blocking their independent processing.

The scheduled Fabric pipeline has built-in **Failure notifications** enabled
for an accepted Microsoft Entra B2B guest. A failed scheduled run sends an
email notification to the assigned guest user.

This is notification-only monitoring. It does not retry, rerun, or backfill
the notebook, pipeline, semantic model, or source data. No Azure Mobile App or
Logic App notification path is used.

## Cost approach

- The workspace currently uses the active Fabric Trial capacity.
- The paid `fabf2sea01` F2 capacity remains paused and is not assigned to this workspace.
- The notebook processes only source files not already recorded in `dbo.ingestion_processed_files`.

## GitHub preparation

This repository contains the documented notebook and semantic-model artifacts.
No credentials, OAuth tokens, API keys, storage keys, or personal access tokens
are included.
