#!/usr/bin/env python3
"""Build the kShimC multi-boot image (Android + Windows) for Xiaomi Pad 6S Pro (sheng).

This wraps MultiBootKernelPatcher (packer) and the boot-image writer vendored in
scripts/kshimc/, producing a boot.img v4 whose kernel is the kShimC packed blob.

Inputs (all are external, not stored in this repo):
  runtime   sheng-runtime-windows.bin   4 MiB kShimC runtime, labels already Android/Windows
  kernel    stock-kernel.raw            46676480 B raw ARM64 kernel from the HyperOS boot.img
  fd        SILICIUM_UEFI_16GB.fd       3145728 B official v1.7.4 16 GB UEFI (or 12GB/8GB)
  base-boot stock boot.img v4           header donor (page size / version); no ramdisk
  shim      (optional) 192 B BootShim   default: first 192 bytes of an existing UEFI payload
  packer    MultiBootKernelPatcher.exe  from kShimC4sheng prebuilt/windows

Output: boot_kshimc_<tag>.img (53.01 MiB) + .sha256

Example (Windows, from the repo root):
  python scripts/build_kshimc.py ^
      --runtime D:\\kShimC\\sheng-runtime-windows.bin ^
      --kernel  D:\\kShimC\\stock-kernel.raw ^
      --fd      D:\\v1.7.4\\dist\\SILICIUM_UEFI_16GB.fd ^
      --base-boot D:\\v1.7.4\\boot-uncompressed.img ^
      --packer  D:\\kShimC\\kShimC4sheng-master\\prebuilt\\windows\\MultiBootKernelPatcher.exe ^
      --out     boot_kshimc_v1.7.4.img
"""
import argparse
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'kshimc'))
try:
    import bootimg
    import manifest
except ImportError as e:  # pragma: no cover
    sys.exit('missing scripts/kshimc/*.py (bootimg.py / manifest.py): %s' % e)

EXPECTED = {
    'runtime': 'e0c4cfc49b5bac874a44cecdbe2f3b71fc70167c926ba02435e49e69df416a4c',
    'kernel': '18054a71afae7d1cdecf025c9741ce667a748703bcfabcb9ce197191ae7dc1f3',
    'fd16': '1c8afc2eafe05238ae6584615ebb448df1a2106d6b3573e5cb95ed71d9915d3a',
    'fd12': '66404f5431ced96f67494811b0e405438f6ce08376310cef9277d1fda14c1d9e',
    'fd8': '8e894b2aa943587d2c92c8ca7ddcf256aa24673f42334fa805dc2fc688988b99',
}
SHIM_SHA = 'f7ee5e091c70ece86710bcc99256974a66b41134b5b07d77ceea2cfa9f758d16'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def need(path, what):
    if not path or not os.path.isfile(path):
        sys.exit('%s not found: %s' % (what, path))
    return os.path.abspath(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--runtime', required=True, help='sheng-runtime-windows.bin (4 MiB)')
    ap.add_argument('--kernel', required=True, help='stock-kernel.raw (46676480 B)')
    ap.add_argument('--fd', required=True, help='SILICIUM_UEFI_*.fd (3145728 B)')
    ap.add_argument('--base-boot', required=True, help='stock boot.img v4 (header donor)')
    ap.add_argument('--packer', required=True, help='MultiBootKernelPatcher.exe')
    ap.add_argument('--out', required=True, help='output image path')
    ap.add_argument('--work', default=None, help='work dir (must be ASCII-only)')
    ap.add_argument('--shim', default=None, help='192 B BootShim.bin (optional if --shim-from)')
    ap.add_argument('--shim-from', default=None,
                    help='file whose first 192 bytes are the BootShim (e.g. an existing uefi-payload-*.bin)')
    ap.add_argument('--timeout', type=int, default=8000)
    ap.add_argument('--tag', default='', help='label for console output only')
    ap.add_argument('--no-hash-check', action='store_true', help='do not verify known-size sha256')
    a = ap.parse_args()

    runtime = need(a.runtime, 'runtime')
    kernel = need(a.kernel, 'kernel')
    fd = need(a.fd, 'fd')
    base = need(a.base_boot, 'base-boot')
    packer = need(a.packer, 'packer')

    if os.path.getsize(runtime) != 4194304:
        sys.exit('runtime size %d != 4194304' % os.path.getsize(runtime))
    if os.path.getsize(kernel) != 46676480:
        sys.exit('kernel size %d != 46676480' % os.path.getsize(kernel))
    if os.path.getsize(fd) != 3145728:
        sys.exit('fd size %d != 3145728' % os.path.getsize(fd))

    if not a.no_hash_check:
        for name, path, expect in (('runtime', runtime, EXPECTED['runtime']),
                                   ('kernel', kernel, EXPECTED['kernel'])):
            got = sha256(path)
            if got != expect:
                print('[WARN] %s sha256 %s != expected %s (use --no-hash-check to silence)' % (name, got, expect))
        got_fd = sha256(fd)
        fd_names = {v: k for k, v in EXPECTED.items() if k.startswith('fd')}
        if got_fd in fd_names:
            print('[ok] fd = %s (%s)' % (got_fd[:12], fd_names[got_fd]))
        else:
            print('[WARN] fd sha256 %s is not a known v1.7.4 FD' % got_fd)

    # ASCII-only work dir: the packer fails on non-ASCII paths.
    work = a.work or os.path.join(os.path.dirname(os.path.abspath(a.out)), '.kshimc-work')
    work = os.path.abspath(work)
    if any(ord(c) > 127 for c in work):
        sys.exit('work dir must be ASCII-only (packer limitation): %s' % work)
    os.makedirs(work, exist_ok=True)
    rt = os.path.join(work, 'runtime.bin')
    if os.path.abspath(runtime) != rt:
        with open(runtime, 'rb') as s, open(rt, 'wb') as d:
            d.write(s.read())

    # shim (192 B) + FD = UEFI payload
    if a.shim:
        with open(need(a.shim, 'shim'), 'rb') as f:
            shim = f.read()
            if len(shim) > 192:
                sys.exit('shim file is %d bytes; expected 192' % len(shim))
    elif a.shim_from:
        with open(need(a.shim_from, 'shim-from'), 'rb') as f:
            shim = f.read(192)
    else:
        sys.exit('pass --shim or --shim-from')
    if len(shim) != 192:
        sys.exit('shim is %d bytes, expected 192' % len(shim))
    shim_sha = hashlib.sha256(shim).hexdigest()
    print('[ok] shim192 sha256 %s%s' % (shim_sha, '' if shim_sha == SHIM_SHA else '  (differs from reference)'))

    with open(fd, 'rb') as f:
        payload = shim + f.read()
    payload_path = os.path.join(work, 'uefi-payload.bin')
    with open(payload_path, 'wb') as f:
        f.write(payload)
    print('[ok] payload %d B sha256 %s' % (len(payload), sha256(payload_path)))

    ini = '''[Pack]
Shim = {rt}
Output = {out}
Default = Image-00
Timeout = {timeout}

[Image-00]
Name = Android
Path = {k}
Type = Linux
BaseImage = true
Align = 21

[Image-01]
Name = Windows
Path = {fd}
Type = FreeExec
CopyTo = 0xFFC00000
CopySizeMax = 0x400000
EntryOffset = 0
Align = 21

[Manifest]
Type = Manifest
'''.format(rt=rt, out=os.path.join(work, 'packed.bin'), k=kernel, fd=payload_path, timeout=a.timeout)
    cfg = os.path.join(work, 'pack.ini')
    with open(cfg, 'w', encoding='utf-8', newline='\n') as f:
        f.write(ini)

    proc = subprocess.run([packer, cfg], capture_output=True, text=True)
    print('[packer] rc=%d' % proc.returncode)
    for line in (proc.stdout or '').splitlines():
        print('  ' + line)
    if proc.returncode != 0:
        print(proc.stderr or '')
        sys.exit('packer failed')

    packed_path = os.path.join(work, 'packed.bin')
    with open(packed_path, 'rb') as f:
        packed = f.read()
    m = manifest.parse(packed)
    print('[manifest] entries=%d default=%d timeout=%d' % (len(m['entries']), m['default_entry'], m['timeout_ms']))
    for i, e in enumerate(m['entries']):
        print('  %d %-9s %-24s off=0x%08x size=%-9d %s'
              % (i, e['type_name'], ','.join(e['flag_names']) or '-', e['offset'], e['size'], e['name']))
    menu = [e['name'] for e in m['entries'] if 'EXECUTABLE' in e['flag_names']]
    print('[menu] ' + ' -> '.join(menu))

    with open(base, 'rb') as f:
        base_bytes = f.read()
    parsed = bootimg.parse(base_bytes)
    if parsed['version'] != 4:
        sys.exit('base boot is v%d, need v4' % parsed['version'])
    if parsed['ramdisk_size']:
        sys.exit('base boot carries a %d-byte ramdisk; kShimC drops it (use a ramdisk-less v4 header)'
                 % parsed['ramdisk_size'])
    img = bootimg.build(parsed, packed)

    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with open(out, 'wb') as f:
        f.write(img)
    digest = hashlib.sha256(img).hexdigest()
    with open(out + '.sha256', 'w', encoding='utf-8', newline='\n') as f:
        f.write('%s  %s\n' % (digest, os.path.basename(out)))
    print('[out] %s  %d bytes (%.2f MiB)' % (out, len(img), len(img) / 1048576.0))
    print('[sha256] %s' % digest)


if __name__ == '__main__':
    main()
