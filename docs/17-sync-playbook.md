# 17 · 上游同步标准流程（本仓库固定做法）

> 从 v1.7.4 起，本仓库与上游 `SharkyWoA/SharkyWoA-sheng` 的每次合并都按本流程执行。

## 0. 前置

- 上游新 release：记录 `tag`、`dist/*.fd` 与 `*.img` 的 sha256
- 本机工具：Python 3.12、WSL Ubuntu（UEFI 构建树 `/root/build/uefi-src`）、
  kShimC4sheng（`MultiBootKernelPatcher.exe`、`sheng-runtime-windows.bin`）、`stock_kernel_raw.bin`、
  `boot_uncompressed.img`（stock boot v4 头）

## 1. 同步上游安装器

1. 解压上游 installer zip 到 `v<ver>/`
2. `dist/` 全量替换；记录 `UEFI-sheng{,-12gb,-16gb}.img`、`SILICIUM_UEFI*.fd`、`BootShim.Dualboot.bin` 新哈希
3. 更新 `docs/08` 版本表、`docs/06` 16GB 说明、`CHANGELOG`

## 2. 汉化（保持与 v1.7.4 一致的做法）

对 `installer/install.bat`：

- 用 GBK 保存，首行 `chcp 936`
- 内嵌 Python 助手改为 `encoding='gbk'`（它读取 install.bat 自身）
- 菜单：**2 项**（官方 Sharky 原生菜单 / 多系统 kShimC 菜单），位于"单双系统"之后
- `:resolve_flash_uefi_choice`：1 → `auto/dualboot`，2 → `no`
- 部署阶段提示保持**中英双语**（`中文 / English`）

对 `installer/generate_payload.py`：

- 生成的 WinPE 脚本以 **GBK** 写盘（`.encode("gbk","replace")`），开头 `chcp 936`
- `[N/6]`、`[N/7]`、`[OK]/[WARN]/[FATAL]` 提示保持中英双语

## 3. 两版 UEFI（核心）

| 版本 | 来源 | 用途 |
|---|---|---|
| 完整菜单 | 上游 `SILICIUM_UEFI_*.fd` | 官方 dualboot 镜像 |
| **Windows-only** | 上游 `UEFI-sheng` 源码 + [`patches/0006-uefi-skip-dynamic-menu-v174.diff`](../patches/0006-uefi-skip-dynamic-menu-v174.diff) 重编 | kShimC 镜像内嵌 |

重编步骤：

1. 把上游 `UEFI-sheng` 的 Sheng 包文件覆盖进 WSL 构建树 `Platforms/Xiaomi/shengPkg/`
2. 应用补丁：`ShengShowDynamicBootMenu(...)` 调用处改为"选第一个 `SharkyActionEfi` 项"
3. 分别构建 8 / 12 / 16 GB（`MemoryMapLib.c` 顶部加/不加 `SHENG_12GB_MEMORY_MAP`、`SHENG_16GB_MEMORY_MAP`）
4. 校验产物 3,145,728 字节；记录 sha256；实机验证"kShimC → Windows 不再弹 Sharky 菜单"

## 4. 镜像重建

- 官方 dualboot：`patch_dualboot.py patch --boot boot_uncompressed.img --shim BootShim.Dualboot.bin --fd SILICIUM_UEFI_<ram>.fd`
- kShimC：`scripts/build_kshimc.py --runtime … --kernel … --fd <winonly fd> --base-boot … --packer … --shim-from …`
- 三种内存版本各一套；记录大小与 sha256（官方 49,827,840 B / kShimC 55,582,720 B）

## 5. 打包（固定拆两个包）

| 包 | 内容 |
|---|---|
| `sheng-boot-flasher-v<ver>-zh.zip` | `INSTALL.bat`(GBK)、`install-boot.ps1`(BOM)、`payloads/<ram>/`（dualboot + kShimC）、`tools/fastboot.exe`、`README.txt`(BOM)、`payloads/SHA256SUMS.txt` |
| `sheng-windows-installer-v<ver>-zh.zip` | `INSTALL-WINDOWS.bat`(GBK)、`installer-pack/`（含汉化 install.bat / generate_payload.py）、`tools/python`、`tools/fastboot.exe`、`payloads/<ram>/`（仅 kShimC）、`README.txt` |

**引导方案只剩两种**：官方 Sharky 原生菜单、kShimC；A/B 切槽已放弃，不再打包。

## 6. 发布与归档

1. 新 Release：两个 zip 作为资产，notes 写明大小/sha256/流程变化
2. 更新 `docs/16`（§0 包说明、kShimC 镜像哈希、两版 FD 表）
3. 更新 `CHANGELOG`
4. 记录实机验证结论（安装器流程、kShimC→Windows 直进、汉化/编码）

## 7. 编码铁律（踩过的坑）

- 所有 `.bat` → **GBK + CRLF**（UTF-8 会被 cmd 读成乱码）
- 所有 `.ps1` / `.txt` → **UTF-8 with BOM**
- 中文文件名不要进 zip（解压后易乱码），一律用 ASCII 文件名
- `install.bat` 汉化后必须把内嵌 Python 助手的读取编码改成 GBK，否则 `Invalid --release-dir`
