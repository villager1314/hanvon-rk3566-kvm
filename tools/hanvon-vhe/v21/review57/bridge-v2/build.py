"""Offline Windows build. No adb or device operations."""
from pathlib import Path
import subprocess as sp, tempfile, hashlib
here=Path(__file__).resolve().parent
import os
zig=os.environ.get('ZIG','zig')
with tempfile.TemporaryDirectory() as td:
    exe=Path(td)/'test.exe'
    sp.run(['gcc','-std=gnu11','-pthread','-O2','-Wall','-Werror','test.c','-o',exe],cwd=here,check=True)
    sp.run([exe],check=True,timeout=20)
    obj=Path(td)/'bridge.o'
    obj.write_bytes(sp.check_output([zig,'clang','-cc1','-triple','aarch64-linux-android30','-target-feature','+reserve-x18',
            '-mrelocation-model','pic','-pic-level','2','-O2','-Wall','-Werror','-emit-obj',
            '-o','-','-x','c','-'],input=(here/'bridge.c').read_bytes()))
    lib=sp.check_output([zig,'ld.lld','-shared','-z','noexecstack','-z','relro','-z','now',
                         '-soname','bridge-v2.so','-o','-',obj])
    assert lib[:4]==b'\x7fELF' and lib[18:20]==b'\xb7\0'
    (here/'bridge-v2.so').write_bytes(lib)
    print(len(lib),hashlib.sha256(lib).hexdigest())
