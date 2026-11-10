import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
import joblib
from sklearn.metrics import confusion_matrix

BASE = Path("data/UrBAN_Dataset/audio_dataset")

df = pd.read_csv(BASE / "training_data.csv")

feature_cols = [
    col for col in df.columns
    if col.startswith("mfcc_")
] + ["spectral_centroid", "zero_crossing_rate"]

X = df[feature_cols]
y = df["queen_status"]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, random_state=42, stratify=y
)

model = RandomForestClassifier(
    n_estimators=100,
    random_state=42,
    class_weight="balanced"
)

model.fit(X_train, y_train)

predictions = model.predict(X_test)

print("Accuracy:", accuracy_score(y_test, predictions))
print("\nClassification Report:")
print(classification_report(y_test, predictions, zero_division=0))

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, predictions, labels=model.classes_))
print("\nClass order:", model.classes_)

joblib.dump(model, BASE / "queen_status_model.pkl")

print("\nModel saved successfully!")