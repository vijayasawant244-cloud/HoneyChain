
import pandas as pd
import librosa
import numpy as np
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")
SEGMENT_DIR = BASE / "all_segments"

labels = pd.read_csv(BASE / "audio_labels.csv")

label_map = dict(
    zip(labels["audio_file"], labels["user_obs_status_queen"])
)

features = []

total_files = 0
skipped_files = 0

for audio_path in SEGMENT_DIR.glob("*.wav"):

    total_files += 1

    try:
        original_name = (
            audio_path.stem.rsplit("_", 1)[0] + ".wav"
        )

        # Load audio
        y, sr = librosa.load(
            audio_path,
            sr=None,
            mono=True
        )

        # Skip audio shorter than 5 seconds
        if len(y) < sr * 5:
            skipped_files += 1
            continue

        # Skip silent or empty audio
        if len(y) == 0 or np.max(np.abs(y)) < 1e-6:
            skipped_files += 1
            continue

        # Extract MFCC features
        mfcc = librosa.feature.mfcc(
            y=y,
            sr=sr,
            n_mfcc=13
        )

        # Spectral centroid
        centroid = librosa.feature.spectral_centroid(
            y=y,
            sr=sr
        )

        # Zero crossing rate
        zcr = librosa.feature.zero_crossing_rate(y)

        features.append({
            "segment_file": audio_path.name,
            "audio_file": original_name,
            "queen_status": label_map.get(
                original_name, "unknown"
            ),
            **{
                f"mfcc_{i+1}": float(np.mean(mfcc[i]))
                for i in range(13)
            },
            "spectral_centroid": float(np.mean(centroid)),
            "zero_crossing_rate": float(np.mean(zcr)),
        })

    except Exception as e:
        skipped_files += 1
        print(f"Skipped {audio_path.name}: {e}")

# Save extracted features
df = pd.DataFrame(features)

output_path = BASE / "segment_features.csv"
df.to_csv(output_path, index=False)

print("\nSegment feature extraction complete!")
print("Total files:", total_files)
print("Valid segments:", len(df))
print("Skipped files:", skipped_files)
print("Saved:", output_path)
