import soundfile as sf
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")
AUDIO_DIR = BASE / "extracted"
OUTPUT_DIR = BASE / "segments"

OUTPUT_DIR.mkdir(exist_ok=True)

audio_file = next(AUDIO_DIR.glob("*.wav"))

audio, sr = sf.read(audio_file)

segment_length = 10 * sr

for i, start in enumerate(range(0, len(audio), segment_length)):
    segment = audio[start:start + segment_length]

    if len(segment) == 0:
        continue

    output_file = OUTPUT_DIR / f"segment_{i+1}.wav"
    sf.write(output_file, segment, sr)

print("Audio segmentation complete!")
print("Segments created:", len(list(OUTPUT_DIR.glob("*.wav"))))
print("Saved in:", OUTPUT_DIR)