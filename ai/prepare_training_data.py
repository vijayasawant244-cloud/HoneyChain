import pandas as pd
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")

df = pd.read_csv(BASE / "audio_features.csv")

df["queen_status"] = df["queen_status"].str.strip()

df = df[df["queen_status"].str.lower() != "unknown"].copy()

df.to_csv(BASE / "training_data.csv", index=False)

print("Training data prepared!")
print("Total labelled recordings:", len(df))
print(df["queen_status"].value_counts())