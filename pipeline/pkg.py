"""Unpack a PS4 fake package (a decrypted backup .pkg) into a folder, checking every block.

A fake package keeps the game in an encrypted outer PFS image. Its key (EKPFS) is derived from
the content ID and the package passcode:
SHA-256(SHA-256(index as 4 big-endian bytes) + SHA-256(content ID padded to 48) + passcode).
Most backup packages use 32 zeros as passcode; others recover EKPFS from the package's fake
image key. From EKPFS and the image's seed come the XTS keys (HMAC-SHA256 with index 1: tweak key, data key)
and the block signing key (index 2). The outer image is AES-128-XTS encrypted in 0x1000-byte
sectors from its second block on. Its "pfs_image.dat" is the compressed inner image.

Every outer block is checked against its signature and every compressed inner block against its
Adler-32 checksum, so a wrong passcode or a damaged package stops with an error instead of
producing broken files.
"""
from __future__ import annotations

import hashlib
import hmac
import struct
from pathlib import Path

from pipeline import pfs

PKG_MAGIC = b"\x7fCNT"
ZERO_PASSCODE = "0" * 32
SECTOR = 0x1000
NEW_CRYPT = 0x2000000000000000
ENTRY_KEYS = 0x10
IMAGE_KEY = 0x20

_DK3_PRIVATE = bytes.fromhex(
    "32D903908FBDB08F572B285E0B8DB3EA5CD17EA890888CDD6A80BBB1DFC1F70D"
    "AA32F0B77CCB88800E8B64B0BE4CD60E9B8C1E2A64E1F35CD77601415E935C94"
    "FEDD4662C31B5AE2A0BC2DEBC3980AA7B7856970682B644AB31FCC7DDC7C26F4"
    "77F65CF2AE5A442DD3AB16620419BAFB90FFE23050896ECB56B2EBC09116925E"
    "308EAEC7945DFD35E120F8AD3EBC08BFC036749FD5BB5208FD0666F37AB304F4"
    "75295DE95FAA1030B20F5A1AC12AB3FECB21AD80EC8F20091CDBC55894C29CC6"
    "CE82653E5790BCA98B06B4F072F677DF9864F1ECFE372DBCAE8C08811FC3C989"
    "1AC742824B2EDC8E8D73CEB1CC01D90870873C4408EC498F815AE240FF77FC0D"
)
_DK3_MODULUS = bytes.fromhex(
    "D212FC335F6DDB831609628B0356273782D477853529392D526B8C4C8CFB06C1"
    "845BE7D4F7BCD24E6245CD2ABBD77776453655273FB3F5F98EDA4BEFAA59AEB3"
    "9BEA5498D206326A58312AE0D44F90B50A7DECF43A9C52672D99318E0C43E682"
    "FE0746E12E50D41F2D2F7ED908BA06B3BF2E203F4E3FFE44FFAA504357916994"
    "49158282E40F4C8D9D2CC95B1D64BF888BD4C594E76547841EE57910FB989347"
    "B97D8512A640982CF792BC951932EDE890560D65C1AA78C62E54FD5F54A1F67E"
    "E5E05F61C120B4B9B4330870E4DF8956ED012946775F8CB8A9F51E2EB3B9BFE0"
    "09B78D28D4A6C3B81E1F07EBB4120B95B88530FDDC3913D07CDC8FEDF9C9A3C1"
)
_FAKE_PRIVATE = bytes.fromhex(
    "7F76CD0EE2D4DE051CC6D9A80E8DFA7BCA1EAA271A40F8F1228735DDDBFDEEF8"
    "C2BCBD01FB8BE23E63B2B1225C56496E11BE07440B9A2666D1492C8FD31BCFA4"
    "A1B8D1FBA49ED2212883098AF6A00BA3D60F9B6368CCBC0C4E145B27A4A9F42B"
    "B9B87BC0E651AD1D77D46BB9CE20D126667E5E9EA2E96B90F373B8528F441103"
    "0C1397393D132258D5438249DA6E7CA1C58CA5B009E0CE3DDFF49D3C9715E26A"
    "C72B3C509323DBBA4A226644AC78BB0E1A2743B57167AFF4AB48469373D042AB"
    "9363E56C9ADE5024C0237D99793F2207E0C148561BDF830912B42D456BC9C068"
    "85999079961AD7F54D1F3783404AEC3937A680927DC580C7D66FFE8A7989C6B1"
)
_FAKE_MODULUS = bytes.fromhex(
    "C6CF71E7E59AF0D12A2C458BF92A0EC143058BC37117801DCD497DDE359D259B"
    "A0D7A0F27D6C087EAA5502682B23C644B84418EB56CF16A24803C9E74F87EB3D"
    "30C31588BF20E79DFF770CDE1D241E63A94F8ABF5BBE601968333BFCED9F474E"
    "5FF8EACB3D00BD6701F92C6DC6AC1364E76714F3DC52696AB9832C4230131BB2"
    "D8A5020D79ED96B10DF8CC0CDF81954F035809570E80692EFEFF5277EA7528A8"
    "FBC9BEBF9FBBB7798E1805E180BD50349481D353C269A2D24CCF6CF4572C104A"
    "3FFB22FD8B97E2C95BA62BCDD61B6BDB687F4BC2A05034C005E58DEF2467FF93"
    "40CF2D62A2A050B1F13AA83DFD80D1F9B80522AFC8354590588EE33A7CBD3E27"
)


class PkgError(Exception):
    pass


def read_header(path: Path) -> dict:
    with open(path, "rb") as f:
        head = f.read(0x460)
    if len(head) < 0x460 or head[:4] != PKG_MAGIC:
        raise PkgError(f"{Path(path).name} is not a PS4 package")
    cid = head[0x40:0x64].split(b"\0", 1)[0].decode("ascii", "replace")
    flags, offset, size = struct.unpack_from(">QQQ", head, 0x408)
    return {"content_id": cid, "pfs_flags": flags, "pfs_offset": offset, "pfs_size": size}


PARAM_SFO = 0x1000


def _entry_record(path: Path, entry_id: int) -> tuple[bytes, tuple[int, ...]]:
    with open(path, "rb") as f:
        head = f.read(0x20)
        count, table = struct.unpack_from(">I", head, 0x10)[0], struct.unpack_from(">I", head, 0x18)[0]
        if count > 10000:
            raise PkgError("package entry table is damaged")
        f.seek(table)
        rows = f.read(32 * count)
        if len(rows) != 32 * count:
            raise PkgError("package ends early")
        for i in range(count):
            eid, name, flags, flags2, off, size, _pad = struct.unpack_from(">IIIIIIQ", rows, 32 * i)
            if eid == entry_id:
                f.seek(off)
                data = f.read(size)
                if len(data) != size:
                    raise PkgError("package ends early")
                return data, (eid, name, flags, flags2, off, size)
    raise PkgError(f"package has no entry {entry_id:#x}")


def read_entry(path: Path, entry_id: int) -> bytes:
    """Bytes of a plain (unencrypted) entry of the package's entry table, such as param.sfo."""
    data, meta = _entry_record(path, entry_id)
    if meta[2] & 0x80000000:
        raise PkgError(f"package entry {entry_id:#x} is encrypted")
    return data


def _rsa_pkcs1_decrypt(ciphertext: bytes, private: bytes, modulus: bytes) -> bytes:
    if len(ciphertext) != len(modulus):
        raise PkgError("RSA-encrypted package key has the wrong size")
    value = pow(int.from_bytes(ciphertext, "big"), int.from_bytes(private, "big"),
                int.from_bytes(modulus, "big")).to_bytes(len(modulus), "big")
    if value[0] != 0 or value[1] != 2:
        raise PkgError("package is not a recoverable fake package")
    sep = value.find(b"\0", 2)
    if sep < 10:
        raise PkgError("package is not a recoverable fake package")
    return value[sep + 1:]


def _entry_meta_bytes(meta: tuple[int, ...]) -> bytes:
    return struct.pack(">IIIIII", *meta) + b"\0" * 8


def _fake_ekpfs(path: Path) -> bytes:
    keys = read_entry(path, ENTRY_KEYS)
    if len(keys) != 0x800:
        raise PkgError("package key table is damaged")
    image, image_meta = _entry_record(path, IMAGE_KEY)
    dk3 = _rsa_pkcs1_decrypt(keys[0x400:0x500], _DK3_PRIVATE, _DK3_MODULUS)
    if len(dk3) != 32:
        raise PkgError("package is not a recoverable fake package")
    iv_key = hashlib.sha256(_entry_meta_bytes(image_meta) + dk3).digest()
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    dec = Cipher(algorithms.AES(iv_key[16:32]), modes.CBC(iv_key[:16])).decryptor()
    image_dec = dec.update(image) + dec.finalize()
    ekpfs = _rsa_pkcs1_decrypt(image_dec, _FAKE_PRIVATE, _FAKE_MODULUS)
    if len(ekpfs) != 32:
        raise PkgError("package is not a recoverable fake package")
    return ekpfs


def ekpfs_from_passcode(content_id: str, passcode: str = ZERO_PASSCODE) -> bytes:
    if len(content_id) != 36 or len(passcode) != 32:
        raise PkgError("content ID must have 36 characters and the passcode 32")
    sha = lambda b: hashlib.sha256(b).digest()  # noqa: E731
    return sha(sha(struct.pack(">I", 1)) + sha(content_id.encode("ascii").ljust(48, b"\0"))
               + passcode.encode("ascii"))


def pfs_keys(ekpfs: bytes, seed: bytes, new_crypt: bool) -> tuple[bytes, bytes, bytes]:
    """(tweak key, data key, sign key)."""
    def gen(key: bytes, index: int) -> bytes:
        return hmac.new(key, struct.pack("<I", index) + seed, hashlib.sha256).digest()
    enc = gen(hmac.new(ekpfs, seed, hashlib.sha256).digest() if new_crypt else ekpfs, 1)
    return enc[:16], enc[16:], gen(ekpfs, 2)


class XtsSource:
    """The outer image inside the package, decrypted on the fly."""

    def __init__(self, path: Path, offset: int, size: int, tweak_key: bytes, data_key: bytes, start_sector: int):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        self._Cipher, self._algo, self._modes = Cipher, algorithms.AES(data_key + tweak_key), modes
        self.f = open(path, "rb")
        self.offset, self.size, self.start = offset, size, start_sector

    def read(self, offset: int, n: int) -> bytes:
        n = max(0, min(n, self.size - offset))
        first = offset // SECTOR
        last = -(-(offset + n) // SECTOR)
        self.f.seek(self.offset + first * SECTOR)
        raw = self.f.read((last - first) * SECTOR)
        out = bytearray()
        for i in range(len(raw) // SECTOR):
            sec = first + i
            chunk = raw[i * SECTOR:(i + 1) * SECTOR]
            if sec >= self.start:
                d = self._Cipher(self._algo, self._modes.XTS(sec.to_bytes(16, "little"))).decryptor()
                chunk = d.update(chunk) + d.finalize()
            out += chunk
        skip = offset - first * SECTOR
        return bytes(out[skip:skip + n])

    def close(self):
        self.f.close()


def _open_pfs(path: Path, h: dict, seed: bytes, bs: int, ekpfs: bytes, new_crypt: bool) -> pfs.Image:
    tweak, data, sign = pfs_keys(ekpfs, seed, new_crypt)
    src = XtsSource(path, h["pfs_offset"], h["pfs_size"], tweak, data, bs // SECTOR)
    try:
        img = pfs.Image(src, sign)
    except Exception:
        src.close()
        raise
    try:
        ino, typ = img.find("uroot", "pfs_image.dat")
        if typ != pfs.T_FILE:
            raise PkgError("package has no inner image")
    except Exception:
        img.close()
        raise
    return img


def open_outer(path: Path, passcode: str = ZERO_PASSCODE) -> pfs.Image:
    h = read_header(path)
    with open(path, "rb") as f:
        f.seek(h["pfs_offset"])
        head = f.read(0x400)
    seed = head[0x370:0x380]
    bs = struct.unpack_from("<I", head, 0x20)[0]
    candidates = [ekpfs_from_passcode(h["content_id"], passcode)]
    try:
        fake = _fake_ekpfs(path)
        if fake not in candidates:
            candidates.append(fake)
    except (PkgError, ValueError):
        pass
    error: Exception | None = None
    new_crypt = bool(h["pfs_flags"] & NEW_CRYPT)
    for ekpfs in candidates:
        for variant in (new_crypt, not new_crypt):
            try:
                return _open_pfs(path, h, seed, bs, ekpfs, variant)
            except Exception as e:  # noqa: BLE001 - try the next key/KDF, then report the last failure
                if variant == new_crypt:  # the other variant only fails with noise
                    error = e
    raise PkgError(f"could not read the package image ({error})") from error


def unpack(path: Path, out: Path, scratch: Path, passcode: str = ZERO_PASSCODE, log=print) -> int:
    """Unpack the package's game files into out (via scratch/inner.img). Returns the file count."""
    outer = open_outer(path, passcode)
    try:
        ino, typ = outer.find("uroot", "pfs_image.dat")
        if typ != pfs.T_FILE:
            raise PkgError("package has no inner image")
        scratch.mkdir(parents=True, exist_ok=True)
        inner = scratch / "inner.img"
        log(f"decompressing the game image ({outer.file_size(ino) / 1e9:.1f} GB)")
        pfs.decompress_pfsc(outer.iter_file(ino, stored=True), inner)
        if outer.signed and not outer.checked:
            raise PkgError("no block signatures were checked")
    finally:
        outer.close()
    log("copying the game files")
    try:
        n = pfs.extract(inner, out)
    finally:
        inner.unlink(missing_ok=True)
    sce = Path(out) / "sce_sys"
    sce.mkdir(parents=True, exist_ok=True)
    (sce / "param.sfo").write_bytes(read_entry(path, PARAM_SFO))
    return n + 1
