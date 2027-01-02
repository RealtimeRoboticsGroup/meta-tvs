#!/usr/bin/env python3
"""Puts the Jetson on a TVS-Adapter-v1 into recovery mode over the adapter's
USB serial chip, an FT232R.  The flasher runs this for --tvs-adapter.

  CBUS2 -> ~REC, CBUS3 -> ~SYS_RESET

A low CBUS pin asserts its line; high or undriven releases it.  The adapter
needs R1 and R2 fitted, and CBUS2 and CBUS3 set to GPIO in the FT232R's
EEPROM.  This only reads the EEPROM.

These are vendor control requests, which usbfs allows without claiming the
interface, so ftdi_sio stays bound and /dev/ttyUSB* stays usable.
"""

import argparse
import ctypes
import fcntl
import glob
import os
import signal
import sys
import time

REC = 1 << 2
RESET = 1 << 3
BOTH = REC | RESET

# Requests, modes and the EEPROM layout, as in Linux's ftdi_sio.h.
SET_BITMODE = 0x0B
READ_PINS = 0x0C
READ_EEPROM = 0x90
MODE_UART = 0x00
MODE_CBUS = 0x20
EEPROM_CBUS_WORD = 0x14 // 2
CBUS_MUX_GPIO = 0xA


class CtrlTransfer(ctypes.Structure):
    """struct usbdevfs_ctrltransfer"""
    _fields_ = [("bRequestType", ctypes.c_uint8),
                ("bRequest", ctypes.c_uint8),
                ("wValue", ctypes.c_uint16),
                ("wIndex", ctypes.c_uint16),
                ("wLength", ctypes.c_uint16),
                ("timeout", ctypes.c_uint32),
                ("data", ctypes.c_void_p)]


# _IOWR('U', 0, struct usbdevfs_ctrltransfer)
USBDEVFS_CONTROL = (3 << 30) | (ctypes.sizeof(CtrlTransfer) << 16) | (ord("U") << 8)


class Ft232r:
    def __init__(self, serial, node):
        self.serial = serial
        self.fd = os.open(node, os.O_RDWR)

    def control(self, request_type, request, value=0, index=0, length=0):
        data = ctypes.create_string_buffer(max(length, 1))
        fcntl.ioctl(self.fd, USBDEVFS_CONTROL,
                    CtrlTransfer(request_type, request, value, index, length,
                                 1000, ctypes.addressof(data)))
        return data.raw[:length]

    def has_gpio(self):
        """Whether the EEPROM sets both CBUS2 and CBUS3 to GPIO."""
        word = int.from_bytes(
            self.control(0xC0, READ_EEPROM, index=EEPROM_CBUS_WORD, length=2),
            "little")
        return (word >> 8) & 0xF == CBUS_MUX_GPIO and word >> 12 == CBUS_MUX_GPIO

    def drive(self, asserted):
        """Pulls the lines in asserted low and drives the others high."""
        pins = BOTH & ~asserted
        self.control(0x40, SET_BITMODE, MODE_CBUS << 8 | BOTH << 4 | pins)
        actual = self.control(0xC0, READ_PINS, length=1)[0] & BOTH
        if actual != pins:
            print(f"WARNING: CBUS pins read back {actual:#x}, not {pins:#x}",
                  file=sys.stderr)

    def release(self):
        self.control(0x40, SET_BITMODE, MODE_UART << 8)


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def find_adapter(serial):
    """Returns the one adapter.  Other FT232Rs, e.g. USB serial cables, are
    told apart by their EEPROMs."""
    chips = []
    for d in sorted(glob.glob("/sys/bus/usb/devices/*")):
        if (read(d + "/idVendor"), read(d + "/idProduct")) != ("0403", "6001"):
            continue
        if serial and read(d + "/serial") != serial:
            continue
        node = "/dev/bus/usb/%03d/%03d" % (int(read(d + "/busnum")),
                                           int(read(d + "/devnum")))
        chips.append(Ft232r(read(d + "/serial"), node))
    if not chips:
        sys.exit("No TVS adapter found%s.  Is its USB-C port connected?"
                 % (f" with serial {serial}" if serial else ""))
    adapters = [c for c in chips if c.has_gpio()]
    if not adapters:
        sys.exit("FT232R %s doesn't have CBUS2 and CBUS3 set to GPIO in its "
                 "EEPROM.\nA TVS adapter needs that programmed once before it "
                 "can do this." % ", ".join(c.serial for c in chips))
    if len(adapters) > 1:
        sys.exit("More than one TVS adapter is connected; choose one by serial: "
                 + ", ".join(c.serial for c in adapters))
    return adapters[0]


def enter_recovery(adapter):
    # Release the lines if this is killed, too.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(1))
    try:
        adapter.drive(REC)
        time.sleep(0.1)
        adapter.drive(REC | RESET)
        time.sleep(0.1)
        adapter.drive(REC)
        time.sleep(2)
        adapter.drive(0)
        time.sleep(0.05)
    finally:
        adapter.release()


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serial", default="", help="the adapter's USB serial number")
    parser.add_argument("--check", action="store_true",
                        help="only check that the adapter is there and set up")
    args = parser.parse_args()
    try:
        adapter = find_adapter(args.serial)
        print(f"Found TVS adapter {adapter.serial}", flush=True)
        if not args.check:
            enter_recovery(adapter)
    except OSError as e:
        sys.exit(f"Can't talk to the TVS adapter: {e}")


if __name__ == "__main__":
    main()
