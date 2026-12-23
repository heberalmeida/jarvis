#!/usr/bin/env python3
"""Ajusta a area NVS (configuracoes) do aparelho sem apagar Wi-Fi nem vinculo.

    python -m esptool --port COM3 read-flash 0x9000 0x4000 nvs.bin
    python tools/nvs_ajustes.py nvs.bin nvs-novo.bin --potencia 34 --tema dark
    python -m esptool --port COM3 write-flash 0x9000 nvs-novo.bin

Os arquivos .bin contem a senha do seu Wi-Fi: nao compartilhe.
"""
import argparse
import struct
import zlib

PAGE, ENTRY, ENTRIES = 4096, 32, 126
ACTIVE, FULL = 0xFFFFFFFE, 0xFFFFFFFC
TYPE_I8, TYPE_STR, WRITTEN, EMPTY = 0x11, 0x21, 2, 3


def crc32(data):
    return zlib.crc32(data, 0xFFFFFFFF) & 0xFFFFFFFF


class Nvs:
    def __init__(self, data):
        self.d = bytearray(data)

    def state(self, page, i):
        return (self.d[page + 32 + i // 4] >> (i % 4 * 2)) & 3

    def items(self):
        for page in range(0, len(self.d), PAGE):
            if struct.unpack_from("<I", self.d, page)[0] not in (ACTIVE, FULL):
                continue
            i = 0
            while i < ENTRIES:
                off = page + 64 + i * ENTRY
                if self.state(page, i) != WRITTEN:
                    i += 1
                    continue
                key = bytes(self.d[off + 8 : off + 24]).split(b"\0")[0].decode()
                yield page, i, off, self.d[off], self.d[off + 1], self.d[off + 2], key
                i += max(self.d[off + 2], 1)

    def namespace(self, name):
        for _, _, off, ns, _, _, key in self.items():
            if ns == 0 and key == name:
                return self.d[off + 24]
        raise SystemExit(f"Namespace '{name}' nao existe. Configure o Wi-Fi uma vez antes.")

    def find(self, ns, key):
        return next((it for it in self.items() if it[3] == ns and it[6] == key), None)

    def seal(self, off):
        head = bytes(self.d[off : off + 4]) + bytes(self.d[off + 8 : off + 32])
        struct.pack_into("<I", self.d, off + 4, crc32(head))

    def set_i8(self, namespace, key, value):
        ns = self.namespace(namespace)
        item = self.find(ns, key)
        if item:
            off = item[2]
            if self.d[off + 1] != TYPE_I8:
                raise SystemExit(f"'{key}' existe com outro tipo.")
            self.d[off + 24] = value & 0xFF
            self.seal(off)
            return
        for page in range(0, len(self.d), PAGE):
            if struct.unpack_from("<I", self.d, page)[0] != ACTIVE:
                continue
            for i in range(ENTRIES):
                if all(self.state(page, j) == EMPTY for j in range(i, ENTRIES)):
                    off = page + 64 + i * ENTRY
                    self.d[off : off + 32] = (
                        bytes([ns, TYPE_I8, 1, 0xFF, 0, 0, 0, 0])
                        + key.encode().ljust(16, b"\0")
                        + bytes([value & 0xFF])
                        + b"\xff" * 7
                    )
                    self.seal(off)
                    self.d[page + 32 + i // 4] &= ~(1 << (i % 4 * 2)) & 0xFF
                    return
        raise SystemExit("Sem espaco livre na NVS.")

    def set_short_str(self, namespace, key, text):
        """Troca um texto que ja existe e ocupa duas entradas (ate 31 bytes)."""
        item = self.find(self.namespace(namespace), key)
        value = text.encode() + b"\0"
        if not item or item[4] != TYPE_STR or item[5] != 2 or len(value) > 32:
            raise SystemExit(f"Nao foi possivel alterar '{key}'. Troque o tema por voz.")
        off = item[2]
        self.d[off + 32 : off + 64] = value.ljust(32, b"\xff")
        struct.pack_into("<HHI", self.d, off + 24, len(value), 0xFFFF, crc32(value))
        self.seal(off)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entrada")
    p.add_argument("saida")
    p.add_argument("--potencia", type=int, help="potencia Wi-Fi em 0,25 dBm (34 = 8,5 dBm)")
    p.add_argument("--tema", choices=["dark", "light"])
    args = p.parse_args()
    with open(args.entrada, "rb") as f:
        nvs = Nvs(f.read())
    if args.potencia is not None:
        if not 8 <= args.potencia <= 84:
            p.error("--potencia deve ficar entre 8 e 84")
        nvs.set_i8("wifi", "max_tx_power", args.potencia)
    if args.tema:
        nvs.set_short_str("display", "theme", args.tema)
    with open(args.saida, "wb") as f:
        f.write(nvs.d)
    print("Gravado em", args.saida)


if __name__ == "__main__":
    main()
