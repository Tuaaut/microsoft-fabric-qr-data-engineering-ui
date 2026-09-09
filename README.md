# Microsoft Fabric QR Data Engineering UI

Portfolio implementation of a QR printing-event data pipeline in Microsoft Fabric.

## Current architecture

```text
ADLS Gen2 raw JSON  (stqrdenativeui740561 / datalake / raw/machine_api)
  -> OneLake shortcut (Files/sc_source_machine_api_json)
  -> Fabric Notebook: nb_qr_de_fabric_ui_medallion
  -> Bronze / Silver / Gold Delta tables
  -> Semantic model: sm_qr_de_fabric_ui_gold_print_event_kpis
  -> Report: rpt_qr_de_fabric_ui_print_event_kpis
```

The Fabric Pipeline runs the notebook first and refreshes the semantic model only after the notebook succeeds.

## Current status

The solution runs on the active Microsoft Fabric Trial capacity (`FTL64`). One
schedule runs `pl_qr_de_fabric_ui_medallion` on **Monday and Thursday at 12:30
Asia/Bangkok**, matching the source generator's twice-weekly cadence. The
pipeline executes the notebook first and refreshes the semantic model only after
the notebook completes successfully.

The coordinated run-day sequence (Mondays and Thursdays) is:

```text
12:00  func-qr-de-native-gen-740561 writes the day's machine API JSON to
       stqrdenativeui740561 / datalake / landing/machine_api/<timestamp>/
12:00  Native ADF pl_ingest_machine_api_json copies landing -> raw/machine_api
12:30  Fabric Pipeline reads raw/machine_api via the OneLake shortcut and
       updates Bronze, Silver, Gold, and the semantic model
```

### This project owns no source

> **This project has no generator and no storage account of its own.** Every
> resource in the 12:00 rows above belongs to
> [Azure-Native-Data-Engineering-UI](https://github.com/Tuaaut/Azure-Native-Data-Engineering-UI),
> in resource group `rg-qr-de-native-demo-UI`. This repository contributes the
> Fabric side only: the OneLake shortcut, the medallion notebook, the semantic
> model and the report.

What that means in practice:

- if `rg-qr-de-native-demo-UI`, `stqrdenativeui740561` or
  `func-qr-de-native-gen-740561` is deleted, this pipeline stops having a source
- data freshness here is bounded by that project's generator and Copy activity
  succeeding first, so an incident there shows up here
- the shortcut authenticates with the storage account key held in the Fabric
  connection `conn_adls_stqrdenativeui740561_datalake`; rotating that key breaks
  the shortcut until the connection credential is updated

This is not hypothetical. Until 2026-08-31 the source was a different shared
ADLS Gen2 lake (`qrdbx06162114`, resource group `rg-qr-dbx-demo`) fed daily by
`func-qr-daily-740561`. That resource group was deleted without checking which
projects consumed it, and this pipeline's scheduled runs on 2026-09-01 and
09-02 failed with `2451` / `ExternalStorageAccountNotFound`. The generator and
lake now live in the Azure-native project's resource group, and this project's
OneLake shortcut was repointed there on 2026-09-02.

Before any cleanup of upstream Azure resources, check this repository as a
consumer. The upstream README carries the matching warning.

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
| Schedule ID | `216c1773-d13a-44a7-8219-75014ca358e3` |
| Schedule | Weekly, Monday and Thursday at 12:30 |
| Time zone | `SE Asia Standard Time` |
| Runtime state | Enabled |
| Capacity | Active Fabric Trial (`FTL64`) |
| Source connection | `conn_adls_stqrdenativeui740561_datalake` (ADLS Gen2, account-key auth) |

Pipeline dependency:

```text
run_nb_qr_de_fabric_ui_medallion
  -- On success --> refresh_sm_qr_de_fabric_ui_gold_print_event_kpis
```

## Failure observability

The scheduled Fabric pipeline has built-in **Failure notifications** enabled
for an accepted Microsoft Entra B2B guest. A failed scheduled run sends an
email notification to the assigned guest user. This surfaces both pipeline
faults and an unreachable source (for example error `2451` /
`ExternalStorageAccountNotFound` if the shortcut target or its connection
credential is broken).

> The earlier shared-source data-quality rule (`ar-qr-shared-source-dq-failed`
> against Application Insights `appi-qr-shared-source-observability`, via the
> `ag-qr-function-email-alerts` Action Group) lived in `rg-qr-dbx-demo` and was
> removed with that resource group on 2026-08-31. Source freshness is now
> covered on the Azure-native side (`ar-qr-adf-pipeline-failed`).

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
are included. The source ADLS Gen2 account key is held only in the Fabric cloud
connection `conn_adls_stqrdenativeui740561_datalake` (encrypted at rest by
Fabric); if that key is rotated on `stqrdenativeui740561`, update the connection
credential or the shortcut stops resolving.
