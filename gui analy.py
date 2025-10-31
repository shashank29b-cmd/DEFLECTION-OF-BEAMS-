# beam_predictor_pro.py
import tkinter as tk
from tkinter import ttk, messagebox
import joblib
import numpy as np
import math
from pathlib import Path

# -------------------------------------------------
#  CONFIG
# -------------------------------------------------
MODEL_FOLDER = "trained_models"

# -------------------------------------------------
#  RANGES – EXACTLY FROM YOUR PDF
# -------------------------------------------------
RANGES = {
    "L": [1.0, 5.0], "Load_N": [100.0, 1000.0], "E_Pa": [70e9, 200e9],
    "I_m4": [1e-11, 2e-3], "c_m": [0.025, 0.25],
    "b": [0.05, 0.3], "h": [0.05, 0.5], "d": [0.05, 0.3],
    "D": [0.1, 0.3], "d_inner": [0.05, 0.28],
    "b_f": [0.05, 0.2], "t_f": [0.005, 0.02],
    "h_web": [0.1, 0.4], "t_w": [0.005, 0.02]
}

RANGE_LABELS = {
    "L": "Beam Length (m)", "Load_N": "Applied Load (N)",
    "b": "Breadth (m)", "h": "Height (m)", "d": "Diameter (m)",
    "D": "Outer Dia (m)", "d_inner": "Inner Dia (m)",
    "b_f": "Flange Width (m)", "t_f": "Flange Thick (m)",
    "h_web": "Web Height (m)", "t_w": "Web Thick (m)"
}

# -------------------------------------------------
#  MATERIALS, SECTIONS, LOADINGS
# -------------------------------------------------
MATERIALS = {
    "Steel": {"E": 200e9}, "Aluminum": {"E": 70e9}, "Brass": {"E": 100e9},
    "Titanium": {"E": 110e9}, "CarbonFiber": {"E": 150e9}
}
SECTIONS = ["Rectangular", "Circular", "HollowCircular", "IBeam", "TBeam"]
LOADINGS = [
    "SS_PointCenter", "SS_UDL", "Cantilever_Point", "Cantilever_UDL",
    "SS_TwoPointLoads", "Cantilever_VaryingUDL", "SS_QuarterLoad",
    "SS_MidSpanMoment", "Cantilever_TipMoment", "SS_UniformMoment"
]

# -------------------------------------------------
#  MOMENT OF INERTIA (same as before)
# -------------------------------------------------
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
        I = (b_f * t_f**3 / 12) + (t_w * (h - 2*t_f)**3 / 12) + 2 * b_f * t_f * (h/2 - t_f/2)**2
        c = h / 2
    elif section == "TBeam":
        b_f, t_f, h, t_w = dims
        A1 = b_f * t_f
        A2 = t_w * (h - t_f)
        y1 = h - t_f/2
        y2 = (h - t_f)/2
        y_bar = (A1 * y1 + A2 * y2) / (A1 + A2)
        I1 = b_f * t_f**3 / 12 + A1 * (y1 - y_bar)**2
        I2 = t_w * (h - t_f)**3 / 12 + A2 * (y2 - y_bar)**2
        I = I1 + I2
        c = h - y_bar
    else:
        return None, None
    return I, c

# -------------------------------------------------
#  ANALYTICAL FORMULAS (Exact Physics)
# -------------------------------------------------
def analytical_calc(L, P, I, c, E, loading):
    if loading == "SS_PointCenter":
        M_max = P * L / 4
        sigma = M_max * c / I
        delta = P * L**3 / (48 * E * I)
    elif loading == "SS_UDL":
        w = P / L
        M_max = w * L**2 / 8
        sigma = M_max * c / I
        delta = 5 * w * L**4 / (384 * E * I)
    elif loading == "Cantilever_Point":
        M_max = P * L
        sigma = M_max * c / I
        delta = P * L**3 / (3 * E * I)
    elif loading == "Cantilever_UDL":
        w = P / L
        M_max = w * L**2 / 2
        sigma = M_max * c / I
        delta = w * L**4 / (8 * E * I)
    else:
        return None, None  # Not implemented
    return delta, sigma

# -------------------------------------------------
#  HELPERS
# -------------------------------------------------
def validate(name, val):
    if name not in RANGES: return True
    mn, mx = RANGES[name]
    return mn <= val <= mx

def fmt_range(key):
    if key not in RANGES: return ""
    mn, mx = RANGES[key]
    if key == "E_Pa":
        return f"{mn:.0f}×10⁹ – {mx:.0f}×10⁹"
    if key == "I_m4":
        return f"≈{mn:.0e} – {mx:.0e}"
    return f"{mn:.3f} – {mx:.3f}"

def rounded_rect(canvas, x1, y1, x2, y2, radius=12, **kwargs):
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, **kwargs, smooth=True)

# -------------------------------------------------
#  GUI
# -------------------------------------------------
class BeamPredictorPro:
    def __init__(self, root):
        self.root = root
        self.root.title("Beam Stress & Deflection Predictor Pro")
        self.root.geometry("1180x920")
        self.root.configure(bg="#f4f6f9")

        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Title.TLabel", font=("Helvetica", 16, "bold"), foreground="#2c3e50")
        style.configure("Treeview", background="white", fieldbackground="white", rowheight=22)
        style.map("Treeview", background=[('selected', '#3498db')])

        self.vars = {}
        self.entries = {}
        self.dim_frame = None
        self.range_labels = {}

        self.create_ui()

    def create_ui(self):
        ttk.Label(self.root, text="Beam Stress Prediction ML Model", style="Title.TLabel").pack(pady=(15,8))

        main = ttk.Frame(self.root)
        main.pack(fill="both", expand=True, padx=20, pady=10)

        # LEFT: INPUTS
        left = ttk.Frame(main)
        left.pack(side="left", fill="y", padx=(0,20))

        sel = ttk.LabelFrame(left, text="Configuration", padding=12)
        sel.pack(fill="x", pady=8)
        self.add_dropdown(sel, "Material:", list(MATERIALS.keys()), 0, self.update_model_status)
        self.add_dropdown(sel, "Section:", SECTIONS, 1, self.update_dimensions)
        self.add_dropdown(sel, "Loading Condition:", LOADINGS, 2, self.update_model_status)

        common = ttk.LabelFrame(left, text="Beam & Load", padding=12)
        common.pack(fill="x", pady=8)
        self.add_entry_with_range(common, "Length (m):", "L", 0)
        self.add_entry_with_range(common, "Load (N):", "Load_N", 1)

        self.dim_frame = ttk.LabelFrame(left, text="Cross-Section Dimensions", padding=12)
        self.dim_frame.pack(fill="x", pady=8)

        btns = ttk.Frame(left)
        btns.pack(pady=12)
        ttk.Button(btns, text="Calculate", command=self.calculate).pack(side="left", padx=5)
        ttk.Button(btns, text="Clear", command=self.clear_all).pack(side="left", padx=5)

        # RIGHT: RANGES + RESULTS
        right = ttk.Frame(main)
        right.pack(side="right", fill="both", expand=True)

        # Ranges Table
        tbl = ttk.LabelFrame(right, text="Input & Output Ranges", padding=10)
        tbl.pack(fill="both", expand=True, pady=(0,10))

        cols = ("Parameter", "Symbol / Unit", "Range", "Description")
        tree = ttk.Treeview(tbl, columns=cols, show="headings", height=16)
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, anchor="w", width=160 if c != "Description" else 280)
        tree.pack(fill="both", expand=True)

        pdf_rows = [
            ("Beam Length", "L (m)", "1 – 5", "Span of beam between supports or fixed end"),
            ("Applied Load", "P or w (N / N·m⁻¹)", "100 – 1000", "Point or distributed load magnitude"),
            ("Elastic Modulus", "E (Pa)", "70×10⁹ – 200×10⁹", "Varies by material (Aluminum to Steel)"),
            ("Moment of Inertia", "I (m⁴)", "≈1×10⁻¹¹ – 2×10⁻³", "Depends on cross-section geometry"),
            ("Neutral Axis Distance", "c (m)", "0.025 – 0.25", "Distance from neutral axis to outer fiber"),
            ("Breadth (Rectangular)", "b (m)", "0.05 – 0.3", "Base width of rectangular beam"),
            ("Height (Rectangular)", "h (m)", "0.05 – 0.5", "Depth/height of rectangular beam"),
            ("Diameter (Circular)", "d (m)", "0.05 – 0.3", "Diameter of solid circular beam"),
            ("Outer Diameter (Hollow)", "D (m)", "0.1 – 0.3", "Outer diameter of hollow circular beam"),
            ("Inner Diameter (Hollow)", "d (m)", "0.05 – 0.28", "Inner diameter (less than D)"),
            ("Flange Width (I/T Beam)", "b_f (m)", "0.05 – 0.2", "Width of flange portion"),
            ("Flange Thickness", "t_f (m)", "0.005 – 0.02", "Thickness of flange plate"),
            ("Web Height", "h (m)", "0.1 – 0.4", "Total height of I/T section"),
            ("Web Thickness", "t_w (m)", "0.005 – 0.02", "Thickness of web section"),
            ("Stress (Output)", "σ (Pa)", "≈1×10⁶ – 1×10⁹", "Predicted bending stress"),
            ("Deflection (Output)", "δ (m)", "≈1×10⁻⁶ – 1×10⁻²", "Predicted tip or midspan deflection")
        ]
        for r in pdf_rows:
            tree.insert("", "end", values=r)

        # Result Box
        self.result_frame = ttk.LabelFrame(right, text="Prediction vs Analytical", padding=15)
        self.result_frame.pack(fill="x", pady=8)
        self.result_canvas = tk.Canvas(self.result_frame, bg="white", highlightthickness=0, height=300)
        self.result_canvas.pack(fill="x", expand=True)

        self.status = ttk.Label(self.root, text="Select configuration...", foreground="#7f8c8d")
        self.status.pack(pady=5)

        self.update_dimensions()
        self.update_model_status()

    def add_dropdown(self, parent, label, values, row, cmd):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=4)
        var = tk.StringVar()
        combo = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=28)
        combo.grid(row=row, column=1, padx=5, pady=4)
        combo.bind("<<ComboboxSelected>>", lambda e: cmd())
        key = label.split(":")[0].strip().lower().replace(" ", "_")
        self.vars[key] = var

    def add_entry_with_range(self, parent, label, key, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=4)
        entry = ttk.Entry(parent, width=18)
        entry.grid(row=row, column=1, padx=5, pady=4)
        rng = ttk.Label(parent, text=fmt_range(key), foreground="#2980b9", font=("Helvetica", 9, "italic"))
        rng.grid(row=row, column=2, padx=12, pady=4)
        self.entries[key] = entry
        self.range_labels[key] = rng

    def update_dimensions(self):
        for w in self.dim_frame.winfo_children():
            w.destroy()
        self.entries = {k: v for k, v in self.entries.items() if k in ("L", "Load_N")}
        self.range_labels = {k: v for k, v in self.range_labels.items() if k in ("L", "Load_N")}

        sec = self.vars.get("section", tk.StringVar()).get()
        row = 0
        dim_map = {
            "Rectangular": [("b", "Breadth (m)"), ("h", "Height (m)")],
            "Circular": [("d", "Diameter (m)")],
            "HollowCircular": [("D", "Outer Dia (m)"), ("d_inner", "Inner Dia (m)")],
            "IBeam": [("b_f", "Flange Width (m)"), ("t_f", "Flange Thick (m)"),
                      ("h_web", "Web Height (m)"), ("t_w", "Web Thick (m)")],
            "TBeam": [("b_f", "Flange Width (m)"), ("t_f", "Flange Thick (m)"),
                      ("h_web", "Web Height (m)"), ("t_w", "Web Thick (m)")]
        }
        if sec in dim_map:
            for key, txt in dim_map[sec]:
                self.add_entry_with_range(self.dim_frame, txt + ":", key, row)
                row += 1

    def update_model_status(self):
        mat = self.vars.get("material", tk.StringVar()).get()
        sec = self.vars.get("section", tk.StringVar()).get()
        cond = self.vars.get("loading_condition", tk.StringVar()).get()
        if not all([mat, sec, cond]):
            self.status.config(text="Select all fields...", foreground="#7f8c8d")
            return
        base = f"beam_{mat}_{sec}_{cond}_AP"
        def_p = Path(MODEL_FOLDER) / f"{base}_deflection.pkl"
        str_p = Path(MODEL_FOLDER) / f"{base}_stress.pkl"
        if def_p.exists() and str_p.exists():
            self.status.config(text="Model ready", foreground="#27ae60")
        else:
            self.status.config(text="Model missing", foreground="#e74c3c")

    def get_model(self, kind):
        mat = self.vars["material"].get()
        sec = self.vars["section"].get()
        cond = self.vars["loading_condition"].get()
        base = f"beam_{mat}_{sec}_{cond}_AP"
        p = Path(MODEL_FOLDER) / f"{base}_{kind}.pkl"
        if not p.exists():
            raise FileNotFoundError(f"Model not found: {p.name}")
        return joblib.load(p)

    def calculate(self):
        try:
            L = float(self.entries["L"].get())
            P = float(self.entries["Load_N"].get())
            mat = self.vars["material"].get()
            sec = self.vars["section"].get()
            loading = self.vars["loading_condition"].get()
            E = MATERIALS[mat]["E"]

            if not validate("L", L): raise ValueError(f"Length must be in {fmt_range('L')}")
            if not validate("Load_N", P): raise ValueError(f"Load must be in {fmt_range('Load_N')}")

            dim_keys = {
                "Rectangular": ["b", "h"], "Circular": ["d"],
                "HollowCircular": ["D", "d_inner"],
                "IBeam": ["b_f", "t_f", "h_web", "t_w"],
                "TBeam": ["b_f", "t_f", "h_web", "t_w"]
            }[sec]

            dims = []
            for k in dim_keys:
                v = float(self.entries[k].get())
                if not validate(k, v):
                    raise ValueError(f"{RANGE_LABELS.get(k, k)} must be in {fmt_range(k)}")
                dims.append(v)

            I, c = moment_inertia(sec, dims)
            if I is None: raise ValueError("Invalid dimensions")

            # ML Prediction
            model_def = self.get_model("deflection")
            model_str = self.get_model("stress")
            X = np.array([[L, P, I, c, E]])
            ml_delta = model_def.predict(X)[0]
            ml_sigma = model_str.predict(X)[0]

            # Analytical (Exact)
            ana_delta, ana_sigma = analytical_calc(L, P, I, c, E, loading)
            if ana_delta is None:
                raise ValueError(f"Analytical formula not implemented for {loading}")

            # Draw Result
            self.result_canvas.delete("all")
            rounded_rect(self.result_canvas, 15, 15, 750, 280, radius=12, fill="#ffffff", outline="#bdc3c7", width=2)

            self.result_canvas.create_text(390, 35, text="PREDICTION vs ANALYTICAL", font=("Helvetica", 14, "bold"), fill="#2c3e50")

            y = 70
            self._line(30, y, f"Material: {mat} | Section: {sec} | Loading: {loading}", "#34495e"); y += 28
            self._line(30, y, f"L = {L:.3f} m | P = {P:.1f} N | I = {I:.3e} m⁴ | c = {c:.4f} m", "#8e44ad"); y += 35

            # Table header
            self.result_canvas.create_line(30, y, 720, y, fill="#bdc3c7")
            self._line(50, y+18, "DEFLECTION (δ)", "#27ae60", bold=True)
            self._line(300, y+18, "ML", "#3498db", bold=True)
            self._line(500, y+18, "Analytical", "#e67e22", bold=True); y += 40

            self._line(50, y, f"{ml_delta:.6e} m", "#3498db")
            self._line(300, y, f"{ana_delta:.6e} m", "#e67e22")
            self._line(500, y, f"Error: {abs(ml_delta - ana_delta)/ana_delta*100:.2f}%", "#c0392b"); y += 30

            self.result_canvas.create_line(30, y, 720, y, fill="#bdc3c7"); y += 20

            self._line(50, y, "BENDING STRESS (σ)", "#c0392b", bold=True); y += 25
            self._line(50, y, f"{ml_sigma:.2e} Pa", "#3498db")
            self._line(300, y, f"{ana_sigma:.2e} Pa", "#e67e22")
            self._line(500, y, f"Error: {abs(ml_sigma - ana_sigma)/ana_sigma*100:.2f}%", "#c0392b")

        except Exception as e:
            messagebox.showerror("Input Error", str(e))

    def _line(self, x, y, txt, col, bold=False, size=11):
        f = ("Helvetica", size, "bold") if bold else ("Helvetica", size)
        self.result_canvas.create_text(x, y, text=txt, font=f, fill=col, anchor="w")

    def clear_all(self):
        for e in self.entries.values():
            e.delete(0, tk.END)
        self.result_canvas.delete("all")
        self.status.config(text="Cleared.", foreground="#7f8c8d")

# -------------------------------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = BeamPredictorPro(root)
    root.mainloop()
