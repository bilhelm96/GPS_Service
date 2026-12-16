import os
import pty
import sys
import time
from smbus2 import SMBus, i2c_msg

I2C_BUS = int(os.getenv("I2C_BUS", "1"))
I2C_ADDR = int(os.getenv("I2C_ADDR", "0x42"), 16)
PTY_LINK = os.getenv("PTY_LINK", "/tmp/gps_i2c")


def run_bridge():
    master_fd, slave_fd = pty.openpty()
    slave_name = os.ttyname(slave_fd)

    if os.path.islink(PTY_LINK) or os.path.exists(PTY_LINK):
        os.unlink(PTY_LINK)
    os.symlink(slave_name, PTY_LINK)
    print(f"[I2C Bridge] Bridging /dev/i2c-{I2C_BUS} (0x{I2C_ADDR:02X}) -> {PTY_LINK} ({slave_name})", flush=True)

    with SMBus(I2C_BUS) as bus:
        while True:
            try:
                # Read 2-byte available count from registers 0xFD..0xFE
                write_reg = i2c_msg.write(I2C_ADDR, [0xFD])
                read_len = i2c_msg.read(I2C_ADDR, 2)
                bus.i2c_rdwr(write_reg, read_len)
                raw_len = list(read_len)
                bytes_avail = (raw_len[0] << 8) | raw_len[1]

                if 0 < bytes_avail < 4096:
                    # Read data stream from register 0xFF in chunks of up to 32 bytes
                    remaining = bytes_avail
                    while remaining > 0:
                        chunk_size = min(remaining, 32)
                        read_data = i2c_msg.read(I2C_ADDR, chunk_size)
                        bus.i2c_rdwr(read_data)
                        payload = bytes(list(read_data))
                        # Filter out 0xFF idle filler bytes if present
                        if payload != b"\xff" * len(payload):
                            os.write(master_fd, payload)
                        remaining -= chunk_size
                else:
                    time.sleep(0.05)
            except Exception as exc:
                print(f"[I2C Bridge] Bus read error: {exc}", file=sys.stderr, flush=True)
                time.sleep(0.25)


if __name__ == "__main__":
    run_bridge()