# Firmware – ESP32 fan controller (mod)

ESPHome firmware for devices on the same board (`esp32-fan-controller_mod2mm_2oz`); two examples here.
The devices differ only in what is fitted and how it is used.

| Device | File | Use | User docs |
|-------|-------|---------|--------------|
| V2 server cabinet | `server-cabinet.yaml` | J4–J6, 3 probes, cascade | [v2-server-cabinet.md](../v2-server-cabinet.md) |
| V3 PV inverters | `pv-inverters.yaml` | balcony (J3) + roof (J4), 1 probe each | [v3-pv-inverters.md](../v3-pv-inverters.md) |
| Test | `bringup-test.yaml` | bring-up: every channel in the browser, probe scan, no HA | – |

### Pin assignment

| Connector | GPIO PWM / tach | V2 | V3 |
|-----------|-----------------|----|----|
| J3 (K1) | 32 / 35 | free | balcony inverter |
| J4 (K2) | 33 / 34 | cabinet bottom, 2 fans | roof inverter |
| J5 (K3) | 25 / 39 | cabinet top, single fan | free |
| J6 (K4) | 26 / 36 | cabinet top, group of 5 | free |

| Device | Probes (substitution / vars) |
|-------|------------------------------|
| V2 | `addr_raum` (bottom/room), `addr_luftstrom` (top, in the airflow), `addr_neben` (top, next to the airflow) |
| V3 | per channel `addr_inv` in the include `vars` (roof, balcony) |

J8–J11 are **in parallel on the same 1-Wire bus**. The terminal is documentation only; the firmware tells probes apart solely by ROM address.

## Structure

```
firmware/
├── server-cabinet.yaml               V2 = board + server-cascade (J4–J6)
├── pv-inverters.yaml                 V3 = board + 2× pv-channel (k: balcony J3, k: roof J4) + 2× pv-subdevice
├── bringup-test.yaml                 standalone bring-up firmware
├── secrets.example.yaml              names only; real values live in the ESPHome Builder
├── common/
│   ├── board.yaml                  board: 1-Wire, LED (blinking), button
│   ├── diagnostics.yaml                 status, Wi-Fi, uptime, version, IP, restart
│   ├── pv-channel.yaml              PV/inverter channel; include several times via vars k
│   ├── pv-subdevice.yaml           assigns a PV channel to a sub-device + web UI group
│   ├── server-cascade.yaml           3 probes, fusion, 3-stage cascade (T1/T2/T3)
│   └── fanctl.h                      all control math as pure C++ functions
├── test/test_fanctl.cpp              host tests + curve export
└── upstream/                         original merlindorin/esp32-fan-controller @ 5091ade, unchanged
```

The YAML files only pass readings and parameters in and write the result to the fans. All math is in `fanctl.h`, so the logic can be tested without an ESP:

```sh
c++ -std=c++11 -Wall -I firmware/common firmware/test/test_fanctl.cpp -o /tmp/test_fanctl
/tmp/test_fanctl            # tests
/tmp/test_fanctl --curve    # CSV of the curve (temperature → PWM per channel, up and down)
```

## Common to all channels

### Fan limit
One value per device or sub-device ("Fan Limit", 30–100 %, default **70 %**) limits the
**physical** PWM of all fans of that (sub-)device. Mapped right before the output
(`fanctl::limit_map`):

| logical (slider, curve) | physical at 70 % |
|---|---|
| 0–10 % | unchanged (reliable start) |
| 55 % | 40 % |
| 100 % | 70 % |

- Applies to automatic, **fail-safe** and manual. Sliders and curves keep showing logical
  values; the rpm sensors show the real speed. The log shows `Soll … → PWM …`.
- Fan test: test PWM 50 %; if the limit is lower, the test runs at the limit
  and the expected rpm range is scaled down (`fanctl::test_plan`).
- **ESP off, crash, boot:** the hardware pulls the fans to 100 % – the limit does not apply then.

### Fan test, faults, fail-safe
- **Fan test** after every boot and by the "Start Fan Test" button: 23 s at test PWM, then
  check the mean of the rpm readings from 13 s on per channel (8 s settling + 5 s window, always
  2 readings; P14 Pro: 50 % ≈ 1375 rpm, allowed 1100–1650). Always automatic afterwards.
- **Fault** (binary, diagnostic) + **fault status** (short text, else "OK"), e.g.
  `Probe Bottom missing · Fan test failed: Top Group (0 rpm) · Not spinning: Bottom`.
- **Fail-safe** (all fans of that zone logical 100 %, physical = limit) in automatic on:
  control probe without value (> 60 s, from 30 s after boot) · fan test failed ·
  setpoint ≥ start PWM, but no rpm for 20 s.
- **Manual:** the slider value always applies, even with a fault (only LED/fault report it). Moving a
  slider turns automatic off. In automatic the sliders follow the current value,
  so switching to manual does not jump.
- **Ramp** in automatic, fixed: up 2 %/s, down 0.5 %/s.
- **Start PWM** fixed 10 % (P14 Pro start at 8 %, stop ≤ 4 %).
- Settings live in the ESP's flash (`restore_value`) and survive restart and
  firmware update – as long as the setting's **name** does not change.

## PV / inverter (V3, `common/pv-channel.yaml`)

One channel per include. Without `vars` all IDs are named `inv_…` (single channel). V3 includes the file twice:

```yaml
roof: !include
  file: common/pv-channel.yaml
  vars: { k: roof, inv_pwm_pin: GPIO33, inv_tach_pin: GPIO34, addr_inv: "0x…", offset_inv: "0.0" }
```

`k` is the prefix of all IDs (`roof_auto`, `temp_roof`, …) – do not change it lightly; stored
values of globals are tied to the ID. Identical entity names are allowed on different sub-devices;
ESPHome includes the sub-device in the storage key of the settings.

| Temperature | Fan (logical) |
|------------|--------|
| < T1 − hysteresis | off |
| from T1 (18 °C) | 10 %, linear up to 100 % |
| ≥ T2 (55 °C) | 100 % |
| no reading for 60 s | fail-safe |

Firmware defaults: T1 18 °C, T2 55 °C, hysteresis 2 K, limit 70 %.

**Fan curve** (3× Arctic P14 Pro PST, daisy chain): all stop at ≤ 4 % PWM,
all start at 8 %, linear from 10 % up to ~2460 rpm at 100 %. Data:
`../measurements/fan-curve-p14-pro.csv` (image: `../images/fan-curve-p14-pro.png`).

## Server cabinet (V2 only, `common/server-cascade.yaml`, no sub-devices)

### Probes
| Probe | Location | Use |
|--------|-----|-----------|
| T_top (`addr_luftstrom`) | top, in the exhaust air | control |
| T_mid (`addr_neben`) | in the cabinet, off the airflow | control |
| T_bottom (`addr_raum`) | below the cabinet / room | display only |

**T_inside = max(T_top, T_mid).** If one fails, the other keeps controlling; if both
fail → fail-safe. If only T_bottom is missing, that is reported and control continues.

### 3-stage cascade (logical values, defaults in brackets)
| T_inside | Top single (J5) | Top group (J6) | Bottom (J4) |
|---|---|---|---|
| < T1 − hysteresis | off | off | off |
| from T1 (28 °C) | 10 % → single fan max (40 %) | off | off |
| from T2 (32 °C) | all equal: all fans start (10 %) → 100 % | ← | ← |
| ≥ T3 (45 °C) | 100 % | 100 % | 100 % |

- Six P14 at 10 % (≈ 186 m³/h) move more air than one at 100 % (≈ 176 m³/h,
  Cybenetics) – so it switches to "all" early and runs the single fan only up to 40 %.
- **Back from "all" to "single"** only below T2 − hysteresis **and** after at least 5 min
  in "all" (fixed); otherwise it oscillates, because all fans lower the temperature quickly.
- On switching to "all", the single fan glides to the common value with the ramp.
- Default hysteresis 3 K, fan limit 70 % (applies to all three channels).

**ΔT control** (T_inside − T_bottom) is deliberately not implemented.

## Button and LED
- Button short: automatic on/off (V3: both channels together). ≥ 3 s: restart.
  The button is hidden in HA.
- Yellow LED: blinking on fault, on = automatic (V3: both), off = manual.

## Build and flash
Copy `firmware/` into the ESPHome Builder (e.g. Home Assistant `/config/esphome/`) and keep the secrets in its
`secrets.yaml` (names in `secrets.example.yaml`).

- **First flash via USB:** in the Builder choose *Install → Manual download → Factory format* for the device
  and flash the image: `esptool --port /dev/cu.usbserial-… write_flash 0x0 <file>.factory.bin`
  (or via web.esphome.io). Also works for `bringup-test.yaml` (uses the same Wi-Fi secrets).
- **Afterwards:** updates via OTA from the Builder.
- If you build locally, delete the `.esphome` build cache afterwards; the generated images and
  sources contain the Wi-Fi password and API key.

Devices with several probes need their **ROM addresses**:
1. The address list `Found devices: 0x…` is only in the boot log if built with `logger: level: DEBUG`
   (ESPHome removes it at INFO). So flash a DEBUG test build. Unplug known probes or identify them by warming them by hand.
   Alternatively, `bringup-test.yaml` shows all probes with their ROM IDs in the browser.
2. Enter the addresses (V2: `substitutions`, V3: `vars` per channel).
3. Reflash normally (INFO).

Until the addresses are set, the affected channels run at 100 % via fail-safe (physical: fan limit).

## Hardware differences mod ↔ original
Based on the netlist comparison `hardware/kicad/esp32-fan-controller_mod2mm_2oz.kicad_sch` ↔ `hardware/original/`. The board matches the mod schematic.

- **PWM via 2N7000 (Q1–Q4) as open drain with 100k gate pull-down (R10–R13): the signal is inverted.** All `ledc` outputs therefore have `inverted: true`. On boot, reset or crash the FET is off and the fans run at 100 %.
- **"Fan off" means PWM 0 %.** The board does not switch the fans' 12 V. Some fans stop at 0 % PWM (e.g. current Noctua models), others keep running at minimum speed as the Intel spec intends. Whether stage 1 is really silent depends on the fan model and must be checked on the real fan.
- The GPIO assignment is unchanged (PWM 32/33/25/26, tach 35/34/39/36, 1-Wire 23, I²C 21/22, LED 2, button 0).
- Hardware only:
  - glass fuses (slow-blow, max. T2.5A per channel per silkscreen, T5A at input F5) instead of 0.5 A polyfuses; fitted and recommended values per device in the device docs
  - C1/C8 330 µF
  - Molex KK instead of pin headers
  - 12 V traces 2–4 mm wide on 2 oz copper, so several fans per channel are possible
- In a daisy chain only **one** tach line may be connected per channel. The rpm value then applies to that one fan only.
- `fan_daisy.kicad_sch` is not included (work in progress).
- Bill of materials and 3D-printed case: see the main [README](../README.md).

## Notes
- OTA is encrypted with the API key. V2 and V3 have an open web UI (port 80, no login); remove `web_server` if you do not want that.
- Keep the device powered for at least 2 minutes after every flash: ESPHome marks a new firmware as good only after
  1 minute of uptime, otherwise it rolls back to the previous one on the next boot.
