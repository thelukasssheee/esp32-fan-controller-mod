# ESP32 fan controller (ESPHome) – mod

A small ESP32 board that drives up to four groups of 4-pin PWM fans from DS18B20 temperature probes,
fully integrated into Home Assistant via ESPHome. It is used here in two ways: to ventilate a server
cabinet (eight fans in three groups) and to cool two PV inverters (one fan chain each).

The project started from [merlindorin/esp32-fan-controller](https://github.com/merlindorin/esp32-fan-controller) (MIT)
and changes it in two places:

- **Hardware:** PWM via 2N7000 FETs (fail-safe: if the ESP is off or crashes, the fans run at full speed),
  glass fuses per channel, 12 V traces on 2 oz copper for several fans per channel, Molex KK connectors,
  and a 3D-printed slide-in case.
- **Firmware:** written from scratch in ESPHome. Temperature curves with hysteresis and ramps, a fan limit
  for quiet operation, a fan test after every boot, rpm monitoring, fault status texts and fail-safe.
  All control math lives in one header (`firmware/common/fanctl.h`) and is covered by host tests.
  Settings are adjustable in Home Assistant and survive restarts and updates.

![Board V2: connections](images/board-v2.png)

**Archived snapshot.** This repository is a one-time publication of a finished private project, shared as an
example. It is not maintained and comes without support; issues and pull requests are not accepted.
Feel free to fork, copy and adapt it.

## Devices (examples)

| Device | Purpose | Docs |
|---|---|---|
| V2 server cabinet | 8 fans in 3 groups, 3 probes, 3-stage cascade | [v2-server-cabinet.md](v2-server-cabinet.md) |
| V3 PV inverters | 2 inverters (roof, balcony), one channel each | [v3-pv-inverters.md](v3-pv-inverters.md) |

Both devices use the same board; they differ only in which parts are fitted and in their YAML.

## Bill of materials (fully populated board)

All parts are through-hole. Source: `hardware/fabrication/bom.csv` (KiCad export).

| Ref | Qty | Part | Notes |
|---|---|---|---|
| U1 | 1 | ESP32-DevKitC V4 (38 pin) | |
| M1 | 1 | MP1584EN buck module, set to 5 V | supplies the DevKitC from 12 V |
| Q1–Q4 | 4 | 2N7000 (TO-92) | PWM stage, one per fan channel |
| R10–R13 | 4 | 100 kΩ | gate pull-downs (fail-safe → fans 100 %) |
| R2–R5 | 4 | 10 kΩ | tach pull-ups |
| R7–R9 | 3 | 4.7 kΩ | pull-ups: R7/R8 I²C, R9 1-Wire bus |
| R1 | 1 | 1 kΩ | power LED D2 |
| R6 | 1 | 470 Ω | LED D3 |
| C1, C8 | 2 | 330 µF / 25 V electrolytic, Ø 8 mm | bulk capacitors |
| C9 | 1 | 10 µF / 16 V electrolytic, Ø 8 mm | 5 V rail |
| C6 | 1 | 10 µF ceramic | 5 V rail |
| C2–C5, C7 | 5 | 100 nF ceramic | decoupling |
| D1 | 1 | 1.5KE15A TVS diode | 12 V input protection |
| D2 | 1 | LED 3 mm green | power |
| D3 | 1 | LED 3 mm yellow | status |
| SW1 | 1 | push button 6 mm | automatic on/off, ≥ 3 s restart (GPIO0) |
| J1 | 1 | terminal block 2-pin, 5.08 mm (Phoenix MKDS 1,5/2) | 12 V input |
| J8–J11 | 4 | terminal block 3-pin, 5.08 mm (Phoenix MKDS 1,5/3) | DS18B20 probes (all on one bus) |
| J3–J6 | 4 | Molex KK 254, 4-pin vertical (AE-6410-04A) | 4-pin PWM fans |
| J7 | 1 | pin header 1×4, 2.54 mm | I²C (optional, unused) |
| F1–F5 | 5 | fuse holder 5×20 mm, PCB clips (ESKA 120800 style) | |
| F1–F4 | 4 | glass fuse 5×20 mm, slow-blow, ≤ T2.5A | size per channel: current at 100 % ≤ 75 % of the rating |
| F5 | 1 | glass fuse 5×20 mm, slow-blow, ≤ T5A | input |

Plus per device: DS18B20 probes (waterproof version), 4-pin PWM fans, a 12 V supply sized for all fans
(≈ 0.4 A per Arctic P14 Pro PST), and the case below. Fitted and recommended fuse values for V2/V3 are in
the device docs. Unused channels can be left unpopulated (connector, fuse, Q, R).

## Case

![3D-printed slide-in case](images/case.png)

The board slides into the body; the lid closes the open end. Outer size ≈ 89 × 161 × 44 mm
(board 85 × 155 mm).

| File | Contents |
|---|---|
| `hardware/case/case-body.stl` | body, ready to print |
| `hardware/case/case-lid.stl` | lid |
| `hardware/case/case.f3d` | Fusion 360 source |

## Folders

| Folder | Contents |
|---|---|
| `firmware/` | ESPHome YAMLs, shared packages, control logic + host tests; developer docs in [firmware/README.md](firmware/README.md) |
| `hardware/` | KiCad project (`kicad/`), fabrication data (`fabrication/`), 3D-printed case (`case/`), original project for comparison (`original/`) |
| `images/` | Images used in the docs; regenerate with `images/make_images.py` |
| `measurements/` | Fan curve and probe calibration (raw data) |

Secrets (Wi-Fi, API keys) live only in the ESPHome Builder's `secrets.yaml`, never in this repo.
`firmware/secrets.example.yaml` lists the names.

License: MIT, see [LICENSE](LICENSE).
