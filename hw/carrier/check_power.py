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
for r,ps in exp.items():
    for p,n in ps.items(): ok(pin.get((r,p))==n,f'{r}.{p} is {pin.get((r,p))}, want {n}')
offsheet={'EFUSE_SHDN_N'}
for n,s in nets.items():
    if len(s)<2 and not n.startswith('unconnected') and n not in offsheet: ok(False,f'single-pin net {n}: {s}')
adr={'GND':0,'V3V3_IO':1,'HK_I2C_SDA':2,'HK_I2C_SCL':3}
a={u:0x40+4*adr[pin[(u,'1')]]+adr[pin[(u,'2')]] for u in('U7','U8','U9','U10')}; print({k:hex(v) for k,v in a.items()}); ok(len(set(a.values()))==4 and 0x40 not in a.values(),'I2C clash')
Rt=887+75+40.2
print('UVLO %.2f V, OVP %.2f V, eFuse limit %.2f A, PG %.2f V'%(1.2*Rt/115.2,1.2*Rt/40.2,18/3.65,1.2*(499+71.5)/71.5))
v=.6*(1+88.7/19.6); r=.002*88.7/108.3
drop=1.0*3*.005/3*3
lo,hi=v*(1-.01-r)-.015,v*(1+.01+r); print('3V3 %.3f..%.3f (limits 3.234..3.399)'%(lo,hi)); ok(lo>3.234 and hi<3.399,'3V3 window')
print(len(nets),'nets',len(pin),'pins','FAILS',bad)
