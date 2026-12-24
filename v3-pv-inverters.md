# V3 PV inverters

Firmware: `firmware/pv-inverters.yaml` + `firmware/common/` (ESPHome 2026.12.2) · HA device: "PV Inverter Fan Controller"

Cools two inverters, **roof** and **balcony**, independently of each other. Control logic
`firmware/common/pv-channel.yaml`, included twice (one channel per inverter).

The fan test window (`inv_test_rpm_min/max`, 1100–1650 rpm at 50 %) is set for the P14 Pro PST. Other fans,
like the P8 PWM PST on the balcony channel (up to ≈ 3000 rpm), need their own window.

---

## 1. Overview

| Channel | Connector | GPIO PWM / tach | Fans | Probe (terminal) | HA sub-device |
|---|---|---|---|---|---|
| **Balcony** | J3 (K1) | 32 / 35 | 3 × Arctic P8 PWM PST, daisy chain | `0xD10B257F7FFC4828` (J8) | Balcony Inverter |
| **Roof** | J4 (K2) | 33 / 34 | 3 × Arctic P14 Pro PST, daisy chain | `0x130B257F25A58328` (J9) | Roof Inverter |
| free | J5, J6 | 25 / 39, 26 / 36 | – | J10, J11 | – |

Home Assistant shows a main device (Wi-Fi, uptime, restart, firmware) with the sub-devices
**"Roof Inverter"** and **"Balcony Inverter"**.

## 2. Hardware

Parts list and 3D-printed case (`hardware/case/`): see the [README](README.md#bill-of-materials-fully-populated-board).

| | Value |
|---|---|
| Board | `esp32-fan-controller_mod2mm_2oz` (2N7000 PWM mod, PWM inverted) |
| ESP32 | ESP32-D0WDQ6 rev 1.0 (older than on V2, irrelevant for the firmware) |

![Board V3: connections](images/board-v3.png)

### Fuses (slow-blow)

| Fuse | Channel | Current at 100 % | Fitted | Recommended (minimum) |
|---|---|---|---|---|
| F1 | J3 balcony, 3 × P8 PWM | 0.27 A | 1 A | ≥ T400mA ✅ |
| F2 | J4 roof, 3 × P14 Pro | 1.2 A | 2 A | ≥ T1.6A ✅ |
| F5 | input (fans + ESP) | ≈ 1.6 A | 3 A | ≥ T2.5A ✅ |

Rule: current at 100 % at most 75 % of the rating. P14 Pro PST ≈ 0.40 A (datasheet 0.35 A,
measured by Cybenetics 0.40 A), P8 PWM PST 0.09 A (datasheet). The fans run at full speed on boot, ESP failure
and fail-safe; the fan limit does not help then.

- PWM via 2N7000 (inverted): **ESP off, crash or boot → fans 100 %** (hardware, independent of the firmware).
- "Fan off" = PWM 0 %; the board does not switch the 12 V. P14 Pro stop at ≤ 4 %, P8 PWM below 5 % per the manufacturer.
- In a daisy chain only **one** tach line may be connected per channel.

### Temperature probes (DS18B20, 1-Wire on GPIO23)

| Channel | Terminal | ROM address | Offset |
|---|---|---|---|
| Balcony | J8 | `0xD10B257F7FFC4828` | 0 (not calibrated) |
| Roof | J9 | `0x130B257F25A58328` | 0 (not calibrated) |

- J8–J11 are in parallel on the same bus; the firmware tells probes apart only by ROM address.
- **Replacing or reassigning a probe:** the address list is only in the log if the firmware is built with
  `logger: level: DEBUG` (ESPHome removes it at INFO). Flash a DEBUG test build,
  read `Found devices:` in the log, enter the address in `firmware/pv-inverters.yaml`, reflash normally.
- Calibrate both probes in an ice bath if needed; for the PV thresholds a few tenths of a degree do not matter.

## 3. Control logic (each channel independent)

![Control curve PV channel](images/control-curve-pv.png)

| Channel temperature | Fan (logical) |
|---|---|
| < T1 − hysteresis | off |
| from **T1 – fan on** | 10 %, rising linearly |
| from **T2 – fan full** | 100 % |

- **Start PWM 10 %** fixed, **ramp** up 2 %/s, down 0.5 %/s.
- **Fan limit** (default 70 %): physical upper limit per channel. 0–10 % unchanged, 100 % → limit,
  linear in between. Also applies in fail-safe and manual mode.
- **Fan test** after every boot and by button per channel: 23 s at 50 %, then check the mean of the
  rpm readings from 13 s on (always 2 readings; expected 1100–1650 rpm). Back to automatic afterwards.
- **Fail-safe** in automatic (logical 100 %, physical = limit) on: probe without value (> 60 s; from 30 s
  after boot) · fan test failed · 20 s without rpm despite a setpoint.
- **Manual:** the slider value always applies, even with a fault. Moving it turns the channel's automatic off.

## 4. Settings (per sub-device, HA "Configuration")

| Setting | Default | Range |
|---|---|---|
| T1 - Fan On | 18 °C | 15–80 |
| T2 - Fan Full | 55 °C | 20–90 |
| Hysteresis | 2 K | 0.5–10 |
| Fan Limit | 70 % | 30–100 |

The defaults are starting values, not tuned to real inverter temperatures. The values live in flash and survive restart and update.

## 5. Operation

### Home Assistant
- Per sub-device (Roof Inverter, Balcony Inverter): temperature, fan rpm, automatic,
  fan (slider), start fan test; configuration: section 4; diagnostics: fault, fault status.
- Main device: status, Wi-Fi signal, uptime, ESPHome version, IP address, restart, firmware update.
- **Fault status** per channel: `OK` or e.g. `Probe missing · Fan test failed (0 rpm)`.

### On the device
- **Button** short: automatic of both channels on/off together. ≥ 3 s: restart.
- **Yellow LED:** blinking = fault on a channel · on = both automatic · off = at least one manual.

### Web UI and hotspot
- Web UI `http://<IP>/` (port 80, **currently without login**), grouped by roof / balcony.
- If the device cannot find its Wi-Fi it opens the hotspot **`esp-pv-inverters`**
  (password = secret `wifi_fallback_password`).

## 6. Network and credentials

| | Value |
|---|---|
| Hostname | `esp-pv-inverters` (`.local`) |
| IP | DHCP |
| API | encrypted, key = secret `pv_inverters_api_key` |
| OTA | encrypted (Noise, API key); also upload via the web UI |

## 7. Files

| File | Contents |
|---|---|
| `firmware/pv-inverters.yaml` | V3: channels, pins, probe addresses, sub-devices, web UI |
| `firmware/common/pv-channel.yaml` | PV channel (included per channel with tag `roof` / `balcony`) |
| `firmware/common/pv-subdevice.yaml` | assigns a channel to a sub-device and web UI group |
| `firmware/common/board.yaml`, `firmware/common/diagnostics.yaml`, `firmware/common/fanctl.h` | shared with V2 |
| `images/` | images of these docs; regenerate with `make_images.py` |
