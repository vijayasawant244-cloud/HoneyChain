import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix
import joblib

BASE = Path("data/UrBAN_Dataset/audio_dataset")

df = pd.read_csv(BASE / "binary_training_data.csv")

features = [
    c for c in df.columns if c.startswith("mfcc_")
] + ["spectral_centroid", "zero_crossing_rate"]

X = df[features]
y = df["queen_status_binary"]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, random_state=42, stratify=y
)

model = RandomForestClassifier(
    n_estimators=100,
    class_weight="balanced",
    random_state=42
)

model.fit(X_train, y_train)
predictions = model.predict(X_test)

print("Accuracy:", accuracy_score(y_test, predictions))
print("\n", classification_report(y_test, predictions, zero_division=0))
print("Confusion Matrix:\n", confusion_matrix(y_test, predictions))

joblib.dump(model, BASE / "queen_binary_model.pkl")
print("\nBinary model saved!")