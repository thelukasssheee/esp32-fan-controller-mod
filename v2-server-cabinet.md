# V2 server cabinet

Firmware: `firmware/server-cabinet.yaml` + `firmware/common/` (ESPHome 2026.12.2) · HA device: "Server Cabinet Fan Controller"

---

## 1. Overview

One ESP32 board (`esp32-fan-controller_mod2mm_2oz`) controls the fans of a server cabinet from three
probes using a 3-stage cascade.

| Zone | Connector | Fans | Probes |
|---|---|---|---|
| Bottom | J4 | 2 × Arctic P14 Pro PST | – |
| Top single | J5 | 1 × P14 Pro PST | – |
| Top group | J6 | 5 × P14 Pro PST, daisy chain | – |
| Probes | J9–J11 | – | T_bottom, T_top, T_mid |
| free | J3, J8 | – | – |

Home Assistant shows one device without sub-devices.

## 2. Hardware and wiring

Parts list and 3D-printed case (`hardware/case/`): see the [README](README.md#bill-of-materials-fully-populated-board).

![Board V2: connections](images/board-v2.png)

### Fan connectors and fuses (slow-blow)

| Connector | GPIO PWM / tach | Use | Current at 100 % | Fuse fitted | Recommended (minimum) |
|---|---|---|---|---|---|
| J3 (K1) | 32 / 35 | free | – | F1 removed | – |
| J4 (K2) | 33 / 34 | bottom (2 fans) | 0.8 A | F2 1 A | **≥ T1.25A** ⚠️ |
| J5 (K3) | 25 / 39 | top single (1 fan) | 0.4 A | F3 1 A | ≥ T630mA ✅ |
| J6 (K4) | 26 / 36 | top group (5 fans) | 2.0 A | F4 3 A | ≥ T3A ✅ |
| F5 | – | input (fans + ESP) | ≈ 3.35 A | T5A | ≥ T5A ✅ |

- Rule: current at 100 % at most 75 % of the rating. P14 Pro PST ≈ 0.40 A (datasheet 0.35 A,
  measured by Cybenetics 0.40 A). The fans run at full speed on boot, ESP failure and fail-safe; the fan limit does not help then.
- **F2** at 1 A is 80 % loaded → replace with T1.25A.
- **F4** at 3 A is above the silkscreen "max T2.5A". The 12 V trace (2 mm, 2 oz) can take it;
  the limit is the KK connector (≈ 2.5 A per contact). 2.0 A continuous is fine.
- In a daisy chain only **one** tach line is connected per channel; the rpm applies to that one fan.
- PWM via 2N7000 (inverted): **ESP off, crash or boot → fans 100 %** (hardware, independent of the firmware).
- "Fan off" = PWM 0 %; the board does not switch the 12 V. P14 Pro stop at ≤ 4 %.

### Temperature probes (DS18B20, 1-Wire on GPIO23)

| Name | Terminal | Location | ROM address | Offset | Use |
|---|---|---|---|---|---|
| **T_bottom** | J9 | room, below the cabinet | `0x0000000676C12128` | −0.31 K | display only |
| **T_top** | J10 | cabinet top, in the exhaust air | `0x5100000677DD1328` | −0.19 K | control |
| **T_mid** | J11 | in the cabinet, off the airflow | `0xFA000006775E4328` | −0.20 K | control |

- J8–J11 are **in parallel on the same bus**; the firmware tells probes apart only by ROM address.
- Assignment by warming each probe by hand; calibration in an ice bath (2026-12-21,
  data `measurements/ds18b20-calibration-2026-12-21.csv`). **After replacing a probe: find the address, set the offset to 0, recalibrate.**

![Probe calibration](images/calibration.png)

- Wiring: as linear as possible (bus, no stars), DQ and GND twisted. On errors (CRC errors in the log)
  check the connectors first, then consider an extra pull-up (2.2 kΩ in parallel).

## 3. Control logic

![Fan curve P14 Pro PST](images/fan-curve-p14-pro.png)

### General
- **Start PWM 10 %**, fixed (P14 Pro start at 8 %).
- **Ramp** in automatic, fixed: up 2 %/s, down 0.5 %/s.
- **Fan limit** (default 70 %): physical upper limit for all three channels. 0–10 % stay
  unchanged, 100 % → limit, linear in between (at 70 %: 55 % → 40 %). Also applies in **fail-safe**
  and manual mode. Sliders and curves show logical values; the rpm sensors show the real speed.
- **Fan test** after every boot and by button: 23 s at 50 % (or at the limit, if lower),
  then check the mean of the rpm readings from 13 s on per channel (8 s settling + 5 s window, always
  2 readings; expected 1100–1650 rpm, scaled for a lower limit). The fault status shows the
  measured value. Back to automatic afterwards.
- **Fail-safe** in automatic (all channels logical 100 %, physical = limit) on:
  no control probe (T_top and T_mid without value, > 60 s; from 30 s after boot) · fan test failed ·
  20 s without rpm despite a setpoint.
- **Manual:** the slider value always applies, even with a fault. Moving a slider turns automatic off;
  the fan test turns it back on.

### Cascade

![Control curve server cabinet](images/control-curve-server.png)

Control temperature **T_inside = max(T_top, T_mid)**. If one fails, the other controls; if both fail → fail-safe.
T_bottom is display only; if it is missing, that is reported and control continues.

| T_inside | Top single | Top group | Bottom |
|---|---|---|---|
| < T1 − hysteresis | off | off | off |
| from **T1** | 10 % → **T2 single fan max** | off | off |
| from **T2** | all equal: **T2 all fans start** → 100 % | ← | ← |
| from **T3** | 100 % | 100 % | 100 % |

- Six P14 at 10 % (≈ 186 m³/h) move more air than one at 100 % (≈ 176 m³/h) – so switch to "all" early.
- Back from "all" to "single" only below T2 − hysteresis **and** after at least 5 min in "all" (prevents oscillation).
- ΔT control (T_inside − T_bottom) is deliberately not implemented.

![Theoretical airflow of the top fans](images/airflow-server.png)

Theoretical airflow of the 6 top fans (free-blowing, bottom fans not counted). On switching to
"all" it jumps from ≈ 79 to ≈ 186 m³/h; with the 70 % limit at most ≈ 760 m³/h.
In the cabinet the real value is lower because of grilles and pressure loss.

## 4. Settings (HA "Configuration", kept across restart and update)

| Setting | Default | Range |
|---|---|---|
| T1 - Fan On | 28 °C | 15–60 |
| T2 - Switch Fans | 32 °C | 15–70 |
| T2 - Single Fan Max | 40 % | 10–100 |
| T2 - All Fans Start | 10 % | 10–100 |
| T3 - Fans Full | 45 °C | 20–80 |
| Hysteresis | 3 K | 0.5–10 |
| Fan Limit | 70 % | 30–100 |

The values live in the ESP's flash. They fall back to the default if a setting's **name** or its
sub-device changes, or the flash is erased.

## 5. Operation

### Home Assistant
- Temperature top / mid / bottom (room), rpm top group / top single / bottom, automatic,
  three sliders (independent), start fan test.
- Configuration: section 4. Diagnostics: fault, fault status, Wi-Fi signal, uptime, ESPHome version,
  IP address, restart, firmware update.
- **Fault status** is a short text, else "OK", e.g.
  `Probe Bottom missing · Fan test failed: Bottom (1720 rpm) · Not spinning: Top Single`.

### On the device
- **Button** short: automatic on/off. ≥ 3 s: restart.
- **Yellow LED:** blinking = fault or fail-safe · on = automatic · off = manual.

### Web UI and hotspot
- Web UI `http://<IP>/` (port 80, **currently without login**). Works without Home Assistant.
- If the device cannot find its Wi-Fi it opens the hotspot **`esp-server-cabinet`**
  (password = secret `wifi_fallback_password`), where new Wi-Fi credentials can be entered.

## 6. Network and credentials

| | Value |
|---|---|
| Hostname | `esp-server-cabinet` (`.local`) |
| IP | DHCP |
| API | encrypted, key = secret `server_cabinet_api_key` |
| OTA | encrypted (Noise, API key); also upload via the web UI |

## 7. Files

| File | Contents |
|---|---|
| `firmware/server-cabinet.yaml` | V2: addresses, offsets, web UI |
| `firmware/common/server-cascade.yaml` | server cabinet logic (V2 only) |
| `firmware/common/board.yaml`, `firmware/common/diagnostics.yaml` | 1-Wire, LED, button, diagnostics (all devices) |
| `firmware/common/fanctl.h` + `firmware/test/test_fanctl.cpp` | control math and host tests (all devices) |
| `measurements/ds18b20-calibration-2026-12-21.csv` | probe calibration (raw data) |
| `measurements/fan-curve-p14-pro.csv` | fan curve P14 Pro PST |
| `images/` | images of these docs; regenerate with `make_images.py` |
| `firmware/README.md` | developer docs (structure, deployment) |
