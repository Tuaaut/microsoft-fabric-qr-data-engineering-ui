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

## Dashboard outcome

![Power BI report: Print Event Operations Overview](assets/report-dashboard.jpg)

The report gives Operations and Quality teams a shared daily view of print performance by date, machine, and product. The screenshot above is from the successfully refreshed Fabric semantic model and uses the current historical test sample (19-20 June 2026).

### Business insights demonstrated

| Observation | What the business can do |
| --- | --- |
| `5,760` total print events are available for the selected period. | Use one trusted operational total rather than reconciling raw machine files manually. |
| `90.71%` success rate and `9.29%` reject rate (`535` events) provide a clear quality baseline. | Set an agreed reject-rate threshold and investigate when a machine/product/day exceeds it. |
| The two daily success rates are stable (`90.69%` and `90.73%`). | Identify real deviations from the normal baseline instead of reacting to random noise. |
| QR grade score (`0.91`) and average absolute position error (`0.194 mm`) are visible alongside output KPIs. | Diagnose whether rejection is more likely related to QR readability or print alignment; compare with engineering tolerance once a target is defined. |

The dashboard is designed to become more valuable as new source files arrive: trend charts and filters will expose performance changes by machine and product over time.

## Cost approach

- Use the active Fabric Trial while it remains available.
- Do not resume or use the paid F2 capacity for this project at present.
- After the trial, move the workspace to F2 only when needed.
- A future F2 capacity does not pause automatically when idle. Pause/resume automation must be designed separately before enabling a recurring Fabric schedule.

## GitHub preparation

This folder intentionally contains documentation only; no credentials, OAuth tokens, API keys, storage keys, or personal access tokens are included. Add exported notebook/pipeline definitions only after reviewing them for secrets.
