#!/usr/bin/env python3
"""Generate the K26 carrier KiCad project (root, power, SOM connector and Ethernet/microSD sheets).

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
SYM = {k: stock(*k.split(':')) for k in ['Device:R','Device:C','Device:C_Polarized','Device:L','Device:LED','Device:Fuse',
       'Device:D_TVS','Connector:TestPoint','Connector_Generic:Conn_01x02','power:GND','power:PWR_FLAG',
       'Power_Management:TPS26630RGE','Transistor_FET:CSD19537Q3','Transistor_FET:CSD18563Q5A','Transistor_FET:BSS138']}
SYM['carrier:LM5148RGYR'] = custom('LM5148RGYR',
  [('12','VIN',PI),('19','EN',I),('16','VCCX',PI),('9','VCC',PO),('8','VDDA',PO),('6','FB',I),('5','EXTCOMP',P),('4','RT',P),('3','CNFG',P),('18','PFM/SYNC',I),('7','AGND',PI),('10','PGND',PI),('25','EP',P)],
  [('15','CBOOT',P),('13','HO',O),('14','SW',P),('11','LO',O),('20','ISNS+',I),('21','VOUT',I),('17','PG/SYNCOUT',OC),None,('1','NC',P),('2','NC',P),('22','NC',P),('23','NC',P),('24','NC',P)])
SYM['carrier:TPS62813QWRWYRQ1'] = custom('TPS62813QWRWYRQ1',
  [('2','VIN',PI),('8','EN',I),('1','MODE/SYNC',I),('7','COMP/FSET',I),('6','SS/TR',P),('4','GND',PI)],
  [('3','SW',O),None,('5','FB',I),None,('9','PG',OC)])
SYM['carrier:INA238AIDGSR'] = custom('INA238AIDGSR',
  [('10','IN+',I),('9','IN-',I),('8','VBUS',I),('2','A0',I),('1','A1',I)],
  [('6','VS',PI),('5','SCL',I),('4','SDA','bidirectional'),('3','ALERT',OC),('7','GND',PI)])
SYM['carrier:TPS7A2033PDBVR'] = custom('TPS7A2033PDBVR', [('1','IN',PI),('3','EN',I),('2','GND',PI)], [('5','OUT',PO),None,('4','NC','no_connect')])
SYM['carrier:TPS2553DBVR'] = custom('TPS2553DBVR', [('1','IN',PI),('3','EN',I),('2','GND',PI)], [('6','OUT',PO),('4','~{FAULT}',OC),('5','ILIM',P)])

GLOBAL = {'VBAT_RAW','VBAT_LOGIC','VCC_SOM_5V','V5_AUX','V3V3_IO','V3V3_A','V3V3_B','HK_I2C_SCL','HK_I2C_SDA','PWROFF_C2M_L',
          'VCCOEN_PL_M2C','V3V3_IO_PG','PWR_ALERT_N','EFUSE_FLT_N','EFUSE_SHDN_N','V5_AUX_FLT_N'}
NC = 'NC'
SHEETS = {'power': ([], []), 'som': ([], []), 'io': ([], [])}
PARTS, TEXT = SHEETS['power']
def add(sym, ref, val, at, nets, fp='', mpn='', unit=1): PARTS.append((sym, ref, val, at, nets, fp, mpn, unit))
RF = {'1206':'Resistor_SMD:R_1206_3216Metric','0402':'Resistor_SMD:R_0402_1005Metric','2512':'Resistor_SMD:R_2512_6332Metric','0612':'Resistor_SMD:R_0612_1632Metric'}
CF = {'1206':'Capacitor_SMD:C_1206_3216Metric','0402':'Capacitor_SMD:C_0402_1005Metric','0603':'Capacitor_SMD:C_0603_1608Metric','0805':'Capacitor_SMD:C_0805_2012Metric','1210':'Capacitor_SMD:C_1210_3225Metric'}
def R(ref, val, at, a, b, s='0402', mpn=''): add('Device:R', ref, val, at, {'1':a,'2':b}, RF[s], mpn)
def C(ref, val, at, a, b='GND', s='0402', mpn=''): add('Device:C', ref, val, at, {'1':a,'2':b}, CF[s], mpn)
def TP(ref, at, net): add('Connector:TestPoint', ref, net, at, {'1':net}, 'TestPoint:TestPoint_Pad_D1.0mm')
def FL(n, at, net): add('power:PWR_FLAG', f'#FLG{n:02d}', 'PWR_FLAG', at, {'1':net})
def fet(ref, part, at, g, d, s, fp, mpn): add('Transistor_FET:'+part, ref, part, at, {'1':s,'2':s,'3':s,'4':g,'5':d}, fp, mpn)

# ---- 1. input protection
TEXT.append((20, 20, '1. INPUT PROTECTION   battery to VBAT_LOGIC. Reverse polarity, surge, inrush, 4.9 A limit'))
add('Connector_Generic:Conn_01x02','J1','LOGIC_BATT',(35,50),{'1':'VBAT_RAW','2':'GND'},'Connector_AMASS:AMASS_XT30U-M_1x02_P5.0mm_Vertical','XT30U-M')
add('Device:Fuse','F1','10A 63V',(55,50),{'1':'VBAT_RAW','2':'VBAT_FUSED'})
add('Device:D_TVS','D1','SMCJ33CA',(82,50),{'1':'VBAT_FUSED','2':'GND'},'Diode_SMD:D_SMC','SMCJ33CA-13-F')
C('C1','1uF 100V',(105,50),'VBAT_FUSED',s='1210')
fet('Q1','CSD19537Q3',(125,50),'EF_BGATE','EF_IN','VBAT_FUSED','Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET','CSD19537Q3')
add('Transistor_FET:BSS138','Q2','BSS138',(155,50),{'1':'EF_DRV','2':'VBAT_FUSED','3':'EF_BGATE'},'Package_TO_SOT_SMD:SOT-23','BSS138')
add('Power_Management:TPS26630RGE','U1','TPS26630RGER',(75,105),{'1':'EF_IN','2':'EF_IN','3':'EF_BGATE','4':'EF_DRV','5':'VBAT_FUSED','6':'EF_UVLO','7':'EF_OVP','8':'GND','9':'EF_DVDT','10':'EF_ILIM','11':'GND','12':'EFUSE_SHDN_N','13':NC,'14':'EFUSE_FLT_N','15':'EF_PGTH','16':'EFUSE_PG','17':'VBAT_LOGIC','18':'VBAT_LOGIC','19':NC,'20':NC,'21':NC,'22':NC,'23':NC,'24':NC,'25':'GND'},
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
R('R10','4mR 1% 1W',(330,95),'BK_ISNS','V5_BUCK','0612','KRL2012E-M-R004-F-T5')
for k in range(4): C(f'C{8+k}','47uF 10V X7S',(345+15*k,95),'V5_BUCK',s='1210',mpn='CGA6P1X7S1A476M250AC')
C('C12','2.2uF 16V',(225,130),'BK_VCC',s='0603'); C('C13','100nF 25V',(240,130),'BK_VDDA')
R('R11','24.9k 1%',(255,130),'BK_VDDA','BK_FB'); R('R12','49.9k 1%',(270,130),'BK_RT','GND'); R('R13','41.2k 1%',(285,130),'BK_CNFG','GND')
R('R14','4.22k 1%',(300,130),'BK_COMP','BK_COMP_RC'); C('C14','15nF',(315,130),'BK_COMP_RC'); C('C15','150pF C0G',(330,130),'BK_COMP')
R('R16','5mR 1% 1W',(360,130),'V5_BUCK','VCC_SOM_5V','2512'); C('C16','22uF 10V',(375,130),'VCC_SOM_5V',s='1210'); C('C17','100nF 25V',(390,130),'VCC_SOM_5V')
FL(5,(400,95),'VBAT_LOGIC'); FL(6,(405,130),'VCC_SOM_5V'); FL(7,(415,95),'V5_BUCK')

# ---- 3. 3.3 V I/O
TEXT.append((20, 175, '3. 3.3 V I/O   for K26 VCCO banks 43/44/45. Starts only when the SOM raises VCCOEN_PL_M2C'))
add('carrier:TPS62813QWRWYRQ1','U3','TPS62813QWRWYRQ1',(55,205),{'2':'V5_BUCK','8':'VCCOEN_PL_M2C','1':'V5_BUCK','7':'GND','6':'IO_SS','4':'GND','3':'IO_SW','5':'IO_FB','9':'V3V3_IO_PG'},'','TPS62813QWRWYRQ1')
C('C18','22uF 10V',(100,205),'V5_BUCK',s='1210'); add('Device:L','L2','0.47uH 5A',(115,205),{'1':'IO_SW','2':'IO_OUT'})
for k in range(3): C(f'C{19+k}','22uF 10V',(130+15*k,205),'IO_OUT',s='1210')
R('R17','88.7k 0.1%',(175,205),'IO_OUT','IO_FB'); R('R18','19.6k 0.1%',(190,205),'IO_FB','GND')
C('C22','10pF C0G',(40,240),'IO_OUT','IO_FB'); C('C23','4.7nF',(55,240),'IO_SS'); R('R19','100k',(70,240),'VCCOEN_PL_M2C','GND')
R('R20','100k',(85,240),'V3V3_IO','V3V3_IO_PG'); R('R21','5mR 1% 1W',(100,240),'IO_OUT','V3V3_IO','2512'); C('C24','100nF 25V',(115,240),'V3V3_IO')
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
    add('carrier:INA238AIDGSR',f'U{u}','INA238AIDGSR',(x,305),{'10':hi,'9':lo,'8':lo,'2':a0,'1':a1,'6':'V3V3_IO','5':'HK_I2C_SCL','4':'HK_I2C_SDA','3':'PWR_ALERT_N','7':'GND'},'Package_SO:VSSOP-10_3x3mm_P0.5mm','INA238AIDGSR')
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
PL = pin_table(); assert len(PL) >= 54
# BMI088 second chip select and interrupt (k26-carrier-sensors.md), not in the generated table yet.
for k, v in {('SOM240_2','B57'):'imu_b_cs2_n', ('SOM240_2','B58'):'imu_b_drdy2'}.items():
    assert PL.get(k, v) == v; PL[k] = v
FIXED = {'GND':'GND','VCC_SOM':'VCC_SOM_5V','VCCO_HDA':'V3V3_IO','VCCO_HDB':'V3V3_IO','VCCO_HDC':'V3V3_IO',
  'VCCO_HPA':'GND','VCCO_HPB':'GND','VCCO_HPC':'GND','VCC_BATT':'GND',   # unused HP banks and battery: data sheet says tie to GND
  'PWROFF_C2M_L':'PWROFF_C2M_L','VCCOEN_PL_M2C':'VCCOEN_PL_M2C','VCCOEN_PS_M2C':'VCCOEN_PS_M2C',
  'MODE0_C2M':'MODE0','MODE2_C2M':'MODE2','MODE3_C2M':'MODE3',           # MODE1 floats high on the SOM pull-up: 0010 = QSPI
  'JTAG_TMS_C2M':'JTAG_TMS','JTAG_TCK_C2M':'JTAG_TCK','JTAG_TDO_M2C':'JTAG_TDO','JTAG_TDI_C2M':'JTAG_TDI',
  'MIO24_I2C_SCK':'PS_I2C_SCL_1V8','MIO25_I2C_SDA':'PS_I2C_SDA_1V8','MIO36':'UART1_TXD_1V8','MIO37':'UART1_RXD_1V8',
  'MIO31_SHUTDOWN':'MIO31_SHUTDOWN','MIO35_WD_OUT':'MIO35_WD_OUT','PS_POR_L':'PS_POR_L','PS_SRST_C2M_L':'PS_SRST_L',
  'PWRGD_PL_M2C':'PWRGD_PL','PWRGD_LPD_M2C':'PWRGD_PS','PWRGD_FPD_M2C':'PWRGD_PS','PS_ERROR_OUT_M2C':'PS_ERR_OUT','PS_ERROR_STATUS_M2C':'PS_ERR_STATUS'}
# PS MIO used by the Ethernet and microSD sheet: GEM3 RGMII on 64-77, SD1 on 45-51, as on AMD's KV260.
# Reset and card power are GPIOs on 44 and 26 so that SPI0 on 38-43 and USB0 on 52-63 stay free.
MIO = {26:'SD_PWR_EN',44:'ETH_RST_L',45:'SD_CD_L',46:'SD_D0_H',47:'SD_D1_H',48:'SD_D2_H',49:'SD_D3_H',50:'SD_CMD_H',51:'SD_CLK_H',
  64:'ETH_TXC',65:'ETH_TXD0',66:'ETH_TXD1',67:'ETH_TXD2',68:'ETH_TXD3',69:'ETH_TX_CTL',
  70:'ETH_RXC',71:'ETH_RXD0',72:'ETH_RXD1',73:'ETH_RXD2',74:'ETH_RXD3',75:'ETH_RX_CTL',76:'ETH_MDC',77:'ETH_MDIO'}
FIXED |= {f'MIO{k}': v for k, v in MIO.items()}
SOMNETS = {}
for r in ROWS:
    k = (r['connector'], r['pin']); SOMNETS[k] = PL.get(k) or FIXED.get(r['signal'], NC)
    assert not (k in PL and not r['signal'].startswith('HD')), k
GLOBAL |= set(PL.values()) | {'VCCOEN_PS_M2C','V1V8_PS'} | set(MIO.values())
TEXT.append((20, 20, 'SOM240_1   columns A to D')); TEXT.append((300, 20, 'SOM240_2   columns A to D'))
for j, (ref, conn) in enumerate((('J2','SOM240_1'),('J3','SOM240_2'))):
    for u, col in enumerate('ABCD', 1):
        add('carrier:'+conn, ref, 'ADM6-60-01.5-L-4-2-A', (40+70*(u-1)+280*j, 105), {p: n for (c, p), n in SOMNETS.items() if c == conn and p[0] == col},
            'carrier:Samtec_ADM6-60-01.5-L-4-2-A', 'ADM6-60-01.5-L-4-2-A', unit=u)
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
FL(20,(265,190),'V2V5_ETH'); FL(21,(265,245),'V1V0_ETH')

TEXT.append((300, 165, '4. MICROSD   PS SD1, 3.3 V high speed only (no-1-8-v in the device tree)'))
for k, (h, t) in enumerate((('SD_D0_H','SD_D0_A'),('SD_D1_H','SD_D1_A'),('SD_D2_H','SD_D2_A'),('SD_D3_H','SD_D3_A'),('SD_CMD_H','SD_CMD_A'),('SD_CLK_H','SD_CLK_A'))): R(f'R{66+k}','33R',(310+15*k,195),h,t)
add('carrier:NVT4858HKZ','U16','NVT4858HKZ',(430,195),{'15':'V1V8_PS','3':'SD_D0_A','4':'SD_D1_A','1':'SD_D2_A','2':'SD_D3_A','16':'SD_CMD_A','5':'SD_CLK_A','6':NC,'14':'V3V3_SD','10':'SD_D0','9':'SD_D1','12':'SD_D2','11':'SD_D3','13':'SD_CMD','8':'SD_CLK','7':'GND'},'carrier:NXP_SOT1161-2_XQFN16','NVT4858HKZ')
add('Connector:Micro_SD_Card_Det_Hirose_DM3AT','J7','DM3AT-SF-PEJM5',(510,195),{'1':'SD_D2','2':'SD_D3','3':'SD_CMD','4':'V3V3_SD','5':'SD_CLK','6':'GND','7':'SD_D0','8':'SD_D1','9':'SD_CD_L','10':'GND','11':'GND'},'Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5','DM3AT-SF-PEJM5')
C('C95','1uF 16V',(310,245),'V1V8_PS',s='0603'); C('C96','100nF 25V',(325,245),'V3V3_SD'); R('R72','10k',(340,245),'V1V8_PS','SD_CD_L')
TEXT.append((300, 275, '5. CARD POWER   about 0.6 A limit, on by default, GPIO can power-cycle the card'))
add('carrier:TPS2553DBVR','U17','TPS2553DBVR',(335,300),{'1':'V3V3_IO','3':'SD_PWR_EN','2':'GND','6':'V3V3_SD','4':'SD_FLT_L','5':'SD_ILIM'},'Package_TO_SOT_SMD:SOT-23-6','TPS2553DBVR')
R('R73','10k',(380,300),'V1V8_PS','SD_PWR_EN'); R('R74','43.2k 1%',(395,300),'SD_ILIM','GND'); R('R75','10k',(410,300),'V3V3_IO','SD_FLT_L')
C('C97','1uF 16V',(425,300),'V3V3_IO',s='0603'); C('C98','10uF 10V',(440,300),'V3V3_SD',s='0805'); R('R76','1k',(455,300),'V3V3_SD','GND')
TP('TP30',(480,300),'SD_FLT_L'); TP('TP31',(494,300),'V2V5_ETH'); TP('TP32',(508,300),'V1V0_ETH'); TP('TP33',(522,300),'V3V3_SD'); FL(22,(536,300),'V3V3_SD')

def pins(sym, unit=1):
    s = SYM[sym]; out = []
    if f'_{unit}_1"' in s and unit in MULTI.get(sym, ()): s = block(s, re.search(rf'\(symbol "[^"]*_{unit}_1"', s).start())
    for m in re.finditer(r'\(pin (\w+) \w+\s+\(at ([-\d.]+) ([-\d.]+) (\d+)\)', s):
        b = block(s, m.start()); out.append((re.search(r'\(number "([^"]*)"', b)[1], float(m[2]), float(m[3]), int(m[4]), m[1]))
    return out

TITLE = {'power': 'K26 carrier: logic power', 'som': 'K26 carrier: SOM connectors', 'io': 'K26 carrier: Ethernet and microSD'}
GNDCOUNT = [0]
def build(name):
    PARTS, TEXT = SHEETS[name]; SHEET = uid('sheet-'+name)
    used = [k for k in SYM if k in {p[0] for p in PARTS} | {'power:GND'}]
    o = [f'(kicad_sch (version 20230121) (generator eeschema) (uuid {uid(name+"-file")}) (paper "A2")',
         f'(title_block (title "{TITLE[name]}") (rev "0.3 DRAFT") (comment 1 "Not reviewed, simulated or built. Battery up to 6S is an assumption.") (comment 2 "Generated by gen_schematic.py"))',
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
        if sym == 'Power_Management:TPS26630RGE': lx = 18; r, v = -24, 24
        if ref.startswith('TP'): r, v = -7, 8
        hide = ' hide' if ref[0] == '#' or ref.startswith('TP') else ''
        o.append(f'(symbol (lib_id "{sym}") (at {x} {y} 0) (unit {unit}) (in_bom {"no" if ref[0]=="#" else "yes"}) (on_board yes) (dnp no) (uuid {uid(ref+('' if unit == 1 else f'u{unit}'))}) '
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

def box(name, x, page):
    return f'''(sheet (at {x} 40) (size 60 30) (stroke (width 0.15) (type solid)) (fill (color 0 0 0 0)) (uuid {uid("sheet-"+name)})
 (property "Sheetname" "{name}" (at {x} 39 0) (effects (font (size 1.27 1.27)) (justify left bottom)))
 (property "Sheetfile" "{name}.kicad_sch" (at {x} 71 0) (effects (font (size 1.27 1.27)) (justify left top)))
 (instances (project "{PROJ}" (path "/{ROOT}" (page "{page}")))))'''
root = f'''(kicad_sch (version 20230121) (generator eeschema) (uuid {ROOT}) (paper "A4")
(title_block (title "K26 flight controller carrier") (rev "0.3 DRAFT"))
(lib_symbols )
(text "Still to come: sensors A/B, safe-state gate and arming loop, 8 motor channels" (at 30 100 0) (effects (font (size 2 2)) (justify left bottom)) (uuid {uid("t")}))
{box("power", 40, 2)}
{box("som", 120, 3)}
{box("io", 200, 4)}
(sheet_instances (path "/" (page "1"))))
'''
if __name__ == '__main__':
    d = pathlib.Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
    for n in SHEETS: (d/f'{n}.kicad_sch').write_text(build(n))
    (d/f'{PROJ}.kicad_sch').write_text(root)
    if not (d/f'{PROJ}.kicad_pro').exists(): (d/f'{PROJ}.kicad_pro').write_text('{"meta":{"filename":"k26-carrier.kicad_pro","version":1}}\n')
    lib = '(kicad_symbol_lib (version 20220914) (generator gen_schematic)\n' + '\n'.join(v.replace('(symbol "carrier:', '(symbol "', 1) for k, v in SYM.items() if k.startswith('carrier:')) + '\n)\n'
    (d/'carrier.kicad_sym').write_text(lib)
    (d/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/carrier.kicad_sym")(options "")(descr "K26 carrier parts")))\n')
    (d/'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/carrier.pretty")(options "")(descr "K26 carrier footprints")))\n')
    print(sum(len({p[1] for p in v[0]}) for v in SHEETS.values()), 'parts')
