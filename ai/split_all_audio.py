import soundfile as sf
from pathlib import Path

BASE = Path("data/UrBAN_Dataset/audio_dataset")
AUDIO_DIR = BASE / "extracted"
OUTPUT_DIR = BASE / "all_segments"

OUTPUT_DIR.mkdir(exist_ok=True)

total_segments = 0

for audio_file in AUDIO_DIR.glob("*.wav"):
    audio, sr = sf.read(audio_file)
    segment_length = 10 * sr

    for i, start in enumerate(range(0, len(audio), segment_length)):
        segment = audio[start:start + segment_length]

        if len(segment) == 0:
            continue

        output_file = OUTPUT_DIR / f"{audio_file.stem}_{i+1}.wav"
        sf.write(output_file, segment, sr)
        total_segments += 1

print("All audio segmentation complete!")
print("Total audio files:", len(list(AUDIO_DIR.glob("*.wav"))))
print("Total segments:", total_segments)