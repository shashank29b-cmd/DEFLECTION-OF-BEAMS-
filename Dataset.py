import numpy as np
import pandas as pd
import math
import os

# Output folder
output_folder = "beam_datasets_AP"
os.makedirs(output_folder, exist_ok=True)

# Material properties
materials = {
    "Steel": {"E": 200e9, "yield_strength": 250e6},
    "Aluminum": {"E": 70e9, "yield_strength": 150e6},
    "Brass": {"E": 100e9, "yield_strength": 200e6},
    "Titanium": {"E": 110e9, "yield_strength": 300e6},
    "CarbonFiber": {"E": 150e9, "yield_strength": 500e6}
}

# Cross-sections
sections = ["Rectangular", "Circular", "HollowCircular", "IBeam", "TBeam"]

# Loading conditions
loading_conditions = [
    "SS_PointCenter", "SS_UDL", "Cantilever_Point", "Cantilever_UDL",
    "SS_TwoPointLoads", "Cantilever_VaryingUDL", "SS_QuarterLoad",
    "SS_MidSpanMoment", "Cantilever_TipMoment", "SS_UniformMoment"
]

# Moment of inertia and neutral axis
def moment_inertia(section, dims):
    if section == "Rectangular":
        b, h = dims
        I = b * h**3 / 12
        c = h / 2
    elif section == "Circular":
        d, = dims
        I = math.pi * d**4 / 64
        c = d / 2
    elif section == "HollowCircular":
        D, d = dims
        I = math.pi * (D**4 - d**4) / 64
        c = D / 2
    elif section == "IBeam":
        b_f, t_f, h, t_w = dims
        I = 2 * (b_f * t_f**3 / 12) + (t_w * (h - 2*t_f)**3 / 12)
        c = h / 2
    elif section == "TBeam":
        b_f, t_f, h, t_w = dims
        I = (b_f * t_f**3 / 12) + (t_w * (h - t_f)**3 / 12)
        c = h / 2
    else:
        I, c = None, None
    return I, c

# Beam stress & deflection formulas
def calc_beam(E, L, I, c, load, cond):
    if cond == "SS_PointCenter":
        M = load * L / 4
        δ = load * L**3 / (48 * E * I)
    elif cond == "SS_UDL":
        M = load * L**2 / 8
        δ = 5 * load * L**4 / (384 * E * I)
    elif cond == "Cantilever_Point":
        M = load * L
        δ = load * L**3 / (3 * E * I)
    elif cond == "Cantilever_UDL":
        M = load * L**2 / 2
        δ = load * L**4 / (8 * E * I)
    else:
        # Generic fallback
        M = load * L / 5
        δ = load * L**3 / (60 * E * I)
    σ = M * c / I
    return σ, δ

# Generate datasets using arithmetic progression (AP)
for material, props in materials.items():
    for section in sections:
        for cond in loading_conditions:
            rows = []

            # Use evenly spaced values instead of random
            L_values = np.linspace(1, 5, 25)       # 1 m to 5 m (25 steps)
            load_values = np.linspace(100, 1000, 20)  # 100 N to 1000 N (20 steps)

            for L in L_values:
                for load in load_values:

                    # Dimension sets in arithmetic progression
                    if section == "Rectangular":
                        b_values = np.linspace(0.05, 0.3, 10)
                        h_values = np.linspace(0.05, 0.5, 10)
                        for b, h in zip(b_values, h_values):
                            I, c = moment_inertia(section, [b, h])
                            σ, δ = calc_beam(props["E"], L, I, c, load, cond)
                            rows.append([material, section, cond, L, load, I, c, props["E"], σ, δ])

                    elif section == "Circular":
                        d_values = np.linspace(0.05, 0.3, 15)
                        for d in d_values:
                            I, c = moment_inertia(section, [d])
                            σ, δ = calc_beam(props["E"], L, I, c, load, cond)
                            rows.append([material, section, cond, L, load, I, c, props["E"], σ, δ])

                    elif section == "HollowCircular":
                        D_values = np.linspace(0.1, 0.3, 8)
                        d_values = np.linspace(0.05, 0.28, 8)
                        for D, d in zip(D_values, d_values):
                            if d >= D:
                                continue
                            I, c = moment_inertia(section, [D, d])
                            σ, δ = calc_beam(props["E"], L, I, c, load, cond)
                            rows.append([material, section, cond, L, load, I, c, props["E"], σ, δ])

                    elif section in ["IBeam", "TBeam"]:
                        b_f_values = np.linspace(0.05, 0.2, 6)
                        t_f_values = np.linspace(0.005, 0.02, 6)
                        h_values = np.linspace(0.1, 0.4, 6)
                        t_w_values = np.linspace(0.005, 0.02, 6)
                        for b_f, t_f, h, t_w in zip(b_f_values, t_f_values, h_values, t_w_values):
                            I, c = moment_inertia(section, [b_f, t_f, h, t_w])
                            σ, δ = calc_beam(props["E"], L, I, c, load, cond)
                            rows.append([material, section, cond, L, load, I, c, props["E"], σ, δ])

            # Save each combination as a CSV
            df = pd.DataFrame(rows, columns=[
                "Material", "Section", "Condition", "Length_m", "Load_N",
                "I_m4", "c_m", "E_Pa", "Stress_Pa", "Deflection_m"
            ])
            file_name = f"beam_{material}_{section}_{cond}_AP.csv"
            df.to_csv(os.path.join(output_folder, file_name), index=False)
            print(f"✅ Saved: {file_name} | Rows: {len(df)}")
