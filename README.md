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

The solution is implemented and manually tested successfully on the Microsoft Fabric Trial capacity. The pipeline schedule is deliberately **not configured yet**. It must be aligned with the upstream Azure ADLS/ADF delivery schedule first.

## Repository contents

- [Notebook source](notebooks/nb_qr_de_fabric_ui_medallion.py) - the incremental PySpark medallion implementation.
- [DAX measures](semantic-model/MEASURES.dax) - measures used by the Direct Lake semantic model.
- [Business workflow](docs/business-workflow.svg) - business-facing value flow.
- [Technical workflow](docs/technical-workflow.svg) - platform/data lineage flow.

## Cost approach

- Use the active Fabric Trial while it remains available.
- Do not resume or use the paid F2 capacity for this project at present.
- After the trial, move the workspace to F2 only when needed.
- A future F2 capacity does not pause automatically when idle. Pause/resume automation must be designed separately before enabling a recurring Fabric schedule.

## GitHub preparation

This folder intentionally contains documentation only; no credentials, OAuth tokens, API keys, storage keys, or personal access tokens are included. Add exported notebook/pipeline definitions only after reviewing them for secrets.
