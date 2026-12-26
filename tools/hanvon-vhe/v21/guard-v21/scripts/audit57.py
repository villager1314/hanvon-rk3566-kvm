import sys,struct,hashlib,csv,re,collections
from pathlib import Path
image,ko,symvers=map(Path,sys.argv[1:])
b=image.read_bytes()
assert hashlib.sha256(b).hexdigest()=='15fbd3276ef6c04073739f133e504bdab423b3530b1178f3785924a34ef6b3da'
stock={}
for k in range(11447):
 i=24056320+8*k+4
 j=i+struct.unpack_from('<i',b,i)[0]
 n=b[j:j+128].split(b'\0')[0].decode('ascii')
 assert n not in stock and re.fullmatch(r'[A-Za-z_][A-Za-z_0-9.]*',n)
 stock[n]=struct.unpack_from('<I',b,24147896+k*4)[0]
assert stock['module_layout']==0x7ba4db9b
base={a[1]:int(a[0],16) for a in map(str.split,symvers.read_text().splitlines()) if a}
print('stock vs baseline',collections.Counter('absent' if n not in base else 'same' if base[n]==v else 'different' for n,v in stock.items()))
e=ko.read_bytes()
assert e[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',e,18)[0]==183
off=struct.unpack_from('<Q',e,40)[0]
size,num,si=struct.unpack_from('<HHH',e,58)
sh=[struct.unpack_from('<IIQQQQIIQQ',e,off+i*size) for i in range(num)]
def sec(h):return e[h[4]:h[4]+h[5]]
def name(b,i):return b[i:b.index(b'\0',i)].decode()
d={name(sec(sh[si]),h[0]):h for h in sh}
h=d['.symtab'];st=sec(sh[h[6]])
imp={name(st,n) for n,info,_,ndx,_,_ in struct.iter_unpack('<IBBHQQ',sec(h)) if not ndx and n and info>>4 in (1,2)}
v={name(n,0):crc for crc,n in struct.iter_unpack('<Q56s',sec(d['__versions']))}
print('imports',len(imp),'versions',len(v),'version only',v.keys()-imp)
print('extra imports not in original 18',sorted(imp-stock.keys()-set(Path('expected.txt').read_text().split())))
def fmt(x):return '' if x is None else f'0x{x:08x}'
c=collections.Counter()
with open('module57.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['name','import','module_crc','baseline_crc','stock57_crc','status'])
 for n in sorted(imp|v.keys()):
  s='not_exported' if n not in stock else 'no_crc' if n not in v else 'match' if stock[n]==v[n] else 'mismatch'
  c[s]+=1
  if s in ('mismatch','no_crc'): print(n,fmt(v.get(n)),fmt(stock[n]))
  w.writerow([n,int(n in imp),fmt(v.get(n)),fmt(base.get(n)),fmt(stock.get(n)),s])
print(c)
assert all(base.get(n)==x for n,x in v.items())
assert imp-stock.keys()==set(Path('expected.txt').read_text().split())
