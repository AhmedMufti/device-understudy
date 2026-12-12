"""Run a guest serial worker and wire its controller channel to the UART.

The worker's stdin/stdout pass through unchanged. Every A or B byte the guest
client writes to its controller descriptor (the worker's stderr) is sent into
the host end of the guest's second UART, so it arrives through devc-ser8250's
receive path. Any other stderr byte is a worker diagnostic and is passed on.
"""
import os
import socket
import subprocess
import sys
import threading

SOCK = os.path.join(os.environ.get("UNDERSTUDY_VM", os.path.expanduser("~/qimg/device-understudy")),
                    "ser2.sock")


def main():
    uart = socket.socket(socket.AF_UNIX)
    uart.connect(SOCK)
    proc = subprocess.Popen(sys.argv[1:], stdin=sys.stdin, stdout=sys.stdout, stderr=subprocess.PIPE)

    def relay():
        while True:
            byte = proc.stderr.read(1)
            if not byte:
                return
            if byte in (b"A", b"B"):
                uart.sendall(byte)
            else:
                sys.stderr.buffer.write(byte)
                sys.stderr.flush()

    thread = threading.Thread(target=relay, daemon=True)
    thread.start()
    code = proc.wait()
    thread.join(5)
    uart.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
