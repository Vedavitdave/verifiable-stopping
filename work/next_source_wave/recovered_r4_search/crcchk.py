import re,random
src=open('gh/ultraembedded_core_usb_host/src_v/usbh_crc16.v').read()
eqs={}
for m in re.finditer(r"assign crc_o\[(\d+)\]\s*=\s*([^;]+);",src):
    eqs[int(m.group(1))]=[(a,int(b)) for a,b in re.findall(r"(data_i|crc_i)\[(\d+)\]",m.group(2))]
def ref(c,d):
    o=0
    for b,terms in eqs.items():
        v=0
        for n,i in terms: v^=((c if n=='crc_i' else d)>>i)&1
        o|=v<<b
    return o
def rev(x,n): return int(format(x,'0%db'%n)[::-1],2)
def crc_ref(c,d,poly=0xA001):
    c^=d
    for _ in range(8): c=(c>>1)^(poly if c&1 else 0)
    return c
def crc_msb(c,d,poly=0x8005):
    for i in range(8):
        bit=((d>>i)&1)^(c>>15); c=((c<<1)&0xFFFF)^(poly if bit else 0)
    return c
tests=[(random.getrandbits(16),random.getrandbits(8)) for _ in range(2000)]
for name,f in [('reflected',crc_ref),('msb lsbfirst',crc_msb),('reflected rev io',lambda c,d: rev(crc_ref(rev(c,16),d),16)),('msb rev io',lambda c,d: rev(crc_msb(rev(c,16),d),16)),
  ('msb msbfirst',lambda c,d: crc_msb(c,rev(d,8))),('msb msbfirst revio',lambda c,d: rev(crc_msb(rev(c,16),rev(d,8)),16))]:
    print(name, all(f(c,d)==ref(c,d) for c,d in tests))
