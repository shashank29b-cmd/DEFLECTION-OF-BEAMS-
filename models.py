# --------------------------------------------------------------
#  BEAM MODEL TRAINER – MATCHES YOUR NEW FILENAMES
#  Files: beam_Steel_Rectangular_SS_PointCenter_AP.csv
# --------------------------------------------------------------

import os
import pandas as pd
import numpy as np
import joblib
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline

# ---------------------- CONFIGURATION -------------------------
DATA_FOLDER      = "beam_datasets_AP"      # <-- your generated folder
MODEL_FOLDER     = "trained_models"
RESULTS_FILE     = "model_accuracy_summary_AP.csv"

os.makedirs(MODEL_FOLDER, exist_ok=True)

# ---------------------- HELPERS -------------------------------
def parse_filename(fname: str):
    """
    Expected: beam_{material}_{section}_{condition}_AP.csv
    Returns: material, section, condition
    """
    base = Path(fname).stem
    if not base.endswith("_AP"):
        raise ValueError(f"Filename {fname} does not end with '_AP'")
    
    name_part = base[:-3]  # remove "_AP"
    parts = name_part.split("_")
    if len(parts) < 4 or parts[0] != "beam":
        raise ValueError(f"Invalid format: {fname}")
    
    material = parts[1]
    section = parts[2]
    condition = "_".join(parts[3:])  # may have multiple underscores
    return material, section, condition

def build_candidate_pipelines(degree=3):
    """Return list of (name, pipeline) to try."""
    pipelines = []

    # 1. Polynomial + Linear
    pipelines.append(('PolyLin', Pipeline([
        ('poly', PolynomialFeatures(degree=degree, include_bias=False)),
        ('scaler', StandardScaler()),
        ('lin', LinearRegression())
    ])))

    # 2. Polynomial + Ridge
    pipelines.append(('PolyRidge', Pipeline([
        ('poly', PolynomialFeatures(degree=degree, include_bias=False)),
        ('scaler', StandardScaler()),
        ('ridge', Ridge(alpha=1.0))
    ])))

    # 3. Random Forest
    pipelines.append(('RandomForest', Pipeline([
        ('scaler', StandardScaler()),
        ('rf', RandomForestRegressor(
            n_estimators=300,
            max_depth=None,
            random_state=42,
            n_jobs=-1
        ))
    ])))

    return pipelines

def train_best_model(X, y, test_size=0.2, random_state=42):
    X_tr, X_val, y_tr, y_val = train_test_split(X, y, test_size=test_size, random_state=random_state)
    
    best_r2 = -np.inf
    best_name = None
    best_pipe = None

    for name, pipe in build_candidate_pipelines():
        pipe.fit(X_tr, y_tr)
        pred = pipe.predict(X_val)
        r2 = r2_score(y_val, pred)
        if r2 > best_r2:
            best_r2 = r2
            best_name = name
            best_pipe = pipe

    # Refit on full training data
    X_full = pd.concat([X_tr, X_val])
    y_full = pd.concat([y_tr, y_val])
    best_pipe.fit(X_full, y_full)

    return best_pipe, best_name, best_r2

# ---------------------- MAIN LOOP -----------------------------
summary = []

data_path = Path(DATA_FOLDER)
csv_files = list(data_path.glob("beam_*_AP.csv"))

if not csv_files:
    raise FileNotFoundError(f"No files matching 'beam_*_AP.csv' found in {DATA_FOLDER}")

print(f"Found {len(csv_files)} dataset(s). Starting training...\n")

for csv_path in csv_files:
    try:
        material, section, condition = parse_filename(csv_path.name)
    except Exception as e:
        print(f"Skipping {csv_path.name}: {e}")
        continue

    # Load data
    df = pd.read_csv(csv_path)
    df = df.select_dtypes(include=[np.number]).dropna()

    required = {"Deflection_m", "Stress_Pa"}
    if not required.issubset(df.columns):
        missing = required - set(df.columns)
        print(f"Skipping {csv_path.name}: missing columns {missing}")
        continue

    # Features: everything except targets
    feature_cols = [c for c in df.columns if c not in required]
    X = df[feature_cols]

    # --- Deflection Model ---
    y_def = df["Deflection_m"]
    model_def, algo_def, r2_def = train_best_model(X, y_def)

    # --- Stress Model ---
    y_str = df["Stress_Pa"]
    model_str, algo_str, r2_str = train_best_model(X, y_str)

    # --- Save Models ---
    base_name = csv_path.stem  # includes _AP
    joblib.dump(model_def, f"{MODEL_FOLDER}/{base_name}_deflection.pkl")
    joblib.dump(model_str, f"{MODEL_FOLDER}/{base_name}_stress.pkl")

    # --- Record Summary ---
    summary.append({
        "File"              : csv_path.name,
        "Material"          : material,
        "Section"           : section,
        "LoadingCondition"  : condition,
        "Deflection_Algo"   : algo_def,
        "Deflection_R2"     : round(r2_def, 5),
        "Stress_Algo"       : algo_str,
        "Stress_R2"         : round(r2_str, 5)
    })

    print(f"Trained {csv_path.name}")
    print(f"   Deflection → {algo_def}  | R² = {r2_def:.5f}")
    print(f"   Stress     → {algo_str}  | R² = {r2_str:.5f}\n")

# ---------------------- SAVE SUMMARY -------------------------
summary_df = pd.DataFrame(summary)
summary_df.to_csv(RESULTS_FILE, index=False)

print(f"\nAll done! {len(summary)} model pairs trained.")
print(f"Summary saved → {RESULTS_FILE}")
print(summary_df[['File', 'Deflection_Algo', 'Deflection_R2', 'Stress_Algo', 'Stress_R2']])
