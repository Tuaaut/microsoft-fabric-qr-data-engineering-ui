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
performance by date, machine, and product. The screenshot records the initial
two-day baseline; the current semantic model also contains the 1 August 2026
partition.

### Business insights demonstrated

| Observation | What the business can do |
| --- | --- |
| `8,640` unique print events are available across three event dates. | Use one trusted operational total rather than reconciling raw machine files manually. |
| `90.58%` success rate and `9.42%` reject rate (`814` events) provide a clear quality baseline. | Compare daily quality consistently by machine and product. |
| Daily success rates are `90.69%`, `90.73%`, and `90.31%`. | Identify the lower-performing day directly from the shared KPI view. |
| Duplicate source deliveries remain traceable in Bronze but are deduplicated by `event_id` in Silver. | Preserve ingestion lineage without double-counting Gold KPIs or report totals. |

The dashboard exposes performance changes by date, machine, and product as each
new source delivery is processed.

## Current data result

| Event date | Total events | Successful | Rejected | Success rate | Reject rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2026-06-19 | 2,880 | 2,612 | 268 | 90.69% | 9.31% |
| 2026-06-20 | 2,880 | 2,613 | 267 | 90.73% | 9.27% |
| 2026-08-01 | 2,880 | 2,601 | 279 | 90.31% | 9.69% |
| **Total** | **8,640** | **7,826** | **814** | **90.58%** | **9.42%** |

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

## Cost approach

- The workspace currently uses the active Fabric Trial capacity.
- The paid `fabf2sea01` F2 capacity remains paused and is not assigned to this workspace.
- The notebook processes only source files not already recorded in `dbo.ingestion_processed_files`.

## GitHub preparation

This repository contains the documented notebook and semantic-model artifacts.
No credentials, OAuth tokens, API keys, storage keys, or personal access tokens
are included.
