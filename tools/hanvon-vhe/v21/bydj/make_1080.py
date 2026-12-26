"""Build a separate PE-only EDK2 image from the verified Termux firmware."""
from pathlib import Path
import hashlib, lzma, struct

root = Path(__file__).parent
fd = bytearray((root / 'edk2-stock.fd').read_bytes())
assert hashlib.sha256(fd).hexdigest() == '47765fe344818cbc464b1c14ae658fb4b854f5c2ceffa982411731eb4865594d'
p = 0x4edf8
end = p + int.from_bytes(fd[p+20:p+23], 'little')
assert fd[p+17:p+20] == b'\xaa\x0b\x00'
raw = bytearray(lzma.decompress(fd[p+48:end]))
original = raw[:]
assert raw[0x7705b0+17:0x7705b0+20] == b'\xaa\x07\x00'
table = b''.join(struct.pack('<III24x', 0, w, h) for w,h in [(640,480),(800,600),(1024,768)])
assert raw.count(table) == 1 and raw.index(table) == 0x7766e0
offset = raw.index(table) + 36 + 4
struct.pack_into('<II', raw, offset, 1920, 1080)
packed = bytearray(lzma.compress(raw, format=lzma.FORMAT_ALONE, preset=7))
packed[5:13] = struct.pack('<Q', len(raw))
assert packed[:13] == fd[p+48:p+61]
new_end = p+48+len(packed)
assert new_end < 0x1000000 and all(x==255 for x in fd[end:new_end])
fd[p+48:max(end,new_end)] = packed.ljust(max(end,new_end)-p-48,b'\xff')
fd[p+20:p+23] = (new_end-p).to_bytes(3,'little')
fd[p+24:p+27] = (new_end-p-24).to_bytes(3,'little')
fd[p+16] = 0
fd[p+16] = (-sum(fd[p:p+17])-sum(fd[p+18:p+23])) & 255
assert (sum(fd[p:p+17])+sum(fd[p+18:p+23])) % 256 == 0
# EDK2 reads the explicit length; liblzma's streaming decoder uses the EOS marker.
check = bytearray(lzma.decompress(fd[p+48:p+53]+b'\xff'*8+fd[p+61:new_end]))
assert check == raw and len(fd) == 67108864
check[offset:offset+8] = original[offset:offset+8]
assert check == original
(root/'edk2-1080.fd').write_bytes(fd)
print(hashlib.sha256(fd).hexdigest())
