#!/usr/bin/env python3
"""Step the arming, radio kill and motor gate logic from the exported netlists.

Logic model only: no analog behaviour, noise or real part timing. Run it with the slowest and fastest one-shot tolerance.
Usage: sim_arming.py carrier.net power-board.net
"""
import re, sys
def load(f):
    t = open(f).read(); pin = {}
    for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)(?=\n    \(net |\Z)', t, re.S):
        for p in re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', m[2]): pin[p] = m[1].split('/')[-1]
    return pin, dict(re.findall(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', t))
PIN, VAL = load(sys.argv[1]); PPIN, PVAL = load(sys.argv[2])
num = lambda s: float(re.match(r'[\d.]+', s)[0]) * {'k': 1e3, 'M': 1e6, 'n': 1e-9, 'u': 1e-6}.get(re.match(r'[\d.]+(.)', s)[1], 1)
def other(net, kind):
    """Value of the one resistor or capacitor on a timing net."""
    return next(num(VAL[r]) for (r, _), n in PIN.items() if n == net and r.startswith(kind))
DT = 10e-6
class Sim:
    def __init__(s, tol):
        s.v = {'GND': 0, 'V3V3_IO': 1}; s.t = 0; s.plug = s.stop = s.power = s.refresh = True; s.rx = {1: None, 2: None}; s.gate = 'V'; s.rc = 0.0; s.last = None
        s.parts = {r: v for r, v in VAL.items() if v.startswith(('SN74', '74LVC'))}
        s.width = {r: tol * other(PIN[(r, '7')], 'R') * other(PIN[(r, '7')], 'C') for r, v in s.parts.items() if '1G123' in v}
        s.end = {r: -1 for r in s.width}; s.old = {}; s.reg = {r: [1] * 8 for r, v in s.parts.items() if 'HC164' in v}   # worst case power-up state
        s.ff = {(r, h): [1, 0] for r, v in s.parts.items() if 'HC74' in v for h in (1, 2)}
    def g(s, r, p): return s.v.get(PIN.get((r, p)), 0)
    def put(s, r, p, x): s.v[PIN[(r, p)]] = int(x)
    def rise(s, r, p):
        a = s.g(r, p); o = s.old.get((r, p), a); s.old[(r, p)] = a; return a and not o
    def logic(s):
        for r, v in s.parts.items():
            g = lambda p: s.g(r, p)
            if '1G123' in v:
                assert g('1') == 0 and g('3') == 1
                if s.rise(r, '2'): s.end[r] = s.t + s.width[r]
                s.put(r, '5', s.t < s.end[r])
            elif 'HC14P' in v:
                for a, y in (('1','2'), ('3','4'), ('5','6'), ('9','8')): s.put(r, y, not g(a))
            elif 'HC164' in v:
                if s.rise(r, '8'): s.reg[r] = [g('1') & g('2')] + s.reg[r][:7]
                if not g('9'): s.reg[r] = [0] * 8
                for k, p in enumerate(('3','4','5','6')): s.put(r, p, s.reg[r][k])
            elif 'HC21' in v:
                s.put(r, '6', g('1') & g('2') & g('4') & g('5')); s.put(r, '8', g('9') & g('10') & g('12') & g('13'))
            elif 'HC20' in v: s.put(r, '6', not (g('1') & g('2') & g('4') & g('5')))
            elif 'HC74' in v:
                for h, (pre, clr, q, qn) in enumerate((('4','1','5','6'), ('10','13','9','8')), 1):
                    a, b = g(pre), g(clr); st = s.ff[(r, h)]
                    if not a or not b: st[:] = [int(not a), int(not b)]
                    elif st == [1, 1]: st[:] = [0, 1]
                    s.put(r, q, st[0]); PIN[(r, qn)].startswith('unconnected') or s.put(r, qn, st[1])
            elif '1G17' in v: s.put(r, '4', s.rc > .5)
            elif '1G02' in v: s.put(r, '4', not (g('1') | g('2')))
            elif '1G08' in v: s.put(r, '4', g('1') & g('2'))
            elif '1G10' in v: s.put(r, '4', not (g('1') & g('3') & g('6')))
        s.v['ARMED_J'] = s.v.get('ARMED', 0)   # R433
        assert (PIN[('R422', '1')], PIN[('R422', '2')]) == ('RADIO2_OK', 'RADIO2_ARM'); s.v['RADIO2_ARM'] = s.v.get('RADIO2_OK', 0)
        # power board: loop source, plug, stop switch, back over the stack connector
        w = {'LOOP_SRC': 1, PPIN[('J200', '5')]: s.v[PIN[('J60', '5')]]}
        for closed, j in ((s.plug, 'J206'), (s.stop, 'J207')):
            for a, b in (('1','2'), ('3','4')): w[PPIN[(j, b)]] = w.get(PPIN[(j, a)], 0) if closed else 0
        s.v[PIN[('J60', '3')]] = w[PPIN[('J200', '3')]]; s.v[PIN[('J60', '7')]] = w[PPIN[('J200', '7')]]
    def run(s, sec):
        for _ in range(round(sec / DT)):
            s.t += DT; ph = s.t % .02
            for n, us in s.rx.items(): s.v[f'PWM{n}_F'] = int(us == 'high' or isinstance(us, (int, float)) and ph < us * 1e-6)
            s.v['PWRGD_PL'] = int(s.power); s.v['esc_refresh'] = int(s.t % .002 < .001) if s.refresh is True else s.refresh
            s.rc += (s.v.get('LOOP_IN', 0) - s.rc) * DT / .01
            # evaluate only when an input or a timer changed; the logic settles within 8 passes
            now = (tuple(s.v[k] for k in ('PWM1_F','PWM2_F','PWRGD_PL','esc_refresh')), s.rc > .5, s.plug, s.stop, tuple(s.t < e for e in s.end.values()))
            if now != s.last:
                s.last = now
                for _ in range(8): s.logic()
        s.v['open'] = int(not s.v['GATE_BLOCK']); return s.v['open']
bad = 0
def ok(c, m):
    global bad; print('ok  ' if c else 'FAIL', m); bad += not c
for tol in (.88, 1, 1.12):
    print(f'one-shot width x {tol}'); LOW, MID, HIGH = 1000, 1500, 2000
    def armed(rx=(LOW, LOW)):
        s = Sim(tol); s.rx = dict(zip((1, 2), rx)); s.run(.4); return s
    s = armed(); ok(s.v['open'] == 1, 'arms with both radios at not-kill')
    for rx in ((None, LOW), (LOW, None), (MID, LOW), (LOW, MID), (HIGH, LOW), (LOW, HIGH), ('high', LOW), (LOW, 'high')): ok(armed(rx).v['open'] == 0, f'refuses to arm with radios {rx}')
    for n in (1, 2):
        for us in (None, MID, 'high'): s = armed(); s.rx[n] = us; ok(s.run(1) == 1, f'radio {n} going to {us} in flight keeps the motors on')
        s = armed(); s.rx[n] = HIGH; ok(s.run(.12) == 0, f'radio {n} kill cuts within 0.12 s'); s.rx[n] = LOW; ok(s.run(.4) == 0, 'releasing the kill does not re-arm')
        s.plug = False; s.run(.1); s.plug = True; ok(s.run(.3) == 1, 'pulling and refitting the plug re-arms')
        s = armed(); s.rx = {1: None, 2: None}; s.rx[n] = HIGH; ok(s.run(.2) == 0, f'radio {n} kill works with the other radio lost')
        s = armed(); s.rx[n] = HIGH; s.run(.05); s.rx[n] = LOW; ok(s.run(.3) == 1, 'a kill of 3 frames or fewer is ignored')
    s = armed(); s.rx = {1: None, 2: None}; ok(s.run(2) == 1, 'losing both radios keeps the motors on')
    for a in ('plug', 'stop'): s = armed(); setattr(s, a, False); ok(s.run(.001) == 0, f'opening the {a} cuts within 1 ms')
    s = armed(); s.power = False; ok(s.run(.001) == 0, 'FPGA power loss cuts')
    for x in (0, 1): s = armed(); s.refresh = x; ok(s.run(.0062) == 0, f'refresh stuck at {x} cuts within 6.2 ms')
    s = Sim(tol); s.plug = False; s.rx = {1: LOW, 2: LOW}; ok(s.run(.4) == 0, 'stays blocked with the plug out')
print('FAILS', bad); sys.exit(bool(bad))
