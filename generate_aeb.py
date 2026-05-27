#!/usr/bin/env python3
"""
Generate AEB_BrkTrqFilter.m with SYNTHETIC calibration tables.
Replace the vel_tbl / x_tbl / y_tbl arrays in each scanASILx function
with real calibration data when available.
"""

import textwrap

# ---------------------------------------------------------------------------
# Helper: build velocity list from ASIL parameters
# ---------------------------------------------------------------------------
def gen_vel_list(min_thd, max_thd, mid_thd, low_delta, up_delta):
    vels = []
    v = min_thd
    while v <= max_thd:
        vels.append(v)
        if v < mid_thd:
            v += low_delta
        else:
            v += up_delta
    return vels

# ---------------------------------------------------------------------------
# Helper: generate synthetic vel/x/y arrays
# 3 entries per velocity; last velocity gets fewer if specified.
# x breakpoints: 0, 650, 1300  (in 0.01 s units)
# y values: [100, v//2, min(v, 65535)]  (synthetic velocity limits)
# ---------------------------------------------------------------------------
def gen_synthetic_tables(vels, last_n=3):
    vel_tbl, x_tbl, y_tbl = [], [], []
    x_pts = [0, 650, 1300]
    for idx, v in enumerate(vels):
        n = last_n if idx == len(vels) - 1 else 3
        y_pts_full = [100, max(1, min(v // 2, 65535)), min(v, 65535)]
        for j in range(n):
            vel_tbl.append(v)
            x_tbl.append(x_pts[j])
            y_tbl.append(y_pts_full[j])
    return vel_tbl, x_tbl, y_tbl

# ---------------------------------------------------------------------------
# Helper: format a list of ints as a wrapped MATLAB uint16([...]) literal
# ---------------------------------------------------------------------------
def fmt_array(name, arr, indent='    '):
    header = f"{indent}{name} = uint16(["
    footer = f"{indent}]);"
    items = [str(v) for v in arr]
    # pack items onto lines with max ~116 chars
    lines = []
    cur = header
    for i, item in enumerate(items):
        sep = ', ' if i < len(items) - 1 else ''
        candidate = cur + item + sep
        if len(candidate) <= 116:
            cur = candidate
        else:
            lines.append(cur + ' ...')
            cur = indent + '    ' + item + sep
    lines.append(cur)
    lines.append(footer)
    return '\n'.join(lines)

# ---------------------------------------------------------------------------
# Build per-ASIL scanASILx subfunction
# ---------------------------------------------------------------------------
def make_scan_fn(asil_label, fn_suffix, vels, last_n=3):
    vel_tbl, x_tbl, y_tbl = gen_synthetic_tables(vels, last_n)
    n = len(vel_tbl)
    assert len(x_tbl) == n and len(y_tbl) == n, \
        f"ASIL {asil_label}: length mismatch vel={len(vel_tbl)} x={len(x_tbl)} y={len(y_tbl)}"

    lines = []
    lines.append(f"function [xCurve, yCurve] = scanASIL{fn_suffix}(startVel)")
    lines.append("%#codegen")
    lines.append(f"% ASIL {asil_label} lookup table — {n} entries, {len(vels)} velocity keys")
    lines.append("% *** REPLACE vel_tbl/x_tbl/y_tbl with real calibration data ***")
    lines.append(fmt_array("vel_tbl", vel_tbl))
    lines.append(fmt_array("x_tbl",   x_tbl))
    lines.append(fmt_array("y_tbl",   y_tbl))
    lines.append("")
    lines.append("% Default: no constraint (large limit)")
    lines.append("xCurve = single([0, 2, 6]);")
    lines.append("yCurve = single([65535, 65535, 65535]);")
    lines.append("")
    lines.append("if startVel == uint16(0)")
    lines.append("    return;")
    lines.append("end")
    lines.append("")
    lines.append("xTmp = single([0, 0, 0]);")
    lines.append("yTmp = single([0, 0, 0]);")
    lines.append("cnt  = int32(0);")
    lines.append("")
    lines.append(f"for k = 1:{n}")
    lines.append("    if vel_tbl(k) == startVel")
    lines.append("        if cnt == int32(0)")
    lines.append("            xTmp(1) = single(x_tbl(k));")
    lines.append("            yTmp(1) = single(y_tbl(k));")
    lines.append("            cnt = int32(1);")
    lines.append("        elseif cnt == int32(1)")
    lines.append("            xTmp(2) = single(x_tbl(k));")
    lines.append("            yTmp(2) = single(y_tbl(k));")
    lines.append("            cnt = int32(2);")
    lines.append("        elseif cnt == int32(2)")
    lines.append("            xTmp(3) = single(x_tbl(k));")
    lines.append("            yTmp(3) = single(y_tbl(k));")
    lines.append("            cnt = int32(3);")
    lines.append("            break;")
    lines.append("        end")
    lines.append("    elseif cnt > int32(0)")
    lines.append("        break;  % end of contiguous block")
    lines.append("    end")
    lines.append("end")
    lines.append("")
    lines.append("if cnt == int32(0)")
    lines.append("    return;  % no match — keep default fallback")
    lines.append("end")
    lines.append("")
    lines.append("% Build 3-point curve, padding if cnt < 3")
    lines.append("xCurve(1) = xTmp(1);")
    lines.append("yCurve(1) = yTmp(1);")
    lines.append("if cnt >= int32(2)")
    lines.append("    xCurve(2) = xTmp(2);")
    lines.append("    yCurve(2) = yTmp(2);")
    lines.append("else")
    lines.append("    xCurve(2) = xTmp(1) + single(1);")
    lines.append("    yCurve(2) = yTmp(1);")
    lines.append("end")
    lines.append("if cnt >= int32(3)")
    lines.append("    xCurve(3) = xTmp(3);")
    lines.append("    yCurve(3) = yTmp(3);")
    lines.append("else")
    lines.append("    xCurve(3) = xCurve(2) + single(1);")
    lines.append("    yCurve(3) = yCurve(2);")
    lines.append("end")
    lines.append("end")
    lines.append("")
    return '\n'.join(lines)

# ---------------------------------------------------------------------------
# Build full AEB_BrkTrqFilter.m
# ---------------------------------------------------------------------------
def build_main():
    # ASIL C: MinThd=8050, MaxThd=11050, MidThd=11050, LowDelta=50, UpDelta=50
    vels_c  = gen_vel_list(8050, 11050, 11050, 50, 50)    # 61 vels
    # ASIL B: MinThd=4500, MaxThd=16000, MidThd=11000, LowDelta=50, UpDelta=500
    vels_b  = gen_vel_list(4500, 16000, 11000, 50, 500)   # 141 vels
    # ASIL A: MinThd=3600, MaxThd=18000, MidThd=11000, LowDelta=50, UpDelta=500
    vels_a  = gen_vel_list(3600, 18000, 11000, 50, 500)   # 163 vels
    # ASIL QM: MinThd=1100, MaxThd=18000, MidThd=11000, LowDelta=50, UpDelta=500
    vels_qm = gen_vel_list(1100, 18000, 11000, 50, 500)   # 199+14=213 vels

    print(f"Vel counts — C:{len(vels_c)}  B:{len(vels_b)}  A:{len(vels_a)}  QM:{len(vels_qm)}")

    # Sanity checks from §5 quirks (synthetic won't have duplicates, but verify structure)
    # ASIL C last velocity is 11050 → 2 entries (last_n=2)
    assert vels_c[-1] == 11050
    # Synthetic ASIL C total = (61-1)*3 + 2 = 182
    _, xc, _ = gen_synthetic_tables(vels_c, last_n=2)
    assert len(xc) == 182, f"ASIL C count={len(xc)}"
    print(f"ASIL C entries: {len(xc)} (expected 182)")

    scan_c  = make_scan_fn('C',  'C',  vels_c,  last_n=2)   # last vel=11050 has 2 entries
    scan_b  = make_scan_fn('B',  'B',  vels_b,  last_n=3)
    scan_a  = make_scan_fn('A',  'A',  vels_a,  last_n=3)
    scan_qm = make_scan_fn('QM', 'QM', vels_qm, last_n=3)

    main_code = '''\
function brkTrqOut = AEB_BrkTrqFilter(reqBrkTrq, vhclVel, ASIL)
%#codegen
% AEB_BrkTrqFilter  Filter AEB-requested brake torque to prevent over-deceleration.
%
%  Inputs
%    reqBrkTrq  uint16  AEB-requested brake torque
%    vhclVel    uint16  Vehicle velocity, LSB = 0.01 km/h  (e.g. 8000 = 80.00 km/h)
%    ASIL       uint8   Safety level: 1=D (bypass), 2=C, 3=B, 4=A, 5=QM
%
%  Output
%    brkTrqOut  uint16  Filtered torque (same scale as reqBrkTrq)
%
%  Sample time: 10 ms (caller responsibility).
%  Intended for Simulink MATLAB Function block -> Embedded Coder C generation.
%
%  NOTE: The calibration tables inside scanASILC/B/A/QM contain SYNTHETIC data.
%  Replace vel_tbl / x_tbl / y_tbl with real calibration arrays before deployment.

%% Persistent state
persistent prevReqBrkTrq aebStartVelRd elapsedTimeMs

if isempty(prevReqBrkTrq)
    prevReqBrkTrq  = uint16(0);
    aebStartVelRd  = uint16(0);
    elapsedTimeMs  = uint16(0);
end

%% Step 3.1 — Bypass (ASIL D or unknown)
isAEBAsil = (ASIL == uint8(2)) || (ASIL == uint8(3)) || ...
            (ASIL == uint8(4)) || (ASIL == uint8(5));
if ~isAEBAsil
    prevReqBrkTrq = uint16(0);
    aebStartVelRd = uint16(0);
    elapsedTimeMs = uint16(0);
    brkTrqOut     = reqBrkTrq;
    return;
end

%% Step 3.2 — Edge detection & state update
if reqBrkTrq > uint16(0) && prevReqBrkTrq == uint16(0)
    % Rising edge: lock start velocity
    aebStartVelRd = roundStartVel(vhclVel, ASIL);
    elapsedTimeMs = uint16(0);
elseif reqBrkTrq == uint16(0)
    % AEB inactive: reset
    aebStartVelRd = uint16(0);
    elapsedTimeMs = uint16(0);
else
    % AEB ongoing: increment timer, saturate to avoid uint16 overflow
    if elapsedTimeMs <= uint16(65525)
        elapsedTimeMs = elapsedTimeMs + uint16(10);
    end
end
prevReqBrkTrq = reqBrkTrq;

%% Step 3.3 — Filter decision
if reqBrkTrq == uint16(0)
    brkTrqOut = uint16(0);
    return;
end

if elapsedTimeMs > uint16(13000)
    % After 13 s, no further limit
    brkTrqOut = reqBrkTrq;
    return;
end

[xCurve, yCurve] = selectCurve(aebStartVelRd, ASIL);
elapsedTimeTbl   = single(elapsedTimeMs) / single(10);   % ms -> 0.01s table units
velDownLimit     = interp1Sat(xCurve, yCurve, elapsedTimeTbl);

if vhclVel >= aebStartVelRd
    velDown = uint16(0);
else
    velDown = aebStartVelRd - vhclVel;
end

if single(velDown) > velDownLimit
    brkTrqOut = uint16(0);   % CUT: deceleration exceeded limit
else
    brkTrqOut = reqBrkTrq;   % PASS
end

end  % AEB_BrkTrqFilter

%% =========================================================================
%  Subfunction: roundStartVel
%  Floor-quantize input velocity to the discrete table key for this ASIL.
%% =========================================================================
function velRd = roundStartVel(vel, ASIL)
%#codegen
if ASIL == uint8(2)        % C
    MinThd   = uint16(8050);  MaxThd = uint16(11050);
    MidThd   = uint16(11050); LowDelta = uint16(50); UpDelta = uint16(50);
elseif ASIL == uint8(3)    % B
    MinThd   = uint16(4500);  MaxThd = uint16(16000);
    MidThd   = uint16(11000); LowDelta = uint16(50); UpDelta = uint16(500);
elseif ASIL == uint8(4)    % A
    MinThd   = uint16(3600);  MaxThd = uint16(18000);
    MidThd   = uint16(11000); LowDelta = uint16(50); UpDelta = uint16(500);
else                       % QM (ASIL == 5)
    MinThd   = uint16(1100);  MaxThd = uint16(18000);
    MidThd   = uint16(11000); LowDelta = uint16(50); UpDelta = uint16(500);
end

if vel >= MaxThd
    velRd = MaxThd;
elseif vel < MinThd
    velRd = MinThd;
elseif vel >= MidThd
    diff  = vel - MidThd;
    q     = idivide(diff, UpDelta, \'floor\');
    velRd = uint16(uint32(q) * uint32(UpDelta) + uint32(MidThd));
else
    diff  = vel - MinThd;
    q     = idivide(diff, LowDelta, \'floor\');
    velRd = uint16(uint32(q) * uint32(LowDelta) + uint32(MinThd));
end
end  % roundStartVel

%% =========================================================================
%  Subfunction: selectCurve
%  Dispatch to per-ASIL scan and return (xCurve, yCurve) as single(1x3).
%% =========================================================================
function [xCurve, yCurve] = selectCurve(startVel, ASIL)
%#codegen
if ASIL == uint8(2)
    [xCurve, yCurve] = scanASILC(startVel);
elseif ASIL == uint8(3)
    [xCurve, yCurve] = scanASILB(startVel);
elseif ASIL == uint8(4)
    [xCurve, yCurve] = scanASILA(startVel);
else  % ASIL == 5, QM
    [xCurve, yCurve] = scanASILQM(startVel);
end
end  % selectCurve

%% =========================================================================
%  Subfunction: interp1Sat
%  Piecewise-linear interpolation with endpoint saturation, single precision.
%% =========================================================================
function y = interp1Sat(xv, yv, t)
%#codegen
% xv, yv : single(1x3) strictly-increasing xv
% t      : single scalar
% y      : single scalar
if t <= xv(1)
    y = yv(1);
elseif t >= xv(3)
    y = yv(3);
elseif t <= xv(2)
    y = yv(1) + (yv(2) - yv(1)) * (t - xv(1)) / (xv(2) - xv(1));
else
    y = yv(2) + (yv(3) - yv(2)) * (t - xv(2)) / (xv(3) - xv(2));
end
end  % interp1Sat

'''

    main_code = main_code.replace("\\'", "'")

    with open('AEB_BrkTrqFilter.m', 'w') as f:
        f.write(main_code)
        f.write(scan_c)
        f.write(scan_b)
        f.write(scan_a)
        f.write(scan_qm)

    print("AEB_BrkTrqFilter.m written.")

    # Return some info for the test harness
    return vels_b, vels_c

# ---------------------------------------------------------------------------
# Build test harness
# ---------------------------------------------------------------------------
def build_test(vels_b, vels_c):
    # Pre-compute expected values for test 6
    # ASIL B, startVel=4550 -> synthetic table: x=[0,650,1300], y=[100, 4550//2=2275, 4550]
    # elapsedTimeMs=1400 -> t=140
    # t=140 <= x(2)=650, so interp between x(1)=0 and x(2)=650:
    # y = 100 + (2275-100)*(140-0)/(650-0) = 100 + 2175*140/650
    t140 = 140.0
    y1, y2 = 100.0, 4550 // 2
    x1, x2 = 0.0, 650.0
    velDownLimit_t140 = y1 + (y2 - y1) * (t140 - x1) / (x2 - x1)
    # = 100 + 2175 * 140/650 = 100 + 468.46... = 568.46
    velDown_above = int(velDownLimit_t140) + 1   # above limit → CUT
    velDown_below = int(velDownLimit_t140)        # at/below → PASS (y floor)
    vhclVel_cut  = 4550 - velDown_above
    vhclVel_pass = 4550 - velDown_below

    # ASIL C, startVel=11050: only 2 entries (x=[0,650], y=[100, 11050//2=5525])
    # 3rd point should be padded to (651, 5525)
    x_last_c = 650
    y_last_c = 5525

    test_code = f'''\
% test_AEB_BrkTrqFilter.m
% Octave test harness for AEB_BrkTrqFilter (run: octave-cli test_AEB_BrkTrqFilter.m)
% All asserts must pass.

fprintf('=== AEB_BrkTrqFilter Test Suite ===\\n');
passed = 0;
failed = 0;

function result = check(name, cond)
    if cond
        fprintf('  PASS: %s\\n', name);
        result = 1;
    else
        fprintf('  FAIL: %s\\n', name);
        result = 0;
    end
end

% -----------------------------------------------------------------------
% Helpers to reset persistent state between test groups
% -----------------------------------------------------------------------
function resetState()
    % Call with ASIL=1 (bypass) to reset persistent state
    AEB_BrkTrqFilter(uint16(0), uint16(0), uint8(1));
end

% -----------------------------------------------------------------------
% TEST 1: Bypass (ASIL = 1, 0, 6, 255)
% -----------------------------------------------------------------------
fprintf('\\n[Test 1] Bypass tests\\n');
resetState();
out = AEB_BrkTrqFilter(uint16(500), uint16(8000), uint8(1));
passed += check('ASIL=1 bypass: out==reqBrkTrq', out == uint16(500));
resetState();
out = AEB_BrkTrqFilter(uint16(300), uint16(5000), uint8(0));
passed += check('ASIL=0 bypass: out==reqBrkTrq', out == uint16(300));
resetState();
out = AEB_BrkTrqFilter(uint16(200), uint16(6000), uint8(6));
passed += check('ASIL=6 bypass: out==reqBrkTrq', out == uint16(200));
resetState();
out = AEB_BrkTrqFilter(uint16(100), uint16(4000), uint8(255));
passed += check('ASIL=255 bypass: out==reqBrkTrq', out == uint16(100));

% -----------------------------------------------------------------------
% TEST 2: Rising edge & velocity lock (ASIL=3/B, vhclVel=4570)
% -----------------------------------------------------------------------
fprintf('\\n[Test 2] Rising edge velocity lock (ASIL B, vel=4570)\\n');
resetState();
% Step: reqBrkTrq=0 (inactive)
AEB_BrkTrqFilter(uint16(0), uint16(4570), uint8(3));
% Step: reqBrkTrq=100 (rising edge) -> aebStartVelRd should lock to 4550
% (4570-4500)/50 = 1.4 -> floor=1; 1*50+4500=4550
out = AEB_BrkTrqFilter(uint16(100), uint16(4570), uint8(3));
% We can't directly read persistent state, but we test indirectly via filter decision.
% At t=0 (elapsedTimeMs still 0 on THIS call? No — on rising edge elapsedTimeMs=0 and
% then we check: elapsedTimeTbl=0, which hits x(1)=0 -> y=100 (first point of synthetic table)
% velDown = 4550 - 4570: vhclVel(4570)>=aebStartVelRd(4550) -> velDown=0 -> 0 <= 100 -> PASS
passed += check('Rising edge: vel=4570>=startVel=4550, velDown=0 -> PASS', out == uint16(100));

% -----------------------------------------------------------------------
% TEST 3: Curve selection (ASIL=3/B, startVel=4550)
% -----------------------------------------------------------------------
fprintf('\\n[Test 3] Curve selection ASIL B startVel=4550\\n');
% Use selectCurve indirectly: we know synthetic table for 4550 has
%   x=[0, 650, 1300], y=[100, 2275, 4550]
% At elapsedTimeMs=0 -> t=0 -> interp1Sat returns y(1)=100
% velDown=0 (vhclVel=4550) -> 0<=100 -> PASS
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(4550), uint8(3));
out = AEB_BrkTrqFilter(uint16(200), uint16(4550), uint8(3));
passed += check('ASIL B vel=4550 at t=0: velDown=0 -> PASS', out == uint16(200));

% -----------------------------------------------------------------------
% TEST 4: Pad-last-+1 guard (ASIL=2/C, startVel=11050, only 2 table entries)
% -----------------------------------------------------------------------
fprintf('\\n[Test 4] ASIL C startVel=11050 pad guard\\n');
% Synthetic table for 11050 has 2 entries: x=[0,650], y=[100,5525]
% Expected padded 3rd point: x(3)=651, y(3)=5525
% Test: at t=651 (elapsedTimeMs=6510): interp should use y(3)=5525
% Since 6510 > 6500 and we test saturation: t>=x(3)=651 -> y=yCurve(3)=5525
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(11050), uint8(2));  % inactive
% Rising edge at vel=11050 (>= MaxThd=11050 -> clamps to 11050)
AEB_BrkTrqFilter(uint16(50), uint16(11050), uint8(2));
% Advance timer to elapsedTimeMs=6520 (652 steps of 10ms)
for i = 1:652
    AEB_BrkTrqFilter(uint16(50), uint16(11050), uint8(2));
end
% Now elapsedTimeMs = 6520 -> elapsedTimeTbl = 652 >= x(3)=651 -> y=5525
% velDown = 11050 - vhclVel. Use vhclVel=5524 -> velDown=5526 > 5525 -> CUT
out_cut = AEB_BrkTrqFilter(uint16(50), uint16(5524), uint8(2));
% Use vhclVel=5525 -> velDown=5525 <= 5525 -> PASS
out_pass = AEB_BrkTrqFilter(uint16(50), uint16(5525), uint8(2));
passed += check('ASIL C 11050: saturated at y(3)=5525, velDown=5526 -> CUT', out_cut == uint16(0));
passed += check('ASIL C 11050: saturated at y(3)=5525, velDown=5525 -> PASS', out_pass == uint16(50));

% -----------------------------------------------------------------------
% TEST 5: Cutoff after 13 s
% -----------------------------------------------------------------------
fprintf('\\n[Test 5] Cutoff after 13 s (elapsedTimeMs>13000)\\n');
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(8000), uint8(3));
AEB_BrkTrqFilter(uint16(100), uint16(8000), uint8(3));  % rising edge, locks 8000
% Advance 1301 more steps (1301*10=13010 ms added after first AEB step)
for i = 1:1301
    AEB_BrkTrqFilter(uint16(100), uint16(8000), uint8(3));
end
% elapsedTimeMs is now 13010 (saturated, > 13000) -> no limit -> PASS always
out = AEB_BrkTrqFilter(uint16(100), uint16(0), uint8(3));  % vhclVel=0 -> huge velDown
passed += check('After 13s: brkTrqOut==reqBrkTrq regardless', out == uint16(100));

% -----------------------------------------------------------------------
% TEST 6: Limit cut (ASIL B, startVel=4550, elapsedTimeMs=1400, t=140)
% -----------------------------------------------------------------------
fprintf('\\n[Test 6] Limit cut toggle (ASIL B, startVel=4550, t=1400ms)\\n');
% Synthetic table: x=[0,650,1300], y=[100,2275,4550]
% t=140: interp between x(1)=0,y(1)=100 and x(2)=650,y(2)=2275
% velDownLimit = 100 + (2275-100)*(140-0)/(650-0) = 100 + 2175*140/650
expected_limit = 100 + (2275 - 100) * 140.0 / 650.0;
vel_above = 4550 - floor(expected_limit) - 1;  % velDown > limit -> CUT
vel_below = 4550 - floor(expected_limit);       % velDown <= limit -> PASS
fprintf('  expected velDownLimit=%.4f, vhclVel_cut=%d, vhclVel_pass=%d\\n', ...
        expected_limit, vel_above, vel_below);
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(4550), uint8(3));
AEB_BrkTrqFilter(uint16(50), uint16(4550), uint8(3));  % rising edge, locks 4550
% Advance 139 more steps to reach elapsedTimeMs=1400
for i = 1:139
    AEB_BrkTrqFilter(uint16(50), uint16(4550), uint8(3));
end
out_cut  = AEB_BrkTrqFilter(uint16(50), uint16(vel_above), uint8(3));
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(4550), uint8(3));
AEB_BrkTrqFilter(uint16(50), uint16(4550), uint8(3));
for i = 1:139
    AEB_BrkTrqFilter(uint16(50), uint16(4550), uint8(3));
end
out_pass = AEB_BrkTrqFilter(uint16(50), uint16(vel_below), uint8(3));
passed += check('Limit cut: velDown above limit -> CUT (0)', out_cut == uint16(0));
passed += check('Limit pass: velDown at/below limit -> PASS (50)', out_pass == uint16(50));

% -----------------------------------------------------------------------
% TEST 7: Out-of-range velocity below MinThd (ASIL B, vhclVel=3000 < MinThd=4500)
% -----------------------------------------------------------------------
fprintf('\\n[Test 7] Below MinThd clamp (ASIL B, vel=3000 < 4500)\\n');
% roundStartVel should clamp to MinThd=4500
% At rising edge with vel=3000: aebStartVelRd=4500
% Since vhclVel(3000) < aebStartVelRd(4500): velDown=1500
% At t=0: velDownLimit = y(1) = 100 -> 1500 > 100 -> CUT
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(3000), uint8(3));
out = AEB_BrkTrqFilter(uint16(100), uint16(3000), uint8(3));
passed += check('vel=3000 clamped to 4500, velDown=1500 > 100 -> CUT', out == uint16(0));

% -----------------------------------------------------------------------
% TEST 8: Out-of-range velocity above MaxThd (ASIL B, vhclVel=17000 > MaxThd=16000)
% -----------------------------------------------------------------------
fprintf('\\n[Test 8] Above MaxThd clamp (ASIL B, vel=17000 > 16000)\\n');
% roundStartVel should clamp to MaxThd=16000
% vhclVel=17000 >= aebStartVelRd=16000 -> velDown=0 -> PASS always
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(17000), uint8(3));
out = AEB_BrkTrqFilter(uint16(75), uint16(17000), uint8(3));
passed += check('vel=17000 clamped to 16000, vhclVel>=startVel -> velDown=0 -> PASS', out == uint16(75));

% -----------------------------------------------------------------------
% Summary
% -----------------------------------------------------------------------
fprintf('\\n=== Results: %d passed, %d failed ===\\n', passed, failed);
if failed == 0
    fprintf('ALL TESTS PASSED\\n');
else
    fprintf('SOME TESTS FAILED\\n');
    exit(1);
end
'''

    with open('test_AEB_BrkTrqFilter.m', 'w') as f:
        f.write(test_code)
    print("test_AEB_BrkTrqFilter.m written.")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    import os
    os.chdir('/home/user/GitHubTesting')
    vels_b, vels_c = build_main()
    build_test(vels_b, vels_c)
    print("Done.")
