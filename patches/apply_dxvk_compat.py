#!/usr/bin/env python3
"""
apply_dxvk_compat.py — 让 Adreno740-D3D11-DXVK 的 UMD 源码能编译当前 dxvk `umd` HEAD。

UMD 的 `a740_dxvk.cpp` 直接访问 D3D11ImmediateContext 内部成员（m_csThread、
WaitForResource、GetCurrentSequenceNumber、TrackTextureSequenceNumber）并调用
受保护的 `EmitCs()`；上游 dxvk 把这些改成了 private/protected，而 UMD 仓库没有提供
对应 DXVK 的 pin。这里只做**访问级别放宽**，不改任何运行语义（trimMemory 由
`apply_dxvk_adreno740.py` 提供真实实现）。

用法：python apply_dxvk_compat.py <dxvk-root>
"""
import sys
from pathlib import Path


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    data = path.read_bytes().decode("utf-8", errors="surrogateescape")
    if new in data:
        print(f"  [already applied] {label}")
        return
    if old not in data:
        raise RuntimeError(f"anchor not found: {label} in {path}")
    path.write_bytes(data.replace(old, new, 1).encode("utf-8", errors="surrogateescape"))
    print(f"  [ok] {label}")


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} <dxvk-root>")
    root = Path(sys.argv[1])

    replace_once(
        root / "src/d3d11/d3d11_context_imm.h",
        "  private:\n    \n    DxvkCsThread            m_csThread;",
        "  public:\n    \n    DxvkCsThread            m_csThread;",
        "d3d11_context_imm.h: expose immediate-context internals for the UMD bridge",
    )

    replace_once(
        root / "src/d3d11/d3d11_context.h",
        "  protected:\n\n    D3D11DeviceContextExt<ContextType>        m_contextExt;",
        "  public:\n\n    D3D11DeviceContextExt<ContextType>        m_contextExt;",
        "d3d11_context.h: expose EmitCs()/context helpers for the UMD bridge",
    )

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
