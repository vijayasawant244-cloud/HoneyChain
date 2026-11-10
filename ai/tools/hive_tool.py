import csv
from pathlib import Path
from datetime import datetime

HIVE_DATA_FILE = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "UrBAN_Dataset"
    / "hive_data_2021_merged.csv"
)


def check_hive_health(hive_id: str) -> dict:
    if not HIVE_DATA_FILE.exists():
        raise FileNotFoundError(
            f"Hive dataset not found: {HIVE_DATA_FILE}"
        )

    matching_readings = []

    with open(HIVE_DATA_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row.get("Tag number", "").strip() == str(hive_id).strip():
                matching_readings.append(row)

    if not matching_readings:
        raise ValueError(f"No readings found for hive ID: {hive_id}")

    latest = max(
        matching_readings,
        key=lambda row: row.get("Date", "")
    )

    temp_value = latest.get("avg_temperature", "").strip()
    humidity_value = latest.get("avg_humidity", "").strip()
    queen_status = latest.get("Queen status", "").strip()

    temperature = float(temp_value) if temp_value else None
    humidity = float(humidity_value) if humidity_value else None

    return {
        "hive_id": str(hive_id),
        "date": latest.get("Date"),
        "temp": temperature,
        "humidity": humidity,
        "queen_status": queen_status or "Unknown",
        "condition": (
            "ideal" if temperature is not None and temperature >= 27.5
            else "non_ideal" if temperature is not None
            else "unknown"
        ),
        "recommendation_id": None,
        "data_source": "UrBAN dataset",
        "note": "Temperature condition uses a simple 27.5°C rule, not a diagnosis."
    }