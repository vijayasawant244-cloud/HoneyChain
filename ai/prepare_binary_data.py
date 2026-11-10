import pandas as pd
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")

df = pd.read_csv(BASE / "audio_features.csv")

df["queen_status"] = df["queen_status"].str.strip().str.lower()

df = df[df["queen_status"] != "unknown"].copy()

df["queen_status_binary"] = df["queen_status"].apply(
    lambda x: "queen absent" if x == "queen not present"
    else "queen present"
)

df.to_csv(BASE / "binary_training_data.csv", index=False)

print("Binary dataset prepared!")
print(df["queen_status_binary"].value_counts())