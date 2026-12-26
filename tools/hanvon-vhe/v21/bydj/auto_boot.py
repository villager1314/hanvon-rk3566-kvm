"""Send Space through a shared local VNC connection only during EDK2 USB boot."""
import socket
import struct
import subprocess
import sys
import time


def connect_vnc(sock):
    def read(n):
        data = bytearray()
        while len(data) < n:
            part = sock.recv(n - len(data))
            if not part:
                raise EOFError("VNC closed")
            data.extend(part)
        return bytes(data)

    version = b"RFB 003.008\n"
    if read(12) != version:
        raise ValueError("unexpected VNC version")
    sock.sendall(version)
    if 1 not in read(read(1)[0]):
        raise ValueError("VNC requires authentication")
    sock.sendall(b"\x01")
    if read(4) != bytes(4):
        raise ValueError("VNC connection rejected")
    sock.sendall(b"\x01")  # shared: keep RealVNC connected
    size = int.from_bytes(read(24)[20:], "big")
    if size > 4096 or b"QEMU" not in read(size):
        raise ValueError("unexpected VNC desktop")


def main(serial, directory):
    import re
    if not re.fullmatch(r"/data/local/tmp/pevm\.[A-Za-z0-9]{6}", directory):
        raise ValueError("bad run directory")
    # Watch only this launch's UART. Do not send keys in the firmware menu or shell.
    cmd = (f"su -c 'cd {directory} || exit 1; "
           "for i in $(seq 1 200); do "
           "grep -q \"BdsDxe: starting .*Internal Shell\" uart.log 2>/dev/null && exit 1; "
           "grep -q \"BdsDxe: starting .*QEMU USB HARDDRIVE\" uart.log 2>/dev/null && exit 0; "
           "sleep 0.2; done; exit 1'")
    if subprocess.run(["adb", "-s", serial, "shell", cmd], timeout=55).returncode:
        return
    with socket.create_connection(("127.0.0.1", 5901), timeout=2) as sock:
        connect_vnc(sock)
        for _ in range(5):
            time.sleep(0.35)
            for down in (1, 0):
                sock.sendall(struct.pack(">BBHI", 4, down, 0, 32))
                time.sleep(0.07)


if __name__ == "__main__":
    main(*sys.argv[1:])
