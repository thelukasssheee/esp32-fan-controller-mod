"""Generates the documentation images in images/.

Run (from the project root):  uv run --no-project --with matplotlib --with pillow python images/make_images.py
Board render (only if needed again):
  kicad-cli pcb render --side top --width 2400 --height 1600 --quality high \
    -o images/board-render.png hardware/kicad/esp32-fan-controller_mod2mm_2oz.kicad_pcb
  (fan connectors: in a copy, replace the Molex KK model with Connector.3dshapes/FanPinHeader_1x04_P2.54mm_Vertical.step)
"""
import csv, os, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch, Polygon
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "measurements")
OUT = HERE
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 160, "savefig.bbox": "tight", "savefig.pad_inches": 0.15})

C = dict(blau="#2563eb", rot="#dc2626", gruen="#16a34a", lila="#9333ea", orange="#ea580c",
         gelb="#ca8a04", grau="#6b7280", tuerkis="#0891b2", pink="#db2777", dunkel="#1f2937")

def save(fig, name):
    fig.savefig(os.path.join(OUT, name))
    plt.close(fig)
    print("  ", name)

# ---------------------------------------------------------------------------
# 1. Board views
# ---------------------------------------------------------------------------
# Render: 10 px/mm, x_px = 566 + 10·x_mm, y_px = 10·y_mm − 168 (derived from pad positions)
PX0, PY0, S = 566, -168, 10.0
BX = (19.9, 104.6)    # board outline in mm (from the render)
BY = (17.8, 172.3)

def mm2px(x, y):
    return PX0 + S * x, PY0 + S * y

TERM = {"J1": 30.0, "J8": 48.0, "J9": 65.0, "J10": 82.0, "J11": 99.0}   # pin 1 (right) in mm
FAN = {"J3": 30.0, "J4": 46.0, "J5": 62.0, "J6": 78.0}
FUSE = {"J3": "F1", "J4": "F2", "J5": "F3", "J6": "F4"}
FUSE_C = {"F1": (39.6, 130.6), "F2": (55.6, 130.6), "F3": (71.6, 130.6), "F4": (87.6, 130.6)}
K = {"J3": "K1", "J4": "K2", "J5": "K3", "J6": "K4"}
GPIO = {"J3": "PWM 32 · Tach 35", "J4": "PWM 33 · Tach 34", "J5": "PWM 25 · Tach 39",
        "J6": "PWM 26 · Tach 36"}

def term_box(j):
    p1 = TERM[j]
    n = 2 if j == "J1" else 3
    return (p1 - 5.08 * (n - 1) - 3.2, p1 + 3.2, 20.2, 30.6)

def fan_box(j):
    x = FAN[j]
    return (x - 3.3, x + 3.3, 141.2, 152.2)

def board(name, title, fans, sensors, extra_note, fname, f5, f5_rec):
    img = Image.open(os.path.join(HERE, "board-render.png")).convert("RGB")
    x0, y0 = mm2px(BX[0], BY[0]); x1, y1 = mm2px(BX[1], BY[1])
    crop = np.asarray(img.crop((int(x0), int(y0), int(x1), int(y1)))).astype(float) / 255
    ext = (BX[0], BX[1], BY[1], BY[0])
    dim = crop * 0.42 + 0.58 * np.array([0.93, 0.93, 0.93])

    fig, ax = plt.subplots(figsize=(10.5, 13.2))
    ax.imshow(dim, extent=ext, interpolation="lanczos")

    def spot(box, col, lw=2.4):
        a, b, c, d = box
        sub = crop[int((c - BY[0]) * S):int((d - BY[0]) * S), int((a - BX[0]) * S):int((b - BX[0]) * S)]
        ax.imshow(sub, extent=(a, b, d, c), interpolation="lanczos", zorder=3)
        ax.add_patch(Rectangle((a, c), b - a, d - c, fill=False, ec=col, lw=lw, zorder=4))

    def spot_fuse(f, col):
        cx, cy = FUSE_C[f]
        h, w = 11.8, 3.4   # half length / half width along −45°
        u = np.array([0.7071, -0.7071]); v = np.array([0.7071, 0.7071])
        pts = [np.array([cx, cy]) + sa * h * u + sb * w * v for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        a, b = min(p[0] for p in pts), max(p[0] for p in pts)
        c, d = min(p[1] for p in pts), max(p[1] for p in pts)
        sub = crop[int((c - BY[0]) * S):int((d - BY[0]) * S), int((a - BX[0]) * S):int((b - BX[0]) * S)]
        im = ax.imshow(sub, extent=(a, b, d, c), interpolation="lanczos", zorder=3)
        poly = Polygon(pts, closed=True, fill=False, ec=col, lw=2.0, zorder=4)
        ax.add_patch(poly)
        im.set_clip_path(poly)

    # 12 V input + F5
    spot(term_box("J1"), C["rot"])
    spot((24.0, 46.0, 31.3, 37.6), C["rot"], 1.6)
    ax.text(27.5, 16.4, "J1\n12 V\ninput", ha="center", va="bottom", fontsize=8.6, fontweight="bold",
            color=C["rot"], linespacing=1.15)
    ax.text(24.92, 19.9, "GND", ha="center", va="bottom", fontsize=6.8, color=C["dunkel"])
    ax.text(30.0, 19.9, "+12V", ha="center", va="bottom", fontsize=6.8, color=C["dunkel"])
    ax.annotate(f"F5 input\nfitted {f5}\nrec. ≥ {f5_rec}", xy=(24.0, 34.5), xytext=(4, 40), va="center", fontsize=8.5, color=C["rot"],
                ha="right", arrowprops=dict(arrowstyle="-", color=C["rot"], lw=1))

    # Probe terminals
    for j, (lbl, col) in sensors.items():
        spot(term_box(j), col)
        p1 = TERM[j]
        ax.text(p1 - 5.08, 16.4, f"{j}\n{lbl}", ha="center", va="bottom", fontsize=8.4,
                fontweight="bold", color=col, linespacing=1.15)
        for k, t in enumerate(["GND", "DQ", "3V3"]):
            ax.text(p1 - 5.08 * k, 19.9, t, ha="center", va="bottom", fontsize=6.8, color=C["dunkel"])

    # Fan channels
    for j, (lbl, col, (fit, rec, ok)) in fans.items():
        spot(fan_box(j), col)
        spot_fuse(FUSE[j], col)
        x = FAN[j]
        ax.text(x, 174.0, f"{j} · {K[j]}", ha="center", va="top", fontsize=9, fontweight="bold", color=col)
        lines = [(t, C["dunkel"], "normal") for t in lbl.split("\n")]
        lines += [(f"{FUSE[j]}: {fit}", C["dunkel"] if ok else C["rot"], "bold"),
                  (f"rec. ≥{rec}", C["gruen"] if ok else C["rot"], "normal")]
        lines += [(t, C["grau"], "normal") for t in GPIO[j].split(" · ")]
        for k, (t, c, w) in enumerate(lines):
            ax.text(x, 177.8 + 2.25 * k, t, ha="center", va="top", fontsize=7.0, color=c, fontweight=w)
        cx, cy = FUSE_C[FUSE[j]]
        ax.text(cx + 6.5, cy - 7.5, FUSE[j], fontsize=8, fontweight="bold", color=col, zorder=5,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=col, lw=0.8))

    # Fan connector pinout (left of the first connector used)
    jl = min(fans, key=lambda j: FAN[j])
    xl = FAN[jl] - 3.6
    for pin, t in zip([1, 2, 3, 4], ["1 GND", "2 +12 V", "3 Tach", "4 PWM"]):
        y = 151.0 - 2.54 * (pin - 1)
        ax.annotate(t, xy=(xl, y), xytext=(BX[0] - 1.5, 147.2 - (pin - 2.5) * 3.4), fontsize=7.6,
                    ha="right", va="center", color=C["dunkel"],
                    arrowprops=dict(arrowstyle="-", color=C["grau"], lw=0.7))
    ax.text(BX[0] - 1.5, 139.6, "Fan connector\n(all the same)", ha="right", va="bottom", fontsize=7.8,
            fontweight="bold", color=C["dunkel"])

    # Controls
    spot((75.6, 84.6, 86.6, 97.2), C["dunkel"], 1.8)
    ax.annotate("SW1 button\nshort: automatic on/off\n≥ 3 s: restart", xy=(84.6, 91.3), xytext=(108, 86),
                fontsize=8, va="center", arrowprops=dict(arrowstyle="-", color=C["dunkel"], lw=0.9))
    spot((88.6, 93.2, 101.8, 106.2), C["gelb"], 1.8)
    ax.annotate("D3 yellow LED (status)\non = automatic · off = manual\nblinking = fault", xy=(93.2, 104),
                xytext=(108, 102), fontsize=8, va="center",
                arrowprops=dict(arrowstyle="-", color=C["gelb"], lw=0.9))
    ax.annotate("D2 power (5 V)", xy=(93.2, 112), xytext=(108, 113), fontsize=8, va="center",
                color=C["grau"], arrowprops=dict(arrowstyle="-", color=C["grau"], lw=0.8))
    ax.annotate("ESP32-DevKitC\nUSB port at the bottom edge\n(log, first flash)", xy=(48.5, 100.5),
                xytext=(108, 62), fontsize=8, va="center", color=C["dunkel"],
                arrowprops=dict(arrowstyle="-", color=C["grau"], lw=0.8))
    ax.text(108, 30, "1-Wire bus\nJ8–J11 in parallel on GPIO23\nprobes are identified by\nROM address,\nnot by terminal",
            fontsize=8, va="center", color=C["dunkel"],
            bbox=dict(boxstyle="round,pad=0.4", fc="#f8fafc", ec=C["grau"], lw=0.7))
    ax.text(108, 168, "Fuses slow-blow (T).\nrec. = minimum: current at\n100 % ≤ 75 % of the rating\n(P14 Pro 0.40 A, P8 PWM 0.09 A).\nFans run at 100 % on boot,\nESP failure and fail-safe.",
            fontsize=7.6, va="center", color=C["dunkel"],
            bbox=dict(boxstyle="round,pad=0.4", fc="#f0fdf4", ec=C["gruen"], lw=0.7))
    if extra_note:
        ax.text(108, 135, extra_note, fontsize=8, va="center", color=C["dunkel"],
                bbox=dict(boxstyle="round,pad=0.4", fc="#fff7ed", ec=C["orange"], lw=0.8))

    ax.set_xlim(-12, 150); ax.set_ylim(200, 5)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(f"{name} – connections\n{title}", fontsize=12.5, fontweight="bold", loc="left", pad=4)
    save(fig, fname)

def boards():
    board("V2 server cabinet", "3 fan groups, 3 probes; J3 and J8 free",
          fans={"J4": ("Bottom\n2× P14 Pro", C["gruen"], ("1 A", "T1.25A", False)),
                "J5": ("Top single\n1× P14 Pro", C["tuerkis"], ("1 A", "T630mA", True)),
                "J6": ("Top group\n5× P14 Pro", C["blau"], ("3 A", "T3A", True))},
          sensors={"J9": ("T_bottom\nroom", C["lila"]), "J10": ("T_top\nairflow", C["rot"]),
                   "J11": ("T_mid\noff-flow", C["orange"])},
          extra_note="J3 free (F1 removed,\n1 kΩ pin 4 → 3V3 from\nthe CAT test, harmless).\nJ8 free.\n\nPWM via 2N7000 inverted:\nESP off → fans 100 %.",
          fname="board-v2.png", f5="T5A", f5_rec="T5A")
    board("V3 PV inverters", "2 inverters, one channel and one probe each",
          fans={"J3": ("Balcony\n3× P8 PWM", C["orange"], ("1 A", "T400mA", True)),
                "J4": ("Roof\n3× P14 Pro", C["blau"], ("2 A", "T1.6A", True))},
          sensors={"J8": ("Balcony\n0xD1…4828", C["orange"]), "J9": ("Roof\n0x13…8328", C["blau"])},
          extra_note="Probes: J8 = balcony,\nJ9 = roof. The firmware\nidentifies them by address;\nswapping terminals does\nno harm.\n\nJ5, J6, J10, J11 free.\nPWM via 2N7000 inverted:\nESP off → fans 100 %.",
          fname="board-v3.png", f5="3 A", f5_rec="T2.5A")

# ---------------------------------------------------------------------------
# 2. Fan curve P14 Pro PST with markers
# ---------------------------------------------------------------------------
def fan_curve():
    rows = list(csv.DictReader(open(os.path.join(DATA, "fan-curve-p14-pro.csv"))))
    up = [(int(r["pwm"]), int(r["rpm"])) for r in rows if r["direction"] == "up"]
    dn = sorted((int(r["pwm"]), int(r["rpm"])) for r in rows if r["direction"] == "down")
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.axvspan(0, 5, color="#e5e7eb", zorder=0)
    ax.text(2.5, 2350, "stop\n≤ 4 %", ha="center", va="top", fontsize=8.5, color=C["grau"])
    ax.plot(*zip(*up), "-o", color=C["blau"], ms=4, lw=2, label="ramping up")
    ax.plot(*zip(*dn), "--s", color=C["orange"], ms=3.5, lw=1.5, label="ramping down")

    ax.annotate("starts at 8 %", xy=(8, 668), xytext=(13, 1150), fontsize=9,
                arrowprops=dict(arrowstyle="->", color=C["dunkel"]))
    ax.axvline(10, color=C["gruen"], lw=1.2, ls=":")
    ax.text(10.6, 80, "start PWM 10 %\n(fixed)", fontsize=8.5, color=C["gruen"])

    ax.add_patch(Rectangle((47, 1100), 6, 550, fc=C["lila"], alpha=0.15, ec=C["lila"], lw=1.2))
    ax.text(35, 1700, "fan test 50 %\nexpected 1100–1650 rpm", fontsize=8.5, color=C["lila"], va="bottom")

    ax.axvline(70, color=C["rot"], lw=1.2, ls="--")
    ax.plot([70], [1800], "o", ms=8, mfc="none", mec=C["rot"], mew=1.8)
    ax.text(71, 1500, "Fan Limit 70 %\n(default, 30–100 %)\n≈ 1800 rpm\n= upper limit, also in\nfail-safe and manual",
            fontsize=8.5, color=C["rot"], va="top")
    ax.set_xlim(0, 101); ax.set_ylim(0, 2600)
    ax.set_xticks(range(0, 101, 10))
    ax.set_xlabel("PWM at the fan (physical) [%]"); ax.set_ylabel("speed [rpm]")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", bbox_to_anchor=(0.06, 1.0), frameon=False)
    ax.set_title("Fan curve Arctic P14 Pro PST (measured 2026-12-06, chain of 3, 12 V)",
                 loc="left", fontsize=11.5, fontweight="bold")
    save(fig, "fan-curve-p14-pro.png")

# ---------------------------------------------------------------------------
# 3. Control curves with settings
# ---------------------------------------------------------------------------
def lin(t, a, b, lo, hi):
    return np.clip(lo + (t - a) * (hi - lo) / (b - a), lo, hi)

def limit_map(p, lim, lo=10.0):
    p = np.asarray(p, float)
    return np.where(p <= lo, p, lo + (p - lo) * (lim - lo) / (100 - lo))

def setting(ax, x, y, txt, col, ha="left"):
    ax.text(x, y, txt, fontsize=8.5, color=col, ha=ha, va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=col, lw=0.8))

def control_pv():
    T1, T2, H, LIM = 18, 55, 2, 70
    t = np.linspace(10, 65, 800)
    up = np.where(t >= T1, lin(t, T1, T2, 10, 100), 0)
    fig, ax = plt.subplots(figsize=(10, 5.4))
    ax.plot(t, up, color=C["blau"], lw=2.2, label="logical setpoint (slider, curve)")
    ax.plot(t, limit_map(up, LIM), color=C["rot"], lw=1.8, ls="--", label=f"at the fan with limit {LIM} %")
    ax.plot([T1 - H, T1], [10, 10], color=C["blau"], lw=2.2)
    ax.plot([T1 - H, T1 - H], [10, 0], color=C["blau"], lw=2.2)
    ax.annotate("", xy=(T1 - H, 5), xytext=(T1, 5), arrowprops=dict(arrowstyle="->", color=C["grau"]))
    ax.annotate("", xy=(T1, 15), xytext=(T1 - H, 15), arrowprops=dict(arrowstyle="->", color=C["grau"]))
    ax.text(T1 - H / 2, 21, "off only below\nT1 − hysteresis", ha="center", fontsize=8, color=C["grau"])
    setting(ax, T1 + 0.8, 40, f"T1 - Fan On\n{T1} °C (15–80)", C["blau"])
    setting(ax, T2 - 0.8, 85, f"T2 - Fan Full\n{T2} °C (20–90)", C["blau"], ha="right")
    setting(ax, T1 - H - 0.5, 60, f"Hysteresis\n{H} K (0.5–10)", C["grau"], ha="right")
    setting(ax, 56.5, LIM - 8, f"Fan Limit\n{LIM} % (30–100)", C["rot"])
    ax.axhline(10, color=C["gruen"], lw=0.8, ls=":")
    ax.text(64.5, 12, "start PWM 10 % (fixed)", ha="right", fontsize=8, color=C["gruen"])
    for x in (T1, T2):
        ax.axvline(x, color=C["grau"], lw=0.6, ls=":")
    ax.text(10.3, 96, "fixed ramp: up 2 %/s, down 0.5 %/s\nfail-safe (probe missing, test failed,\n"
            "fan not spinning): 100 % logical = limit", fontsize=8, va="top", color=C["dunkel"])
    ax.set_xlim(10, 65); ax.set_ylim(-2, 105)
    ax.set_xlabel("inverter temperature [°C]"); ax.set_ylabel("fan [%]")
    ax.grid(alpha=0.3); ax.legend(loc="lower right", frameon=False)
    ax.set_title("Control curve PV channel (V3, per channel) – defaults", loc="left", fontsize=11.5,
                 fontweight="bold")
    save(fig, "control-curve-pv.png")

def control_server():
    T1, T2, T3, H, SMAX, AMIN, LIM = 28, 32, 45, 3, 40, 10, 70
    t = np.linspace(20, 50, 900)
    single = np.where((t >= T1) & (t < T2), lin(t, T1, T2, 10, SMAX), np.nan)
    allf = np.where(t >= T2, lin(t, T2, T3, AMIN, 100), np.nan)
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.axvspan(T1, T2, color=C["tuerkis"], alpha=0.07)
    ax.axvspan(T2, 50, color=C["blau"], alpha=0.05)
    ax.plot(t, single, color=C["tuerkis"], lw=2.4, label="stage 1: top single only (group, bottom off)")
    ax.plot(t, allf, color=C["blau"], lw=2.4, label="stage 2: all fans equal (group, single, bottom)")
    ax.plot(t, limit_map(np.nan_to_num(allf, nan=np.nan), LIM), color=C["rot"], lw=1.6, ls="--",
            label=f"at the fan with limit {LIM} %")
    ax.plot(t, limit_map(single, LIM), color=C["rot"], lw=1.6, ls="--")
    ax.plot([T2, T2], [SMAX, AMIN], color=C["grau"], lw=1, ls=":")
    ax.plot([T1 - H, T1], [10, 10], color=C["tuerkis"], lw=2.4)
    ax.annotate("", xy=(T1 - H, 4), xytext=(T1, 4), arrowprops=dict(arrowstyle="->", color=C["grau"]))
    ax.text(T1 - H - 0.7, 4, "single off below T1 − hyst.", ha="right", va="center", fontsize=8, color=C["grau"])
    ax.annotate("", xy=(T2 - H, 2 + 20), xytext=(T2, 22), arrowprops=dict(arrowstyle="->", color=C["grau"]))
    ax.text(T2 - H - 0.2, 27, "back to single only below\nT2 − hyst. and after ≥ 5 min",
            ha="right", fontsize=8, color=C["grau"])
    setting(ax, T1 + 0.3, 58, f"T1 - Fan On\n{T1} °C (15–60)", C["tuerkis"])
    setting(ax, T2 + 0.4, SMAX + 7, f"T2 - Single Fan Max\n{SMAX} % (10–100)", C["tuerkis"])
    setting(ax, T2 + 0.4, 74, f"T2 - Switch Fans\n{T2} °C (15–70)", C["blau"])
    setting(ax, T2 + 1.0, 3.5, f"T2 - All Fans Start  {AMIN} % (10–100)", C["blau"])
    setting(ax, T3 - 0.4, 92, f"T3 - Fans Full\n{T3} °C (20–80)", C["blau"], ha="right")
    setting(ax, 20.5, 46, f"Hysteresis {H} K (0.5–10)", C["grau"])
    setting(ax, 45.6, LIM - 9, f"Fan Limit\n{LIM} % (30–100)", C["rot"])
    for x in (T1, T2, T3):
        ax.axvline(x, color=C["grau"], lw=0.6, ls=":")
    ax.text(20.3, 99, "control temperature T_inside = max(T_top, T_mid)\nfixed ramp: up 2 %/s, down 0.5 %/s",
            fontsize=8, va="top", color=C["dunkel"])
    ax.set_xlim(20, 50); ax.set_ylim(-2, 105)
    ax.set_xlabel("T_inside [°C]"); ax.set_ylabel("fan [%]")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.13), frameon=False, fontsize=8.5, ncol=2)
    ax.set_title("Control curve server cabinet (V2) – defaults", loc="left", fontsize=11.5, fontweight="bold")
    save(fig, "control-curve-server.png")

# ---------------------------------------------------------------------------
# 4. Calibration
# ---------------------------------------------------------------------------
def calibration():
    rows = [r for r in csv.DictReader(open(os.path.join(DATA, "ds18b20-calibration-2026-12-21.csv")))
            if "NA" not in r.values()]
    S_ = ["t_top", "t_mid", "t_bottom", "t_pv_retired"]
    NAME = {"t_top": "T_top (J10)", "t_mid": "T_mid (J11)", "t_bottom": "T_bottom (J9)",
            "t_pv_retired": "T_PV (J8, retired)"}
    COL = {"t_top": C["rot"], "t_mid": C["orange"], "t_bottom": C["lila"], "t_pv_retired": C["grau"]}
    OFF = {"t_bottom": -0.31, "t_pv_retired": -0.38, "t_mid": -0.20, "t_top": -0.19}
    tt = lambda s: dt.datetime.strptime(s, "%H:%M:%S")
    a, b = tt("08:19:27"), tt("08:22:04")
    ice = [r for r in rows if a <= tt(r["time"]) <= b]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw=dict(width_ratios=[1.5, 1]))
    x = [(tt(r["time"]) - a).total_seconds() for r in ice]
    for k, s in enumerate(S_):
        ax1.plot(x, [float(r[s]) + (k - 1.5) * 0.004 for r in ice], color=COL[s], lw=1.8, label=NAME[s],
                 drawstyle="steps-post")
    ax1.axhline(0, color=C["dunkel"], lw=1.2)
    ax1.text(x[-1], 0.012, "reference 0.00 °C (ice bath)", ha="right", fontsize=8.5)
    ax1.set_xlabel("time in ice bath [s]"); ax1.set_ylabel("raw reading [°C]")
    ax1.set_ylim(-0.05, 0.5); ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8, frameon=False, loc="lower left", bbox_to_anchor=(0.0, 0.1), ncol=2)
    ax1.set_title("raw readings in ice bath (resolution 0.0625 K)", loc="left", fontsize=10)
    ys = np.arange(len(S_))
    ax2.barh(ys, [OFF[s] for s in S_], color=[COL[s] for s in S_], height=0.55)
    for y, s in zip(ys, S_):
        ax2.text(OFF[s] - 0.01, y, f"{OFF[s]:+.2f} K", ha="right", va="center", fontsize=9)
    ax2.set_yticks(ys, [NAME[s] for s in S_], fontsize=8.5)
    ax2.set_xlim(-0.5, 0.02); ax2.axvline(0, color=C["dunkel"], lw=0.8)
    ax2.set_xlabel("offset in the firmware [K]"); ax2.grid(axis="x", alpha=0.3)
    ax2.invert_yaxis()
    ax2.set_title("applied correction", loc="left", fontsize=10)
    fig.suptitle("DS18B20 calibration, 2026-12-21 (V2 probes) – data: measurements/ds18b20-calibration-2026-12-21.csv",
                 x=0.01, ha="left", fontsize=11, fontweight="bold")
    fig.tight_layout()
    save(fig, "calibration.png")

def airflow_server():
    """Theoretical airflow of the top fans (single + group of 5) over T_inside.
    Model: free-blowing, Q linear in rpm, fitted to Cybenetics values
    P14 Pro PST: 10 % ≈ 31 m³/h, 100 % ≈ 176 m³/h; rpm from fan-curve-p14-pro.csv."""
    T1, T2, T3, SMAX, AMIN = 28, 32, 45, 40, 10
    rows = list(csv.DictReader(open(os.path.join(DATA, "fan-curve-p14-pro.csv"))))
    up = sorted((int(r["pwm"]), int(r["rpm"])) for r in rows if r["direction"] == "up")
    px, rx = zip(*[u for u in up if u[0] >= 10])
    r10, r100, q10, q100 = 510.0, 2460.0, 31.0, 176.0
    def q(p):  # m³/h per fan at physical PWM p
        p = np.asarray(p, float)
        rpm = np.interp(p, px, rx)
        return np.where(p < 8, 0.0, q10 + (rpm - r10) * (q100 - q10) / (r100 - r10))
    t = np.linspace(24, 50, 1200)
    fig, ax = plt.subplots(figsize=(10, 5.6))
    for lim, ls, lw, lab in ((100, "-", 2.4, "no limit (100 %)"), (70, "--", 1.8, "with limit 70 % (default)")):
        single = np.where((t >= T1) & (t < T2), limit_map(lin(t, T1, T2, 10, SMAX), lim), np.nan)
        allp = np.where(t >= T2, limit_map(lin(t, T2, T3, AMIN, 100), lim), np.nan)
        qs = q(np.nan_to_num(single)); qa = 6 * q(np.nan_to_num(allp))
        tot = np.where(t < T1, 0, np.where(t < T2, qs, qa))
        ax.plot(t, tot, color=C["blau"] if lim == 100 else C["rot"], ls=ls, lw=lw, label=lab)
        if lim == 70:
            ax.text(50, tot[-1] - 30, f"max. ≈ {tot[-1]:.0f} m³/h", ha="right", va="top", fontsize=8.5, color=C["rot"])
        else:
            ax.text(T3 + 0.4, tot[-1] + 15, f"max. ≈ {tot[-1]:.0f} m³/h", ha="left", va="bottom", fontsize=8.5, color=C["blau"])
            q1 = float(q(SMAX)); q6 = float(6 * q(AMIN))
            ax.annotate(f"switching at T2:\n1 fan {SMAX} % ≈ {q1:.0f} m³/h\n→ 6 fans {AMIN} % ≈ {q6:.0f} m³/h",
                        xy=(T2, q6), xytext=(24.5, 420), fontsize=8.5,
                        arrowprops=dict(arrowstyle="->", color=C["dunkel"]))
    ax.axhline(176, color=C["grau"], lw=0.8, ls=":")
    ax.text(24.2, 182, "1 fan at 100 % ≈ 176 m³/h", fontsize=8, color=C["grau"])
    ax.axvspan(T1, T2, color=C["tuerkis"], alpha=0.07); ax.axvspan(T2, 50, color=C["blau"], alpha=0.05)
    ax.text((T1 + T2) / 2, 1180, "stage 1\ntop single only", ha="center", va="top", fontsize=8.5, color=C["tuerkis"])
    ax.text((T2 + T3) / 2, 1180, "stage 2: top single + top group (6 fans)", ha="center", va="top",
            fontsize=8.5, color=C["blau"])
    for x, n in ((T1, "T1 28 °C"), (T2, "T2 32 °C"), (T3, "T3 45 °C")):
        ax.axvline(x, color=C["grau"], lw=0.6, ls=":")
        ax.text(x + 0.15, 1120, n, ha="left", va="top", fontsize=8, color=C["grau"])
    ax.text(40.6, 330, "Theory: free-blowing, without\npressure loss of grille/filter/cabinet.\n"
            "Q ∝ rpm, based on Cybenetics data\nfor the P14 Pro PST.\nBottom fans (J4) not counted.",
            fontsize=8, va="top", color=C["dunkel"])
    ax.set_xlim(24, 50); ax.set_ylim(0, 1200)
    ax.set_xlabel("T_inside [°C]"); ax.set_ylabel("airflow top [m³/h]")
    ax.grid(alpha=0.3); ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.93), frameon=False, fontsize=8.5)
    ax.set_title("Theoretical airflow of the top fans (V2, defaults)", loc="left", fontsize=11.5,
                 fontweight="bold")
    save(fig, "airflow-server.png")

if __name__ == "__main__":
    boards(); fan_curve(); control_pv(); control_server(); airflow_server(); calibration()
