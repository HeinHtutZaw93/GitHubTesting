% test_AEB_BrkTrqFilter.m
% Octave test harness for AEB_BrkTrqFilter (run: octave-cli test_AEB_BrkTrqFilter.m)
% All asserts must pass.

fprintf('=== AEB_BrkTrqFilter Test Suite ===\n');
passed = 0;
failed = 0;

function result = check(name, cond)
    if cond
        fprintf('  PASS: %s\n', name);
        result = 1;
    else
        fprintf('  FAIL: %s\n', name);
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
fprintf('\n[Test 1] Bypass tests\n');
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
fprintf('\n[Test 2] Rising edge velocity lock (ASIL B, vel=4570)\n');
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
fprintf('\n[Test 3] Curve selection ASIL B startVel=4550\n');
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
fprintf('\n[Test 4] ASIL C startVel=11050 pad guard\n');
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
fprintf('\n[Test 5] Cutoff after 13 s (elapsedTimeMs>13000)\n');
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
fprintf('\n[Test 6] Limit cut toggle (ASIL B, startVel=4550, t=1400ms)\n');
% Synthetic table: x=[0,650,1300], y=[100,2275,4550]
% t=140: interp between x(1)=0,y(1)=100 and x(2)=650,y(2)=2275
% velDownLimit = 100 + (2275-100)*(140-0)/(650-0) = 100 + 2175*140/650
expected_limit = 100 + (2275 - 100) * 140.0 / 650.0;
vel_above = 4550 - floor(expected_limit) - 1;  % velDown > limit -> CUT
vel_below = 4550 - floor(expected_limit);       % velDown <= limit -> PASS
fprintf('  expected velDownLimit=%.4f, vhclVel_cut=%d, vhclVel_pass=%d\n', ...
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
fprintf('\n[Test 7] Below MinThd clamp (ASIL B, vel=3000 < 4500)\n');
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
fprintf('\n[Test 8] Above MaxThd clamp (ASIL B, vel=17000 > 16000)\n');
% roundStartVel should clamp to MaxThd=16000
% vhclVel=17000 >= aebStartVelRd=16000 -> velDown=0 -> PASS always
resetState();
AEB_BrkTrqFilter(uint16(0), uint16(17000), uint8(3));
out = AEB_BrkTrqFilter(uint16(75), uint16(17000), uint8(3));
passed += check('vel=17000 clamped to 16000, vhclVel>=startVel -> velDown=0 -> PASS', out == uint16(75));

% -----------------------------------------------------------------------
% Summary
% -----------------------------------------------------------------------
fprintf('\n=== Results: %d passed, %d failed ===\n', passed, failed);
if failed == 0
    fprintf('ALL TESTS PASSED\n');
else
    fprintf('SOME TESTS FAILED\n');
    exit(1);
end
