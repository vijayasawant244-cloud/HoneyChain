
import pandas as pd
import numpy as np
import joblib

from sklearn.model_selection import GroupShuffleSplit
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    recall_score
)

# Load data
df = pd.read_csv(
    "data/UrBAN_Dataset/audio_dataset/segment_features.csv"
)

df = df[df["queen_status"] != "unknown"].copy()

# Binary labels
df["binary_label"] = df["queen_status"].apply(
    lambda x: "queen absent"
    if x == "queen not present"
    else "queen present"
)

feature_columns = [
    col for col in df.columns
    if col.startswith("mfcc_")
    or col in ["spectral_centroid", "zero_crossing_rate"]
]

X = df[feature_columns]
y = df["binary_label"]
groups = df["audio_file"]

# First split: training pool and final test set
split1 = GroupShuffleSplit(
    n_splits=1, test_size=0.25, random_state=42
)

train_pool_idx, test_idx = next(
    split1.split(X, y, groups)
)

# Second split: training and validation recordings
X_pool = X.iloc[train_pool_idx]
y_pool = y.iloc[train_pool_idx]
groups_pool = groups.iloc[train_pool_idx]

split2 = GroupShuffleSplit(
    n_splits=1, test_size=0.25, random_state=21
)

train_idx, val_idx = next(
    split2.split(X_pool, y_pool, groups_pool)
)

X_train = X_pool.iloc[train_idx]
y_train = y_pool.iloc[train_idx]

X_val = X_pool.iloc[val_idx]
y_val = y_pool.iloc[val_idx]

X_test = X.iloc[test_idx]
y_test = y.iloc[test_idx]

print("Training recordings:", groups_pool.iloc[train_idx].nunique())
print("Validation recordings:", groups_pool.iloc[val_idx].nunique())
print("Testing recordings:", groups.iloc[test_idx].nunique())

print("\nTraining labels:\n", y_train.value_counts())
print("\nValidation labels:\n", y_val.value_counts())
print("\nTesting labels:\n", y_test.value_counts())

# Train model
model = RandomForestClassifier(
    n_estimators=300,
    class_weight="balanced_subsample",
    random_state=42
)

model.fit(X_train, y_train)

# Tune threshold on validation data
absent_index = list(model.classes_).index("queen absent")
val_probabilities = model.predict_proba(X_val)[:, absent_index]

print("\nValidation threshold results:")

best_threshold = 0.5
best_score = -1

for threshold in np.arange(0.1, 0.91, 0.05):
    val_predictions = np.where(
        val_probabilities >= threshold,
        "queen absent",
        "queen present"
    )

    absent_recall = recall_score(
        y_val,
        val_predictions,
        pos_label="queen absent",
        zero_division=0
    )

    print(
        f"Threshold: {threshold:.2f} | "
        f"Queen absent recall: {absent_recall:.2f}"
    )

    if absent_recall > best_score:
        best_score = absent_recall
        best_threshold = threshold

print("\nSelected threshold:", best_threshold)

# Evaluate once on untouched test data
test_probabilities = model.predict_proba(X_test)[:, absent_index]

test_predictions = np.where(
    test_probabilities >= best_threshold,
    "queen absent",
    "queen present"
)

print("\nTest Accuracy:", accuracy_score(y_test, test_predictions))

print("\nClassification Report:")
print(classification_report(
    y_test,
    test_predictions,
    zero_division=0
))

print("\nConfusion Matrix:")
print(confusion_matrix(
    y_test,
    test_predictions,
    labels=["queen absent", "queen present"]
))

# Save model and threshold
joblib.dump(
    {
        "model": model,
        "threshold": best_threshold,
        "features": feature_columns
    },
    "queen_segment_binary_model.pkl"
)

print("\nModel and threshold saved successfully!")
