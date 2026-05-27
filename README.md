# AEB_BrkTrqFilter — MATLAB Function Block

Filters AEB-requested brake torque to prevent over-deceleration.
Targets **Simulink MATLAB Function block → Embedded Coder C auto-generation**.

---

## Files

| File | Purpose |
|------|---------|
| `AEB_BrkTrqFilter.m` | Main deliverable — single self-contained file with all subfunctions and constants |
| `test_AEB_BrkTrqFilter.m` | Octave test harness (all 8 §7 test scenarios, 13 assertions) |
| `generate_aeb.py` | Python script used to generate the two `.m` files |

---

## Interface

```matlab
function brkTrqOut = AEB_BrkTrqFilter(reqBrkTrq, vhclVel, ASIL)
```

| Port | Type | Description |
|------|------|-------------|
| `reqBrkTrq` | `uint16` | AEB-requested brake torque |
| `vhclVel` | `uint16` | Vehicle velocity, LSB = 0.01 km/h (e.g. 8000 = 80.00 km/h) |
| `ASIL` | `uint8` | 1=D (bypass), 2=C, 3=B, 4=A, 5=QM |
| `brkTrqOut` | `uint16` | Filtered torque, same scale as `reqBrkTrq` |

Sample time: **10 ms** (caller responsibility).

---

## How to Use in Simulink

1. Drop a **MATLAB Function** block into your model.
2. Open the block editor and paste the entire content of `AEB_BrkTrqFilter.m`.
3. Connect ports: `reqBrkTrq` → `uint16`, `vhclVel` → `uint16`, `ASIL` → `uint8`.
4. Set block **Sample time** to `0.01` (10 ms).

Alternatively, place the file on the MATLAB path and reference `AEB_BrkTrqFilter` by filename.

---

## Calibration Data WARNING

> **The current file contains SYNTHETIC calibration tables.**
> Each `scanASILx` subfunction (C/B/A/QM) has placeholder `vel_tbl`, `x_tbl`, and `y_tbl` arrays
> with 3 breakpoints per velocity. Replace with real `RefCPConstant6/7/8` arrays before deployment.

### Replacement procedure

1. Strip `U` suffixes from raw C arrays: `sed 's/U//g'`
2. Verify equal lengths for vel/x/y within each ASIL (stop and report if mismatch).
3. Apply known quirks (§5 of prompt):
   - **ASIL C**: velocity 11050 has exactly **2** entries — handled by the pad guard.
   - **ASIL B**: if raw vel has 1527 entries with `12000` appearing 3×, insert one more `12000` → 1528 total.
   - **ASIL A**: if raw vel has 2409 entries with `5950` appearing 53×, remove one `5950` → 2408 total.
   - **ASIL QM**: verify vel/x/y lengths match.
4. Replace `vel_tbl`, `x_tbl`, `y_tbl` literals in the four `scanASILx` subfunctions.

---

## Non-Standard MATLAB Constructs & Embedded Coder Notes

| Construct | Embedded Coder behaviour |
|-----------|--------------------------|
| `%#codegen` on every function | Required; Coder emits errors for unsupported constructs. |
| `persistent` + `if isempty(...)` | Maps to `static` variables in generated C. |
| `idivide(x, d, 'floor')` | Integer floor division; maps to truncating integer divide in C. |
| `uint32` intermediates | Defensive overflow guard for `q * delta` products. |
| `single(...)` in `interp1Sat` | float32 for embedded MCU FPU; avoids `double`. |
| `if/elseif/else` ASIL dispatch | Coder specializes chains on constant inputs; `switch` avoided. |
| Fixed-size `xCurve(1x3)` arrays | No dynamic allocation; mapped to stack arrays. |
| Loop bound `1:N` with compile-time `N` | `numel(vel_tbl)` on a literal constant is compile-time → bounded loop. |

---

## Test Results

Validated with `octave-cli` (GNU Octave 8.4.0) — **13/13 passed**:

```
[Test 1] Bypass: ASIL=1,0,6,255 → PASS (4 checks)
[Test 2] Rising edge lock: vel=4570 → aebStartVelRd=4550 → PASS
[Test 3] Curve selection: ASIL B, startVel=4550 → PASS
[Test 4] Pad guard: ASIL C, 11050 has 2 entries; 3rd padded → CUT/PASS
[Test 5] 13 s cutoff: no limit after 13 s → PASS
[Test 6] Limit cut toggle: velDownLimit=568.46, vhclVel=3981 → CUT, 3982 → PASS
[Test 7] Below MinThd: vel=3000 clamped to 4500 → CUT
[Test 8] Above MaxThd: vel=17000 clamped to 16000 → PASS
=== Results: 13 passed, 0 failed ===
```

---

## Algorithm Summary

```
ASIL ∉ {2,3,4,5}  →  bypass (pass-through, reset state)

Rising edge (reqBrkTrq>0 && prev==0):  lock aebStartVelRd = roundStartVel(vhclVel, ASIL)
AEB inactive (reqBrkTrq==0):           reset aebStartVelRd, elapsedTimeMs
AEB ongoing:                           elapsedTimeMs += 10 ms (sat at 65535)

Filter:
  reqBrkTrq==0          → output 0
  elapsedTimeMs > 13000 → output reqBrkTrq (no limit after 13 s)
  otherwise:
    (xCurve, yCurve) = selectCurve(aebStartVelRd, ASIL)
    velDownLimit = interp1Sat(xCurve, yCurve, elapsedTimeMs/10)
    velDown = max(0, aebStartVelRd - vhclVel)
    velDown > velDownLimit → CUT (output 0)
    velDown ≤ velDownLimit → PASS (output reqBrkTrq)
```
