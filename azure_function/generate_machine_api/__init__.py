"""Timer-triggered generator for the Fabric project's own QR machine-API source.

Writes one day's machine_api_response.json straight to this project's own
ADLS Gen2 lake (no ADF, no shared storage) at:

    <container>/raw/machine_api/<UTC-timestamp>/machine_api_response.json

The OneLake shortcut in the Fabric lakehouse points at
<container>/raw/machine_api and reads whichever timestamped folder is under
it via a wildcard, so no separate landing/raw copy stage is needed here.
"""

import logging
import os
from datetime import datetime, timezone

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient

from machine_api_generator import build_payload_json


def main(timer: func.TimerRequest) -> None:
    account_name = os.environ["STORAGE_ACCOUNT_NAME"]
    container_name = os.environ.get("STORAGE_CONTAINER", "datalake")
    line_id = os.environ.get("GENERATOR_LINE_ID", "line-01")
    machine_id = os.environ.get("GENERATOR_MACHINE_ID", "M01")
    product_id = os.environ.get("GENERATOR_PRODUCT_ID", "SKU-COLA-330")
    product_name = os.environ.get("GENERATOR_PRODUCT_NAME", "Cola Can 330ml")
    planned_speed_cpm = float(os.environ.get("GENERATOR_PLANNED_SPEED_CPM", "84"))
    events_per_hour = int(os.environ.get("GENERATOR_EVENTS_PER_HOUR", "120"))

    run_time = datetime.now(timezone.utc)
    business_date = run_time.date()

    payload_json = build_payload_json(
        business_date,
        line_id=line_id,
        machine_id=machine_id,
        product_id=product_id,
        product_name=product_name,
        planned_speed_cpm=planned_speed_cpm,
        events_per_hour=events_per_hour,
    )

    timestamp = run_time.strftime("%Y%m%dT%H%M%SZ")
    file_path = f"raw/machine_api/{timestamp}/machine_api_response.json"

    credential = DefaultAzureCredential()
    service_client = DataLakeServiceClient(
        account_url=f"https://{account_name}.dfs.core.windows.net",
        credential=credential,
    )
    file_client = service_client.get_file_system_client(container_name).get_file_client(file_path)
    data = payload_json.encode("utf-8")
    file_client.upload_data(data, overwrite=True, length=len(data))

    logging.info(
        "generate_machine_api: wrote %s/%s/%s (%d bytes, business_date=%s)",
        account_name,
        container_name,
        file_path,
        len(data),
        business_date.isoformat(),
    )

    if timer.past_due:
        logging.warning("generate_machine_api: timer trigger fired past due")
