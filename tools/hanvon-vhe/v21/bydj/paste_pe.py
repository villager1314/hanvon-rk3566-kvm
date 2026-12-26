"""Type printable US ASCII via QEMU extended key events. Never submit the line."""
import socket
import struct
import sys
import time
from auto_boot import connect_vnc

keys = {}
for start, normal, shifted in [
    (2, '1234567890-=', '!@#$%^&*()_+'),
    (16, 'qwertyuiop[]', 'QWERTYUIOP{}'),
    (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
    (43, '\\zxcvbnm,./', '|ZXCVBNM<>?'),
    (57, ' ', ' '),
]:
    for scan, (a, b) in enumerate(zip(normal, shifted), start):
        keys[b] = scan, True
        keys[a] = scan, False


def negotiate(sock):
    sock.sendall(struct.pack('>BBHii', 2, 0, 2, -258, -261))
    with sock.makefile('rb') as stream:
        seen = set()
        for _ in range(2):
            header = stream.read(16)
            if len(header) != 16 or header[:4] != b'\0\0\0\1':
                raise ValueError('Missing QEMU keyboard extension')
            encoding = int.from_bytes(header[12:], 'big', signed=True)
            seen.add(encoding)
            if encoding == -261:
                leds, = stream.read(1)
        if seen != {-258, -261}:
            raise ValueError('Cannot verify scancodes and keyboard LEDs')
    return bool(leds & 4)


def type_text(sock, text, caps):
    def event(scan, symbol, down):
        sock.sendall(struct.pack('>BBHII', 255, 0, down, symbol, scan))
        time.sleep(0.065)

    shift = False
    try:
        for c in text:
            scan, high = keys[c]
            need = high ^ (caps and c.isalpha())
            if need != shift:
                shift = need
                event(42, 0xffe1, shift)
            try:
                event(scan, ord(c), True)
            finally:
                event(scan, ord(c), False)
    finally:
        if shift:
            event(42, 0xffe1, False)


if __name__ == '__main__':
    text = sys.stdin.readline().rstrip('\r\n')
    if not 1 <= len(text) <= 1024 or any(c not in keys for c in text):
        sys.exit('Expected one printable ASCII line')
    with socket.create_connection(('127.0.0.1', 5901), timeout=3) as sock:
        connect_vnc(sock)
        caps = negotiate(sock)
        print('Caps Lock:', caps, '- review text in PE before pressing Enter.')
        type_text(sock, text, caps)
