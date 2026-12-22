import re,sys,collections
# datasheet pin -> role, typed from the datasheets, independent of the generator tables
def load(f):
    t=open(f).read(); nets={}
    for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)(?=\n    \(net |\Z)',t,re.S):
        n=m[1].split('/')[-1]; assert n not in nets,f'{n} is a separate net on two sheets'
        nets[n]=set(re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)',m[2]))
    return nets,{p:n for n,s in nets.items() for p in s}
nets,pin=load(sys.argv[1]); pnets,ppin=load(sys.argv[2])   # carrier, power distribution board
bad=0
def ok(c,msg):
    global bad
    if not c: bad+=1; print('FAIL',msg)
exp={'U1':{'1':'EF_IN','2':'EF_IN','3':'EF_BGATE','4':'EF_DRV','5':'VBAT_FUSED','8':'GND','11':'GND','17':'VBAT_LOGIC','18':'VBAT_LOGIC','25':'GND','16':'EFUSE_PG'},
'Q1':{'1':'VBAT_FUSED','4':'EF_BGATE','5':'EF_IN'},'Q2':{'1':'EF_DRV','2':'VBAT_FUSED','3':'EF_BGATE'},
'U2':{'12':'VBAT_LOGIC','13':'BK_HO','11':'BK_LO','14':'BK_SW','15':'BK_BOOT','16':'V5_BUCK','17':'PWROFF_C2M_L','18':'GND','19':'EFUSE_PG','20':'BK_ISNS','21':'V5_BUCK','7':'GND','10':'GND','25':'GND'},
'Q3':{'4':'BK_HO','5':'VBAT_LOGIC','1':'BK_SW'},'Q4':{'4':'BK_LO','5':'BK_SW','1':'GND'},
'U3':{'1':'V5_BUCK','2':'VCCOEN_PL_M2C','3':'V5_BUCK','4':'GND','5':'IO_FB','6':'V3V3_IO_PG','7':'IO_SW','8':'GND'},
'U4':{'1':'V5_BUCK','2':'GND','3':'V3V3_IO_PG','5':'LDO_A'},'U5':{'1':'V5_BUCK','2':'GND','3':'V3V3_IO_PG','5':'LDO_B'},
'U6':{'1':'V5_BUCK','2':'GND','3':'PWROFF_C2M_L','4':'V5_AUX_FLT_N','5':'AUX_ILIM','6':'V5_AUX'}}
for u,(hi,lo) in {'U7':('V5_BUCK','VCC_SOM_5V'),'U8':('IO_OUT','V3V3_IO'),'U9':('LDO_A','V3V3_A'),'U10':('LDO_B','V3V3_B')}.items():
    exp[u]={'10':hi,'9':lo,'8':lo,'7':'GND','6':'V3V3_IO','5':'HK_I2C_SCL','4':'HK_I2C_SDA','3':'PWR_ALERT_N'}
# Ethernet and microSD: DP83867 RGZ, NVT4858 XQFN16, TLV757 DBV, KV260 MIO map on SOM240_1
exp|={'U13':{'1':'ETH_MDI0_P','2':'ETH_MDI0_N','4':'ETH_MDI1_P','5':'ETH_MDI1_N','7':'ETH_MDI2_P','8':'ETH_MDI2_N','10':'ETH_MDI3_P','11':'ETH_MDI3_N','3':'V2V5_ETH','9':'V2V5_ETH',
 '6':'V1V0_ETH','24':'V1V0_ETH','31':'V1V0_ETH','42':'V1V0_ETH','19':'V1V8_PS','30':'V1V8_PS','41':'V1V8_PS','49':'GND','12':'ETH_RBIAS','15':'ETH_CLK25','16':'ETH_MDC','17':'ETH_MDIO','43':'ETH_RST_L',
 '29':'ETH_TXC','28':'ETH_TXD0','27':'ETH_TXD1','26':'ETH_TXD2','25':'ETH_TXD3','37':'ETH_TX_CTL','32':'ETH_RXC','33':'ETH_RXD0','34':'ETH_RXD1','35':'ETH_RXD2','36':'ETH_RXD3','38':'ETH_RX_CTL'},
'J6':{'11':'ETH_MDI0_P','10':'ETH_MDI0_N','4':'ETH_MDI1_P','5':'ETH_MDI1_N','3':'ETH_MDI2_P','2':'ETH_MDI2_N','8':'ETH_MDI3_P','9':'ETH_MDI3_N'},
'U14':{'1':'V3V3_IO','2':'GND','3':'V3V3_IO','5':'V2V5_ETH'},'U15':{'1':'V3V3_IO','2':'GND','3':'V3V3_IO','5':'V1V0_ETH'},
'U16':{'1':'SD_D2_A','2':'SD_D3_A','3':'SD_D0_A','4':'SD_D1_A','5':'SD_CLK_A','7':'GND','8':'SD_CLK','9':'SD_D1','10':'SD_D0','11':'SD_D3','12':'SD_D2','13':'SD_CMD','14':'V3V3_SD','15':'V1V8_PS','16':'SD_CMD_A'},
'J7':{'1':'SD_D2','2':'SD_D3','3':'SD_CMD','4':'V3V3_SD','5':'SD_CLK','6':'GND','7':'SD_D0','8':'SD_D1'},
'U17':{'1':'V3V3_IO','2':'GND','3':'SD_PWR_EN','4':'SD_FLT_L','5':'SD_ILIM','6':'V3V3_SD'},
'J2':{'D40':'ETH_TXC','D41':'ETH_TXD0','D42':'ETH_TXD1','C42':'ETH_TXD2','C43':'ETH_TXD3','C44':'ETH_TX_CTL','B44':'ETH_RXC','B45':'ETH_RXD0','B46':'ETH_RXD1','A42':'ETH_RXD2','A43':'ETH_RXD3','A44':'ETH_RX_CTL','D44':'ETH_MDC','D45':'ETH_MDIO',
 'D34':'SD_D0_H','C34':'SD_D1_H','C35':'SD_D2_H','C36':'SD_D3_H','B36':'SD_CMD_H','B37':'SD_CLK_H','D33':'SD_CD_L','D32':'ETH_RST_L','D28':'SD_PWR_EN'}}
ct=[pin.get(('J6',p)) for p in('12','6','1','7')]; ok(len(set(ct))==4 and 'GND' not in ct,'separate centre taps')
# Sensors: pin numbers retyped from the data sheets
gnd=lambda *p:{str(k):'GND' for k in p}
exp|={'U20':{'1':'imu_a_miso','4':'imu_a_drdy','5':'V3V3_A','6':'GND','8':'V3V3_A','12':'imu_a_cs_n','13':'imu_a_sclk','14':'imu_a_mosi'},
'U21':{'1':'V3V3_A','2':'air_a_sclk',**gnd(3,8,9),'4':'air_a_mosi','5':'air_a_miso','6':'air_a_cs_n','7':'air_a_drdy','10':'V3V3_A'},
'U22':{'3':'V3V3_B','11':'V3V3_B',**gnd(2,4,6,7),'5':'imu_b_cs2_n','14':'imu_b_cs_n','8':'imu_b_sclk','9':'imu_b_mosi','10':'imu_b_miso','15':'imu_b_miso','16':'imu_b_drdy','12':'imu_b_drdy2'},
'U23':{'1':'V3V3_B',**gnd(2,3),'4':'air_b_cs_n','5':'air_b_cs_n','6':'air_b_miso','7':'air_b_mosi','8':'air_b_sclk'},
'U26':{'1':'mag_scl','2':'V3V3_IO','4':'V3V3_IO','16':'mag_sda','10':'MAG_CAP',**gnd(9,11),'15':'mag_drdy','13':'V3V3_IO'},
'U27':{'1':'V3V3_IO','2':'mag_scl','3':'mag_sda','4':'GND','5':'mag_buf_en','6':'MAG_X_SDA','7':'MAG_X_SCL','8':'V3V3_IO'},'J12':{'1':'V3V3_MAGX','2':'MAG_X_SCL','4':'MAG_X_SDA',**gnd(3,5,6)},
'U29':{'1':'HK_I2C_SCL','2':'GND','4':'GND','5':'V3V3_IO','6':'HK_I2C_SDA'},'U30':{'1':'HK_I2C_SCL','2':'GND','4':'V3V3_IO','5':'V3V3_IO','6':'HK_I2C_SDA'},
'U33':{'12':'imu_c_cs_n','13':'imu_c_sclk','14':'imu_c_mosi','1':'imu_c_miso','4':'imu_c_drdy','5':'V1V8_B','8':'V3V3_IO',**gnd(2,3,6,7)},
'U34':{'19':'flow_cs_n','17':'flow_sclk','16':'flow_mosi','18':'flow_miso','15':'flow_motion','2':'V1V9_FLOW','3':'V1V9_FLOW','4':'FLOW_VREG','7':'flow_rst_n',**gnd(1,21,29)},
'U35':{'1':'V3V3_IO','2':'GND','3':'V1V8_A','5':'V1V9_FLOW'}}
for u,m,c in(('U31','U32','A'),('U36','U37','B')):   # bank supplies and their monitors
    exp[u]={'1':'V5_BUCK','2':'V3V3_IO_PG','3':'V5_BUCK','4':'GND','5':f'PL18{c}_FB','7':f'PL18{c}_SW','8':'GND'}
    exp[m]={'10':f'PL18{c}_OUT','9':f'V1V8_{c}','8':f'V1V8_{c}','7':'GND','6':'V3V3_IO','5':'HK_I2C_SCL','4':'HK_I2C_SDA','3':'PWR_ALERT_N'}
exp|={'R234':{'1':'V1V8_B','2':'batt_scl'},'R235':{'1':'V1V8_B','2':'batt_sda'},'R236':{'1':'V1V8_B','2':'batt_alert_n'}}
# Obstacle chains, connector order from k26-carrier-obstacle-sensing.md
for b,c in enumerate('ab'):
    C=c.upper(); u=40+4*b
    exp[f'U{u}']={'1':f'OBST_{C}_TXD','2':'GND','3':'V5_AUX','4':f'obst_can_{c}_rx','5':f'V1V8_{C}','6':f'OBST_{C}_L','7':f'OBST_{C}_H','8':f'obst_can_{c}_stby'}
    exp[f'U{u+1}']={'1':f'OBST_{C}_DVDT','2':f'obst_{c}_pwr_en','3':'V5_BUCK','4':'V5_BUCK','5':f'V5_OBST_{C}','6':'PWR_ALERT_N','7':f'OBST_{C}_ILM','8':'GND','9':'GND'}
    exp[f'U{u+2}']={'1':f'V1V8_{C}','2':'GND','3':f'obst_{c}_chain_en','4':f'OBST_{C}_EN_B','5':f'V1V8_{C}','6':'V3V3_IO'}
    exp[f'J{20+b}']={'1':f'V5_OBST_{C}','2':f'OBST_{C}_H','3':f'OBST_{C}_L','4':'GND','5':'GND','6':f'OBST_{C}_EN'}
for u,c,o in(('U24','A','B'),('U25','B','A')):
    l=c.lower(); exp[u]={'2':f'GNSS_{c}_RFIN','7':f'GNSS_{c}_VRF','33':f'V3V3_{c}','34':f'V3V3_{c}','36':f'V3V3_{c}','42':f'gnss_{l}_rx','43':f'gnss_{l}_tx','49':f'gnss_{l}_rst_n','53':f'gnss_{l}_pps','26':f'GNSS_{c}_RXD2','27':f'GNSS_{c}_TXD2',**gnd(1,3,12,14,32,37,38,41,48,55)}
# Isolated links, pins retyped from the ISO1452, UCC12050, ISO1044 (D package) and LM748x data sheets
iso=set()
def dcdc(u,v,g,sel): return {'1':'V5_BUCK','3':'V5_BUCK',**gnd(2,4,6,7,8),'13':sel,'14':v,**{str(k):g for k in(9,10,11,12,15,16)}}
for k,(n,tx,rx,de,vio,u,j) in enumerate([(f'CCDL{i}',f'ccdl{i}_tx',f'ccdl{i}_rx','V1V8_A','V1V8_A',70+2*i,50+i) for i in(0,1)]+[(f'VOTE{i}',f'vote_tx[{i}]',f'vote_rx[{i}]','V1V8_A','V1V8_A',74+2*i,52+i) for i in range(4)]+[('BMS','bms_tx','bms_rx','bms_de','V3V3_IO',86,59)]):
    v,g=n+'_3V3',n+'_GND'; iso.add(n)
    exp[f'U{u}']={'1':vio,'2':'GND','3':rx,'4':'GND','5':de,'6':tx,'8':'GND','9':g,'11':n+'_Y','12':n+'_Z','13':n+'_B','14':n+'_A','15':g,'16':v}; exp[f'U{u+1}']=dcdc(u,v,g,g)
    exp[f'J{j}']={'1':n+'_Y','2':n+'_Z','3':g,'4':n+'_A','5':n+'_B','6':g}
for i,c in enumerate('ab'):
    n=f'CAN_{c.upper()}'; v,g=n+'_5V',n+'_GND'; iso.add(n); u=82+2*i
    exp[f'U{u}']={'1':'V3V3_IO','2':n+'_TXD','3':f'can_{c}_rx','4':'GND','5':n+'_L','6':n+'_H','7':g,'8':v}; exp[f'U{u+1}']=dcdc(u,v,g,v); exp[f'J{57+i}']={'1':n+'_H','2':n+'_L','3':g,'4':g}
exp|={'U90':{'1':'PACK_N','4':'PACK_F','5':'GND','6':'GND','8':'LANE_12V','9':'LANE_12V'},'U91':{'1':'OR_VCAP','2':'GND','3':'LANE_12V','4':'VBAT_RAW','5':'OR_GATE','6':'LANE_12V'},'Q50':{'1':'LANE_12V','4':'OR_GATE','5':'VBAT_RAW'},
 'U92':{'1':'BU_DG','2':'BU_IN','3':'BU_MID','4':'BU_SW','5':'BU_OV','6':'BU_EN','7':'GND','8':'BU_HG','9':'VBAT_RAW','10':'BU_MID','11':'BU_CAP','12':'BU_MID'},'Q51':{'1':'BU_IN','4':'BU_DG','5':'BU_MID'},'Q52':{'1':'VBAT_RAW','4':'BU_HG','5':'BU_MID'},
 'J64':{'1':'V5_AUX','2':'GND','3':'RC_RX_J','4':'RC_TX_J'}}
# Motor signal gate, arming, radio kill, video: pins retyped from the data sheets
stk={'1':'V3V3_IO','2':'V3V3_IO','3':'LOOP_IN','5':'ARMED_J','7':'ARM_EN','9':'PWR_ALERT_N','11':'batt_scl','13':'batt_sda','15':'batt_alert_n',**gnd(4,6,8,10,12,14,16)}
exp|={'J60':stk,'U100':{**{str(k+2):f'esc_cmd[{k}]' for k in range(8)},**{str(18-k):f'ESC_S{k+1}' for k in range(8)},'19':'GATE_BLOCK','20':'V3V3_IO','10':'GND'},
 'U102':{'1':'REFRESH_OK','3':'PWRGD_PL','6':'ARM_EN','4':'GATE_BLOCK','2':'GND','5':'V3V3_IO'},'R411':{'1':'V3V3_IO','2':'GATE_BLOCK'},
 'U109':{'1':'HK_I2C_SDA','3':'GND','4':'ESCA_I','5':'ESCB_I','6':'VIDEO_V','8':'V3V3_IO','9':'HK_I2C_SDA','10':'HK_I2C_SCL'},
 'J67':{'1':'V5_RX1','2':'GND','3':'KRX1_J'},'J68':{'1':'V5_RX2','2':'GND','3':'RC2_J','4':'KRX2_J'},'F6':{'1':'V5_BUCK','2':'V5_RX1'},'F7':{'1':'V5_BUCK','2':'V5_RX2'},'R485':{'1':'RC2_J','2':'rc2_rx'},
 'U140':{'1':'GND','2':'VID_IN','3':'VIDEO_EN','4':'VID_RON','5':'VID_FB','7':'VID_BST','8':'VID_SW','9':'GND'},'F8':{'1':'VBAT_RAW','2':'VID_F'},'D67':{'1':'VID_IN','2':'VID_F'},
 'U141':{'1':'V1V8_PS','3':'OSD_TX_1V8','4':'OSD_TX','5':'V1V8_PS','6':'V3V3_IO'},'U142':{'1':'V1V8_PS','3':'OSD_RX_1V8','4':'OSD_RX','5':'GND','6':'V3V3_IO'},'U143':{'1':'V1V8_PS','3':'VIDEO_EN_1V8','4':'VIDEO_EN','5':'V1V8_PS','6':'V3V3_IO'},'J69':{'1':'V9_VIDEO','2':'GND','3':'OSD_TX_J','4':'OSD_RX_J'}}
for k,c in enumerate('AB'): exp[f'J{65+k}']={'1':f'ESC{c}_CUR','2':f'ESC{c}_TLM',**{str(6-i):f'ESC_S{4*k+i+1}' for i in range(4)},'8':'GND'}; ok(pin.get((f'J{65+k}','7'),'unconnected').startswith('unconnected'),'battery on ESC connector must stay open')
for k in range(8): ok(('R%d'%(412+k),'1') in nets[f'ESC_S{k+1}'] and pin[('R%d'%(412+k),'2')]=='GND',f'pull-down on ESC_S{k+1}'); ok((f'R{370+k}','1') in nets[f'esc_cmd[{k}]'],f'pull-down on esc_cmd[{k}]')
ok(('R378','1') in nets['esc_refresh'],'esc_refresh pull-down')
for n in ('esc_cmd[0]','ESC_S1'): ok(not any(r.startswith('U') and r!='U100' for r,_ in nets[n]),f'{n} bypasses the gate')
def shunt(k): return {'1':f'VBAT_PACK{k+1}','4':f'VBAT_S{k+1}','2':f'SH{k}_P','3':f'SH{k}_N'}
pexp={'J200':stk,'R500':shunt(0),'R501':shunt(1),'U203':{'10':'P2_INP','9':'P2_INN','8':'P2_VBUS','1':'V3V3_IO',**gnd(2,7),'6':'V3V3_IO','5':'batt_scl','4':'batt_sda','3':'batt_alert_n'},'U200':{'10':'P1_INP','9':'P1_INN','8':'P1_VBUS',**gnd(1,2,7),'6':'V3V3_IO','5':'batt_scl','4':'batt_sda','3':'batt_alert_n'},
 'J206':{'1':'LOOP_SRC','2':'LOOP_MID','3':'ARMED_J','4':'ARM_MID'},'J207':{'1':'LOOP_MID','2':'LOOP_IN','3':'ARM_MID','4':'ARM_EN'},'J205':{'1':'LOGIC_OR','2':'GND'},'F200':{'1':'VBAT_PACK1','2':'OR0_IN'},'F201':{'1':'VBAT_PACK2','2':'OR1_IN'},'J201':{'1':'VBAT_PACK1'},'J203':{'1':'VBAT_PACK2'},'J212':{'1':'VBAT_BUS1'},'J213':{'1':'VBAT_BUS2'},
 **{f'U{204+k}':{'1':f'OR{k}_CAP','2':'GND','3':f'OR{k}_IN','4':'LOGIC_OR','5':f'OR{k}_G','6':f'OR{k}_IN'} for k in(0,1)},**{f'Q{210+k}':{'1':f'OR{k}_IN','4':f'OR{k}_G','5':'LOGIC_OR'} for k in(0,1)}}
for k in(0,1):
    v,b,d=f'VBAT_S{k+1}',f'VBAT_BUS{k+1}',f'PD{k+1}'
    pexp[f'U{210+k}']={'1':d+'_CAP','2':'GND','3':v,'4':b,'5':d+'_GATE','6':v}
    for i in range(3): pexp[f'Q{212+3*k+i}']={'1':f'{d}_G{i}','9':b,**{str(j):v for j in range(2,9)}}; pexp[f'R{550+3*k+i}']={'1':d+'_GATE','2':f'{d}_G{i}'}
    # Only the ideal diode may connect the pack side to the bus
    ok({r for r,_ in pnets[v]}&{r for r,_ in pnets[b]}=={f'U{210+k}',*(f'Q{212+3*k+i}' for i in range(3))},f'pack {k+1} reaches the bus around its ideal diode')
part2=collections.defaultdict(set)
for (r,p),n in ppin.items(): part2[r]|={x for x in(1,2) if n in(f'VBAT_PACK{x}',f'VBAT_S{x}',f'VBAT_BUS{x}')}
ok(all(len(v)<2 for v in part2.values()),'a part joins the two battery sides')
for k,c in enumerate('AB'):
    q=lambda x:f'{c}_{x}'
    pexp[f'U{201+k}']={'1':q('UV'),'2':'PRE_ON','3':'SW_ON','4':'PWR_ALERT_N','5':'PWR_ALERT_N',**gnd(6,7,8,10),'9':q('TMR'),'11':q('PG'),'12':q('BST'),'13':q('OUT'),'14':q('GATE'),'15':q('GATE'),'17':q('CSN'),'18':q('CSP'),'19':q('ISCP'),'20':q('VS')}
    pexp[f'R{510+20*k}']={'1':f'VBAT_BUS{k+1}','2':q('KP'),'3':q('CSN'),'4':q('SW')}; pexp[f'J{208+2*k}']={'1':q('OUT')}
    for i,z in enumerate((0,1,3,4)): pexp[f'Q{200+5*k+z}']={'1':q(f'G{i}'),'9':q('SW'),**{str(j):q('OUT') for j in range(2,9)}}
    pexp[f'Q{202+5*k}']={'4':q('PG'),'5':q('PRE'),**{str(j):q('OUT') for j in(1,2,3)}}
    ok({r for r,_ in pnets[q('OUT')]}&{r for r,_ in pnets[f'VBAT_BUS{k+1}']}==set(),f'block {c} output joined to the bus')
for r,ps in pexp.items():
    for p,n in ps.items(): ok(ppin.get((r,p))==n,f'power board {r}.{p} is {ppin.get((r,p))}, want {n}')
for n,q in pnets.items(): ok(len(q)>1 or n.startswith('unconnected'),f'power board single-pin net {n}')
print('motor power trip %.0f A (%.0f to %.0f), undervoltage on %.2f V off %.2f V'%(*((i*1e-6*(2740+464))/2e-4 for i in(15.6,13.7,17.6)),1.18*6.76,1.11*6.76))
for a in (70,100):
    fet=(a/4)**2*1.05e-3*1.5; print('power board at %d A a side: %.2f W per MOSFET (x4), pack shunt and switch shunt %.1f W each of 10 W'%(a,fet,a*a*2e-4))   # 1.05 mohm maximum, x1.5 when hot
for a in (75,100,110): print('pack ideal diode at %d A: %.2f W per MOSFET (x3)'%(a,(a/3)**2*1.05e-3*1.5))
print('pack shunt at 100 A: 20.0 mV, full scale 40.96 mV = 205 A'); print('video %.2f V, %.0f kHz'%(1.2*(1+453/69.8),1.2*(1+453/69.8)*2500/75))
import pathlib
for r,ps in exp.items():
    for p,n in ps.items(): ok(pin.get((r,p))==n,f'{r}.{p} is {pin.get((r,p))}, want {n}')
# Channel separation: a part on V3V3_A must not also touch V3V3_B, and only the two moving-base resistors may join A and B nets
side=lambda n:'A' if n in('V3V3_A','V1V8_A') or re.match(r'(imu_a|air_a|gnss_a|GNSS_A|obst_a|obst_can_a|OBST_A|PL18A|flow)_',n) else 'B' if n in('V3V3_B','V1V8_B') or re.match(r'(imu_b|air_b|gnss_b|GNSS_B|obst_b|obst_can_b|OBST_B|PL18B|imu_c)_',n) else ''
part=collections.defaultdict(set)
for (r,p),n in pin.items(): part[r].add(side(n))
ok({r for r,s in part.items() if {'A','B'}<=s and r!='J3'}=={'R111','R121'},f"A/B coupling {[r for r,s in part.items() if {'A','B'}<=s]}")
H=pathlib.Path(__file__).resolve().parent/'../../docs/hardware/k26-custom-carrier-io-table.md'
tab={(m[2],f'{m[3]}{int(m[4]):02d}'):m[1] for m in re.finditer(r'^\| `([^`]+)` \| \w+ \| SOM240_(\d)_([A-D])(\d+) \|',H.read_text(),re.M)}
# pod enables: two chains use four of the six ports, the other two pins stay open
use={'obst_pod_en[0]':'obst_a_pwr_en','obst_pod_en[1]':'obst_a_chain_en','obst_pod_en[3]':'obst_b_pwr_en','obst_pod_en[4]':'obst_b_chain_en'}
for (c,p),n in tab.items():
    if n in('obst_pod_en[2]','obst_pod_en[5]'): ok(pin.get((f'J{int(c)+1}',p),'unconnected').startswith('unconnected'),f'{n} should be open')
tab={k:use.get(n,n) for k,n in tab.items() if n not in('obst_pod_en[2]','obst_pod_en[5]')}
ok(len(tab)==106,f'pin table {len(tab)}')
# 1.8 V banks: a port listed in bank 64 must be on an HPC pin, bank 65 on HPB, everything else on HD pins
import csv
sig={(r['connector'][-1],r['pin']):r['signal'] for r in csv.DictReader(open(pathlib.Path(__file__).resolve().parent/'som240_pins.csv'))}
for m in re.finditer(r'^\| `[^`]+` \| \w+ \| SOM240_(\d)_([A-D])(\d+) \| \w+ \| (\d+) \|',H.read_text(),re.M):
    q=sig[(m[1],f'{m[2]}{int(m[3]):02d}')]; ok(q.startswith({'64':'HPC','65':'HPB','66':'HPA'}.get(m[4],'HD')),f'bank {m[4]} pin {m[2]}{m[3]} is {q}')
for (c,p),n in tab.items(): ok(pin.get((f'J{int(c)+1}',p))==n,f'SOM240_{c} {p} is {pin.get((f"J{int(c)+1}",p))}, want {n}')
ds={'J2':{'A59':'VCC_SOM_5V','A60':'VCC_SOM_5V','B60':'VCC_SOM_5V','C59':'VCC_SOM_5V','C60':'VCC_SOM_5V','D60':'VCC_SOM_5V','B13':'V3V3_IO','B14':'V3V3_IO','D01':'V1V8_A','D02':'V1V8_A','A01':'GND',
 'B26':'PWROFF_C2M_L','A20':'VCCOEN_PL_M2C','A19':'VCCOEN_PS_M2C','D24':'PWRGD_PS','D25':'PWRGD_PS','D26':'PWRGD_PL','C15':'PS_POR_L','C26':'PS_I2C_SCL_1V8','C27':'PS_I2C_SDA_1V8','B29':'UART1_TXD_1V8','B30':'UART1_RXD_1V8'},
 'J3':{'B59':'V3V3_IO','B60':'V3V3_IO','D59':'V3V3_IO','D60':'V3V3_IO','A44':'V1V8_B','B42':'V1V8_B','C44':'V1V8_A','D42':'V1V8_A'}}
for r,ps in ds.items():
    for p,n in ps.items(): ok(pin.get((r,p))==n,f'{r}.{p} is {pin.get((r,p))}, want {n}')
print('SOM pins on VCC_SOM_5V:',sum(1 for r,_ in nets['VCC_SOM_5V'] if r=='J2'),' GND:',sum(1 for r,_ in nets['GND'] if r in('J2','J3')))
sens=re.compile(r'(imu|air|gnss|mag|batt)_')
offsheet={n for n in tab.values() if not sens.match(n)}
hpnet=re.compile(r'(imu_c|flow|obst|batt)_')
offsheet-={n for n in offsheet if hpnet.match(n) or re.match(r'(ccdl|vote|lane_id|esc_|bms_|rc_|rc2_)',n) or n in('can_a_rx','can_a_tx','can_b_rx','can_b_tx',*(f'disc_in[{k}]' for k in range(5)))}
for n,s in nets.items():
    if len(s)<2 and not n.startswith('unconnected') and n not in offsheet: ok(False,f'single-pin net {n}: {s}')
adr={'GND':0,'V3V3_IO':1,'HK_I2C_SDA':2,'HK_I2C_SCL':3}
a={u:0x40+4*adr[pin[(u,'1')]]+adr[pin[(u,'2')]] for u in('U7','U8','U9','U10')}
a|={**{u:0x40+4*adr[pin[(u,'1')]]+adr[pin[(u,'2')]] for u in('U32','U37')},**{u:0x48+adr[pin[(u,'4')]] for u in('U29','U30')},'U109':0x48+adr[pin[('U109','1')]]}; print({k:hex(v) for k,v in a.items()})
ok(len(set(a.values()))==9 and 0x40 not in a.values(),'I2C clash')
Rt=887+75+40.2
print('UVLO %.2f V, OVP %.2f V, eFuse limit %.2f A, PG %.2f V'%(1.2*Rt/115.2,1.2*Rt/40.2,18/3.65,1.2*(499+71.5)/71.5))
v=.6*(1+88.7/19.6); r=.002*88.7/108.3
drop=1.0*3*.005/3*3
leak=70e-9*88.7e3; reg=.0015*v   # 70 nA FB leakage, 0.05 %/A load regulation
lo,hi=v*(1-.01-r)-.015-leak-reg,v*(1+.01+r)+leak; print('3V3 %.3f..%.3f (limits 3.234..3.399)'%(lo,hi)); ok(lo>3.234 and hi<3.399,'3V3 window')
v8=.6*(1+40.2/20); r8=.002*40.2/60.2; lk8=70e-9*40.2e3; lo8=v8*(1-.01-r8)-.3*.02-lk8; hi8=v8*(1+.01+r8)+lk8; print('obstacle feed limit %.2f A (connector 3 A)'%(2000/806+.04)); print('1V8 bank supplies %.3f..%.3f at 0.3 A (limits 1.764..1.854)'%(lo8,hi8)); ok(lo8>1.764 and hi8<1.854,'1V8 window')
# FPGA ports on banks 64/65: must reach both the sensor side and the K26
hp=[n for n in nets if hpnet.match(n)]; ok(len(hp)==24,f'HP ports {len(hp)}')
vf=1.9; df=.015;   # TLV75719 fixed output, +/-1.5 %
print('1V9 flow %.3f..%.3f (limits 1.8..2.1)'%(vf*(1-df),vf*(1+df))); ok(vf*(1-df)>1.8 and vf*(1+df)<2.1,'1V9')
wait=[n for n in hp if n not in tab.values()]; print('HP-bank nets still without a SOM240 pin:',len(wait)); ok(not wait,f'no pin for {wait}')
for n in hp: ok(len(nets[n])>=2 and any(r=='J3' for r,_ in nets[n]),f'{n} not at the K26')
# Galvanic barrier: only the isolator, its supply and the 1M bleed may touch both sides, and no part may join two links
dom=lambda n:next((i for i in iso if n.startswith(i+'_') and not n.endswith('_TXD')),'main') if n and not n.startswith('unconnected') else None
span=collections.defaultdict(set)
for (r_,p),n in pin.items():
    if dom(n): span[r_].add(dom(n))
bridge={r_ for r_,d in span.items() if len(d)>1}; ok(all(len(d)<3 for d in span.values()),'links joined')
want={f'U{k}' for k in range(70,88)}|{f'R{302+5*k}' for k in range(6)}|{'R354','R360','R364'}; ok(bridge==want,f'barrier bridged by {bridge^want}')
ok(('PACK_N' not in {n for (r_,p),n in pin.items() if r_ in {q for q,m in pin if pin[(q,m)]=='GND'}-{'U90'}}),'pack side joined to GND')
print('backup on %.2f V, off %.2f V, blocked %.2f V'%(1.231*5.32,1.132*5.32,1.231*8.15))
f=(787+178+40.2); print('later logic input: on %.2f V, off above %.1f V, good %.2f V'%(1.2*f/218.2,1.2*f/40.2,1.2*(499+143)/143))
print(len(nets),'nets',len(pin),'pins','FAILS',bad)
