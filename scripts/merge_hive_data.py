import pandas as pd
from pathlib import Path

DATA_DIR = Path("data/UrBAN_Dataset")

# Load cleaned sensor data and inspections
sensor = pd.read_csv(DATA_DIR / "sensor_2021_cleaned.csv")
inspections = pd.read_csv(DATA_DIR / "inspections_2021.csv")

# Convert dates into datetime format
sensor["Date"] = pd.to_datetime(sensor["Date"], utc=True)
inspections["Date"] = pd.to_datetime(inspections["Date"])

# Extract calendar date for matching
sensor["Day"] = sensor["Date"].dt.date
inspections["Day"] = inspections["Date"].dt.date

# Merge using hive ID and calendar date
merged = pd.merge(
    inspections,
    sensor.groupby(["Tag number", "Day"]).agg(
        avg_temperature=("temperature", "mean"),
        avg_humidity=("humidity", "mean"),
        sensor_readings=("temperature", "count")
    ).reset_index(),
    on=["Tag number", "Day"],
    how="left"
)

# Save merged dataset
output = DATA_DIR / "hive_data_2021_merged.csv"
merged.to_csv(output, index=False)

print("Inspection records:", len(inspections))
print("Records with sensor data:", merged["avg_temperature"].notna().sum())
print("Records without sensor data:", merged["avg_temperature"].isna().sum())
print("Saved:", output)