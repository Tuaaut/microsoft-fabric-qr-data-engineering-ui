# Microsoft Fabric QR Data Engineering UI

Portfolio implementation of a QR printing-event data pipeline in Microsoft Fabric.

## Current architecture

```text
Azure Function: func-qr-de-fabric-gen-164561 (own resource group)
  -> ADLS Gen2 raw JSON  (stqrdefabricui164561 / datalake / raw/machine_api)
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

The run-day sequence (Mondays and Thursdays) is:

```text
12:00  func-qr-de-fabric-gen-164561 writes the day's machine API JSON to
       stqrdefabricui164561 / datalake / raw/machine_api/<timestamp>/
12:30  Fabric Pipeline reads raw/machine_api via the OneLake shortcut and
       updates Bronze, Silver, Gold, and the semantic model
```

### This project owns its source (since 2026-09-09)

This project has its own generator and its own storage account, in its own
resource group (`rg-qr-de-fabric-ui-demo`) - deleting anything in
[Azure-Native-Data-Engineering-UI](https://github.com/Tuaaut/Azure-Native-Data-Engineering-UI)
no longer affects this pipeline, and this project owns nothing that project
depends on either.

This is a deliberate change, not the original design. Until 2026-09-09 the
source was `func-qr-de-native-gen-740561` / `stqrdenativeui740561` in the
Azure-native project's resource group, reached the same way this section used
to warn about: no generator or storage of its own here, an ADF copy stage in
between, and one prior outage already caused by that arrangement (an earlier,
different shared lake in `rg-qr-dbx-demo` was deleted without checking who
consumed it, and this pipeline's scheduled runs on 2026-09-01 and 09-02 failed
with `2451` / `ExternalStorageAccountNotFound`). Rather than keep tolerating
that class of failure, this project was given its own generator.

The new generator (`machine_api_generator.py` under `azure_function/`) is
deterministically seeded from `(line_id, machine_id, minute[, event index])`,
matching the upstream project's generator logic exactly - verified byte-for-byte
against a real payload it produced for 2026-09-06 before the cutover. Historical
comparisons between this project's dashboard and the Azure-native project's
Synapse-based one stay valid; there is no ADF copy stage to fall out of sync
with here, since the Function writes directly to the path the shortcut reads.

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
| Source connection | `conn_adls_stqrdefabricui164561_datalake` (ADLS Gen2, account-key auth) |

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

## Own generator

- **Resource group**: `rg-qr-de-fabric-ui-demo` (Southeast Asia), separate from every other project
- **Function App**: `func-qr-de-fabric-gen-164561`, Python 3.11 on Linux Consumption, system-assigned managed identity
- **Storage**: `stqrdefabricui164561`, container `datalake`, ADLS Gen2 (hierarchical namespace) - the Function's identity holds Storage Blob Data Contributor on it, scoped to just this account
- **Timer**: `0 0 5 * * 1,4` (Mon/Thu 05:00 UTC = 12:00 Bangkok), 30 minutes ahead of the 12:30 pipeline schedule
- **Deployed via** `WEBSITE_RUN_FROM_PACKAGE` pointing at a SAS-secured blob containing the code plus its dependencies pre-built for `manylinux2014_x86_64` / Python 3.11. `az functionapp deployment source config-zip` (Oryx remote build) was tried first and reported success but the Functions host never indexed the function; this project's SCM basic-auth publishing credentials are disabled by default, which appears to break that path silently. Run-from-package sidesteps it and is Microsoft's recommended production deployment method regardless.
- Source: [`azure_function/`](azure_function/) in this repository

Verified on 2026-09-09: invoked the Function directly, confirmed the JSON
landed in the new storage account, created a new Fabric connection and
shortcut pointing at it, and confirmed the shortcut resolves (`GET` through
OneLake returned the file with `x-ms-onelake-from-shortcut-path: true`). A full
`pl_qr_de_fabric_ui_medallion` run against the new source was triggered the
same day to confirm the notebook and semantic-model refresh succeed end to end;
see git history for the follow-up commit recording that result once the run
completes.

## GitHub preparation

This repository contains the documented notebook, semantic-model artifacts, and
the generator's Function code. No credentials, OAuth tokens, API keys, storage
keys, or personal access tokens are included. The source ADLS Gen2 account key
is held only in the Fabric cloud connection
`conn_adls_stqrdefabricui164561_datalake` (encrypted at rest by Fabric) and in
the Function App's application settings (`STORAGE_ACCOUNT_NAME` - the key itself
is never set there; the Function authenticates with its managed identity). If
the storage account key is rotated, update the Fabric connection credential or
the shortcut stops resolving; the Function is unaffected since it does not use
the key.
