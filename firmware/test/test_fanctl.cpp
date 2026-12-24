// Host test for common/fanctl.h – runs without an ESP32.
//
//   c++ -std=c++11 -Wall -Wextra -I firmware/common firmware/test/test_fanctl.cpp -o /tmp/test_fanctl
//   /tmp/test_fanctl            # tests
//   /tmp/test_fanctl --curve    # CSV: temperature → target PWM group/single/bottom (up and back down)
#include "fanctl.h"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>

using namespace fanctl;

static int failures = 0;
#define CHECK(cond)                                                    \
  do {                                                                 \
    if (!(cond)) {                                                     \
      std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);    \
      ++failures;                                                      \
    }                                                                  \
  } while (0)
static bool near(float a, float b, float eps = 0.01f) { return std::fabs(a - b) < eps; }

// Defaults as in server-cascade.yaml
static RackParams defaults() {
  RackParams p;
  p.t_on = 28;
  p.t_all = 32;
  p.t_full = 45;
  p.hyst = 3;
  return p;
}

static void test_basics() {
  CHECK(near(lin(5, 0, 10, 0, 100), 50));
  CHECK(near(lin(-1, 0, 10, 0, 100), 0));
  CHECK(near(lin(11, 0, 10, 0, 100), 100));
  CHECK(near(fuse_max(30, 32), 32));
  CHECK(near(fuse_max(NAN, 32), 32));
  CHECK(near(fuse_max(30, NAN), 30));
  CHECK(std::isnan(fuse_max(NAN, NAN)));
  CHECK(near(demand(28, 28, 38), 0));
  CHECK(near(demand(33, 28, 38), 50));
  CHECK(near(demand(NAN, 28, 38), 100));  // fail-safe
}

static void test_ramp() {
  CHECK(near(ramp(0, 20, 2, 0.5, 1), 20));      // start jumps to start PWM
  CHECK(near(ramp(20, 0, 2, 0.5, 1), 0));       // switch-off immediately
  CHECK(near(ramp(20, 30, 2, 0.5, 1), 22));     // up 2 %/s
  CHECK(near(ramp(60, 20, 2, 0.5, 1), 59.5));   // down 0.5 %/s
  CHECK(near(ramp(21, 20, 2, 5, 1), 20));       // no overshoot
}

static void test_rack() {
  RackParams p = defaults();
  RackState st;
  uint32_t t = 0;

  // off
  RackTargets r = rack_targets(27.9f, p, st, t);
  CHECK(r.stage == 1 && r.top_group == 0 && r.top_single == 0 && r.bottom == 0);
  // from 28 °C single only, 10 % …
  r = rack_targets(28, p, st, t);
  CHECK(r.stage == 2 && near(r.top_single, 10) && r.top_group == 0 && r.bottom == 0);
  // … linear to 40 % just below 32 °C
  r = rack_targets(30, p, st, t);
  CHECK(r.stage == 2 && near(r.top_single, 25));
  r = rack_targets(31.99f, p, st, t);
  CHECK(r.stage == 2 && r.top_single <= 40.0f && r.top_single > 39.9f);
  // hysteresis single: 25.5 °C still on, below 25 °C off
  RackState h;
  rack_targets(29, p, h, t);
  CHECK(rack_targets(25.5f, p, h, t).stage == 2);
  CHECK(rack_targets(24.9f, p, h, t).stage == 1);

  // from 32 °C all in sync at 10 %
  r = rack_targets(32, p, st, t = 1000);
  CHECK(r.stage == 3 && near(r.top_group, 10) && near(r.top_single, 10) && near(r.bottom, 10));
  r = rack_targets(38.5f, p, st, t);
  CHECK(near(r.top_group, 55) && near(r.top_single, 55) && near(r.bottom, 55));
  r = rack_targets(45, p, st, t);
  CHECK(near(r.top_group, 100) && near(r.bottom, 100));
  r = rack_targets(50, p, st, t);
  CHECK(near(r.top_single, 100));

  // hysteresis + minimum time "all"
  r = rack_targets(30, p, st, t + 1000);              // in band 29…32 → stays, 10 %
  CHECK(r.stage == 3 && near(r.top_group, 10));
  r = rack_targets(28.5f, p, st, t + 60000);          // below band, but < 300 s
  CHECK(r.stage == 3);
  r = rack_targets(28.5f, p, st, t + 300000);         // minimum time over → single only
  CHECK(r.stage == 2 && near(r.top_group, 0) && near(r.bottom, 0) && r.top_single > 10 && r.top_single < 40);

  // single alone never above 40 %
  RackState s2;
  for (float x = 20; x < 32; x += 0.25f) CHECK(rack_targets(x, p, s2, 0).top_single <= 40.0f);

  // probe gone → 100 %
  RackState f;
  r = rack_targets(NAN, p, f, 0);
  CHECK(near(r.top_group, 100) && near(r.top_single, 100) && near(r.bottom, 100));
}

static void test_inv() {
  InvState st;
  CHECK(near(inv_target(39, 40, 55, 3, 20, st), 0));
  CHECK(near(inv_target(40, 40, 55, 3, 20, st), 20));     // start with start PWM
  CHECK(near(inv_target(55, 40, 55, 3, 20, st), 100));
  CHECK(near(inv_target(38, 40, 55, 3, 20, st), 20));     // hysteresis: still on
  CHECK(near(inv_target(36.9f, 40, 55, 3, 20, st), 0));  // below 37 °C off
  CHECK(near(inv_target(NAN, 40, 55, 3, 20, st), 100));   // fail-safe
}

static void test_fan_check() {
  FanCheck c;
  CHECK(fan_test_eval(c, 1375, 1100, 1650) && !c.test_failed);
  CHECK(!fan_test_eval(c, 0, 1100, 1650) && c.test_failed);
  CHECK(!fan_test_eval(c, NAN, 1100, 1650) && near(c.test_rpm, 0));
  FanCheck n;
  fan_norpm_update(n, true, 0, 1000, 20000);
  CHECK(!n.norpm);
  fan_norpm_update(n, true, 0, 21001, 20000);
  CHECK(n.norpm);
  fan_norpm_update(n, true, 800, 22000, 20000);       // spinning again
  CHECK(!n.norpm && n.norpm_since == 0);
  fan_norpm_update(n, false, 0, 50000, 20000);        // should not run
  CHECK(!n.norpm);
  FanCheck z;                                         // start at millis() = 0
  fan_norpm_update(z, true, 0, 0, 20000);
  fan_norpm_update(z, true, 0, 20002, 20000);
  CHECK(z.norpm);
}

static void test_limit() {
  // 10 % stays, 100 % → limit, linear in between, unchanged below
  CHECK(near(limit_map(100, 70), 70));
  CHECK(near(limit_map(10, 70), 10));
  CHECK(near(limit_map(55, 70), 40));
  CHECK(near(limit_map(5, 70), 5));
  CHECK(near(limit_map(0, 70), 0));
  CHECK(near(limit_map(40, 100), 40));          // unchanged without limit
  CHECK(near(limit_map(100, 5), 10));           // limit never below start PWM
  CHECK(near(limit_map(150, 70), 70));
  // fan test: limit ≥ test PWM → unchanged; below scaled
  TestPlan a = test_plan(50, 1100, 1650, 70);
  CHECK(near(a.pwm, 50) && near(a.rpm_min, 1100) && near(a.rpm_max, 1650));
  TestPlan b = test_plan(50, 1100, 1650, 30);
  CHECK(near(b.pwm, 30) && near(b.rpm_min, 660) && near(b.rpm_max, 990));
}

static void test_texts() {
  CHECK(join({"Oben", "Mitte"}, " + ") == "Oben + Mitte");
  CHECK(join({}, ", ") == "");
  CHECK(limit_utf8("kurz", 250) == "kurz");
  std::string lang(300, 'x');
  CHECK(limit_utf8(lang, 250).size() == 250);
  // an umlaut exactly at the cut is not split
  std::string u = std::string(246, 'x') + "\xC3\xBC" + "yyyy";   // ü = 2 bytes from index 246
  std::string r = limit_utf8(u, 250);
  CHECK(r.size() <= 250 && r.compare(0, 246, std::string(246, 'x')) == 0 && r.substr(246) == "\xE2\x80\xA6");
}

// Temperature 20→50→20 °C in 0.5 K steps, minimum time ignored (static curve)
static void print_curve() {
  RackParams p = defaults();
  p.all_min_on_ms = 0;
  RackState st;
  std::printf("direction,temperature,stage,group,single,bottom\n");
  for (int i = 40; i <= 100; ++i) {
    RackTargets r = rack_targets(i * 0.5f, p, st, 0);
    std::printf("up,%.1f,%d,%.1f,%.1f,%.1f\n", i * 0.5f, r.stage, r.top_group, r.top_single, r.bottom);
  }
  for (int i = 100; i >= 40; --i) {
    RackTargets r = rack_targets(i * 0.5f, p, st, 0);
    std::printf("down,%.1f,%d,%.1f,%.1f,%.1f\n", i * 0.5f, r.stage, r.top_group, r.top_single, r.bottom);
  }
}

// Fan test: only readings from 13 s; with a 23 s test always exactly 2, whatever the phase
static void test_test_window() {
  CHECK(!test_sample_ok(0, 20000, 13000, 23000));          // test not started yet
  for (uint32_t phase = 0; phase < 5000; phase += 250) {
    const uint32_t start = 100000;
    int n = 0; float sum = 0;
    // sensor readings every 5 s, arbitrary offset to the start; test ends at 23 s
    for (uint32_t t = start - 5000 + phase; t <= start + 23000; t += 5000)
      if (t >= start && test_sample_ok(start, t, 13000, 23000)) test_sample_add(sum, n, 1375.0f);
    CHECK(n == 2);
    CHECK(near(test_mean(sum, n), 1375.0f));
  }
  float sum = 0; int n = 0;
  test_sample_add(sum, n, NAN);                     // invalid reading does not count
  CHECK(n == 0 && std::isnan(test_mean(sum, n)));   // no reading → test failed
  test_sample_add(sum, n, 1600.0f); test_sample_add(sum, n, 1200.0f);
  CHECK(near(test_mean(sum, n), 1400.0f));
}

int main(int argc, char **argv) {
  if (argc > 1 && std::strcmp(argv[1], "--curve") == 0) {
    print_curve();
    return 0;
  }
  test_basics();
  test_ramp();
  test_rack();
  test_inv();
  test_fan_check();
  test_test_window();
  test_limit();
  test_texts();
  if (failures == 0) std::printf("All tests OK\n");
  return failures == 0 ? 0 : 1;
}
