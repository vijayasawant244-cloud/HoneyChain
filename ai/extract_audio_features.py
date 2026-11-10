import pandas as pd
import librosa
import numpy as np
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")
AUDIO_DIR = BASE / "extracted"

labels = pd.read_csv(BASE / "audio_labels.csv")

features = []

for _, row in labels.iterrows():
    audio_path = AUDIO_DIR / row["audio_file"]

    y, sr = librosa.load(audio_path, sr=None, mono=True)

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)
    zcr = librosa.feature.zero_crossing_rate(y)

    features.append({
        "audio_file": row["audio_file"],
        "queen_status": row["user_obs_status_queen"],
        **{
            f"mfcc_{i+1}": float(np.mean(mfcc[i]))
            for i in range(13)
        },
        "spectral_centroid": float(np.mean(centroid)),
        "zero_crossing_rate": float(np.mean(zcr)),
    })

output = pd.DataFrame(features)
output.to_csv(BASE / "audio_features.csv", index=False)

print("Feature extraction complete!")
print("Total recordings:", len(output))
print("Saved:", BASE / "audio_features.csv")