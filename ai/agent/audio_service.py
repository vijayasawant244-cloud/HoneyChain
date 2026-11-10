
from pathlib import Path

import joblib
import numpy as np
import soundfile as sf
from scipy.fft import dct


BASE = Path(__file__).resolve().parent.parent
AUDIO_DIR = BASE / "data" / "UrBAN_Dataset" / "audio_dataset"
MODEL_PATH = AUDIO_DIR / "queen_status_model.pkl"

FEATURES = [
    f"mfcc_{i}" for i in range(1, 14)
] + ["spectral_centroid", "zero_crossing_rate"]


def hz_to_mel(hz):
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def mel_to_hz(mel):
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def extract_features(y, sr):
    n_fft = 2048
    hop = 512

    if y.ndim > 1:
        y = np.mean(y, axis=1)

    y = y.astype(np.float64)

    # Frame audio
    y = np.pad(y, (n_fft // 2, n_fft // 2))
    frames = np.lib.stride_tricks.sliding_window_view(
        y, n_fft
    )[::hop]

    window = np.hanning(n_fft + 1)[:-1]
    spectrum = np.fft.rfft(frames * window, axis=1)

    magnitude = np.abs(spectrum)
    power = magnitude ** 2

    # Mel filter bank
    n_mels = 128
    mel_points = np.linspace(
        hz_to_mel(0),
        hz_to_mel(sr / 2),
        n_mels + 2
    )
    hz_points = mel_to_hz(mel_points)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)

    filters = np.zeros((n_mels, len(freqs)))

    for i in range(n_mels):
        left, center, right = hz_points[i:i + 3]

        filters[i] = np.maximum(
            0,
            np.minimum(
                (freqs - left) / max(center - left, 1e-12),
                (right - freqs) / max(right - center, 1e-12)
            )
        )

        filters[i] *= 2.0 / max(right - left, 1e-12)

    mel_power = filters @ power.T
    mel_db = 10.0 * np.log10(np.maximum(mel_power, 1e-10))
    mel_db = np.maximum(mel_db, np.max(mel_db) - 80.0)

    # 13 MFCC features
    mfcc = dct(
        mel_db,
        type=2,
        axis=0,
        norm="ortho"
    )[:13]

    mfcc_means = np.mean(mfcc, axis=1)

    # Spectral centroid
    denominator = np.maximum(
        np.sum(magnitude, axis=1), 1e-10
    )
    centroid = np.sum(
        magnitude * freqs, axis=1
    ) / denominator

    # Zero crossing rate
    signs = np.sign(y)
    crossings = np.abs(np.diff(signs))

    zcr_frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(crossings, (1, 0)),
        n_fft
    )[::hop]

    zcr = np.mean(zcr_frames > 0, axis=1)

    values = {
        f"mfcc_{i + 1}": float(mfcc_means[i])
        for i in range(13)
    }

    values["spectral_centroid"] = float(np.mean(centroid))
    values["zero_crossing_rate"] = float(np.mean(zcr))

    return [[values[name] for name in FEATURES]]


def predict_queen_status(audio_path):
    audio_path = Path(audio_path)

    if not audio_path.is_file():
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Model file not found: {MODEL_PATH}"
        )

    y, sr = sf.read(audio_path)

    if y.size == 0:
        raise ValueError("Audio file is empty.")

    features = extract_features(y, sr)

    model = joblib.load(MODEL_PATH)

    prediction = model.predict(features)[0]
    probabilities = model.predict_proba(features)[0]

    return {
        "status": "success",
        "queen_status": str(prediction),
        "confidence": round(
            float(np.max(probabilities)), 4
        ),
        "probabilities": {
            str(label): round(float(prob), 4)
            for label, prob in zip(
                model.classes_, probabilities
            )
        }
    }
