# 11 · 日常维护流程（上游更新 → 合并 16GB → 跑官方安装器 → 提交仓库）

这是本机验证过的固定动作，上游每发一版就照做一遍。

## 0. 前置工具（放在固定位置，一次性）

```
C:\sheng-work\insttools\full\            7-Zip 完整版（7z.exe + 7z.dll，必须完整版，7za 不支持 ISO9660）
C:\sheng-work\insttools\                  wimlib-imagex.exe + libwim-15.dll（DLL 必须同目录）
D:\Users\Admin\Documents\sheng16\tools\python\   Python 3.12 embeddable
```

`install.bat` 要求 **7-Zip 完整版**（`7za.exe` 只带 7z 格式，解不出 ISO）；
要求 **wimlib-imagex.exe 同级目录有 libwim-15.dll**，否则 `wimlib info` 直接 `0xC0000135`。

获取方式（都不需要管理员）：

```powershell
# 7-Zip 完整版：用 7zr 解 7-Zip 安装器的 7z SFX
curl.exe -sSL -o 7zr.exe       https://www.7-zip.org/a/7zr.exe
curl.exe -sSL -o 7zinst.exe    https://www.7-zip.org/a/7z2501.exe
.\7zr.exe x -y -o tools\7z-full 7zinst.exe        # 7z.exe + 7z.dll
# wimlib
curl.exe -sSL -o wimlib.zip    https://wimlib.net/downloads/wimlib-1.14.4-windows-x86_64-bin.zip
```

## 1. 拉上游新版本

```powershell
# 以 v1.1.16 为例
$tag = 'v1.1.16'
curl.exe -sSL -o installer-$tag.zip `
  "https://github.com/SharkyWoA/SharkyWoA-sheng/releases/download/$tag/SharkyWoA-sheng-installer-$tag.zip"
tar -xf installer-$tag.zip -C C:\sheng-work\$tag
```

## 2. 合并 16GB 内存表

```powershell
python scripts\patch_uefi_16gb.py `
  -i C:\sheng-work\$tag\SharkyWoA-sheng\dist\UEFI-sheng-12gb.img `
  -o C:\sheng-work\$tag\UEFI-sheng-16gb-$tag.img

python scripts\verify_uefi.py `
  -i C:\sheng-work\$tag\SharkyWoA-sheng\dist\UEFI-sheng-12gb.img `
  -n C:\sheng-work\$tag\UEFI-sheng-16gb-$tag.img
```

期望：`fd differing bytes: 1 ['0xff8c']`、`dtb preserved: True`、`高区 -> 0xC00000000`。

## 2b. （可选）需要 kShimC 菜单时，重建 kShimC 镜像

如果日常用的是 kShimC 菜单（[12](12-kshimc-menu.md)），每次上游更新 UEFI 后要重打一次：

1. 用新 UEFI 解出 FD（`zlib.decompressobj` + `BootShim`）
2. 按 `docs/12` 第 3 节的补丁跳过 Sharky 菜单（或等上游合并 `0003`）
3. `10_make_payload.sh` 拼 payload → `11_repack2.py` 重打 53 MiB 的 `boot_a` 镜像
4. `fastboot flash boot_a boot_a_android_windows.img`

> 如果上游接受了 `docs/13` 的提议，这一步可以简化为直接用官方 Windows-only 构建。
## 3. 跑官方安装器升级驱动 + UEFI

平板进 fastboot（关机 → 音量减+电源），然后：

```bat
set PATH=C:\sheng-work\insttools\full;C:\sheng-work\insttools;D:\Users\Admin\Documents\sheng16\tools\python;%PATH%

install.bat --update-drivers --ram 12 ^
  --iso D:\Users\Admin\Desktop\SharkyWoA-sheng\out_installer\Win11_ARM64_en-US.iso ^
  --uefi C:\sheng-work\$tag\UEFI-sheng-16gb-$tag.img ^
  --non-interactive
```

它会：

1. 从 ISO 抽 `sources/boot.wim`（不拆 install.wim）
2. 注入 `WinShengPeInstall.cmd` / `winpeshl.ini` / `WinShengGptFix.exe` / **UEFI-update.img**
3. 构建 4K FAT32 的 `winstage`（约 1.4 GiB）→ 擦 `winesp` → 刷 `winstage`
4. `fastboot boot` 进 WinPE，离线更新 12 个驱动 + UMD + 固件 + **原地更新 UEFI 槽**（带 readback 校验）
5. 自动重启回 Windows

全程约 10–15 分钟，不改 Windows 分区、不动 HyperOS。

## 4. 提交仓库

```powershell
# 更新 CHANGELOG / docs/06 版本表 / docs/08 驱动表
# 用 GitHub Git Data API 一次性提交（本机脚本 push_repo.ps1）
$env:GH_TOKEN='<fine-grained PAT>'
$env:GH_MSG="docs: sync upstream $tag"
powershell -ExecutionPolicy Bypass -File C:\sheng-work\push_repo.ps1
```

提交后立刻 **revoke** token。

## 5. 验证

| 项 | 方法 |
|---|---|
| UEFI 版本 | 开机 Sharky 菜单正常、`fastboot getvar` 正常 |
| 16GB 内存 | Windows 任务管理器 → 内存 ≈15 GB |
| 驱动版本 | 设备管理器 / `pnputil /enum-drivers` |
| 新功能 | v1.1.16 起：屏幕自动旋转（旋转平板看方向是否跟随） |

## 6. 回退

- UEFI 刷坏/启动异常：`fastboot flash partition:4 gpt_restore4_lun4.bin`（LUN4 GPT 备份），再刷回旧 UEFI 镜像
- 驱动异常：WinPE 里重跑 `WinShengPeDrivers.cmd`，或 `pnputil /delete-driver`
- 需要安卓：`fastboot --set-active=a`；回 Windows：`fastboot --set-active=b`
