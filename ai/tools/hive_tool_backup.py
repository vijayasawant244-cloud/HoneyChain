import csv
from pathlib import Path

# Preserve access to the existing Random Forest prediction function.
# This tool does NOT modify or use it for the 27.5°C rule.
from ai.model_service import predict_hive


HIVE_DATA_FILE = (
    Path(__file__).resolve().parents[2]
    / "simulator"
    / "hive_data.csv"
)

NON_IDEAL_GAIN = 171
IDEAL_GAIN = 322


def check_hive_health(hive_id: str) -> dict:
    if not HIVE_DATA_FILE.exists():
        raise FileNotFoundError(
            f"Hive data CSV not found: {HIVE_DATA_FILE}"
        )

    matching_readings = []

    with open(HIVE_DATA_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["hive_id"] == hive_id:
                matching_readings.append(row)

    if not matching_readings:
        raise ValueError(f"No readings found for hive_id: {hive_id}")

    # Find the latest reading using its timestamp.
    latest_reading = max(
        matching_readings,
        key=lambda row: row["timestamp"]
    )

    temp = float(latest_reading["temperature"])

    # Existing threshold logic — unchanged.
    if temp < 27.5:
        condition = "non_ideal"
        honey_gain = NON_IDEAL_GAIN
    else:
        condition = "ideal"
        honey_gain = IDEAL_GAIN

    return {
        "condition": condition,
        "temp": temp,
        "recommendation_id": None
    }