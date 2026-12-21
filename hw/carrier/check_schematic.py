import re,sys,collections
# datasheet pin -> role, typed from the datasheets, independent of the generator tables
t=open(sys.argv[1]).read()
nets={}
for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)(?=\n    \(net |\Z)',t,re.S):
    nets[m[1].split('/')[-1]]=set(re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)',m[2]))
pin={p:n for n,s in nets.items() for p in s}
bad=0
def ok(c,msg):
    global bad
    if not c: bad+=1; print('FAIL',msg)
exp={'U1':{'1':'EF_IN','2':'EF_IN','3':'EF_BGATE','4':'EF_DRV','5':'VBAT_FUSED','8':'GND','11':'GND','17':'VBAT_LOGIC','18':'VBAT_LOGIC','25':'GND','16':'EFUSE_PG'},
'Q1':{'1':'VBAT_FUSED','4':'EF_BGATE','5':'EF_IN'},'Q2':{'1':'EF_DRV','2':'VBAT_FUSED','3':'EF_BGATE'},
'U2':{'12':'VBAT_LOGIC','13':'BK_HO','11':'BK_LO','14':'BK_SW','15':'BK_BOOT','16':'V5_BUCK','17':'PWROFF_C2M_L','18':'GND','19':'EFUSE_PG','20':'BK_ISNS','21':'V5_BUCK','7':'GND','10':'GND','25':'GND'},
'Q3':{'4':'BK_HO','5':'VBAT_LOGIC','1':'BK_SW'},'Q4':{'4':'BK_LO','5':'BK_SW','1':'GND'},
'U3':{'1':'V5_BUCK','2':'V5_BUCK','3':'IO_SW','4':'GND','5':'IO_FB','6':'IO_SS','7':'GND','8':'VCCOEN_PL_M2C','9':'V3V3_IO_PG'},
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
'U23':{**gnd(1,7),'2':'air_b_cs_n','3':'air_b_mosi','4':'air_b_sclk','5':'air_b_miso','6':'V3V3_B','8':'V3V3_B'},
'U26':{'1':'mag_scl','3':'V3V3_IO','4':'mag_sda','5':'MAG_C1',**gnd(6,8),'7':'mag_drdy','9':'V3V3_IO','10':'V3V3_IO'},
'U27':{'1':'V3V3_IO','2':'mag_sda','4':'mag_scl','5':'GND','6':'MAG_DSCLM','7':'MAG_DSCLP','8':'MAG_DSDAP','9':'MAG_DSDAM','10':'V5_AUX'},
'U28':{'1':'V3V3_IO','11':'V3V3_IO',**gnd(2,3,4,6,12),'9':'HK_I2C_SDA','10':'HK_I2C_SCL'},
'U29':{'1':'HK_I2C_SCL','2':'GND','4':'GND','5':'V3V3_IO','6':'HK_I2C_SDA'},'U30':{'1':'HK_I2C_SCL','2':'GND','4':'V3V3_IO','5':'V3V3_IO','6':'HK_I2C_SDA'},
'U33':{'12':'ASM_CS_N','13':'PS_SPI_SCK','14':'PS_SPI_MOSI','1':'PS_SPI_MISO','4':'ASM_INT1','5':'V3V3_IO','8':'V3V3_IO',**gnd(2,3,6,7)},
'U34':{'19':'FLOW_CS_N','17':'PS_SPI_SCK','16':'PS_SPI_MOSI','18':'PS_SPI_MISO','2':'V1V9_FLOW','3':'V3V3_IO','4':'FLOW_VREG','7':'FLOW_RST_N',**gnd(1,21,29)},
'U35':{'1':'V3V3_IO','2':'GND','3':'V3V3_IO','5':'V1V9_FLOW'}}
for u,c,o in(('U24','A','B'),('U25','B','A')):
    l=c.lower(); exp[u]={'2':f'GNSS_{c}_RFIN','7':f'GNSS_{c}_VRF','33':f'V3V3_{c}','34':f'V3V3_{c}','36':f'V3V3_{c}','42':f'gnss_{l}_rx','43':f'gnss_{l}_tx','49':f'gnss_{l}_rst_n','53':f'gnss_{l}_pps','26':f'GNSS_{c}_RXD2','27':f'GNSS_{c}_TXD2',**gnd(1,3,12,14,32,37,38,41,48,55)}
# Level shifters end to end: MIO pin on SOM240_1 -> shifter A side -> B side, UG1085 SPI0 map on MIO 38-43
for mio,a,u,pa,pb,b in(('B32','PS_SPI_SCK_1V8','U31','4','13','PS_SPI_SCK_R'),('A36','PS_SPI_MOSI_1V8','U31','5','12','PS_SPI_MOSI_R'),('A34','ASM_CS_1V8','U31','6','11','ASM_CS_R'),('B34','FLOW_CS_1V8','U31','7','10','FLOW_CS_R'),
  ('A35','PS_SPI_MISO_1V8','U32','2','7','PS_SPI_MISO'),('B33','ASM_INT1_1V8','U32','3','6','ASM_INT1')):
    exp['J2'][mio]=a; exp.setdefault(u,{}).update({pa:a,pb:b})
exp['U31'].update({'1':'V1V8_PS','2':'V1V8_PS','3':'V1V8_PS',**gnd(8,9,14,15),'16':'V3V3_IO'}); exp['U32'].update({'1':'V1V8_PS',**gnd(4,5),'8':'V3V3_IO'})
import pathlib
for r,ps in exp.items():
    for p,n in ps.items(): ok(pin.get((r,p))==n,f'{r}.{p} is {pin.get((r,p))}, want {n}')
# Channel separation: a part on V3V3_A must not also touch V3V3_B, and only the two moving-base resistors may join A and B nets
side=lambda n:'A' if n=='V3V3_A' or re.match(r'(imu_a|air_a|gnss_a|GNSS_A)_',n) else 'B' if n=='V3V3_B' or re.match(r'(imu_b|air_b|gnss_b|GNSS_B)_',n) else ''
part=collections.defaultdict(set)
for (r,p),n in pin.items(): part[r].add(side(n))
ok({r for r,s in part.items() if {'A','B'}<=s and r!='J3'}=={'R111','R121'},f"A/B coupling {[r for r,s in part.items() if {'A','B'}<=s]}")
H=pathlib.Path(__file__).resolve().parent/'../../docs/hardware/k26-custom-carrier-io-table.md'
tab={(m[2],f'{m[3]}{int(m[4]):02d}'):m[1] for m in re.finditer(r'^\| `([^`]+)` \| \w+ \| SOM240_(\d)_([A-D])(\d+) \|',H.read_text(),re.M)}
ok(len(tab)>=54,'pin table')
for (c,p),n in tab.items(): ok(pin.get((f'J{int(c)+1}',p))==n,f'SOM240_{c} {p} is {pin.get((f"J{int(c)+1}",p))}, want {n}')
ds={'J2':{'A59':'VCC_SOM_5V','A60':'VCC_SOM_5V','B60':'VCC_SOM_5V','C59':'VCC_SOM_5V','C60':'VCC_SOM_5V','D60':'VCC_SOM_5V','B13':'V3V3_IO','B14':'V3V3_IO','D01':'GND','D02':'GND','A01':'GND',
 'B26':'PWROFF_C2M_L','A20':'VCCOEN_PL_M2C','A19':'VCCOEN_PS_M2C','D24':'PWRGD_PS','D25':'PWRGD_PS','D26':'PWRGD_PL','C15':'PS_POR_L','C26':'PS_I2C_SCL_1V8','C27':'PS_I2C_SDA_1V8','B29':'UART1_TXD_1V8','B30':'UART1_RXD_1V8'},
 'J3':{'B59':'V3V3_IO','B60':'V3V3_IO','D59':'V3V3_IO','D60':'V3V3_IO','A44':'GND','B42':'GND','C44':'GND','D42':'GND'}}
for r,ps in ds.items():
    for p,n in ps.items(): ok(pin.get((r,p))==n,f'{r}.{p} is {pin.get((r,p))}, want {n}')
print('SOM pins on VCC_SOM_5V:',sum(1 for r,_ in nets['VCC_SOM_5V'] if r=='J2'),' GND:',sum(1 for r,_ in nets['GND'] if r in('J2','J3')))
sens=re.compile(r'(imu|air|gnss|mag)_')
offsheet={'EFUSE_SHDN_N'}|{n for n in tab.values() if not sens.match(n)}
for n,s in nets.items():
    if len(s)<2 and not n.startswith('unconnected') and n not in offsheet: ok(False,f'single-pin net {n}: {s}')
adr={'GND':0,'V3V3_IO':1,'HK_I2C_SDA':2,'HK_I2C_SCL':3}
a={u:0x40+4*adr[pin[(u,'1')]]+adr[pin[(u,'2')]] for u in('U7','U8','U9','U10')}; print({k:hex(v) for k,v in a.items()}); a|={'U28':0x29,**{u:0x48+adr[pin[(u,'4')]] for u in('U29','U30')}}
ok(len(set(a.values()))==7 and 0x40 not in a.values(),'I2C clash')
Rt=887+75+40.2
print('UVLO %.2f V, OVP %.2f V, eFuse limit %.2f A, PG %.2f V'%(1.2*Rt/115.2,1.2*Rt/40.2,18/3.65,1.2*(499+71.5)/71.5))
v=.6*(1+88.7/19.6); r=.002*88.7/108.3
drop=1.0*3*.005/3*3
lo,hi=v*(1-.01-r)-.015,v*(1+.01+r); print('3V3 %.3f..%.3f (limits 3.234..3.399)'%(lo,hi)); ok(lo>3.234 and hi<3.399,'3V3 window')
print(len(nets),'nets',len(pin),'pins','FAILS',bad)
