"""Build a small, read-only Windows ARM64 NetKVM driver CD."""
from pathlib import Path
import sys, hashlib, io, struct
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root/'lib'))
import pycdlib

files = {}
for name in ('netkvm.cat','netkvm.inf','netkvm.sys','netkvmp.exe'):
    data = (root/'netkvm'/name).read_bytes()
    if name.endswith(('.sys','.exe')):
        assert struct.unpack_from('<H',data,struct.unpack_from('<I',data,60)[0]+4)[0] == 0xaa64
    files[name] = data
files['net.cmd'] = b'@echo off\r\ndrvload "%~dp0netkvm.inf" || exit /b 1\r\nwpeutil InitializeNetwork\r\nipconfig /all\r\n'
iso = pycdlib.PyCdlib()
iso.new(vol_ident='NETKVM',joliet=3)
for name,data in files.items():
    iso.add_fp(io.BytesIO(data),len(data),iso_path='/'+name.upper()+';1',joliet_path='/'+name)
path=root/'netkvm-arm64.iso'
iso.write(str(path))
iso.close()
iso.open(str(path))
for name,data in files.items():
    with iso.open_file_from_iso(joliet_path='/'+name) as f:
        assert f.read()==data
iso.close()
print(path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
