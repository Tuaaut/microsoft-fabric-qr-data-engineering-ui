# generate_machine_api

Timer-triggered Azure Function that generates this project's own QR
printing/machine-telemetry source JSON and writes it straight to this
project's ADLS Gen2 lake. No ADF, no landing/raw copy stage - the OneLake
shortcut reads the same `raw/machine_api/` path this Function writes to.

See the main [README](../README.md#own-generator) for the deployed
resources and the 2026-09-09 verification.

## Files

- `machine_api_generator.py` - the deterministic payload generator. Seeded
  from `(line_id, machine_id, minute[, event index])` via sha256, so the same
  inputs always produce the same output. Verified byte-identical against a
  real payload the upstream Azure-Native-Data-Engineering-UI generator
  produced for 2026-09-06.
- `generate_machine_api/__init__.py` - the timer-triggered entry point. Reads
  config from environment variables, builds one day's payload, and uploads it
  via `azure-storage-file-datalake` authenticated with `DefaultAzureCredential`
  (the Function App's system-assigned managed identity in Azure).
- `generate_machine_api/function.json` - timer binding; the schedule comes
  from the `GENERATOR_SCHEDULE` app setting rather than being hardcoded here.

## Configuration (Function App settings)

| Setting | Value used | Purpose |
| --- | --- | --- |
| `GENERATOR_SCHEDULE` | `0 0 5 * * 1,4` | Mon/Thu 05:00 UTC = 12:00 Bangkok |
| `STORAGE_ACCOUNT_NAME` | `stqrdefabricui164561` | target ADLS Gen2 account |
| `STORAGE_CONTAINER` | `datalake` | target container |
| `GENERATOR_LINE_ID`, `GENERATOR_MACHINE_ID`, `GENERATOR_PRODUCT_ID`, `GENERATOR_PRODUCT_NAME`, `GENERATOR_PLANNED_SPEED_CPM`, `GENERATOR_EVENTS_PER_HOUR` | defaults match the upstream project | generator parameters; only needed if you want a different fleet than the default single line/machine |

The Function's managed identity needs **Storage Blob Data Contributor** on
the storage account; no account key or connection string is used at runtime.

## Local development

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "from datetime import date; from machine_api_generator import build_payload_json; print(build_payload_json(date.today())[:500])"
```

There is no `local.settings.json` checked in (it would need real Azure
credentials to actually upload). For a local dry run, call
`machine_api_generator.build_payload_json()` directly as above - it has no
Azure dependency, only `generate_machine_api/__init__.py` needs the storage
SDK and a credential.

## Deployment

`az functionapp deployment source config-zip` (Oryx remote build) reported
success here but the Functions host never indexed the function - this
project's Function App has SCM basic-auth publishing credentials disabled by
default, which appears to break that path silently with no useful error.

What worked, and is Microsoft's recommended production method regardless:
build the dependencies for the target platform locally, zip the source
together with them, upload to blob storage, and point
`WEBSITE_RUN_FROM_PACKAGE` at a SAS URL for that blob.

```powershell
# from this azure_function/ directory
pip install --target .python_packages/lib/site-packages `
  --platform manylinux2014_x86_64 --python-version 3.11 `
  --implementation cp --abi cp311 --only-binary=:all: `
  -r requirements.txt

Compress-Archive -Path * -DestinationPath ..\fabric_function.zip -Force

$key = az storage account keys list --resource-group rg-qr-de-fabric-ui-demo `
  --account-name stfabricfnrun164561 --query "[0].value" -o tsv
az storage blob upload --account-name stfabricfnrun164561 --account-key $key `
  --container-name deploy --name fabric_function.zip --file ..\fabric_function.zip --overwrite

$expiry = (Get-Date).AddYears(1).ToString("yyyy-MM-ddTHH:mmZ")
$sas = az storage blob generate-sas --account-name stfabricfnrun164561 --account-key $key `
  --container-name deploy --name fabric_function.zip --permissions r --expiry $expiry -o tsv
$url = "https://stfabricfnrun164561.blob.core.windows.net/deploy/fabric_function.zip?$sas"

az functionapp config appsettings set --resource-group rg-qr-de-fabric-ui-demo `
  --name func-qr-de-fabric-gen-164561 --settings "WEBSITE_RUN_FROM_PACKAGE=$url"
az functionapp restart --resource-group rg-qr-de-fabric-ui-demo --name func-qr-de-fabric-gen-164561
```

`stfabricfnrun164561` is the Function's own runtime storage account (separate
from `stqrdefabricui164561`, the data lake), created alongside the Function
App. The `deploy` container and the dependency wheels are not checked into
this repository; `.python_packages/` regenerates from `requirements.txt`.
