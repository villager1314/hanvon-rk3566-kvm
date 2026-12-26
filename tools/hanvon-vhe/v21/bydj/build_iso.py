from pathlib import Path
import hashlib,sys,re,struct
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'lib'))
import pycdlib
tree=base/'tree'
wim=base/'data/boot/BOOT/boot.wim'
out=base/'BYDJ-PE-V1.5.2-arm64.iso'
efi=(tree/'efi/boot/bootaa64.efi').read_bytes()
assert struct.unpack_from('<H',efi,struct.unpack_from('<I',efi,60)[0]+4)[0]==0xaa64
assert r'\sources\boot.wim'.encode('utf-16le') in (tree/'efi/microsoft/boot/bcd').read_bytes()
iso=pycdlib.PyCdlib()
iso.new(interchange_level=3,vol_ident='BYDJPE',joliet=3,udf='2.60')
def name(p):
    def short(part):
        stem,dot,ext=part.upper().rpartition('.')
        if not dot: return re.sub('[^A-Z0-9_]','_',ext)[:31]
        return re.sub('[^A-Z0-9_]','_',stem)[:30-len(ext)]+dot+ext
    return '/'+ '/'.join(map(short,p.split('/')))
files={f.relative_to(tree).as_posix():f for f in tree.rglob('*') if f.is_file()}
files['sources/boot.wim']=wim
dirs=set(str(d) for f in files for d in Path(f).parents if str(d)!='.')
for d in sorted(dirs):
    p=Path(d).as_posix()
    iso.add_directory(iso_path=name(p),joliet_path='/'+p,udf_path='/'+p)
for p,f in files.items():
    iso.add_file(str(f),iso_path=name(p)+';1',joliet_path='/'+p,udf_path='/'+p)
iso.add_eltorito('/EFI/MICROSOFT/BOOT/EFISYS.BIN;1',platform_id=0xef,efi=True,
                 joliet_bootcatfile='/boot.cat',udf_bootcatfile='/boot.cat')
iso.write(str(out))
iso.close()
iso=pycdlib.PyCdlib()
iso.open(str(out))
assert iso.eltorito_boot_catalog.validation_entry.platform_id==0xef
for p,f in files.items():
    with iso.open_file_from_iso(udf_path='/'+p) as a, f.open('rb') as b:
        while True:
            data=b.read(1<<20)
            assert a.read(1<<20)==data,p
            if not data:break
iso.close()
with out.open('rb') as f:print(out.name,len(files),out.stat().st_size,hashlib.file_digest(f,'sha256').hexdigest())
