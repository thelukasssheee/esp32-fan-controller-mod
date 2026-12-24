#pragma once
// =============================================================================
//  Fan controller math
//
//  Pure functions without ESPHome dependency: the YAML lambdas only pass in
//  readings and parameters and write the result to the fans.
//  This way the logic can be tested and plotted on the host:
//    c++ -std=c++11 -I firmware/common firmware/test/test_fanctl.cpp -o /tmp/t && /tmp/t
//
//  All percentages 0..100. Temperatures in °C. NaN = no valid reading.
// =============================================================================
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace fanctl {

inline float clampf(float v, float lo, float hi) { return std::min(std::max(v, lo), hi); }

// Linear interpolation x0→y0 … x1→y1, clamped outside.
inline float lin(float x, float x0, float x1, float y0, float y1) {
  if (!(x1 > x0)) return x >= x1 ? y1 : y0;  // misconfigured → step
  float t = clampf((x - x0) / (x1 - x0), 0.0f, 1.0f);
  return y0 + t * (y1 - y0);
}

// ---- Sensor fusion -----------------------------------------------------------
// Inside temperature = maximum of the two inside probes. A failed probe
// (NaN) is ignored; only if both are missing is the result NaN.
inline float fuse_max(float a, float b) {
  if (std::isnan(a)) return b;
  if (std::isnan(b)) return a;
  return std::max(a, b);
}

// ---- Cooling demand ----------------------------------------------------------
// 0 % at t0, 100 % at t100, linear in between. NaN → 100 % (fail-safe).
inline float demand(float t, float t0, float t100) {
  if (std::isnan(t)) return 100.0f;
  return lin(t, t0, t100, 0.0f, 100.0f);
}

// ---- Fan monitoring per channel ----------------------------------------------
// Fan test (fixed PWM, then check the rpm window) and "no rpm despite
// setpoint". One channel = one tach signal (only one fan in a chain).
struct FanCheck {
  bool test_failed = false;
  float test_rpm = 0.0f;
  uint32_t norpm_since = 0;
  bool norpm = false;
};

// Fan test evaluation: the rpm sensor reports the mean of the last 5 s every
// 5 s, at an arbitrary phase relative to the test start. Only readings whose
// window lies completely after the settling time count:
//   reading at t (since test start) counts if settling + window ≤ t < test duration.
// 8 s + 5 s = from 13 s; with a 23 s test (10 s = 2 ticks) always exactly 2
// readings, regardless of phase. Their mean is evaluated
// (none valid → NAN → test failed).
inline bool test_sample_ok(uint32_t start_ms, uint32_t now_ms, uint32_t from_ms, uint32_t until_ms) {
  if (start_ms == 0) return false;
  const uint32_t dt = now_ms - start_ms;
  return dt >= from_ms && dt < until_ms;
}
inline void test_sample_add(float &sum, int &n, float rpm) {
  if (!std::isnan(rpm)) { sum += rpm; n++; }
}
inline float test_mean(float sum, int n) { return n > 0 ? sum / n : NAN; }

inline bool fan_test_eval(FanCheck &c, float rpm, float rpm_min, float rpm_max) {
  c.test_rpm = std::isnan(rpm) ? 0.0f : rpm;
  c.test_failed = !(c.test_rpm >= rpm_min && c.test_rpm <= rpm_max);
  return !c.test_failed;
}

// should_run: setpoint ≥ start PWM (and no test). Fault only after limit_ms.
inline void fan_norpm_update(FanCheck &c, bool should_run, float rpm, uint32_t now_ms, uint32_t limit_ms) {
  if (should_run && (std::isnan(rpm) || rpm < 1.0f)) {
    if (c.norpm_since == 0) c.norpm_since = now_ms ? now_ms : 1;
    c.norpm = (now_ms - c.norpm_since) > limit_ms;
  } else {
    c.norpm_since = 0;
    c.norpm = false;
  }
}

struct ServerChecks {
  FanCheck ch[3];  // 0 = top group, 1 = top single, 2 = bottom
};

// ---- Ramp --------------------------------------------------------------------
// Limits the rate of change of a fan output (%/s).
// Switching on and off (0 ↔ >0) jumps immediately, so a fan starts right at
// its start PWM and does not hang below its minimum speed.
inline float ramp(float cur, float target, float up_per_s, float down_per_s, float dt_s) {
  if (target <= 0.0f || cur <= 0.0f) return target;
  if (target > cur) return std::min(target, cur + up_per_s * dt_s);
  return std::max(target, cur - down_per_s * dt_s);
}

// ---- Server cabinet (rack): three-stage cascade by temperature -------------
//  T < t_on                 all off
//  t_on … t_all             single top fan only, single_min → single_max
//  from t_all               ALL fans (group, single, bottom) in sync,
//                           all_min → 100 % at t_full
//  On thresholds as set, off thresholds each at (threshold − hyst).
//  "All" also switches back no earlier than all_min_on_ms – switching in
//  lowers the temperature quickly; without a minimum time it would oscillate.
//  NaN → everything 100 % (fail-safe).
struct RackParams {
  float t_on, t_all, t_full, hyst;   // from HA
  float single_min = 10.0f;          // single fan from t_on
  float single_max = 40.0f;          // single fan just below t_all
  float all_min = 10.0f;             // all from t_all (6 × 10 % > 1 × 100 % airflow)
  uint32_t all_min_on_ms = 300000;   // minimum time in "all"
};

struct RackState {
  bool single = false;
  bool all = false;
  uint32_t all_since_ms = 0;
};

struct RackTargets {
  float top_group, top_single, bottom;  // target PWM %
  int stage;                     // 1 off, 2 single, 3 all
};

inline RackTargets rack_targets(float t, const RackParams &p, RackState &st, uint32_t now_ms) {
  if (std::isnan(t)) {
    st.single = st.all = true;
    st.all_since_ms = now_ms;
    return {100.0f, 100.0f, 100.0f, 3};
  }
  if (!st.all && t >= p.t_all) {
    st.all = true;
    st.all_since_ms = now_ms;
  } else if (st.all && t < p.t_all - p.hyst && (now_ms - st.all_since_ms) >= p.all_min_on_ms) {
    st.all = false;
  }

  if (st.all) st.single = true;
  else if (!st.single && t >= p.t_on) st.single = true;
  else if (st.single && t < p.t_on - p.hyst) st.single = false;

  if (st.all) {
    const float v = lin(t, p.t_all, p.t_full, p.all_min, 100.0f);
    return {v, v, v, 3};
  }
  if (st.single) return {0.0f, lin(t, p.t_on, p.t_all, p.single_min, p.single_max), 0.0f, 2};
  return {0.0f, 0.0f, 0.0f, 1};
}

// ---- Inverter (PV) -----------------------------------------------------------
// Off below t_on (switching off only below t_on − hyst), from t_on start at
// min_pwm, linear up to 100 % at t_full. NaN → 100 % (fail-safe).
struct InvState {
  bool on = false;
};

inline float inv_target(float t, float t_on, float t_full, float hyst, float min_pwm, InvState &st) {
  if (std::isnan(t)) {
    st.on = true;
    return 100.0f;
  }
  if (!st.on && t >= t_on) st.on = true;
  else if (st.on && t < t_on - hyst) st.on = false;
  return st.on ? lin(t, t_on, t_full, min_pwm, 100.0f) : 0.0f;
}

// ---- Fault texts -------------------------------------------------------------
// "Top", "Mid" → "Top + Mid" (sep can be chosen freely)
inline std::string join(const std::vector<std::string> &v, const char *sep) {
  std::string r;
  for (size_t i = 0; i < v.size(); i++) { if (i) r += sep; r += v[i]; }
  return r;
}

// Home Assistant accepts states of up to 255 characters only. Truncates UTF-8-safe
// to at most max_bytes (incl. "…").
inline std::string limit_utf8(const std::string &s, size_t max_bytes) {
  if (s.size() <= max_bytes) return s;
  size_t n = max_bytes - 3;                                  // room for "…"
  while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) n--;
  return s.substr(0, n) + "\xE2\x80\xA6";
}

// ---- Helpers for the ESPHome side (templates, not needed on the host) --------

// Only drive the fan when the integer speed changes.
template<typename Fan> inline void apply_fan(Fan *f, float pct) {
  int s = (int) std::lround(clampf(pct, 0.0f, 100.0f));
  if (s <= 0) {
    if (f->state) f->turn_off().perform();
  } else if (!f->state || f->speed != s) {
    auto c = f->turn_on();
    c.set_speed(s);
    c.perform();
  }
}

// "Fan Limit" (fan limit): logical setpoint → physical PWM.
// Unchanged up to lo (start PWM, 10 %), linear above: 100 % → limit.
// Applies to automatic, fail-safe and manual; not to the fan test.
inline float limit_map(float pct, float limit, float lo = 10.0f) {
  pct = clampf(pct, 0.0f, 100.0f);
  limit = clampf(limit, lo, 100.0f);
  if (pct <= lo) return pct;
  return lo + (pct - lo) * (limit - lo) / (100.0f - lo);
}

// Fan test under a limit: test PWM at most = limit; the expected
// rpm range is then scaled down by the same ratio (approximation).
struct TestPlan { float pwm, rpm_min, rpm_max; };
inline TestPlan test_plan(float test_pwm, float rpm_min, float rpm_max, float limit) {
  TestPlan p{test_pwm, rpm_min, rpm_max};
  if (limit < test_pwm && test_pwm > 0.0f) {
    const float f = limit / test_pwm;
    p.pwm = limit; p.rpm_min = rpm_min * f; p.rpm_max = rpm_max * f;
  }
  return p;
}

// Current speed of a fan (for the transition manual → automatic).
template<typename Fan> inline float fan_level(Fan *f) { return f->state ? (float) f->speed : 0.0f; }

// Only publish a sensor value when it changes noticeably.
template<typename Sensor> inline void publish_if_changed(Sensor *s, float v, float eps) {
  float o = s->state;
  bool vn = std::isnan(v), on = std::isnan(o);
  if (s->has_state() && ((vn && on) || (!vn && !on && std::fabs(v - o) < eps))) return;
  s->publish_state(v);
}

}  // namespace fanctl
