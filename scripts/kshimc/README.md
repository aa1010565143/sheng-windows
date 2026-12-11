# kShimC helper modules (vendored)

These are the two stdlib-only Python modules used by `scripts/build_kshimc.py`:

| File | Origin |
|---|---|
| `bootimg.py` | `kShimC4sheng-master/packer/bootimg.py` — Android boot image v0–v4 parser/writer |
| `manifest.py` | `kShimC4sheng-master/packer/manifest.py` — kShimC kernel manifest parser |

They come from [kShimC4sheng](https://github.com/SharkyWoA) packaging work
(`packer/`), which is **GPL-3.0** (inherited from kShimC, see
`LICENSE-GPL-3.0.txt`). Vendored unmodified so the build script does not need
the full kShimC tree.

> `MultiBootKernelPatcher.exe` (packer binary) is **not** vendored here — pass
> its path via `--packer` (from `kShimC4sheng-master/prebuilt/windows/`).

## Inputs expected by `scripts/build_kshimc.py`

| Input | Size | sha256 |
|---|---|---|
| `sheng-runtime-windows.bin` | 4,194,304 | `e0c4cfc49b5bac874a44cecdbe2f3b71fc70167c926ba02435e49e69df416a4c` |
| `stock-kernel.raw` | 46,676,480 | `18054a71afae7d1cdecf025c9741ce667a748703bcfabcb9ce197191ae7dc1f3` |
| `SILICIUM_UEFI_16GB.fd` (v1.7.4) | 3,145,728 | `1c8afc2eafe05238ae6584615ebb448df1a2106d6b3573e5cb95ed71d9915d3a` |
| `SILICIUM_UEFI_12GB.fd` (v1.7.4) | 3,145,728 | `66404f5431ced96f67494811b0e405438f6ce08376310cef9277d1fda14c1d9e` |
| `SILICIUM_UEFI.fd` (v1.7.4, 8 GB) | 3,145,728 | `8e894b2aa943587d2c92c8ca7ddcf256aa24673f42334fa805dc2fc688988b99` |
| BootShim 192 B | 192 | `f7ee5e091c70ece86710bcc99256974a66b41134b5b07d77ceea2cfa9f758d16` |

The result reproduced with these inputs (2026-12-12) is
`boot_kshimc_v1.7.4.img`, 55,582,720 B,
`8bc1e00933cd14ae20dcf63e899b7c9904a8ca2b80c0ea168a59c94e5c363559`,
published at
<https://github.com/zyc9521/sheng-windows/releases/tag/kshimc-v1.7.4-16gb>.
