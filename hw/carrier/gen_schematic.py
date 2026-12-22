#!/usr/bin/env python3
"""Generate the K26 carrier KiCad project (root, power, SOM connector, Ethernet/microSD and sensor sheets).

Every pin is wired by net name, so NETS below is the readable form of the schematic.
Usage: gen_schematic.py OUTDIR
"""
import csv, re, sys, uuid, pathlib
LIB = pathlib.Path('/usr/share/kicad/symbols')
NS = uuid.UUID('6f1d2a52-5d0b-4d0e-9d6c-0c26ca221e09')
uid = lambda s: str(uuid.uuid5(NS, s))
PROJ = 'k26-carrier'
ROOT = uid('root')
HERE = pathlib.Path(__file__).resolve().parent

def block(t, i):
    d = 0; q = False; j = i
    while True:
        c = t[j]
        if c == '"' and t[j-1] != '\\': q = not q
        elif not q:
            d += (c == '(') - (c == ')')
            if d == 0: return t[i:j+1]
        j += 1

def stock(lib, name):
    t = (LIB / f'{lib}.kicad_sym').read_text()
    b = block(t, t.index(f'(symbol "{name}"'))
    m = re.search(r'\(extends "([^"]+)"\)', b)
    if m:
        base = m[1]; bb = block(t, t.index(f'(symbol "{base}"'))
        b = bb.replace(f'"{base}_', f'"{name}_').replace(f'(symbol "{base}"', f'(symbol "{name}"', 1)
    return b.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)

def custom(name, left, right):
    """Box symbol. left/right: list of (number, name, type) or None for a gap."""
    n = max(len(left), len(right)); top = (n + 1) // 2 * 2.54; bot = top - (n + 1) * 2.54; w = 12.7
    p = []
    for side, lst in ((-1, left), (1, right)):
        for k, e in enumerate(lst):
            if not e: continue
            y = top - (k + 1) * 2.54
            p.append(f'(pin {e[2]} line (at {side*(w+2.54):.2f} {y:.2f} {0 if side<0 else 180}) (length 2.54)'
                     f' (name "{e[1]}" (effects (font (size 1.27 1.27)))) (number "{e[0]}" (effects (font (size 1.27 1.27)))))')
    f = lambda k, v, y, h='': f'(property "{k}" "{v}" (at 0 {y:.2f} 0) (effects (font (size 1.27 1.27)){h}))'
    return (f'(symbol "carrier:{name}" (in_bom yes) (on_board yes) {f("Reference","U",top+1.27)} {f("Value",name,bot-1.27)}'
            f' {f("Footprint","",0," hide")} {f("Datasheet","",0," hide")}'
            f' (symbol "{name}_0_1" (rectangle (start {-w} {top:.2f}) (end {w} {bot:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))'
            f' (symbol "{name}_1_1" {" ".join(p)}))')

I, O, P, PO, OC, PI = 'input', 'output', 'passive', 'power_out', 'open_collector', 'power_in'
SYM = {k: stock(*k.split(':')) for k in ['Device:R','Device:R_Shunt','Device:C','Device:C_Polarized','Device:L','Device:LED','Device:Fuse',
       'Device:D_TVS','Connector:TestPoint','Connector_Generic:Conn_01x02','power:GND','power:PWR_FLAG',
       'Power_Management:TPS26630RGE','Transistor_FET:CSD19537Q3','Transistor_FET:CSD18563Q5A','Transistor_FET:BSS138']}
SYM['carrier:LM5148RGYR'] = custom('LM5148RGYR',
  [('12','VIN',PI),('19','EN',I),('16','VCCX',PI),('9','VCC',PO),('8','VDDA',PO),('6','FB',I),('5','EXTCOMP',P),('4','RT',P),('3','CNFG',P),('18','PFM/SYNC',I),('7','AGND',PI),('10','PGND',PI),('25','EP',P)],
  [('15','CBOOT',P),('13','HO',O),('14','SW',P),('11','LO',O),('20','ISNS+',I),('21','VOUT',I),('17','PG/SYNCOUT',OC),None,('1','NC',P),('2','NC',P),('22','NC',P),('23','NC',P),('24','NC',P)])
SYM['carrier:TPS628503QDRLRQ1'] = custom('TPS628503QDRLRQ1',
  [('1','VIN',PI),('2','EN',I),('3','MODE/SYNC',I),('4','COMP/FSET',I),('8','GND',PI)],
  [('7','SW',O),None,('5','FB',I),None,('6','PG',OC)])
SYM['carrier:INA226AIDGSR'] = custom('INA226AIDGSR',
  [('10','IN+',I),('9','IN-',I),('8','VBUS',I),('2','A0',I),('1','A1',I)],
  [('6','VS',PI),('5','SCL',I),('4','SDA','bidirectional'),('3','ALERT',OC),('7','GND',PI)])
SYM['carrier:INA228AIDGSR'] = SYM['carrier:INA226AIDGSR'].replace('INA226AIDGSR', 'INA228AIDGSR')   # same pinout
SYM['carrier:TPS7A2033PDBVR'] = custom('TPS7A2033PDBVR', [('1','IN',PI),('3','EN',I),('2','GND',PI)], [('5','OUT',PO),None,('4','NC','no_connect')])
SYM['carrier:TPS2553DBVR'] = custom('TPS2553DBVR', [('1','IN',PI),('3','EN',I),('2','GND',PI)], [('6','OUT',PO),('4','~{FAULT}',OC),('5','ILIM',P)])

GLOBAL = {'PWRGD_PL','VBAT_RAW','VBAT_LOGIC','VCC_SOM_5V','V5_AUX','V3V3_IO','V3V3_A','V3V3_B','HK_I2C_SCL','HK_I2C_SDA','PWROFF_C2M_L',
          'VCCOEN_PL_M2C','V3V3_IO_PG','V5_BUCK','V1V8_A','V1V8_B','PWR_ALERT_N','EFUSE_FLT_N','V5_AUX_FLT_N','LOOP_OK','KILL1','KILL2','RADIO1_OK','RADIO2_OK','V9_VIDEO'}
NC = 'NC'
SHEETS = {'power': ([], []), 'som': ([], []), 'io': ([], []), 'sensors': ([], []), 'pods': ([], []), 'motors': ([], []), 'radio': ([], []), 'interfaces': ([], []), 'links': ([], []), 'lanepower': ([], []), 'pdb': ([], [])}
PDB = {'pdb'}   # sheets of the separate power distribution board; every other sheet belongs to the carrier
PARTS, TEXT = SHEETS['power']
LATER = False; DNP = set()   # parts added while LATER is True have pads but are not fitted on the small vehicle
def add(sym, ref, val, at, nets, fp='', mpn='', unit=1):
    for q in PARTS: assert q[3] != at, f'{ref} is drawn on top of {q[1]}'   # stacked pins would short their nets
    PARTS.append((sym, ref, val, at, nets, fp, mpn, unit))
    if LATER: DNP.add(ref)
RF = {'1206':'Resistor_SMD:R_1206_3216Metric','0402':'Resistor_SMD:R_0402_1005Metric','2512':'Resistor_SMD:R_2512_6332Metric','0612':'Resistor_SMD:R_0612_1632Metric'}
CF = {'1206':'Capacitor_SMD:C_1206_3216Metric','0402':'Capacitor_SMD:C_0402_1005Metric','0603':'Capacitor_SMD:C_0603_1608Metric','0805':'Capacitor_SMD:C_0805_2012Metric','1210':'Capacitor_SMD:C_1210_3225Metric'}
def R(ref, val, at, a, b, s='0402', mpn=''): add('Device:R', ref, val, at, {'1':a,'2':b}, RF[s], mpn)
def C(ref, val, at, a, b='GND', s='0402', mpn=''): add('Device:C', ref, val, at, {'1':a,'2':b}, CF[s], mpn)
def TP(ref, at, net): add('Connector:TestPoint', ref, net, at, {'1':net}, 'TestPoint:TestPoint_Pad_D1.0mm')
def FL(n, at, net): add('power:PWR_FLAG', f'#FLG{n:02d}', 'PWR_FLAG', at, {'1':net})
def fet(ref, part, at, g, d, s, fp, mpn): add('Transistor_FET:'+part, ref, part, at, {'1':s,'2':s,'3':s,'4':g,'5':d}, fp, mpn)

# ---- 1. input protection
TEXT.append((20, 20, '1. INPUT PROTECTION   battery to VBAT_LOGIC. Reverse polarity, surge, inrush, 4.9 A limit'))
add('Connector_Generic:Conn_01x02','J1','LOGIC_BATT',(35,50),{'1':'VBAT_RAW','2':'GND'},'Connector_AMASS:AMASS_XT30UPB-M_1x02_P5.0mm_Vertical','XT30UPB-M')
add('Device:Fuse','F1','10A 63V',(55,50),{'1':'VBAT_RAW','2':'VBAT_FUSED'})
add('Device:D_TVS','D1','SMCJ33CA',(82,50),{'1':'VBAT_FUSED','2':'GND'},'Diode_SMD:D_SMC','SMCJ33CA-13-F')
C('C1','1uF 100V',(105,50),'VBAT_FUSED',s='1210')
fet('Q1','CSD19537Q3',(125,50),'EF_BGATE','EF_IN','VBAT_FUSED','Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET','CSD19537Q3')
add('Transistor_FET:BSS138','Q2','BSS138',(155,50),{'1':'EF_DRV','2':'VBAT_FUSED','3':'EF_BGATE'},'Package_TO_SOT_SMD:SOT-23','BSS138')
# pin 12 (SHDN) open = enabled, the chip holds it at about 2.7 V
add('Power_Management:TPS26630RGE','U1','TPS26630RGER',(75,105),{'1':'EF_IN','2':'EF_IN','3':'EF_BGATE','4':'EF_DRV','5':'VBAT_FUSED','6':'EF_UVLO','7':'EF_OVP','8':'GND','9':'EF_DVDT','10':'EF_ILIM','11':'GND','12':NC,'13':NC,'14':'EFUSE_FLT_N','15':'EF_PGTH','16':'EFUSE_PG','17':'VBAT_LOGIC','18':'VBAT_LOGIC','19':NC,'20':NC,'21':NC,'22':NC,'23':NC,'24':NC,'25':'GND'},
    'Package_DFN_QFN:Texas_RGE0024H_VQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias','TPS26630RGER')
R('R1','887k 1%',(125,95),'VBAT_FUSED','EF_UVLO'); R('R2','75k 1%',(140,95),'EF_UVLO','EF_OVP'); R('R3','40.2k 1%',(155,95),'EF_OVP','GND')
R('R4','499k 1%',(170,95),'VBAT_LOGIC','EF_PGTH'); R('R5','71.5k 1%',(185,95),'EF_PGTH','GND')
R('R6','3.65k 1%',(125,130),'EF_ILIM','GND'); C('C2','100nF 25V',(140,130),'EF_DVDT'); C('C3','1uF 100V',(155,130),'VBAT_LOGIC',s='1210')
R('R7','100k',(170,130),'VBAT_LOGIC','EFUSE_PG'); R('R8','10k',(185,130),'V3V3_IO','EFUSE_FLT_N')
FL(1,(175,50),'VBAT_RAW'); FL(2,(190,50),'GND'); FL(3,(35,95),'EF_IN'); FL(4,(20,95),'VBAT_FUSED')

# ---- 2. 5 V buck
TEXT.append((215, 20, '2. 5 V BUCK   TI LM5148 datasheet Design 3 (5 V, 10 A, 440 kHz), forced PWM'))
add('carrier:LM5148RGYR','U2','LM5148RGYR',(250,65),{'12':'VBAT_LOGIC','19':'EFUSE_PG','16':'V5_BUCK','9':'BK_VCC','8':'BK_VDDA','6':'BK_FB','5':'BK_COMP','4':'BK_RT','3':'BK_CNFG','18':'GND','7':'GND','10':'GND','25':'GND',
    '15':'BK_BOOT','13':'BK_HO','14':'BK_SW','11':'BK_LO','20':'BK_ISNS','21':'V5_BUCK','17':'PWROFF_C2M_L','1':'GND','2':'GND','22':'GND','23':'GND','24':'GND'},'','LM5148RGYR')
C('C4','4.7uF 100V X7S',(300,50),'VBAT_LOGIC',s='1210',mpn='CGA6M3X7S2A475K200'); C('C5','4.7uF 100V X7S',(315,50),'VBAT_LOGIC',s='1210',mpn='CGA6M3X7S2A475K200')
add('Device:C_Polarized','C6','120uF 50V',(330,50),{'1':'VBAT_LOGIC','2':'GND'},'Capacitor_SMD:CP_Elec_10x10.5')
fet('Q3','CSD18563Q5A',(355,50),'BK_HO','VBAT_LOGIC','BK_SW','Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A')
fet('Q4','CSD18563Q5A',(385,50),'BK_LO','BK_SW','GND','Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A')
C('C7','100nF 25V',(300,95),'BK_BOOT','BK_SW'); add('Device:L','L1','2.2uH',(315,95),{'1':'BK_SW','2':'BK_ISNS'},'','XGL6060-222MEC')
add('Device:R','R10','4mR 1% 1W',(330,95),{'1':'BK_ISNS','2':'V5_BUCK'},'','KRL2012E-M-R004-F-T5')   # 0508 size, no stock footprint
for k in range(4): C(f'C{8+k}','47uF 10V X7S',(345+15*k,95),'V5_BUCK',s='1210',mpn='CGA6P1X7S1A476M250AC')
C('C12','2.2uF 16V',(225,130),'BK_VCC',s='0603'); C('C13','100nF 25V',(240,130),'BK_VDDA')
R('R11','24.9k 1%',(255,130),'BK_VDDA','BK_FB'); R('R12','49.9k 1%',(270,130),'BK_RT','GND'); R('R13','41.2k 1%',(285,130),'BK_CNFG','GND')
R('R14','4.22k 1%',(300,130),'BK_COMP','BK_COMP_RC'); C('C14','15nF',(315,130),'BK_COMP_RC'); C('C15','150pF C0G',(330,130),'BK_COMP')
R('R16','5mR 1% 3W',(360,130),'V5_BUCK','VCC_SOM_5V','2512','WSLP25125L000FEA'); C('C16','22uF 10V',(375,130),'VCC_SOM_5V',s='1210'); C('C17','100nF 25V',(390,130),'VCC_SOM_5V')
FL(6,(405,130),'VCC_SOM_5V'); FL(10,(420,130),'V3V3_A'); FL(11,(435,130),'V3V3_B'); FL(7,(415,95),'V5_BUCK')

# ---- 3. 3.3 V I/O
TEXT.append((20, 175, '3. 3.3 V I/O   for K26 VCCO banks 43/44/45. Starts only when the SOM raises VCCOEN_PL_M2C'))
add('carrier:TPS628503QDRLRQ1','U3','TPS628503QDRLRQ1',(55,205),{'1':'V5_BUCK','2':'VCCOEN_PL_M2C','3':'V5_BUCK','4':'GND','8':'GND','7':'IO_SW','5':'IO_FB','6':'V3V3_IO_PG'},'Package_TO_SOT_SMD:SOT-583-8','TPS628503QDRLRQ1')
C('C18','22uF 10V',(100,205),'V5_BUCK',s='1210'); add('Device:L','L2','0.47uH',(115,205),{'1':'IO_SW','2':'IO_OUT'},'','XGL5020-471MEC')
for k in range(3): C(f'C{19+k}','22uF 10V',(130+15*k,205),'IO_OUT',s='1210')
R('R17','88.7k 0.1%',(175,205),'IO_OUT','IO_FB'); R('R18','19.6k 0.1%',(190,205),'IO_FB','GND')
C('C22','10pF C0G',(40,240),'IO_OUT','IO_FB'); R('R19','100k',(70,240),'VCCOEN_PL_M2C','GND')
R('R20','100k',(85,240),'V3V3_IO','V3V3_IO_PG'); R('R21','5mR 1% 3W',(100,240),'IO_OUT','V3V3_IO','2512','WSLP25125L000FEA'); C('C24','100nF 25V',(115,240),'V3V3_IO')
FL(8,(130,240),'IO_OUT'); FL(9,(145,240),'V3V3_IO')

# ---- 4. sensor and aux rails
TEXT.append((215, 175, '4. SENSOR AND AUX RAILS   separate LDO per channel, on only after V3V3_IO is good (no back-feed into the K26)'))
for u, ch, x, c in ((4,'A',240,25),(5,'B',310,27)):
    add('carrier:TPS7A2033PDBVR',f'U{u}','TPS7A2033PDBVR',(x,205),{'1':'V5_BUCK','3':'V3V3_IO_PG','2':'GND','5':f'LDO_{ch}','4':NC},'Package_TO_SOT_SMD:SOT-23-5','TPS7A2033PDBVR')
    C(f'C{c}','1uF 16V',(x-10,240),'V5_BUCK',s='0603'); C(f'C{c+1}','2.2uF 16V',(x+5,240),f'LDO_{ch}',s='0603'); R('R9' if ch=='A' else 'R31','100mR 1%',(x+20,240),f'LDO_{ch}',f'V3V3_{ch}','0612')
add('carrier:TPS2553DBVR','U6','TPS2553DBVR',(380,205),{'1':'V5_BUCK','3':'PWROFF_C2M_L','2':'GND','6':'V5_AUX','4':'V5_AUX_FLT_N','5':'AUX_ILIM'},'Package_TO_SOT_SMD:SOT-23-6','TPS2553DBVR')
C('C29','1uF 16V',(355,240),'V5_BUCK',s='0603'); C('C30','10uF 10V',(370,240),'V5_AUX',s='0805'); R('R22','20k 1%',(385,240),'AUX_ILIM','GND'); R('R23','10k',(400,240),'V3V3_IO','V5_AUX_FLT_N')

# ---- 5. monitors
TEXT.append((20, 275, '5. RAIL MONITORS   I2C 0x41, 0x44, 0x45, 0x42 (0x40 kept for battery INA228)'))
for k,(u,hi,lo,a0,a1) in enumerate(((7,'V5_BUCK','VCC_SOM_5V','V3V3_IO','GND'),(8,'IO_OUT','V3V3_IO','GND','V3V3_IO'),(9,'LDO_A','V3V3_A','V3V3_IO','V3V3_IO'),(10,'LDO_B','V3V3_B','HK_I2C_SDA','GND'))):
    x = 45 + 58*k
    add('carrier:INA226AIDGSR',f'U{u}','INA226AIDGSR',(x,305),{'10':hi,'9':lo,'8':lo,'2':a0,'1':a1,'6':'V3V3_IO','5':'HK_I2C_SCL','4':'HK_I2C_SDA','3':'PWR_ALERT_N','7':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','INA226AIDGSR')
    C(f'C{31+k}','100nF 25V',(x,340),'V3V3_IO')
R('R24','4.7k',(70,340),'V3V3_IO','HK_I2C_SCL'); R('R25','4.7k',(85,340),'V3V3_IO','HK_I2C_SDA'); R('R26','10k',(135,340),'V3V3_IO','PWR_ALERT_N')

# ---- 6. indicators
TEXT.append((270, 275, '6. TEST POINTS AND RAIL LEDS'))
for k,n in enumerate(['VBAT_LOGIC','VCC_SOM_5V','V5_AUX','V3V3_IO','V3V3_A','V3V3_B','GND','PWROFF_C2M_L','V3V3_IO_PG','EFUSE_PG']): TP(f'TP{k+1}',(278+13*k,305),n)
for k,(n,r) in enumerate((('VCC_SOM_5V','2.2k'),('V3V3_IO','1k'),('V3V3_A','1k'),('V3V3_B','1k'))):
    x = 278 + 34*k
    R(f'R{27+k}',r,(x,340),n,f'LED{k+1}_A'); add('Device:LED',f'D{2+k}','green',(x+15,340),{'2':f'LED{k+1}_A','1':'GND'},'LED_SMD:LED_0603_1608Metric')

# ==== SOM sheet ====
PARTS, TEXT = SHEETS['som']
MULTI = {}
ROWS = [r for r in csv.DictReader(open(HERE/'som240_pins.csv'))]
def som_symbol(conn):
    """One connector, one unit per column A..D, 60 pins each. Pin names are the SOM signal names."""
    w = 15.24; units = []
    for u, col in enumerate('ABCD', 1):
        ps = []
        for r in ROWS:
            if r['connector'] == conn and r['pin'][0] == col:
                y = 76.2 - 2.54 * int(r['pin'][1:])
                ps.append(f'(pin passive line (at {w+2.54:.2f} {y:.2f} 180) (length 2.54) (name "{r["signal"]}" (effects (font (size 1 1)))) (number "{r["pin"]}" (effects (font (size 1 1)))))')
        assert len(ps) == 60
        units.append(f'(symbol "{conn}_{u}_1" (rectangle (start {-w} 76.2) (end {w} -78.74) (stroke (width 0.254) (type default)) (fill (type background))) {" ".join(ps)})')
    f = lambda k, v, y, h='': f'(property "{k}" "{v}" (at 0 {y} 0) (effects (font (size 1.27 1.27)){h}))'
    return f'(symbol "carrier:{conn}" (in_bom yes) (on_board yes) {f("Reference","J",80)} {f("Value",conn,-81)} {f("Footprint","",0," hide")} {f("Datasheet","",0," hide")} {" ".join(units)})'
for c in ('SOM240_1', 'SOM240_2'): SYM['carrier:'+c] = som_symbol(c); MULTI['carrier:'+c] = (1, 2, 3, 4)

# PL port -> pin comes from the generated pin table; do not repeat it here.
def pin_table():
    t = (HERE/'../../docs/hardware/k26-custom-carrier-io-table.md').read_text(); d = {}
    for m in re.finditer(r'^\| `([^`]+)` \| \w+ \| (SOM240_\d)_([A-D])(\d+) \|', t, re.M): d[(m[2], f'{m[3]}{int(m[4]):02d}')] = m[1]
    return d
PL = pin_table(); assert len(PL) == 108
# The pods are two daisy chains, so four of the table's six pod enables are used: feed power and chain enable per bus.
POD_EN = {'obst_pod_en[0]':'obst_a_pwr_en','obst_pod_en[1]':'obst_a_chain_en','obst_pod_en[2]':None,
          'obst_pod_en[3]':'obst_b_pwr_en','obst_pod_en[4]':'obst_b_chain_en','obst_pod_en[5]':None}
PL = {k: POD_EN.get(v, v) for k, v in PL.items() if POD_EN.get(v, v)}
FIXED = {'GND':'GND','VCC_SOM':'VCC_SOM_5V','VCCO_HDA':'V3V3_IO','VCCO_HDB':'V3V3_IO','VCCO_HDC':'V3V3_IO',
  'VCCO_HPA':'V1V8_A','VCC_BATT':'GND',   # HPA = bank 66, shares the bank 64 supply; no battery: data sheet says tie to GND
  'VCCO_HPB':'V1V8_B','VCCO_HPC':'V1V8_A',                             # UG1091: HPB = bank 65, HPC = bank 64; one supply each
  'PWROFF_C2M_L':'PWROFF_C2M_L','VCCOEN_PL_M2C':'VCCOEN_PL_M2C','VCCOEN_PS_M2C':'VCCOEN_PS_M2C',
  'MODE0_C2M':'MODE0','MODE2_C2M':'MODE2','MODE3_C2M':'MODE3',           # MODE1 floats high on the SOM pull-up: 0010 = QSPI
  'JTAG_TMS_C2M':'JTAG_TMS','JTAG_TCK_C2M':'JTAG_TCK','JTAG_TDO_M2C':'JTAG_TDO','JTAG_TDI_C2M':'JTAG_TDI',
  'MIO24_I2C_SCK':'PS_I2C_SCL_1V8','MIO25_I2C_SDA':'PS_I2C_SDA_1V8','MIO36':'UART1_TXD_1V8','MIO37':'UART1_RXD_1V8',
  'MIO31_SHUTDOWN':'MIO31_SHUTDOWN','MIO35_WD_OUT':'MIO35_WD_OUT','PS_POR_L':'PS_POR_L','PS_SRST_C2M_L':'PS_SRST_L',
  'PWRGD_PL_M2C':'PWRGD_PL','PWRGD_LPD_M2C':'PWRGD_PS','PWRGD_FPD_M2C':'PWRGD_PS','PS_ERROR_OUT_M2C':'PS_ERR_OUT','PS_ERROR_STATUS_M2C':'PS_ERR_STATUS'}
# PS MIO used by the Ethernet and microSD sheet: GEM3 RGMII on 64-77, SD1 on 45-51, as on AMD's KV260.
# Reset and card power are GPIOs on 44 and 26 so that 38-43 and USB0 on 52-63 stay free.
MIO = {26:'SD_PWR_EN',44:'ETH_RST_L',45:'SD_CD_L',46:'SD_D0_H',47:'SD_D1_H',48:'SD_D2_H',49:'SD_D3_H',50:'SD_CMD_H',51:'SD_CLK_H',
  64:'ETH_TXC',65:'ETH_TXD0',66:'ETH_TXD1',67:'ETH_TXD2',68:'ETH_TXD3',69:'ETH_TX_CTL',
  70:'ETH_RXC',71:'ETH_RXD0',72:'ETH_RXD1',73:'ETH_RXD2',74:'ETH_RXD3',75:'ETH_RX_CTL',76:'ETH_MDC',77:'ETH_MDIO'}
MIO |= {38:'OSD_RX_1V8',39:'OSD_TX_1V8',40:'VIDEO_EN_1V8'}   # UART0 and one GPIO for the video transmitter
FIXED |= {f'MIO{k}': v for k, v in MIO.items()}
SOMNETS = {}
for r in ROWS:
    k = (r['connector'], r['pin']); SOMNETS[k] = PL.get(k) or FIXED.get(r['signal'], NC)
    assert not (k in PL and not r['signal'].startswith('H')), k   # PL ports only on HD or HP I/O pins
# Flight sensors on HP banks 64/65 (k26-carrier-sensors.md). 
HP = {'flow_sclk','flow_mosi','flow_cs_n','flow_miso','flow_motion','flow_rst_n','imu_c_sclk','imu_c_mosi','imu_c_cs_n','imu_c_miso','imu_c_drdy',
  *(f'obst_can_{c}_{s}' for c in 'ab' for s in ('tx','rx','stby')), *(f'obst_{c}_{s}' for c in 'ab' for s in ('pwr_en','chain_en'))}
GLOBAL |= HP | set(PL.values()) | {'VCCOEN_PS_M2C','V1V8_PS'} | set(MIO.values())
TEXT.append((20, 20, 'SOM240_1   columns A to D')); TEXT.append((300, 20, 'SOM240_2   columns A to D'))
for j, (ref, conn) in enumerate((('J2','SOM240_1'),('J3','SOM240_2'))):
    for u, col in enumerate('ABCD', 1):
        add('carrier:'+conn, ref, 'ADM6-60-01.5-L-4-0-A-TR', (40+70*(u-1)+280*j, 105), {p: n for (c, p), n in SOMNETS.items() if c == conn and p[0] == col},
            'carrier:Samtec_ADM6-60-01.5-L-4-2-A', 'ADM6-60-01.5-L-4-0-A-TR', unit=u)   # footprint drawn for the obsolete -4-2-A; confirm the land pattern against Samtec's -4-0-A drawing
TEXT.append((20, 205, 'BOOT MODE   0010 = QSPI (MODE1 floats high on the SOM)'))
for k, n in enumerate(('MODE0','MODE2','MODE3')): R(f'R{40+k}', '0R', (30+20*k, 230), n, 'GND')
R('R43', '10k', (90, 230), 'MIO31_SHUTDOWN', 'GND')
TEXT.append((20, 275, 'SOM DECOUPLING'))
for k in range(3): C(f'C{40+k}', '10uF 10V', (30+15*k, 300), 'V3V3_IO', s='0805'); C(f'C{43+k}', '100nF 25V', (75+15*k, 300), 'V3V3_IO')
C('C46', '47uF 10V X7S', (125, 300), 'VCC_SOM_5V', s='1210', mpn='CGA6P1X7S1A476M250AC'); C('C47', '100nF 25V', (140, 300), 'VCC_SOM_5V')
SYM['carrier:TPS7A2018PDBVR'] = SYM['carrier:TPS7A2033PDBVR'].replace('TPS7A2033', 'TPS7A2018')
SYM['carrier:PCA9306DCUR'] = custom('PCA9306DCUR', [('2','VREF1',PI),('3','SCL1','bidirectional'),('4','SDA1','bidirectional'),('1','GND',PI)], [('7','VREF2',P),('8','EN',I),('6','SCL2','bidirectional'),('5','SDA2','bidirectional')])
TEXT.append((190, 205, 'PS I2C, 1.8 V to 3.3 V'))
add('carrier:PCA9306DCUR','U11','PCA9306DCUR',(225,232),{'2':'V1V8_PS','3':'PS_I2C_SCL_1V8','4':'PS_I2C_SDA_1V8','1':'GND','7':'I2C_VREF2','8':'I2C_VREF2','6':'HK_I2C_SCL','5':'HK_I2C_SDA'},'Package_SO:VSSOP-8_2.3x2mm_P0.5mm','PCA9306DCUR')
R('R44','200k',(270,232),'V3V3_IO','I2C_VREF2'); C('C48','100pF C0G',(285,232),'I2C_VREF2'); C('C49','100nF 25V',(300,232),'V1V8_PS')
TEXT.append((190, 275, '1.8 V PS I/O RAIL   level shifters, Ethernet PHY I/O, JTAG and UART headers'))
add('carrier:TPS7A2018PDBVR','U12','TPS7A2018PDBVR',(225,300),{'1':'VCC_SOM_5V','3':'VCCOEN_PS_M2C','2':'GND','5':'V1V8_PS','4':NC},'Package_TO_SOT_SMD:SOT-23-5','TPS7A2018PDBVR')
C('C50','1uF 16V',(270,300),'VCC_SOM_5V',s='0603'); C('C51','2.2uF 16V',(285,300),'V1V8_PS',s='0603')
SYM['Connector_Generic:Conn_02x07_Odd_Even'] = stock('Connector_Generic','Conn_02x07_Odd_Even'); SYM['Connector_Generic:Conn_01x04'] = stock('Connector_Generic','Conn_01x04')
TEXT.append((350, 205, 'JTAG (Xilinx 2x7, 1.8 V)'))
add('Connector_Generic:Conn_02x07_Odd_Even','J4','JTAG',(380,232),{**{str(i):'GND' for i in range(1,13,2)},'13':NC,'2':'V1V8_PS','4':'JTAG_TMS','6':'JTAG_TCK','8':'JTAG_TDO','10':'JTAG_TDI','12':NC,'14':NC},'Connector_PinHeader_2.00mm:PinHeader_2x07_P2.00mm_Vertical')
TEXT.append((440, 205, 'LINUX CONSOLE (1.8 V only)'))
add('Connector_Generic:Conn_01x04','J5','UART1 1V8',(470,232),{'1':'V1V8_PS','2':'UART1_TXD_1V8','3':'UART1_RXD_1V8','4':'GND'},'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical')
TEXT.append((350, 275, 'STATUS AND RESET TEST POINTS'))
for k, n in enumerate(['PS_POR_L','PS_SRST_L','PWRGD_PS','PWRGD_PL','PS_ERR_OUT','PS_ERR_STATUS','MIO35_WD_OUT','VCCOEN_PS_M2C','VCCOEN_PL_M2C']): TP(f'TP{20+k}', (355+14*k, 300), n)

# ==== Ethernet and microSD sheet ====
PARTS, TEXT = SHEETS['io']
for k in ['Regulator_Linear:TLV75725PDBV','Regulator_Linear:TLV75710PDBV','Transistor_BJT:MMBT3904','Connector:RJ45_JK0654219','Connector:Micro_SD_Card_Det_Hirose_DM3AT']: SYM[k] = stock(*k.split(':'))
B = 'bidirectional'
SYM['carrier:DP83867CRRGZR'] = custom('DP83867CRRGZR',
  [('29','GTX_CLK',I),('28','TX_D0',I),('27','TX_D1',I),('26','TX_D2',I),('25','TX_D3',I),('37','TX_CTRL',I),None,('32','RX_CLK',O),('33','RX_D0',O),('34','RX_D1',O),('35','RX_D2',O),('36','RX_D3',O),('38','RX_CTRL',O),None,
   ('16','MDC',I),('17','MDIO',B),('43','RESET_N',I),('44','INT/PWDN',B),None,('15','X_I',I),('14','X_O',P),('18','CLK_OUT',O),('12','RBIAS',P)],
  [('1','TD_P_A',B),('2','TD_M_A',B),('4','TD_P_B',B),('5','TD_M_B',B),('7','TD_P_C',B),('8','TD_M_C',B),('10','TD_P_D',B),('11','TD_M_D',B),('47','LED_0',O),('46','LED_1',O),('45','LED_2',O),
   ('39','GPIO_0',B),('40','GPIO_1',B),('20','JTAG_CLK',I),('21','JTAG_TDO',O),('22','JTAG_TMS',I),('23','JTAG_TDI',I),
   ('3','VDDA2P5',PI),('9','VDDA2P5',PI),('6','VDD1P0',PI),('24','VDD1P0',PI),('31','VDD1P0',PI),('42','VDD1P0',PI),('19','VDDIO',PI),('30','VDDIO',PI),('41','VDDIO',PI),('13','VDDA1P8',P),('48','VDDA1P8',P),('49','EP',PI)])
SYM['carrier:NVT4858HKZ'] = custom('NVT4858HKZ',
  [('15','VCCA',PI),('3','DAT0A',B),('4','DAT1A',B),('1','DAT2A',B),('2','DAT3A',B),('16','CMDA',B),('5','CLKA',I),('6','CLK_FB',O)],
  [('14','VCCB',PI),('10','DAT0B',B),('9','DAT1B',B),('12','DAT2B',B),('11','DAT3B',B),('13','CMDB',B),('8','CLKB',O),('7','GND',PI)])
SYM['carrier:ECS-2520MV-250-CN-TR'] = custom('ECS-2520MV-250-CN-TR', [('1','EN',I),('2','GND',PI)], [('4','VDD',PI),('3','OUT',O)])

TEXT.append((20, 20, '1. GIGABIT ETHERNET PHY   RGMII to PS GEM3, MDIO address 1, 1.8 V I/O'))
pair = {'1':'ETH_MDI0_P','2':'ETH_MDI0_N','4':'ETH_MDI1_P','5':'ETH_MDI1_N','7':'ETH_MDI2_P','8':'ETH_MDI2_N','10':'ETH_MDI3_P','11':'ETH_MDI3_N'}
add('carrier:DP83867CRRGZR','U13','DP83867CRRGZR',(75,80),{'29':'ETH_TXC','28':'ETH_TXD0','27':'ETH_TXD1','26':'ETH_TXD2','25':'ETH_TXD3','37':'ETH_TX_CTL','32':'ETH_RXC','33':'ETH_RXD0','34':'ETH_RXD1','35':'ETH_RXD2','36':'ETH_RXD3','38':'ETH_RX_CTL',
    '16':'ETH_MDC','17':'ETH_MDIO','43':'ETH_RST_L','44':'ETH_INT_L','15':'ETH_CLK25','14':NC,'18':NC,'12':'ETH_RBIAS',**pair,'47':'ETH_LED_LINK','46':NC,'45':'ETH_LED_ACT','39':NC,'40':NC,
    '20':'ETH_JTCK','21':NC,'22':'ETH_JTMS','23':'ETH_JTDI','3':'V2V5_ETH','9':'V2V5_ETH','6':'V1V0_ETH','24':'V1V0_ETH','31':'V1V0_ETH','42':'V1V0_ETH','19':'V1V8_PS','30':'V1V8_PS','41':'V1V8_PS','13':NC,'48':NC,'49':'GND'},
    'Package_DFN_QFN:VQFN-48-1EP_7x7mm_P0.5mm_EP4.1x4.1mm_ThermalVias','DP83867CRRGZR')
R('R50','11k 1%',(140,45),'ETH_RBIAS','GND')
R('R51','10k 1%',(160,45),'V1V8_PS','ETH_RXD0'); R('R52','2.49k 1%',(160,80),'ETH_RXD0','GND')      # strap mode 2: address 1
R('R53','5.76k 1%',(180,45),'V1V8_PS','ETH_RX_CTL'); R('R54','2.49k 1%',(180,80),'ETH_RX_CTL','GND')  # strap mode 3: required, autonegotiation on
R('R55','2.2k',(200,45),'V1V8_PS','ETH_MDIO'); R('R56','2.2k',(215,45),'V1V8_PS','ETH_INT_L'); R('R57','10k',(230,45),'V1V8_PS','ETH_RST_L')
for k, n in enumerate(('ETH_JTCK','ETH_JTMS','ETH_JTDI')): R(f'R{58+k}','4.7k',(200+15*k,80),'V1V8_PS',n)
add('carrier:ECS-2520MV-250-CN-TR','Y1','ECS-2520MV-250-CN-TR',(180,120),{'1':'V1V8_PS','2':'GND','4':'V1V8_PS','3':'ETH_CLK25'},'Oscillator:Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm','ECS-2520MV-250-CN-TR')
C('C60','100nF 25V',(225,120),'V1V8_PS')

TEXT.append((270, 20, '2. RJ45 WITH MAGNETICS   each centre tap has its own capacitor'))
add('Connector:RJ45_JK0654219','J6','JK0654219NL',(320,60),{'11':'ETH_MDI0_P','10':'ETH_MDI0_N','4':'ETH_MDI1_P','5':'ETH_MDI1_N','3':'ETH_MDI2_P','2':'ETH_MDI2_N','8':'ETH_MDI3_P','9':'ETH_MDI3_N',
    '12':'ETH_CT0','6':'ETH_CT1','1':'ETH_CT2','7':'ETH_CT3','16':'ETH_LED1_A','15':'ETH_LED1_K','14':'ETH_LED2_A','13':'ETH_LED2_K','SH':'ETH_SHIELD'},'Connector_RJ:RJ45_Pulse_JK0654219NL_Horizontal','JK0654219NL')
for k in range(4): C(f'C{61+k}','100nF 50V',(290+15*k,120),f'ETH_CT{k}')
C('C65','1nF 2kV',(360,120),'ETH_SHIELD',s='1206'); R('R61','1M',(375,120),'ETH_SHIELD','GND','1206')
for k, (n, r1, r2) in enumerate((('LINK','R62','R63'),('ACT','R64','R65'))):
    x = 410 + 60*k
    R(r1,'330R',(x,45),'V3V3_IO',f'ETH_LED{k+1}_A'); R(r2,'10k',(x+15,45),f'ETH_LED_{n}',f'ETH_LED{k+1}_B')
    add('Transistor_BJT:MMBT3904',f'Q{5+k}','MMBT3904',(x+5,90),{'1':f'ETH_LED{k+1}_B','2':'GND','3':f'ETH_LED{k+1}_K'},'Package_TO_SOT_SMD:SOT-23','MMBT3904')

TEXT.append((20, 165, '3. PHY SUPPLIES   about 137 mA at 2.5 V and 108 mA at 1.0 V'))
for u, v, x, c in ((14,'V2V5_ETH',55,66),(15,'V1V0_ETH',55,76)):
    y = 190 if u == 14 else 245; q = {14:('TLV75725PDBV','TLV75725PDBVR'),15:('TLV75710PDBV','TLV75710PDBVR')}[u]
    add('Regulator_Linear:'+q[0],f'U{u}',q[1],(x,y),{'1':'V3V3_IO','2':'GND','3':'V3V3_IO','4':NC,'5':v},'Package_TO_SOT_SMD:SOT-23-5',q[1])
    C(f'C{c}','1uF 16V',(100,y),'V3V3_IO',s='0603'); C(f'C{c+1}','10uF 10V',(115,y),v,s='0805'); C(f'C{c+2}','10nF 25V',(130,y),v)
    for k in range(2 if u == 14 else 3): C(f'C{c+3+2*k}','1uF 16V',(145+30*k,y),v,s='0603'); C(f'C{c+4+2*k}','100nF 25V',(160+30*k,y),v)
C('C85','1uF 16V',(235,245),'V1V0_ETH',s='0603'); C('C86','100nF 25V',(250,245),'V1V0_ETH')
TEXT.append((20, 275, 'PHY 1.8 V I/O DECOUPLING'))
C('C87','10uF 10V',(30,300),'V1V8_PS',s='0805'); C('C88','10nF 25V',(45,300),'V1V8_PS')
for k in range(3): C(f'C{89+2*k}','1uF 16V',(60+30*k,300),'V1V8_PS',s='0603'); C(f'C{90+2*k}','100nF 25V',(75+30*k,300),'V1V8_PS')

TEXT.append((300, 165, '4. MICROSD   PS SD1, 3.3 V high speed only (no-1-8-v in the device tree)'))
for k, (h, t) in enumerate((('SD_D0_H','SD_D0_A'),('SD_D1_H','SD_D1_A'),('SD_D2_H','SD_D2_A'),('SD_D3_H','SD_D3_A'),('SD_CMD_H','SD_CMD_A'),('SD_CLK_H','SD_CLK_A'))): R(f'R{66+k}','33R',(310+15*k,195),h,t)
add('carrier:NVT4858HKZ','U16','NVT4858HKZ',(430,195),{'15':'V1V8_PS','3':'SD_D0_A','4':'SD_D1_A','1':'SD_D2_A','2':'SD_D3_A','16':'SD_CMD_A','5':'SD_CLK_A','6':NC,'14':'V3V3_SD','10':'SD_D0','9':'SD_D1','12':'SD_D2','11':'SD_D3','13':'SD_CMD','8':'SD_CLK','7':'GND'},'carrier:NXP_SOT1161-2_XQFN16','NVT4858HKZ')
add('Connector:Micro_SD_Card_Det_Hirose_DM3AT','J7','DM3AT-SF-PEJM5',(510,195),{'1':'SD_D2','2':'SD_D3','3':'SD_CMD','4':'V3V3_SD','5':'SD_CLK','6':'GND','7':'SD_D0','8':'SD_D1','9':'SD_CD_L','10':'GND','11':'GND'},'Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5','DM3AT-SF-PEJM5')
C('C95','1uF 16V',(310,245),'V1V8_PS',s='0603'); C('C96','100nF 25V',(325,245),'V3V3_SD'); R('R72','10k',(340,245),'V1V8_PS','SD_CD_L')
TEXT.append((300, 275, '5. CARD POWER   about 0.6 A limit, on by default, GPIO can power-cycle the card'))
add('carrier:TPS2553DBVR','U17','TPS2553DBVR',(335,300),{'1':'V3V3_IO','3':'SD_PWR_EN','2':'GND','6':'V3V3_SD','4':'SD_FLT_L','5':'SD_ILIM'},'Package_TO_SOT_SMD:SOT-23-6','TPS2553DBVR')
R('R73','10k',(380,300),'V1V8_PS','SD_PWR_EN'); R('R74','43.2k 1%',(395,300),'SD_ILIM','GND'); R('R75','10k',(410,300),'V3V3_IO','SD_FLT_L')
C('C97','1uF 16V',(425,300),'V3V3_IO',s='0603'); C('C98','10uF 10V',(440,300),'V3V3_SD',s='0805'); R('R76','1k',(455,300),'V3V3_SD','GND')
TP('TP30',(480,300),'SD_FLT_L'); TP('TP31',(494,300),'V2V5_ETH'); TP('TP32',(508,300),'V1V0_ETH'); TP('TP33',(522,300),'V3V3_SD')

# ==== Sensor sheet ====
PARTS, TEXT = SHEETS['sensors']
for k in ['Sensor_Pressure:MS5611-01BA','Sensor_Temperature:TMP117xxDRV',
          'Regulator_Linear:TLV75719PDBV','Connector:Conn_Coaxial','Connector_Generic:Conn_01x06']: SYM[k] = stock(*k.split(':'))
SYM['carrier:ICM-45686'] = custom('ICM-45686',
  [('12','CS',I),('13','SCLK',I),('14','SDI',I),('1','SDO',O),('4','INT1',O),('9','INT2',P)],
  [('8','VDD',PI),('5','VDDIO',PI),('6','GND',PI),('2','RESV',P),('3','RESV',P),('7','RESV',P),('10','RESV',P),('11','RESV',P)])
SYM['carrier:BMI088'] = custom('BMI088',
  [('14','CSB1',I),('5','CSB2',I),('8','SCK',I),('9','SDI',I),('15','SDO1','tri_state'),('10','SDO2','tri_state'),('7','PS',I),('16','INT1',O),('12','INT3',O),('1','INT2',P),('13','INT4',P)],
  [('3','VDD',PI),('11','VDDIO',PI),('4','GNDA',PI),('6','GNDIO',PI),('2','NC',P)])
SYM['carrier:BMP384'] = custom('BMP384', [('6','CSB',I),('2','SCK',I),('4','SDI',I),('5','SDO',O),('7','INT',O)], [('10','VDD',PI),('1','VDDIO',PI),('3','VSS',PI),('8','VSS',PI),('9','VSS',PI)])
SYM['carrier:TCA9617ADGKR'] = custom('TCA9617ADGKR', [('1','VCCA',PI),('2','SCLA',B),('3','SDAA',B),('4','GND',PI)], [('8','VCCB',PI),('7','SCLB',B),('6','SDAB',B),('5','EN',I)])
ZED_RSV = [8,9,10,11,13,15,16,17,18,21,22,23,24,25,28,29,30,31,35,52,54]
SYM['carrier:ZED-F9P'] = custom('ZED-F9P',
  [('43','RXD',I),('42','TXD',O),('53','TIMEPULSE',O),('49','RESET_N',I),('26','RXD2',I),('27','TXD2',O),('47','D_SEL',I),('50','SAFEBOOT_N',P),('51','EXTINT',I),('44','SDA',B),('45','SCL',B),('46','TX_READY',O),
   ('19','GEOFENCE_STAT',O),('20','RTK_STAT',O),('4','ANT_DETECT',P),('5','ANT_OFF',O),('6','ANT_SHORT_N',P),('38','V_USB',P),('39','USB_DM',P),('40','USB_DP',P)] + [(str(n),'GND',PI) for n in (1,3,12,14,32,37,41,48,55)],
  [('2','RF_IN',P),('7','VCC_RF',PO),('33','VCC',PI),('34','VCC',PI),('36','V_BCKP',PI)] + [(str(n),'RSV',P) for n in ZED_RSV])
SYM['carrier:MMC5983MA'] = custom('MMC5983MA', [('1','SCL',I),('16','SDA',B),('4','CS',I),('5','SDO',P),('15','INT',P),('10','CAP',P)] + [(str(n),'NC',P) for n in (3,6)],
  [('2','VDD',PI),('13','VDDIO',PI),('9','GND',PI),('11','GND',PI)] + [(str(n),'NC',P) for n in (7,8,12,14)])
SYM['carrier:ASM330LHHX'] = custom('ASM330LHHX', [('12','CS',I),('13','SCL/SPC',I),('14','SDA/SDI',I),('1','SDO',O),('4','INT1',O),('9','INT2',P),('10','NC',P),('11','NC',P)], [('8','VDD',PI),('5','VDDIO',PI),('6','GND',PI),('7','GND',PI),('2','MSDA',P),('3','MSCL',P)])
FLOW_NC = [5,6,8,9,10,11,12,13,14,22,23,24,25,26,27,28]
SYM['carrier:PMW3901MB'] = custom('PMW3901MB', [('19','NCS',I),('17','SCLK',I),('16','MOSI',I),('18','MISO',O),('15','MOTION',O),('7','NRESET',I),('20','LED_N',P)] + [(str(n),'NC',P) for n in FLOW_NC[:8]],
  [('2','VDD',PI),('3','VDDIO',PI),('4','VREG',P),('1','GND',PI),('21','GND',PI),('29','GND',PI)] + [(str(n),'NC',P) for n in FLOW_NC[8:]])

TEXT.append((20, 20, '1. IMU AND BAROMETER, CHANNEL A   V3V3_A, bank 43'))
add('carrier:ICM-45686','U20','ICM-45686',(55,50),{'12':'imu_a_cs_n','13':'imu_a_sclk','14':'imu_a_mosi','1':'imu_a_miso','4':'imu_a_drdy','9':NC,'8':'V3V3_A','5':'V3V3_A','6':'GND',**{str(k):NC for k in (2,3,7,10,11)}},'Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y','ICM-45686')
add('carrier:BMP384','U21','BMP384',(155,50),{'6':'air_a_cs_n','2':'air_a_sclk','4':'air_a_mosi','5':'air_a_miso','7':'air_a_drdy','10':'V3V3_A','1':'V3V3_A','3':'GND','8':'GND','9':'GND'},'','BMP384')
C('C100','100nF 25V',(30,90),'V3V3_A'); C('C101','2.2uF 16V',(45,90),'V3V3_A',s='0603'); C('C102','100nF 25V',(60,90),'V3V3_A'); R('R100','10k',(75,90),'V3V3_A','imu_a_cs_n')
C('C103','100nF 25V',(135,90),'V3V3_A'); C('C104','100nF 25V',(150,90),'V3V3_A'); R('R101','10k',(165,90),'V3V3_A','air_a_cs_n')
TEXT.append((215, 20, '2. IMU AND BAROMETER, CHANNEL B   V3V3_B, bank 44'))
add('carrier:BMI088','U22','BMI088',(250,55),{'14':'imu_b_cs_n','5':'imu_b_cs2_n','8':'imu_b_sclk','9':'imu_b_mosi','15':'imu_b_miso','10':'imu_b_miso','7':'GND','16':'imu_b_drdy','12':'imu_b_drdy2','1':NC,'13':NC,'3':'V3V3_B','11':'V3V3_B','4':'GND','6':'GND','2':'GND'},'','BMI088')
add('Sensor_Pressure:MS5611-01BA','U23','MS561101BA03-50',(350,50),{'1':'V3V3_B','2':'GND','3':'GND','4':'air_b_cs_n','5':'air_b_cs_n','6':'air_b_miso','7':'air_b_mosi','8':'air_b_sclk'},'Package_LGA:LGA-8_3x5mm_P1.25mm','MS561101BA03-50')   # PS low = SPI
C('C105','100nF 25V',(225,90),'V3V3_B'); C('C106','100nF 25V',(240,90),'V3V3_B'); R('R102','10k',(255,90),'V3V3_B','imu_b_cs_n'); R('R103','10k',(270,90),'V3V3_B','imu_b_cs2_n')
C('C107','100nF 25V',(330,90),'V3V3_B'); C('C108','100nF 25V',(345,90),'V3V3_B'); R('R104','10k',(360,90),'V3V3_B','air_b_cs_n')

for ch, u, x, r, c, j, d, l in (('a',24,60,110,110,10,10,10),('b',25,235,120,120,11,11,11)):
    A = ch.upper(); o = 'b' if ch == 'a' else 'a'; v = f'V3V3_{A}'
    TEXT.append((x-40, 115, f'{3 if ch=="a" else 4}. GNSS {A}   ZED-F9P, L1/L2 antenna, UART2 carries moving-base corrections'))
    add('carrier:ZED-F9P',f'U{u}','ZED-F9P-04B',(x,165),{'43':f'gnss_{ch}_tx','42':f'gnss_{ch}_rx','53':f'gnss_{ch}_pps','49':f'gnss_{ch}_rst_n','26':f'GNSS_{A}_RXD2','27':f'GNSS_{A}_TXD2','47':NC,'50':f'GNSS_{A}_SAFEBOOT','51':NC,'44':NC,'45':NC,'46':NC,'19':NC,'20':f'GNSS_{A}_RTK',
        '4':NC,'5':NC,'6':NC,'38':'GND','39':NC,'40':NC,**{str(n):'GND' for n in (1,3,12,14,32,37,41,48,55)},'2':f'GNSS_{A}_RFIN','7':f'GNSS_{A}_VRF','33':v,'34':v,'36':v,**{str(n):NC for n in ZED_RSV}},'RF_GPS:ublox_ZED','ZED-F9P-04B')
    y = 235
    C(f'C{c}','10uF 10V',(x-35,y),v,s='0805'); C(f'C{c+1}','100nF 25V',(x-20,y),v)
    R(f'R{r}','15R',(x-5,y),f'GNSS_{A}_VRF',f'GNSS_{A}_BIAS','1206'); C(f'C{c+2}','10nF 25V',(x+10,y),f'GNSS_{A}_BIAS')
    add('Device:L',f'L{l}','47nH',(x+25,y),{'1':f'GNSS_{A}_BIAS','2':f'GNSS_{A}_ANT'},'Inductor_SMD:L_0402_1005Metric'); C(f'C{c+3}','47pF C0G',(x+40,y),f'GNSS_{A}_ANT',f'GNSS_{A}_RFIN')
    add('Device:D_TVS',f'D{d}','TPD1E05U06',(x+72,y),{'1':f'GNSS_{A}_ANT','2':'GND'},'Diode_SMD:D_SOD-882','TPD1E05U06DPYR')
    add('Connector:Conn_Coaxial',f'J{j}',f'GNSS {A} ANT',(x+102,y),{'1':f'GNSS_{A}_ANT','2':'GND'},'Connector_Coaxial:SMA_Amphenol_132289_EdgeMount','132289')
    R(f'R{r+1}','1k',(x+60,165),f'GNSS_{A}_TXD2',f'GNSS_{o.upper()}_RXD2')
    TP(f'TP{43+3*(u-24)}',(x+75,165),f'GNSS_{A}_SAFEBOOT'); TP(f'TP{44+3*(u-24)}',(x+88,165),f'GNSS_{A}_RTK'); TP(f'TP{45+3*(u-24)}',(x+101,165),f'GNSS_{A}_RXD2')

TEXT.append((400, 20, '5. MAGNETOMETERS   onboard MMC5983MA (0x30), RM3100 on a cable'))
add('carrier:MMC5983MA','U26','MMC5983MA',(440,50),{'1':'mag_scl','16':'mag_sda','4':'V3V3_IO','5':NC,'15':'mag_drdy','10':'MAG_CAP','2':'V3V3_IO','13':'V3V3_IO','9':'GND','11':'GND',**{str(n):NC for n in (3,6,7,8,12,14)}},'Package_LGA:LGA-16_3x3mm_P0.5mm','MMC5983MA')
add('carrier:TCA9617ADGKR','U27','TCA9617ADGKR',(520,50),{'1':'V3V3_IO','2':'mag_scl','3':'mag_sda','4':'GND','5':'mag_buf_en','6':'MAG_X_SDA','7':'MAG_X_SCL','8':'V3V3_IO'},'Package_SO:VSSOP-8_3.0x3.0mm_P0.65mm','TCA9617ADGKR')
add('Connector_Generic:Conn_01x06','J12','EXT MAG',(565,50),{'1':'V3V3_MAGX','2':'MAG_X_SCL','3':'GND','4':'MAG_X_SDA','5':'GND','6':'GND'},'Connector_JST:JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal','SM06B-GHS-TB')
C('C130','10uF 10V',(415,95),'MAG_CAP',s='0805')   # set/reset coil reservoir
C('C131','100nF 25V',(429,95),'V3V3_IO'); C('C132','10uF 10V',(443,95),'V3V3_IO',s='0805'); R('R130','2.2k',(457,95),'V3V3_IO','mag_scl'); R('R131','2.2k',(471,95),'V3V3_IO','mag_sda'); R('R132','4.7k',(485,95),'mag_buf_en','GND'); R('R183','100k',(541,95),'mag_drdy','GND')   # INT floats until enabled
C('C133','100nF 25V',(499,95),'V3V3_IO'); C('C134','100nF 25V',(513,95),'V3V3_IO')
# Cable side: 47R limits a shorted cable supply to 70 mA; pull-ups come from the board rail, not the cable
R('R133','47R 1%',(415,130),'V3V3_IO','V3V3_MAGX','1206'); C('C135','1uF 16V',(430,130),'V3V3_MAGX',s='0603'); FL(42,(443,130),'V3V3_MAGX')
R('R134','2.2k',(460,130),'V3V3_IO','MAG_X_SCL'); R('R135','2.2k',(475,130),'V3V3_IO','MAG_X_SDA')
for k, n in enumerate(('SCL','SDA')): add('Device:D_TVS',f'D{26+k}','PESD5V0S1BB',(505+20*k,130),{'1':f'MAG_X_{n}','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')

TEXT.append((400, 160, '6. BOARD TEMPERATURE   housekeeping I2C 0x48, 0x49'))
for k, (u, a) in enumerate(((29,'GND'),(30,'V3V3_IO'))):   # U29 beside the IMUs, U30 beside the power stage
    add('Sensor_Temperature:TMP117xxDRV',f'U{u}','TMP117AIDRVR',(440+60*k,190),{'1':'HK_I2C_SCL','2':'GND','3':'PWR_ALERT_N','4':a,'5':'V3V3_IO','6':'HK_I2C_SDA'},'Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm','TMP117AIDRVR')
    C(f'C{138+k}','100nF 25V',(440+60*k,235),'V3V3_IO')

TEXT.append((20, 265, '7. 1.8 V BANK SUPPLIES   A for bank 64, B for bank 65, on when V3V3_IO is good. Monitors at 0x46, 0x47'))
for ch, u, y, c, r, l, a0 in (('A',31,285,160,170,12,'HK_I2C_SDA'),('B',36,345,180,180,13,'HK_I2C_SCL')):
    n = f'PL18{ch}'; v = f'V1V8_{ch}'
    add('carrier:TPS628503QDRLRQ1',f'U{u}','TPS628503QDRLRQ1',(50,y),{'1':'V5_BUCK','2':'V3V3_IO_PG','3':'V5_BUCK','4':'GND','8':'GND','7':n+'_SW','5':n+'_FB','6':NC},'Package_TO_SOT_SMD:SOT-583-8','TPS628503QDRLRQ1')
    add('carrier:INA226AIDGSR',f'U{u+1 if ch=="A" else 37}','INA226AIDGSR',(130,y),{'10':n+'_OUT','9':v,'8':v,'2':a0,'1':'V3V3_IO','6':'V3V3_IO','5':'HK_I2C_SCL','4':'HK_I2C_SDA','3':'PWR_ALERT_N','7':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','INA226AIDGSR')
    TP(f'TP{49 if ch=="A" else 51}',(175,y),v); FL(30 if ch=='A' else 37,(188,y),v); FL(38 if ch=='A' else 39,(201,y),n+'_OUT'); y += 30
    C(f'C{c}','22uF 10V',(25,y),'V5_BUCK',s='1210'); add('Device:L',f'L{l}','0.47uH',(38,y),{'1':n+'_SW','2':n+'_OUT'},'','XGL5020-471MEC')
    for k in range(3): C(f'C{c+1+k}','22uF 10V',(51+13*k,y),n+'_OUT',s='1210')
    R(f'R{r}','40.2k 0.1%',(90,y),n+'_OUT',n+'_FB'); R(f'R{r+1}','20k 0.1%',(103,y),n+'_FB','GND'); C(f'C{c+4}','10pF C0G',(116,y),n+'_OUT',n+'_FB')
    R(f'R{r+2}','20mR 1%',(142,y),n+'_OUT',v,'0612','PRL1632-R020-F-T1'); C(f'C{c+6}','100nF 25V',(155,y),'V3V3_IO')
    for k in range(3): C(f'C{c+7+k}','100nF 25V',(168+13*k,y),v)
TEXT.append((225, 285, '8. THIRD IMU   ASM330LHHX, bank 65'))
add('carrier:ASM330LHHX','U33','ASM330LHHXTR',(265,325),{'12':'imu_c_cs_n','13':'imu_c_sclk','14':'imu_c_mosi','1':'imu_c_miso','4':'imu_c_drdy','9':NC,'10':NC,'11':NC,'8':'V3V3_IO','5':'V1V8_B','6':'GND','7':'GND','2':'GND','3':'GND'},'Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y','ASM330LHHXTR')
R('R158','10k',(235,375),'V1V8_B','imu_c_cs_n'); C('C144','100nF 25V',(250,375),'V3V3_IO'); C('C145','100nF 25V',(265,375),'V1V8_B'); C('C146','10uF 10V',(280,375),'V3V3_IO',s='0805')
TEXT.append((330, 285, '9. OPTICAL FLOW   PMW3901, bank 64, faces down, SPI 2 MHz maximum'))
# VDDIO may not be below VDD, and VDD needs 1.8 V minimum, so both run at 1.9 V. LDO is enabled by V1V8_A: no drive into an unpowered bank.
add('carrier:PMW3901MB','U34','PMW3901MB-TXQT',(375,325),{'19':'flow_cs_n','17':'flow_sclk','16':'flow_mosi','18':'flow_miso','15':'flow_motion','7':'flow_rst_n','20':NC,**{str(n):NC for n in FLOW_NC},'2':'V1V9_FLOW','3':'V1V9_FLOW','4':'FLOW_VREG','1':'GND','21':'GND','29':'GND'},'','PMW3901MB-TXQT')
add('Regulator_Linear:TLV75719PDBV','U35','TLV75719PDBVR',(460,325),{'1':'V3V3_IO','2':'GND','3':'V1V8_A','4':NC,'5':'V1V9_FLOW'},'Package_TO_SOT_SMD:SOT-23-5','TLV75719PDBVR')
R('R159','10k',(335,375),'V1V8_A','flow_cs_n'); R('R160','10k',(350,375),'flow_rst_n','GND'); C('C147','100nF 25V',(365,375),'V1V9_FLOW'); C('C148','1uF 16V',(380,375),'V1V9_FLOW',s='0603'); C('C149','100nF 25V',(395,375),'V1V9_FLOW')
C('C150','4.7uF 10V',(410,375),'FLOW_VREG',s='0603'); C('C151','100nF 25V',(425,375),'FLOW_VREG'); C('C152','1uF 16V',(440,375),'V3V3_IO',s='0603')

# ==== Obstacle pod ports ====
PARTS, TEXT = SHEETS['pods']
SYM['carrier:TCAN1044AVDRQ1'] = custom('TCAN1044AVDRQ1', [('1','TXD',I),('4','RXD',O),('8','STB',I),('5','VIO',PI)], [('3','VCC',PI),('7','CANH',B),('6','CANL',B),('2','GND',PI)])
SYM['Device:D_TVS_Dual_AAC'] = stock('Device','D_TVS_Dual_AAC')
SYM['Connector_Generic:Conn_01x06'] = stock('Connector_Generic','Conn_01x06')
SYM['carrier:TPS259531DSGR'] = custom('TPS259531DSGR', [('3','IN',PI),('4','IN',PI),('2','EN/UVLO',I),('1','dVdt',P),('8','GND',PI),('9','EP',PI)], [('5','OUT',PO),('6','~{FLT}',OC),('7','ILM',P)])
SYM['Logic_LevelTranslator:SN74LVC1T45DBV'] = stock('Logic_LevelTranslator','SN74LVC1T45DBV')
for b, (ch, bank, order) in enumerate((('a',64,'front, left, down'),('b',65,'rear, right, up'))):
    A = ch.upper(); y = 20 + 195*b; u = 40 + 4*b; c = 200 + 20*b; r = 200 + 20*b; v = f'V5_OBST_{A}'; w = f'V1V8_{A}'
    TEXT.append((20, y, f'OBSTACLE CHAIN {A}   bank {bank}, CAN-FD at 2 Mbit/s, one cable: carrier to pod to pod to pod ({order}). The last pod closes its 120 ohm jumper'))
    TEXT.append((25, y+12, 'CAN-FD')); TEXT.append((165, y+12, 'SWITCHED 5 V, 2.5 A LIMIT')); TEXT.append((320, y+12, 'CHAIN ENABLE')); TEXT.append((450, y+12, 'CHAIN CONNECTOR'))
    add('carrier:TCAN1044AVDRQ1',f'U{u}','TCAN1044AVDRQ1',(60,y+35),{'1':f'OBST_{A}_TXD','4':f'obst_can_{ch}_rx','8':f'obst_can_{ch}_stby','5':w,'3':'V5_AUX','7':f'OBST_{A}_H','6':f'OBST_{A}_L','2':'GND'},'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm','TCAN1044AVDRQ1')
    C(f'C{c}','100nF 25V',(30,y+80),'V5_AUX'); C(f'C{c+1}','1uF 16V',(45,y+80),'V5_AUX',s='0603'); C(f'C{c+2}','100nF 25V',(60,y+80),w)
    R(f'R{r}','60.4R 1%',(75,y+80),f'OBST_{A}_H',f'OBST_{A}_MID','1206'); R(f'R{r+1}','60.4R 1%',(90,y+80),f'OBST_{A}_MID',f'OBST_{A}_L','1206'); C(f'C{c+3}','4.7nF 50V',(105,y+80),f'OBST_{A}_MID')
    R(f'R{r+6}','0R',(120,y+80),f'obst_can_{ch}_tx',f'OBST_{A}_TXD'); R(f'R{r+7}','10k',(135,y+80),w,f'OBST_{A}_TXD')   # remove the 0R to make this lane listen-only
    add('carrier:TPS259531DSGR',f'U{u+1}','TPS259531DSGR',(205,y+35),{'3':'V5_BUCK','4':'V5_BUCK','2':f'obst_{ch}_pwr_en','1':f'OBST_{A}_DVDT','8':'GND','9':'GND','5':v,'6':'PWR_ALERT_N','7':f'OBST_{A}_ILM'},'Package_SON:WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm_ThermalVias','TPS259531DSGR')
    C(f'C{c+4}','10uF 10V',(170,y+80),'V5_BUCK',s='0805'); R(f'R{r+2}','100k',(185,y+80),f'obst_{ch}_pwr_en','GND'); C(f'C{c+5}','3.3nF 25V',(200,y+80),f'OBST_{A}_DVDT'); R(f'R{r+3}','806R 1%',(215,y+80),f'OBST_{A}_ILM','GND')
    C(f'C{c+6}','22uF 10V',(230,y+80),v,s='1210'); C(f'C{c+7}','100nF 25V',(245,y+80),v); TP(f'TP{60+b}',(260,y+80),v); add('Device:D_TVS',f'D{22+b}','SMBJ6.0A',(280,y+80),{'1':v,'2':'GND'},'Diode_SMD:D_SMB','SMBJ6.0A')
    add('Logic_LevelTranslator:SN74LVC1T45DBV',f'U{u+2}','SN74LVC1T45DBVR',(350,y+35),{'1':w,'2':'GND','3':f'obst_{ch}_chain_en','4':f'OBST_{A}_EN_B','5':w,'6':'V3V3_IO'},'Package_TO_SOT_SMD:SOT-23-6','SN74LVC1T45DBVR')
    R(f'R{r+4}','100k',(325,y+80),f'obst_{ch}_chain_en','GND'); C(f'C{c+8}','100nF 25V',(340,y+80),w); C(f'C{c+9}','100nF 25V',(355,y+80),'V3V3_IO'); R(f'R{r+5}','330R',(370,y+80),f'OBST_{A}_EN_B',f'OBST_{A}_EN'); C(f'C{c+10}','1nF 50V',(385,y+80),f'OBST_{A}_EN')
    add('Device:D_TVS',f'D{24+b}','PESD5V0S1BB',(405,y+80),{'1':f'OBST_{A}_EN','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')
    add('Connector_Generic:Conn_01x06',f'J{20+b}',f'POD CHAIN {A}',(480,y+35),{'1':v,'2':f'OBST_{A}_H','3':f'OBST_{A}_L','4':'GND','5':'GND','6':f'OBST_{A}_EN'},'Connector_JST:JST_XA_S06B-XASK-1_1x06_P2.50mm_Horizontal','S06B-XASK-1')
    add('Device:D_TVS_Dual_AAC',f'D{20+b}','ESD2CAN24-Q1',(480,y+80),{'1':f'OBST_{A}_H','2':f'OBST_{A}_L','3':'GND'},'Package_TO_SOT_SMD:SOT-23','ESD2CAN24DBZRQ1')

# ==== Isolated links: ISO1452 (RS-485, full duplex) or ISO1044 (CAN), each with its own isolated supply ====
SYM['carrier:ISO1452DWR'] = custom('ISO1452DWR', [('1','VCC1',PI),('6','D',I),('5','DE',I),('3','R',O),('4','~{RE}',I),('2','GND1',PI),('8','GND1',PI),('7','NC','no_connect')], [('16','VCC2',PI),('11','Y',O),('12','Z',O),('14','A',I),('13','B',I),('9','GND2',PI),('15','GND2',PI),('10','NC','no_connect')])
SYM['carrier:UCC12050DVER'] = custom('UCC12050DVER', [('3','VINP',PI),('1','EN',I),('4','SYNC',I),('5','~{SYNC_OK}',OC),('2','GNDP',PI),('6','NC',P),('7','NC',P),('8','NC',P)], [('14','VISO',PO),('13','SEL',I),('15','GNDS',PI),('16','GNDS',PI),('9','GNDS',PI),('10','NC',P),('11','NC',P),('12','NC',P)])
SYM['Interface_CAN_LIN:ISO1044BD'] = stock('Interface_CAN_LIN','ISO1044BD')
SYM['Connector_Generic:Conn_01x04'] = stock('Connector_Generic','Conn_01x04')
SYM['Connector_Generic:Conn_02x20_Odd_Even'] = stock('Connector_Generic','Conn_02x20_Odd_Even')
def isolated_supply(u, c, x, y, n, g, five):
    """UCC12050: 5 V in, 3.3 V out with SEL at GNDS, 5 V out with SEL at VISO."""
    add('carrier:UCC12050DVER',f'U{u}','UCC12050DVER',(x,y),{'3':'V5_BUCK','1':'V5_BUCK','4':'GND','5':NC,'2':'GND','6':'GND','7':'GND','8':'GND','14':n,'13':n if five else g,**{k:g for k in ('15','16','9','10','11','12')}},'Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm','UCC12050DVER')
    C(f'C{c}','10uF 16V X7R',(x-20,y+40),'V5_BUCK',s='1206'); C(f'C{c+1}','100nF 25V',(x-7,y+40),'V5_BUCK'); C(f'C{c+2}','10uF 16V X7R',(x+6,y+40),n,g,s='1206'); C(f'C{c+3}','100nF 25V',(x+19,y+40),n,g)
def rs485_link(n, u, c, r, j, x, y, tx, rx, de, vio):
    """n = isolated net prefix. Connector: Y, Z, isolated ground, A, B, isolated ground; the harness crosses the pairs."""
    v, g = f'{n}_3V3', f'{n}_GND'
    add('carrier:ISO1452DWR',f'U{u}','ISO1452DWR',(x+35,y),{'1':vio,'6':tx,'5':de,'3':rx,'4':'GND','2':'GND','8':'GND','7':NC,'16':v,'11':f'{n}_Y','12':f'{n}_Z','14':f'{n}_A','13':f'{n}_B','9':g,'15':g,'10':NC},'Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm','ISO1452DWR')
    isolated_supply(u+1, c, x+125, y, v, g, False)
    C(f'C{c+4}','100nF 25V',(x+10,y+40),vio); C(f'C{c+5}','100nF 25V',(x+23,y+40),v,g); C(f'C{c+6}','10uF 16V X7R',(x+36,y+40),v,g,s='1206')
    R(f'R{r}','120R 1%',(x+49,y+40),f'{n}_A',f'{n}_B','1206'); R(f'R{r+1}','10k',(x+62,y+40),vio,tx); R(f'R{r+2}','1M',(x+75,y+40),g,'GND','1206')   # 1M stops the isolated side floating away
    add('Connector_Generic:Conn_01x06',f'J{j}',n,(x+185,y),{'1':f'{n}_Y','2':f'{n}_Z','3':g,'4':f'{n}_A','5':f'{n}_B','6':g},'Connector_Molex:Molex_Micro-Fit_3.0_43045-0600_2x03_P3.00mm_Horizontal','43045-0600')
    FL(u+1,(x+160,y+40),g)
PARTS, TEXT = SHEETS['links']; LATER = True
TEXT.append((20, 24, 'LANE LINKS FOR THE LARGER VEHICLE   bank 66. NOT FITTED on the small vehicle: footprints only, except the lane number straps'))
for k, (n, t, tx, rx) in enumerate((('CCDL0','to the next lane','ccdl0_tx','ccdl0_rx'),('CCDL1','to the other lane','ccdl1_tx','ccdl1_rx'),*((f'VOTE{i}',f'to motor group voter {i}',f'vote_tx[{i}]',f'vote_rx[{i}]') for i in range(4)))):
    x, y = 20+290*(k%2), 55+110*(k//2)
    TEXT.append((x, y-20, f'{k+1}. {n}   {t}, isolated RS-485'))
    rs485_link(n, 70+2*k, 300+10*k, 300+5*k, 50+k, x, y, tx, rx, 'V1V8_A', 'V1V8_A')
LATER = False
TEXT.append((20, 365, '7. LANE NUMBER   lane_id[2:0]: lane 1 = 001, lane 2 = 010, lane 3 = 100. An open wire reads 1, so one broken wire never reads as another lane'))
for k in range(3):
    R(f'R{330+k}','10k',(30+15*k,390),'V1V8_A',f'LANE_S{k}'); R(f'R{333+k}','1k',(80+15*k,390),f'LANE_S{k}',f'lane_id[{k}]')
    LATER = k == 0; R(f'R{336+k}','0R',(130+15*k,390),f'LANE_S{k}','GND'); LATER = False    # fitted on 1 and 2 only = lane 1
LATER = True
add('Connector_Generic:Conn_01x04','J56','LANE ID',(200,390),{'1':'LANE_S0','2':'LANE_S1','3':'LANE_S2','4':'GND'},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0400_1x04_P3.00mm_Horizontal','43650-0400')
LATER = False

# ==== CAN, BMS and power board connector ====
PARTS, TEXT = SHEETS['interfaces']
for k, (ch, use) in enumerate((('a','bus A'),('b','bus B; remove R356 to make this lane listen-only'))):
    A = ch.upper(); n = f'CAN_{A}'; v, g = f'{n}_5V', f'{n}_GND'; x, y, u, c, r = 20, 55+110*k, 82+2*k, 360+10*k, 350+6*k
    TEXT.append((x, y-20, f'{k+1}. ISOLATED CAN-FD {use}'))
    add('Interface_CAN_LIN:ISO1044BD',f'U{u}','ISO1044BDR',(x+35,y),{'1':'V3V3_IO','2':f'{n}_TXD','3':f'can_{ch}_rx','4':'GND','5':f'{n}_L','6':f'{n}_H','7':g,'8':v},'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm','ISO1044BDR')
    isolated_supply(u+1, c, x+125, y, v, g, True)
    C(f'C{c+4}','100nF 25V',(x+10,y+40),'V3V3_IO'); C(f'C{c+5}','100nF 25V',(x+23,y+40),v,g); C(f'C{c+6}','4.7nF 50V',(x+36,y+40),f'{n}_MID',g)
    R(f'R{r}','0R',(x+49,y+40),f'can_{ch}_tx',f'{n}_TXD'); R(f'R{r+1}','10k',(x+62,y+40),'V3V3_IO',f'{n}_TXD'); R(f'R{r+2}','60.4R 1%',(x+75,y+40),f'{n}_H',f'{n}_MID','1206'); R(f'R{r+3}','60.4R 1%',(x+88,y+40),f'{n}_MID',f'{n}_L','1206'); R(f'R{r+4}','1M',(x+160,y+40),g,'GND','1206')
    add('Device:D_TVS_Dual_AAC',f'D{50+k}','ESD2CAN24-Q1',(x+185,y+40),{'1':f'{n}_H','2':f'{n}_L','3':g},'Package_TO_SOT_SMD:SOT-23','ESD2CAN24DBZRQ1')
    add('Connector_Generic:Conn_01x04',f'J{57+k}',n,(x+185,y),{'1':f'{n}_H','2':f'{n}_L','3':g,'4':g},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0400_1x04_P3.00mm_Horizontal','43650-0400')
    FL(u+1,(x+218,y+40),g)
TEXT.append((20, 255, '3. BATTERY MANAGEMENT SYSTEM   isolated RS-485, bank 45. For a two-wire BMS join Y to A and Z to B in the cable'))
rs485_link('BMS', 86, 380, 362, 59, 20, 275, 'bms_tx', 'bms_rx', 'bms_de', 'V3V3_IO'); R('R365','10k',(195,315),'bms_de','GND')
TEXT.append((310, 200, '4. SAFETY PILOT RECEIVER   CRSF serial, 3.3 V, banks 45 and 43'))
add('Connector_Generic:Conn_01x04','J64','RC RECEIVER',(350,225),{'1':'V5_AUX','2':'GND','3':'RC_RX_J','4':'RC_TX_J'},'Connector_JST:JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal','SM04B-GHS-TB')
R('R383','330R',(380,225),'RC_RX_J','rc_rx'); R('R384','330R',(393,225),'rc_tx','RC_TX_J'); R('R385','100k',(406,225),'V3V3_IO','rc_rx'); C('C390','1uF 16V',(419,225),'V5_AUX',s='0603')
for k, n in enumerate(('RX','TX')): add('Device:D_TVS',f'D{53+k}','PESD5V0S1BB',(440+25*k,225),{'1':f'RC_{n}_J','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')

# ==== Lane power for the larger vehicle ====
PARTS, TEXT = SHEETS['lanepower']; LATER = True
SYM['carrier:TEP75WI'] = custom('TEP75WI', [('4','+Vin',PI),('3','Remote',I),('1','-Vin',PI),('2','Case',P)], [('9','+Vout',PO),('8','+Sense',I),('7','Trim',P),('6','-Sense',I),('5','-Vout',PI)])
SYM['Power_Management:LM74700'] = stock('Power_Management','LM74700')
SYM['carrier:LM74800QDRRRQ1'] = custom('LM74800QDRRRQ1', [('2','A',P),('3','VSNS',I),('4','SW',O),('6','EN/UVLO',I),('5','OV',I),('7','GND',PI)], [('1','DGATE',O),('12','C',P),('10','VS',PI),('11','CAP',P),('8','HGATE',O),('9','OUT',P),('13','RTN','no_connect')])
TEXT.append((20, 24, 'LANE POWER FOR THE LARGER VEHICLE   NOT FITTED on the small vehicle, which uses J1. Output joins VBAT_RAW, so never fit J1 together with this sheet'))
TEXT.append((20, 35, '1. ISOLATED 12 V CONVERTER   Traco TEP 75 half-brick, 14S pack (28S: TEP 75-7212WI, 130 V clamp)'))
add('Connector_Generic:Conn_01x02','J61','PACK BUS',(35,65),{'1':'PACK_P','2':'PACK_N'},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0200_1x02_P3.00mm_Horizontal','43650-0200')
add('Device:Fuse','F2','3.15A 250VDC',(60,65),{'1':'PACK_P','2':'PACK_F'},'Fuse:Fuse_Littelfuse-NANO2-462'); add('Device:D_TVS','D52','SMCJ64A',(85,65),{'1':'PACK_F','2':'PACK_N'},'Diode_SMD:D_SMC','SMCJ64A')
for k in range(2): add('Device:C_Polarized',f'C{400+k}','220uF 100V',(110+15*k,65),{'1':'PACK_F','2':'PACK_N'})
add('carrier:TEP75WI','U90','TEP 75-4812WI',(175,65),{'4':'PACK_F','3':NC,'1':'PACK_N','2':'GND','9':'LANE_12V','8':'LANE_12V','7':NC,'6':'GND','5':'GND'},'','TEP 75-4812WI')   # Remote open = on
C('C402','10uF 25V',(225,65),'LANE_12V',s='1210'); C('C403','100nF 25V',(240,65),'LANE_12V'); FL(90,(255,65),'PACK_F'); FL(91,(268,65),'PACK_N')
TEXT.append((310, 35, '2. IDEAL DIODE   12 V to the lane input'))
add('Power_Management:LM74700','U91','LM74700QDBVRQ1',(350,65),{'1':'OR_VCAP','2':'GND','3':'LANE_12V','4':'VBAT_RAW','5':'OR_GATE','6':'LANE_12V'},'Package_TO_SOT_SMD:SOT-23-6','LM74700QDBVRQ1')
fet('Q50','CSD18563Q5A',(400,65),'OR_GATE','VBAT_RAW','LANE_12V','Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A'); C('C404','100nF 25V',(430,65),'OR_VCAP','LANE_12V'); C('C405','1uF 50V',(445,65),'VBAT_RAW',s='0805')
TEXT.append((20, 125, '3. BACKUP BATTERY   2S lithium, takes over only when the 12 V fails. On above 6.5 V, off below 6.0 V, blocked above 10 V'))
add('Connector_Generic:Conn_01x02','J62','BACKUP 2S',(35,155),{'1':'BU_RAW','2':'GND'},'Connector_AMASS:AMASS_XT30UPB-M_1x02_P5.0mm_Vertical','XT30UPB-M')
add('Device:Fuse','F3','10A 63V',(60,155),{'1':'BU_RAW','2':'BU_F'}); R('R400','5mR 1% 3W',(80,155),'BU_F','BU_IN','2512','WSLP25125L000FEA')
fet('Q51','CSD18563Q5A',(105,155),'BU_DG','BU_MID','BU_IN','Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A'); fet('Q52','CSD18563Q5A',(140,155),'BU_HG','BU_MID','VBAT_RAW','Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A')
add('carrier:LM74800QDRRRQ1','U92','LM74800QDRRRQ1',(195,155),{'2':'BU_IN','3':'BU_MID','4':'BU_SW','6':'BU_EN','5':'BU_OV','7':'GND','1':'BU_DG','12':'BU_MID','10':'BU_MID','11':'BU_CAP','8':'BU_HG','9':'VBAT_RAW','13':NC},'','LM74800QDRRRQ1')
R('R401','43.2k 1%',(35,200),'BU_IN','BU_EN'); R('R402','10k 1%',(50,200),'BU_EN','GND'); R('R403','71.5k 1%',(65,200),'BU_SW','BU_OV'); R('R404','10k 1%',(80,200),'BU_OV','GND')
C('C406','100nF 50V',(95,200),'BU_CAP','BU_MID'); C('C407','100nF 50V',(110,200),'BU_MID'); C('C408','1uF 50V',(125,200),'BU_IN',s='0805')
add('Connector_Generic:Conn_01x02','J63','BACKUP OFF',(150,200),{'1':'BU_EN','2':'GND'},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0200_1x02_P3.00mm_Horizontal','43650-0200')
FL(92,(170,200),'BU_IN'); FL(93,(183,200),'BU_MID')
TEXT.append((195, 200, 'BACKUP OFF: close the switch to stop the backup draining after landing. A broken wire leaves it on'))
TEXT.append((310, 125, '4. BACKUP MONITOR   INA228 at 0x41 on the FPGA batt_* bus'))
add('carrier:INA228AIDGSR','U93','INA228AIDGSR',(360,155),{'10':'BU_F','9':'BU_IN','8':'BU_IN','2':'V3V3_IO','1':'GND','6':'V3V3_IO','5':'batt_scl','4':'batt_sda','3':'batt_alert_n','7':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','INA228AIDGSR'); C('C409','100nF 25V',(410,155),'V3V3_IO')
TEXT.append((20, 235, 'The logic input on sheet 2 needs new divider values for this mode, so it stays on down to a 6 V backup: R1 787k, R2 178k, R5 143k'))
LATER = False

# ==== Motor signal gate, arming logic, motor controller connectors ====
PARTS, TEXT = SHEETS['motors']
for k in ['Connector_Generic:Conn_01x03','Connector_Generic:Conn_01x08','Connector_Generic:Conn_02x08_Odd_Even','Connector_Generic:Conn_01x01','Device:Polyfuse','Device:D_Schottky','Regulator_Switching:LM5164DDA',
          '74xGxx:74LVC1G02','74xGxx:74LVC1G08','74xGxx:74LVC1G10','74xGxx:74LVC1G14','74xGxx:74LVC1G17']: SYM[k] = stock(*k.split(':'))
SYM['carrier:SN74CB3Q3245PWR'] = custom('SN74CB3Q3245PWR', [*((str(2+k),f'A{k+1}',B) for k in range(8)),('19','~{OE}',I),('1','NC','no_connect')], [*((str(18-k),f'B{k+1}',B) for k in range(8)),('20','VCC',PI),('10','GND',PI)])
SYM['carrier:SN74LVC1G123DCUR'] = custom('SN74LVC1G123DCUR', [('1','~{A}',I),('2','B',I),('3','~{CLR}',I),('4','GND',PI)], [('8','VCC',PI),('7','REXT/CEXT',P),('6','CEXT',P),('5','Q',O)])
SYM['carrier:SN74HC74PWR'] = custom('SN74HC74PWR', [('4','~{1PRE}',I),('2','1D',I),('3','1CLK',I),('1','~{1CLR}',I),('10','~{2PRE}',I),('12','2D',I),('11','2CLK',I),('13','~{2CLR}',I)], [('14','VCC',PI),('5','1Q',O),('6','~{1Q}',O),None,('9','2Q',O),('8','~{2Q}',O),('7','GND',PI)])
SYM['carrier:SN74HC20PWR'] = custom('SN74HC20PWR', [('1','1A',I),('2','1B',I),('4','1C',I),('5','1D',I),('9','2A',I),('10','2B',I),('12','2C',I),('13','2D',I)], [('14','VCC',PI),('6','1Y',O),('8','2Y',O),('3','NC','no_connect'),('11','NC','no_connect'),('7','GND',PI)])
SYM['carrier:SN74HC21PWR'] = SYM['carrier:SN74HC20PWR'].replace('SN74HC20', 'SN74HC21')   # AND instead of NAND, same pinout
SYM['carrier:SN74HC164PWR'] = custom('SN74HC164PWR', [('1','A',I),('2','B',I),('8','CLK',I),('9','~{CLR}',I),('7','GND',PI)], [('14','VCC',PI),('3','QA',O),('4','QB',O),('5','QC',O),('6','QD',O),('10','QE',O),('11','QF',O),('12','QG',O),('13','QH',O)])
SYM['carrier:SN74HC14PWR'] = custom('SN74HC14PWR', [('1','1A',I),('3','2A',I),('5','3A',I),('9','4A',I),('11','5A',I),('13','6A',I),('7','GND',PI)], [('2','1Y',O),('4','2Y',O),('6','3Y',O),('8','4Y',O),('10','5Y',O),('12','6Y',O),('14','VCC',PI)])
SYM['carrier:ADS1115IDGSR'] = custom('ADS1115IDGSR', [('4','AIN0',I),('5','AIN1',I),('6','AIN2',I),('7','AIN3',I),('1','ADDR',I)], [('8','VDD',PI),('10','SCL',I),('9','SDA',B),('2','ALERT/RDY',OC),('3','GND',PI)])
TS14 = 'Package_SO:TSSOP-14_4.4x5mm_P0.65mm'; S5 = 'Package_TO_SOT_SMD:SOT-23-5'; S6 = 'Package_TO_SOT_SMD:SOT-23-6'
def oneshot(u, r, c, x, y, trig, q, rv, cv, cs):
    """Rising edge on trig starts or restarts the pulse. Width is close to R times C."""
    add('carrier:SN74LVC1G123DCUR',f'U{u}','SN74LVC1G123DCUR',(x,y),{'1':'GND','2':trig,'3':'V3V3_IO','4':'GND','8':'V3V3_IO','7':f'T{u}_RC','6':f'T{u}_C','5':q},'Package_SO:VSSOP-8_2.3x2mm_P0.5mm','SN74LVC1G123DCUR')
    R(f'R{r}',rv,(x-8,y+32),'V3V3_IO',f'T{u}_RC'); C(f'C{c}',cv,(x+8,y+32),f'T{u}_RC',f'T{u}_C',s=cs)
def gate1(part, u, x, y, nets): add('74xGxx:'+part, f'U{u}', 'SN'+part+'DBVR', (x,y), nets, S5, 'SN'+part+'DBVR')
TEXT.append((20, 20, '1. MOTOR SIGNAL GATE   blocked unless FPGA refresh toggles, FPGA has power, loop is closed'))
add('carrier:SN74CB3Q3245PWR','U100','SN74CB3Q3245PWR',(65,60),{**{str(2+k):f'esc_cmd[{k}]' for k in range(8)},'19':'GATE_BLOCK','1':NC,**{str(18-k):f'ESC_S{k+1}' for k in range(8)},'20':'V3V3_IO','10':'GND'},'Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm','SN74CB3Q3245PWR')
oneshot(101, 410, 420, 150, 55, 'esc_refresh', 'REFRESH_OK', '49.9k 1%', '100nF 5% C0G', '1206')   # 5 ms
add('74xGxx:74LVC1G10','U102','SN74LVC1G10DBVR',(215,55),{'1':'REFRESH_OK','3':'PWRGD_PL','6':'ARM_EN','2':'GND','5':'V3V3_IO','4':'GATE_BLOCK'},S6,'SN74LVC1G10DBVR')   # PWRGD_PL is a 5 V output of the K26 and LVC inputs accept 5 V
R('R411','10k',(190,87),'V3V3_IO','GATE_BLOCK')
for k in range(9): R(f'R{370+k}','10k',(20+13*k,110),'esc_refresh' if k == 8 else f'esc_cmd[{k}]','GND')
for k in range(8): R(f'R{412+k}','10k',(145+13*k,110),f'ESC_S{k+1}','GND')
C('C421','100nF 25V',(20,140),'V3V3_IO'); C('C422','100nF 25V',(35,140),'V3V3_IO'); C('C423','100nF 25V',(50,140),'V3V3_IO')
for k, n in enumerate(('GATE_BLOCK','REFRESH_OK','LOOP_OK','ARMED','ARM_EN','KILLED')): TP(f'TP{81+k}',(75+15*k,140),n)
TEXT.append((275, 20, '2. ARMING LOGIC   no software. Arms when plug and stop are closed AND both radios say not-kill. A kill latches until the plug or stop is opened'))
gate1('74LVC1G17',103,300,55,{'1':NC,'2':'LOOP_RC','3':'GND','4':'LOOP_OK','5':'V3V3_IO'})
R('R420','10k',(290,87),'LOOP_IN','LOOP_RC'); C('C424','1uF 16V',(305,87),'LOOP_RC',s='0603'); R('R421','10k',(320,87),'LOOP_IN','GND')
gate1('74LVC1G02',104,345,55,{'1':'KILL1','2':'KILL2','3':'GND','4':'KILL_N','5':'V3V3_IO'})
gate1('74LVC1G08',105,390,55,{'1':'LOOP_OK','2':'NOT_KILLED','3':'GND','4':'ARM_CLR_N','5':'V3V3_IO'})
add('carrier:SN74HC20PWR','U107','SN74HC20PWR',(445,55),{'1':'RADIO1_OK','2':'RADIO2_ARM','4':'LOOP_OK','5':'NOT_KILLED','9':'GND','10':'GND','12':'GND','13':'GND','14':'V3V3_IO','6':'ARM_SET_N','8':NC,'3':NC,'11':NC,'7':'GND'},TS14,'SN74HC20PWR')
# 1 = kill latch (set by a kill, cleared when plug or stop opens), 2 = armed latch
add('carrier:SN74HC74PWR','U108','SN74HC74PWR',(530,55),{'4':'KILL_N','2':'GND','3':'GND','1':'LOOP_OK','10':'ARM_SET_N','12':'GND','11':'GND','13':'ARM_CLR_N','14':'V3V3_IO','5':'KILLED','6':'NOT_KILLED','9':'ARMED','8':NC,'7':'GND'},TS14,'SN74HC74PWR')
for k in range(5): C(f'C{425+k}','100nF 25V',(340+13*k,87),'V3V3_IO')
R('R422','0R',(410,95),'RADIO2_OK','RADIO2_ARM')
LATER = True; R('R423','0R',(425,95),'V3V3_IO','RADIO2_ARM'); LATER = False
TEXT.append((275, 118, 'R423 replaces R422 only for bench work with one receiver, propellers off')); 
for k, (n, r) in enumerate((('ARM_EN',0),('LOOP_OK',1),('KILLED',2),('RADIO1_OK',3),('RADIO2_OK',4))): R(f'R{424+k}','1k',(290+15*k,140),n,f'disc_in[{r}]')
for k, (n, c) in enumerate((('RADIO1_OK','green'),('RADIO2_OK','green'),('KILLED','red'),('ARM_EN','yellow'))):
    R(f'R{429+k}','1k',(380+34*k,140),n,f'LED{k+60}_A'); add('Device:LED',f'D{60+k}',c,(395+34*k,140),{'2':f'LED{k+60}_A','1':'GND'},'LED_SMD:LED_0603_1608Metric')
TEXT.append((20, 175, '3. POWER BOARD CONNECTOR   ARMED goes out through plug and stop switch, returns as ARM_EN'))
B2B = {1:'V3V3_IO',2:'V3V3_IO',3:'LOOP_IN',5:'ARMED_J',7:'ARM_EN',9:'PWR_ALERT_N',11:'batt_scl',13:'batt_sda',15:'batt_alert_n'}
add('Connector_Generic:Conn_02x08_Odd_Even','J60','POWER BOARD',(60,210),{str(i):B2B.get(i,'GND') for i in range(1,17)},'Connector_IDC:IDC-Header_2x08_P2.54mm_Latch_Vertical')
R('R433','100R',(110,210),'ARMED','ARMED_J'); R('R434','10k',(125,210),'ARM_EN','GND')
R('R234','2.2k',(140,210),'V1V8_B','batt_scl'); R('R235','2.2k',(155,210),'V1V8_B','batt_sda'); R('R236','10k',(170,210),'V1V8_B','batt_alert_n')
TEXT.append((275, 175, '4. MOTOR CONTROLLER CONNECTORS   MicoAir 55A AM32. Pin 7 (battery voltage) stays open. Check the cable end to end'))
for k, ch in enumerate('AB'):
    x = 310+130*k; m = 4*k
    add('Connector_Generic:Conn_01x08',f'J{65+k}',f'CONTROLLER {ch}, esc_cmd {m}-{m+3}',(x,215),{'1':f'ESC{ch}_CUR','2':f'ESC{ch}_TLM','3':f'ESC_S{m+4}','4':f'ESC_S{m+3}','5':f'ESC_S{m+2}','6':f'ESC_S{m+1}','7':NC,'8':'GND'},'Connector_JST:JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal','SM08B-SRSS-TB')
    LATER = True; R(f'R{435+k}','1k',(x+30,215),f'ESC{ch}_TLM','esc_telem'); LATER = False   # fit only if the real controller has a telemetry output on pin 2
    R(f'R{437+k}','1k',(x+45,215),f'ESC{ch}_CUR',f'ESC{ch}_I'); C(f'C{430+k}','100nF 25V',(x+60,215),f'ESC{ch}_I'); R(f'R{439+k}','100k',(x+75,215),f'ESC{ch}_I','GND')
TP('TP80',(550,215),'esc_telem'); R('R386','10k',(565,215),'V3V3_IO','esc_telem')   # serial idles high
TEXT.append((275, 265, '5. MOTOR CONTROLLER CURRENT   12.75 mV per amp, ADS1115 at 0x4A on the housekeeping bus, not flight critical'))
add('carrier:ADS1115IDGSR','U109','ADS1115IDGSR',(330,295),{'4':'ESCA_I','5':'ESCB_I','6':'VIDEO_V','7':'GND','1':'HK_I2C_SDA','8':'V3V3_IO','10':'HK_I2C_SCL','9':'HK_I2C_SDA','2':NC,'3':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','ADS1115IDGSR')
C('C432','100nF 25V',(385,295),'V3V3_IO'); R('R441','39k 1%',(400,295),'V9_VIDEO','VIDEO_V'); R('R442','10k 1%',(415,295),'VIDEO_V','GND')

# ==== Radio kill decoders, backup receiver, video ====
PARTS, TEXT = SHEETS['radio']
for n in (1, 2):
    x, y, u, r, c = 20, 20+150*(n-1), 110+10*n, 435+15*n, 425+15*n; P_, N_ = f'PWM{n}', f'PWM{n}_N'
    TEXT.append((x, y, f'{n}. RADIO KILL {n}   ' + ('2.4 GHz receiver (RadioMaster ER4)' if n == 1 else '915 MHz backup receiver') + '. KILL after 4 pulses in a row over 1.73 ms, OK after 4 in a row under 1.24 ms. No pulses, or a stuck line, never kills'))
    add('carrier:SN74HC14PWR',f'U{u}','SN74HC14PWR',(x+45,y+35),{'1':f'{P_}_F','2':N_,'3':N_,'4':P_,'5':f'LONG{n}_Q','6':f'LONG{n}_CK','9':f'SHORT{n}_Q','8':f'SHORT{n}_CK','11':'GND','10':NC,'13':'GND','12':NC,'7':'GND','14':'V3V3_IO'},TS14,'SN74HC14PWR')
    oneshot(u+1, r, c, x+125, y+30, P_, f'LONG{n}_Q', '78.7k 1%', '22nF 1% C0G', '1206')
    oneshot(u+2, r+1, c+1, x+205, y+30, P_, f'SHORT{n}_Q', '56.2k 1%', '22nF 1% C0G', '1206')
    oneshot(u+3, r+2, c+2, x+285, y+30, P_, f'SEEN{n}', '220k 1%', '470nF 16V X7R', '0603')   # 0.1 s
    q = lambda p: {'14':'V3V3_IO','7':'GND','9':f'SEEN{n}',**{k: f'{p}{n}_{j}' for j, k in enumerate(('3','4','5','6'))},**{k: NC for k in ('10','11','12','13')}}
    add('carrier:SN74HC164PWR',f'U{u+5}','SN74HC164PWR',(x+365,y+35),{'1':P_,'2':'V3V3_IO','8':f'LONG{n}_CK',**q('K')},TS14,'SN74HC164PWR')
    add('carrier:SN74HC164PWR',f'U{u+6}','SN74HC164PWR',(x+440,y+35),{'1':N_,'2':'V3V3_IO','8':f'SHORT{n}_CK',**q('S')},TS14,'SN74HC164PWR')
    add('carrier:SN74HC21PWR',f'U{u+7}','SN74HC21PWR',(x+515,y+35),{'1':f'K{n}_0','2':f'K{n}_1','4':f'K{n}_2','5':f'K{n}_3','9':f'S{n}_0','10':f'S{n}_1','12':f'S{n}_2','13':f'S{n}_3','14':'V3V3_IO','6':f'KILL{n}','8':f'RADIO{n}_OK','3':NC,'11':NC,'7':'GND'},TS14,'SN74HC21PWR')
    if n == 1: add('Connector_Generic:Conn_01x03','J67','KILL RX 1',(x+25,y+100),{'1':'V5_RX1','2':'GND','3':'KRX1_J'},'Connector_JST:JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal','SM03B-GHS-TB')
    else: add('Connector_Generic:Conn_01x04','J68','BACKUP RX',(x+25,y+100),{'1':'V5_RX2','2':'GND','3':'RC2_J','4':'KRX2_J'},'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical')
    add('Device:Polyfuse',f'F{5+n}','0.5A 16V',(x+55,y+100),{'1':'V5_BUCK','2':f'V5_RX{n}'},'Fuse:Fuse_1206_3216Metric','1206L050YR'); C(f'C{c+3}','10uF 10V',(x+70,y+100),f'V5_RX{n}',s='0805')
    R(f'R{r+3}','10k',(x+85,y+100),f'KRX{n}_J',f'{P_}_F'); R(f'R{r+4}','100k',(x+100,y+100),f'KRX{n}_J','GND'); C(f'C{c+4}','1nF 50V',(x+115,y+100),f'{P_}_F')
    add('Device:D_TVS',f'D{63+n}','PESD5V0S1BB',(x+140,y+100),{'1':f'KRX{n}_J','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')
    for k in range(7): C(f'C{c+5+k}','100nF 25V',(x+290+13*k,y+100),'V3V3_IO')
    for k, t in enumerate((P_, f'SEEN{n}', f'LONG{n}_CK', f'SHORT{n}_CK', f'KILL{n}', f'RADIO{n}_OK')): TP(f'TP{80+10*n+k}',(x+400+14*k,y+100),t)
    if n == 2:
        R('R485','330R',(x+170,y+100),'RC2_J','rc2_rx'); R('R486','100k',(x+185,y+100),'V3V3_IO','rc2_rx')
        add('Device:D_TVS','D66','PESD5V0S1BB',(x+210,y+100),{'1':'RC2_J','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')
TEXT.append((20, 325, '3. VIDEO TRANSMITTER SUPPLY   9 V, 1 A buck straight from the battery with its own fuse, so a video short cannot trip the computer supply. Off until Linux turns it on'))
add('Device:Fuse','F8','2A 63V',(30,355),{'1':'VBAT_RAW','2':'VID_F'},'Fuse:Fuse_1206_3216Metric'); add('Device:D_Schottky','D67','B260A',(50,355),{'2':'VID_F','1':'VID_IN'},'Diode_SMD:D_SMA','B260A-13-F')
C('C480','2.2uF 100V X7S',(70,355),'VID_IN',s='1210'); add('Device:C_Polarized','C481','47uF 63V',(85,355),{'1':'VID_IN','2':'GND'},'Capacitor_SMD:CP_Elec_8x10.5'); FL(100,(100,355),'VID_IN')
add('Regulator_Switching:LM5164DDA','U140','LM5164DDAT',(145,355),{'1':'GND','2':'VID_IN','3':'VIDEO_EN','4':'VID_RON','5':'VID_FB','6':NC,'7':'VID_BST','8':'VID_SW','9':'GND'},'Package_SO:Texas_HTSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.95x4.9mm_Mask2.4x3.1mm_ThermalVias','LM5164DDAT')
R('R480','75k 1%',(190,355),'VID_RON','GND'); C('C482','2.2nF 50V X7R',(205,355),'VID_BST','VID_SW'); add('Device:L','L14','47uH 2A',(220,355),{'1':'VID_SW','2':'VID_9V'},'','MSS1246T-473MLB')
R('R481','453k 1%',(235,355),'VID_9V','VID_FB'); R('R482','69.8k 1%',(250,355),'VID_FB','GND')
R('R483','200k 1%',(265,355),'VID_SW','VID_RA'); C('C483','3.3nF C0G',(280,355),'VID_RA','VID_9V'); C('C484','56pF C0G',(295,355),'VID_RA','VID_FB')
for k in range(2): C(f'C{485+k}','22uF 25V X7R',(310+15*k,355),'VID_9V',s='1210')
add('Device:L','L15','4.7uH 3A',(340,355),{'1':'VID_9V','2':'V9_VIDEO'},'')
for k in range(2): C(f'C{487+k}','22uF 25V X7R',(355+15*k,355),'V9_VIDEO',s='1210')
FL(101,(385,355),'V9_VIDEO')
TEXT.append((400, 325, '4. VIDEO DATA   1.8 V serial from Linux to 3.3 V'))
for u, x, a, b, d in ((141,425,'OSD_TX_1V8','OSD_TX','V1V8_PS'),(142,480,'OSD_RX_1V8','OSD_RX','GND'),(143,535,'VIDEO_EN_1V8','VIDEO_EN','V1V8_PS')):   # direction pin high = 1.8 V side drives
    add('Logic_LevelTranslator:SN74LVC1T45DBV',f'U{u}','SN74LVC1T45DBVR',(x,355),{'1':'V1V8_PS','2':'GND','3':a,'4':b,'5':d,'6':'V3V3_IO'},S6,'SN74LVC1T45DBVR')
add('Connector_Generic:Conn_01x04','J69','VIDEO',(40,395),{'1':'V9_VIDEO','2':'GND','3':'OSD_TX_J','4':'OSD_RX_J'},'Connector_JST:JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal','SM04B-GHS-TB')
R('R487','330R',(80,395),'OSD_TX','OSD_TX_J'); R('R488','330R',(95,395),'OSD_RX_J','OSD_RX'); R('R489','100k',(110,395),'V3V3_IO','OSD_RX'); R('R490','100k',(125,395),'VIDEO_EN_1V8','GND'); R('R491','100k',(140,395),'VIDEO_EN','GND')
for k in range(2): C(f'C{489+k}','100nF 25V',(155+15*k,395),('V1V8_PS','V3V3_IO')[k])
for k, n in enumerate(('TX','RX')): add('Device:D_TVS',f'D{68+k}','PESD5V0S1BB',(195+25*k,395),{'1':f'OSD_{n}_J','2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')
TP('TP110',(245,395),'V9_VIDEO')

# ==== Power distribution board: its own PCB and KiCad project ====
PARTS, TEXT = SHEETS['pdb']
SYM['Device:R_Shunt'] = stock('Device','R_Shunt'); SYM['Transistor_FET:CSD18563Q5A'] = stock('Transistor_FET','CSD18563Q5A')
SYM['carrier:TPS48111LQDGXRQ1'] = custom('TPS48111LQDGXRQ1', [('20','VS',PI),('1','EN/UVLO',I),('3','INP',I),('2','INP_G',I),('4','~{FLT_T}',OC),('5','~{FLT_I}',OC),('7','IMON',P),('8','IWRN',P),('9','TMR',P),('10','DIODE',P),('6','GND',PI)], [('18','CS+',I),('19','ISCP',P),('17','CS-',I),('12','BST',P),('15','PU',P),('14','PD',P),('13','SRC',P),('11','G',O)])
SYM['carrier:IPT010N08NM5'] = custom('IPT010N08NM5', [('1','G',I)], [('9','D',P),*((str(k),'S',P) for k in range(2,9))])
SYM['Transistor_FET:CSD19537Q3'] = stock('Transistor_FET','CSD19537Q3')
LUG = 'MountingHole:MountingHole_5.3mm_M5_Pad'
def lug(ref, name, at, net): add('Connector_Generic:Conn_01x01', ref, name, at, {'1':net}, LUG)
TEXT.append((20, 20, '1. BATTERY INPUTS   one XT90-S pigtail per pack, M5 bolts. Copper bar J212 to J213 fitted: both packs feed all motors (4 or 6 motors). No bar: one pack per side (8 motors)'))
lug('J201','PACK 1 +',(40,45),'VBAT_PACK1'); lug('J202','PACK 1 -',(40,60),'GND'); lug('J203','PACK 2 +',(80,45),'VBAT_PACK2'); lug('J204','PACK 2 -',(80,60),'GND')
for k in range(2): add('Device:R_Shunt',f'R{500+k}','0.2mR 1% 10W',(110+35*k,55),{'1':f'VBAT_PACK{k+1}','4':f'VBAT_S{k+1}','2':f'SH{k}_P','3':f'SH{k}_N'},'','WSLP5931L2000FEA')
lug('J212','SIDE LINK 1',(185,45),'VBAT_BUS1'); lug('J213','SIDE LINK 2',(185,60),'VBAT_BUS2')
for k in range(2):
    v = f'VBAT_BUS{k+1}'
    add('Device:D_TVS',f'D{200+k}','SMCJ33CA',(215+90*k,55),{'1':v,'2':'GND'},'Diode_SMD:D_SMC','SMCJ33CA-13-F')
    for i in range(2): C(f'C{500+2*k+i}','4.7uF 100V X7S',(235+15*i+90*k,55),v,s='1210',mpn='CGA6M3X7S2A475K200')
    add('Device:C_Polarized',f'C{(504,513)[k]}','100uF 63V',(265+90*k,55),{'1':v,'2':'GND'},'Capacitor_SMD:CP_Elec_10x10.5'); FL(200+k,(280+90*k,55),v); FL(210+k,(20+15*k,85),f'VBAT_PACK{k+1}')
FL(202,(50,85),'GND')
TEXT.append((420, 20, '2. BATTERY MONITORS   one INA228 per pack, 0x40 and 0x44, 0.2 mohm'))
for k in range(2):
    x = 455+85*k; n = f'P{k+1}'
    add('carrier:INA228AIDGSR',f'U{(200,203)[k]}','INA228AIDGSR',(x,50),{'10':n+'_INP','9':n+'_INN','8':n+'_VBUS','2':'GND','1':'GND' if k == 0 else 'V3V3_IO','6':'V3V3_IO','5':'batt_scl','4':'batt_sda','3':'batt_alert_n','7':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','INA228AIDGSR')
    q = ((502,504,506),(503,505,526))[k]; c = ((505,506,507),(514,515,516))[k]; x = 408+88*k
    R(f'R{q[0]}','10R 1%',(x,88),f'SH{k}_P',n+'_INP'); R(f'R{q[1]}','10R 1%',(x+14,88),f'SH{k}_N',n+'_INN'); C(f'C{c[0]}','100nF 50V',(x+28,88),n+'_INP',n+'_INN')
    R(f'R{q[2]}','10R 1%',(x+42,88),f'VBAT_PACK{k+1}',n+'_VBUS'); C(f'C{c[1]}','100nF 100V',(x+56,88),n+'_VBUS',s='0805'); C(f'C{c[2]}','100nF 25V',(x+70,88),'V3V3_IO')
SYM['Power_Management:LM74700'] = stock('Power_Management','LM74700')
TEXT.append((600, 20, '1b. PACK IDEAL DIODES   a shorted or lower pack cannot draw current from the bus'))
for k in range(2):
    x = 650+105*k; v = f'VBAT_S{k+1}'; b = f'VBAT_BUS{k+1}'; n = f'PD{k+1}'
    for i in range(3):   # three in parallel: about 2.1 W each at 110 A, hot
        add('carrier:IPT010N08NM5',f'Q{212+3*k+i}','IPT010N08NM5ATMA1',(x,50+45*i),{'1':n+f'_G{i}','9':b,**{str(p):v for p in range(2,9)}},'Package_TO_SOT_SMD:Infineon_PG-HSOF-8-1','IPT010N08NM5ATMA1')
        R(f'R{550+3*k+i}','2.2R',(x-30+25*i,235),n+'_GATE',n+f'_G{i}')
    add('Power_Management:LM74700',f'U{210+k}','LM74700QDBVRQ1',(x-10,190),{'1':n+'_CAP','2':'GND','3':v,'4':b,'5':n+'_GATE','6':v},S6,'LM74700QDBVRQ1')
    C(f'C{530+k}','1uF 25V X7R',(x+25,190),n+'_CAP',v,s='0603'); C(f'C{532+k}','100nF 100V',(x-30,270),v,s='0805'); FL(220+k,(x+30,270),v)
    add('Device:D_TVS',f'D{220+k}','SMCJ26CA',(x,270),{'1':v,'2':'GND'},'Diode_SMD:D_SMC','SMCJ26CA-13-F')
TEXT.append((20, 152, '3b. CARRIER SUPPLY   one fuse and one ideal diode per pack, so the computer survives the loss of one pack'))
for k in range(2):
    x = 65+140*k; v = f'OR{k}_IN'
    add('Device:Fuse',f'F{200+k}','15A 63V',(x-35,179),{'1':f'VBAT_PACK{k+1}','2':v}); FL(213+k,(x+90,179),v)
    add('Power_Management:LM74700',f'U{204+k}','LM74700QDBVRQ1',(x,179),{'1':f'OR{k}_CAP','2':'GND','3':v,'4':'LOGIC_OR','5':f'OR{k}_G','6':v},S6,'LM74700QDBVRQ1')
    fet(f'Q{210+k}','CSD18563Q5A',(x+45,179),f'OR{k}_G','LOGIC_OR',v,'Package_TO_SOT_SMD:TDSON-8-1','CSD18563Q5A'); C(f'C{517+k}','100nF 25V',(x+75,179),f'OR{k}_CAP',v)
C('C519','1uF 50V',(315,179),'LOGIC_OR',s='0805'); add('Connector_Generic:Conn_01x02','J205','TO CARRIER J1',(345,179),{'1':'LOGIC_OR','2':'GND'},'Connector_AMASS:AMASS_XT30UPB-F_1x02_P5.0mm_Vertical','XT30UPB-F'); FL(212,(365,179),'LOGIC_OR')
TEXT.append((20, 105, '3. ARMING PLUG AND STOP SWITCH   two contacts each. Contact 1 reports the loop, contact 2 carries the enable, so opening either one cuts motor power without the carrier logic'))
add('Connector_Generic:Conn_01x04','J206','ARMING PLUG',(45,135),{'1':'LOOP_SRC','2':'LOOP_MID','3':'ARMED_J','4':'ARM_MID'},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0400_1x04_P3.00mm_Horizontal','43650-0400')
add('Connector_Generic:Conn_01x04','J207','STOP SWITCH',(105,135),{'1':'LOOP_MID','2':'LOOP_IN','3':'ARM_MID','4':'ARM_EN'},'Connector_Molex:Molex_Micro-Fit_3.0_43650-0400_1x04_P3.00mm_Horizontal','43650-0400')
R('R507','1k',(140,135),'V3V3_IO','LOOP_SRC'); R('R508','10k',(155,135),'ARM_EN','GND')
for k, n in enumerate(('LOOP_SRC','LOOP_MID','ARM_MID','LOOP_IN','ARM_EN')): add('Device:D_TVS',f'D{202+k}','PESD5V0S1BB',(180+25*k,135),{'1':n,'2':'GND'},'Diode_SMD:D_SOD-523','PESD5V0S1BB')
B2B2 = {1:'V3V3_IO',2:'V3V3_IO',3:'LOOP_IN',5:'ARMED_J',7:'ARM_EN',9:'PWR_ALERT_N',11:'batt_scl',13:'batt_sda',15:'batt_alert_n'}
add('Connector_Generic:Conn_02x08_Odd_Even','J200','CARRIER J60',(330,135),{str(i):B2B2.get(i,'GND') for i in range(1,17)},'Connector_IDC:IDC-Header_2x08_P2.54mm_Latch_Vertical'); FL(203,(365,135),'V3V3_IO')
TEXT.append((400, 110, '4. PRECHARGE TIMER   fill the capacitors for about 0.35 s, then switch on'))
gate1('74LVC1G14',206,425,135,{'1':NC,'2':'DLY_RC','3':'GND','4':'DLY_N','5':'V3V3_IO'}); gate1('74LVC1G14',207,465,135,{'1':NC,'2':'DLY_N','3':'GND','4':'DLY','5':'V3V3_IO'})
gate1('74LVC1G08',208,505,135,{'1':'ARM_EN','2':'DLY','3':'GND','4':'SW_ON','5':'V3V3_IO'}); gate1('74LVC1G08',209,550,135,{'1':'ARM_EN','2':'DLY_N','3':'GND','4':'PRE_ON','5':'V3V3_IO'})
R('R509','220k 1%',(415,170),'ARM_EN','DLY_RC'); C('C508','2.2uF 16V X7R',(430,170),'DLY_RC',s='0603'); add('Device:D_Schottky','D207','BAT54H',(450,170),{'2':'DLY_RC','1':'ARM_EN'},'Diode_SMD:D_SOD-123','BAT54T1G')
for k in range(4): C(f'C{509+k}','100nF 25V',(470+13*k,170),'V3V3_IO')
for k, ch in enumerate('AB'):
    y = 230+100*k; u, r, c, d, qn, j = 201+k, 510+20*k, 520+20*k, 210+5*k, 200+5*k, 208+2*k
    n = lambda s: f'{ch}_{s}'
    TEXT.append((20, y-25, f'{5+k}. MOTOR POWER SWITCH {ch}   ' + ('controller A, esc_cmd 0 to 3' if ch == 'A' else 'controller B, esc_cmd 4 to 7') + '. Trips at about 250 A only, retries after about 1.5 s. Precharge through 25 ohm'))
    add('carrier:TPS48111LQDGXRQ1',f'U{u}','TPS48111LQDGXRQ1',(60,y+15),{'20':n('VS'),'1':n('UV'),'3':'SW_ON','2':'PRE_ON','4':'PWR_ALERT_N','5':'PWR_ALERT_N','7':'GND','8':'GND','9':n('TMR'),'10':'GND','6':'GND','18':n('CSP'),'19':n('ISCP'),'17':n('CSN'),'12':n('BST'),'15':n('GATE'),'14':n('GATE'),'13':n('OUT'),'11':n('PG')},'','TPS48111LQDGXRQ1')
    add('Device:R_Shunt',f'R{r}','0.2mR 1% 10W',(125,y),{'1':f'VBAT_BUS{k+1}','4':n('SW'),'2':n('KP'),'3':n('CSN')},'','WSLP5931L2000FEA')
    R(f'R{r+1}','100R 1%',(160,y),n('KP'),n('CSP')); R(f'R{r+2}','2.74k 1%',(175,y),n('ISCP'),n('CSN'))
    R(f'R{r+3}','100R',(190,y),f'VBAT_BUS{k+1}',n('VS')); C(f'C{c}','1uF 100V',(205,y),n('VS'),s='1210'); R(f'R{r+4}','576k 1%',(220,y),n('VS'),n('UV')); R(f'R{r+5}','100k 1%',(235,y),n('UV'),'GND')
    C(f'C{c+1}','68nF 25V',(250,y),n('TMR')); C(f'C{c+2}','2.2uF 25V X7R',(265,y),n('BST'),n('OUT'),s='0603'); FL(204+2*k,(280,y),n('VS'))
    for i in range(4):   # four in parallel: about 0.9 W each at 100 A
        add('carrier:IPT010N08NM5',f'Q{qn+(0,1,3,4)[i]}','IPT010N08NM5ATMA1',(340+75*(i%2),y+5+45*(i//2)),{'1':n(f'G{i}'),'9':n('SW'),**{str(p):n('OUT') for p in range(2,9)}},'Package_TO_SOT_SMD:Infineon_PG-HSOF-8-1','IPT010N08NM5ATMA1')
        R(f'R{r+(6,7,14,15)[i]}','2.2R',(115+15*i,y+40),n('GATE'),n(f'G{i}'))
    fet(f'Q{qn+2}','CSD19537Q3',(470,y),n('PG'),n('PRE'),n('OUT'),'Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET','CSD19537Q3')
    for i, q in enumerate((8,9,12,13)): R(f'R{r+q}','100R pulse',(490+13*i,y),n('SW'),n('PRE'),'2512')
    add('Device:D_Schottky',f'D{d}','B560C',(190,y+40),{'1':n('OUT'),'2':'GND'},'Diode_SMD:D_SMC','B560C-13-F'); add('Device:D_TVS',f'D{d+1}','SMCJ33CA',(215,y+40),{'1':n('OUT'),'2':'GND'},'Diode_SMD:D_SMC','SMCJ33CA-13-F')
    R(f'R{r+11}','4.7k',(240,y+40),n('OUT'),n('LED'),'1206'); add('Device:LED',f'D{d+2}','red LIVE',(255,y+40),{'2':n('LED'),'1':'GND'},'LED_SMD:LED_0603_1608Metric')
    lug(f'J{j}',f'CONTROLLER {ch} +',(560,y),n('OUT')); lug(f'J{j+1}',f'CONTROLLER {ch} -',(560,y+20),'GND'); TP(f'TP{200+k}',(280,y+40),n('GATE'))

def pins(sym, unit=1):
    s = SYM[sym]; out = []
    if f'_{unit}_1"' in s and unit in MULTI.get(sym, ()): s = block(s, re.search(rf'\(symbol "[^"]*_{unit}_1"', s).start())
    for m in re.finditer(r'\(pin (\w+) \w+\s+\(at ([-\d.]+) ([-\d.]+) (\d+)\)', s):
        b = block(s, m.start()); out.append((re.search(r'\(number "([^"]*)"', b)[1], float(m[2]), float(m[3]), int(m[4]), m[1]))
    return out

TITLE = {'power': 'K26 carrier: logic power', 'som': 'K26 carrier: SOM connectors', 'io': 'K26 carrier: Ethernet and microSD', 'sensors': 'K26 carrier: sensors', 'pods': 'K26 carrier: obstacle pod ports', 'motors': 'K26 carrier: motor gate and arming', 'radio': 'K26 carrier: radio kill and video', 'pdb': 'K26 power distribution board', 'interfaces': 'K26 carrier: CAN, BMS and pilot receiver', 'links': 'K26 carrier: lane links (later, not fitted)', 'lanepower': 'K26 carrier: lane power (later, not fitted)'}
GNDCOUNT = [0]
PDB_PROJ, PDB_ROOT = 'k26-power-board', uid('pdb-root')
def build(name):
    PARTS, TEXT = SHEETS[name]; SHEET = uid('sheet-'+name); PROJ, ROOT = (PDB_PROJ, PDB_ROOT) if name in PDB else (globals()['PROJ'], globals()['ROOT'])
    used = [k for k in SYM if k in {p[0] for p in PARTS} | {'power:GND'}]
    o = [f'(kicad_sch (version 20230121) (generator eeschema) (uuid {uid(name+"-file")}) (paper "{"A1" if name in PDB else "A2"}")',
         f'(title_block (title "{TITLE[name]}") (rev "0.11 DRAFT") (comment 1 "Not reviewed, simulated or built. Designed for 6S and two 4-in-1 motor controllers.") (comment 2 "Generated by gen_schematic.py"))',
         '(lib_symbols ' + ' '.join(SYM[k] for k in used) + ')']
    seen = set(); xs = (lambda v: 215+(v-215)*1.5 if v > 215 else v) if name == 'power' else (lambda v: v)
    for x, y, t in [(xs(a), b, c) for a, b, c in TEXT]: o.append(f'(text "{t}" (at {x} {y} 0) (effects (font (size 2.5 2.5) bold) (justify left bottom)) (uuid {uid(t)}))')
    def inst(sym, ref, val, x, y, fp, mpn, ps, unit):
        p = lambda k, v, dy, h='': f'(property "{k}" "{v}" (at {x+(3 if sym.startswith("Device:") and "TVS" not in sym and "LED" not in sym else 0):.2f} {y+dy:.2f} 0) (effects (font (size 1.27 1.27)){" (justify left)" if sym.startswith("Device:") else ""}{h}))' if False else f'(property "{k}" "{v}" (at {x+lx:.2f} {y+dy:.2f} 0) (effects (font (size {fs} {fs})){lj}{h}))'
        ys = [a[2] for a in ps]; big = len(ps) > 4 and 'FET' not in sym
        vert2 = sym.startswith('Device:') and sym.split(':')[1] not in ('D_TVS','LED')
        fs = 1.0 if vert2 else 1.27
        lx, lj = (2.2, ' (justify left)') if vert2 or 'FET' in sym else (0, '')
        if vert2: r, v = -0.9, 0.9
        elif 'FET' in sym: lx = 5; r, v = -1.3, 1.3
        elif big: r, v = -max(ys)-7, max(-min(ys), 0)+7
        else: r, v = -5, 5
        if sym.startswith('carrier:SOM240'): r, v = -80, 81
        if ref == 'J5': r, v = -7, 10
        if sym.endswith('R_Shunt'): lx = 16
        if re.search(r'Conn_01x0[2-4]$', sym): r, v = -max(ys)-3, -min(ys)+4
        if sym.endswith('Conn_01x01'): r, v = -4, 4
        if 'TVS_Dual' in sym: r, v = -7, -4.5
        if ref in ('U29','U30','U42','U46','U82','U84','U91','U103','U104','U105','U106','U124','U134','U204','U205','U206','U207','U208','U209'): lx = 14; r = -max(ys) - 3   # pins on the top edge
        if sym == 'Power_Management:TPS26630RGE': lx = 18; r, v = -24, 24
        if ref.startswith('TP'): r, v = -7, 8
        hide = ' hide' if ref[0] == '#' or ref.startswith('TP') else ''
        o.append(f'(symbol (lib_id "{sym}") (at {x} {y} 0) (unit {unit}) (in_bom {"no" if ref[0]=="#" else "yes"}) (on_board yes) (dnp {"yes" if ref in DNP and ref[0] != "#" else "no"}) (uuid {uid(ref+('' if unit == 1 else f'u{unit}'))}) '
          + p('Reference', ref, r, ' hide' if ref[0]=='#' else '') + p('Value', val, v, hide) + p('Footprint', fp, 0, ' hide') + p('Datasheet', '', 0, ' hide') + (p('MPN', mpn, 0, ' hide') if mpn else '')
          + ' '.join(f'(pin "{a[0]}" (uuid {uid(ref+"."+a[0])}))' for a in ps)
          + f'(instances (project "{PROJ}" (path "/{ROOT}/{SHEET}" (reference "{ref}") (unit {unit})))))')
    g = lambda v: round(round(v / 1.27) * 1.27, 2)
    for sym, ref, val, (x, y), nets, fp, mpn, unit in PARTS:
        assert (ref, unit) not in seen, ref; seen.add((ref, unit)); x, y = g(x if 275 < y < 350 and x < 262 else xs(x)), g(y); ps = pins(sym, unit)
        assert {a[0] for a in ps} == set(nets), (ref, {a[0] for a in ps} ^ set(nets))
        inst(sym, ref, val, x, y, fp, mpn, ps, unit); done = set()
        for num, px, py, ang, typ in ps:
            net = nets[num]; X, Y = round(x+px, 2), round(y-py, 2)
            if (X, Y) in done: continue
            done.add((X, Y))
            if net == NC: o.append(f'(no_connect (at {X} {Y}) (uuid {uid(ref+num+"nc")}))'); continue
            dx, dy = {0:(-1,0),180:(1,0),270:(0,-1),90:(0,1)}[ang]; L = 2.54
            X2, Y2 = round(X+dx*L, 2), round(Y+dy*L, 2)
            o.append(f'(wire (pts (xy {X} {Y}) (xy {X2} {Y2})) (stroke (width 0) (type default)) (uuid {uid(ref+num+"w")}))')
            if net == 'GND':
                GNDCOUNT[0] += 1; ngnd = GNDCOUNT[0]; a = {(0,1):0,(0,-1):180,(-1,0):270,(1,0):90}[(dx,dy)]
                n = f'#PWR{ngnd:03d}'
                o.append(f'(symbol (lib_id "power:GND") (at {X2} {Y2} {a}) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {uid(n)}) (property "Reference" "{n}" (at {X2} {Y2} 0) (effects (font (size 1.27 1.27)) hide)) (property "Value" "GND" (at {X2} {Y2+3} 0) (effects (font (size 1 1)) hide)) (property "Footprint" "" (at {X2} {Y2} 0) (effects (font (size 1 1)) hide)) (property "Datasheet" "" (at {X2} {Y2} 0) (effects (font (size 1 1)) hide)) (pin "1" (uuid {uid(n+"p")})) (instances (project "{PROJ}" (path "/{ROOT}/{SHEET}" (reference "{n}") (unit 1)))))')
                continue
            la, j = {(1,0):(0,'left'),(-1,0):(180,'right'),(0,-1):(90,'left'),(0,1):(270,'right')}[(dx,dy)]
            kind = 'global_label' if net in GLOBAL else 'label'; shp = ' (shape bidirectional)' if net in GLOBAL else ''
            o.append(f'({kind} "{net}"{shp} (at {X2} {Y2} {la}) (effects (font (size 1 1)) (justify {j}{"" if net in GLOBAL else " bottom"})) (uuid {uid(ref+num+"l")}))')
    o.append(')'); return '\n'.join(o)

def box(name, x, page, y=40):
    return f'''(sheet (at {x} {y}) (size 60 30) (stroke (width 0.15) (type solid)) (fill (color 0 0 0 0)) (uuid {uid("sheet-"+name)})
 (property "Sheetname" "{name}" (at {x} {y-1} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))
 (property "Sheetfile" "{name}.kicad_sch" (at {x} {y+31} 0) (effects (font (size 1.27 1.27)) (justify left top)))
 (instances (project "{PROJ}" (path "/{ROOT}" (page "{page}")))))'''
root = f'''(kicad_sch (version 20230121) (generator eeschema) (uuid {ROOT}) (paper "A4")
(title_block (title "K26 flight controller carrier") (rev "0.11 DRAFT"))
(lib_symbols )
(text "The motor power switches are on a separate board, see power-board/" (at 40 205 0) (effects (font (size 2 2)) (justify left bottom)) (uuid {uid("t")}))
{box("power", 40, 2)}
{box("som", 120, 3)}
{box("io", 200, 4)}
{box("sensors", 40, 5, 110)}
{box("pods", 120, 6, 110)}
{box("motors", 200, 7, 110)}
{box("interfaces", 40, 8, 160)}
{box("links", 120, 9, 160)}
{box("lanepower", 200, 10, 160)}
{box("radio", 200, 11, 210)}
(sheet_instances (path "/" (page "1"))))
'''
PROJ, ROOT, was = PDB_PROJ, PDB_ROOT, (PROJ, ROOT)   # box() reads these
pdb_root = f'''(kicad_sch (version 20230121) (generator eeschema) (uuid {ROOT}) (paper "A4")
(title_block (title "K26 power distribution board") (rev "0.11 DRAFT"))
(lib_symbols )
{box("pdb", 40, 2)}
(sheet_instances (path "/" (page "1"))))
'''
PROJ, ROOT = was
if __name__ == '__main__':
    d = pathlib.Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
    b = d/'power-board'; b.mkdir(exist_ok=True)
    for n in SHEETS: ((b if n in PDB else d)/f'{n}.kicad_sch').write_text(build(n))
    (d/f'{PROJ}.kicad_sch').write_text(root); (b/f'{PDB_PROJ}.kicad_sch').write_text(pdb_root)
    if not (b/f'{PDB_PROJ}.kicad_pro').exists(): (b/f'{PDB_PROJ}.kicad_pro').write_text('{"meta":{"filename":"k26-power-board.kicad_pro","version":1}}\n')
    (b/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/../carrier.kicad_sym")(options "")(descr "K26 carrier parts")))\n')
    if not (d/f'{PROJ}.kicad_pro').exists(): (d/f'{PROJ}.kicad_pro').write_text('{"meta":{"filename":"k26-carrier.kicad_pro","version":1}}\n')
    lib = '(kicad_symbol_lib (version 20220914) (generator gen_schematic)\n' + '\n'.join(v.replace('(symbol "carrier:', '(symbol "', 1) for k, v in SYM.items() if k.startswith('carrier:')) + '\n)\n'
    (d/'carrier.kicad_sym').write_text(lib)
    (d/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/carrier.kicad_sym")(options "")(descr "K26 carrier parts")))\n')
    (d/'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/carrier.pretty")(options "")(descr "K26 carrier footprints")))\n')
    print(sum(len({p[1] for p in v[0]}) for v in SHEETS.values()), 'parts')
