# sheng-windows

小米平板 6S Pro 12.4（`sheng` / SM8550 / 骁龙 8 Gen 2）刷 **Windows 11 ARM64 26H2** 的完整流程记录、脚本与踩坑总结。

上游工程：[SharkyWoA](https://github.com/SharkyWoA)（UEFI、驱动、一键安装器，AGPL-3.0）。
本仓库记录的是 **在没有 Linux/macOS、没有 admin 权限的 Windows 主机上**，如何把这套东西跑通，以及如何把 **16GB 内存** 的静态映射合并进官方 UEFI。

> ⚠️ 全程会重写 GPT、覆盖 `boot_a`、压缩/重建 `userdata`，**数据不可恢复**，请先备份。仅供学习交流，风险自负。

---

## 实测设备

| 项目 | 值 |
|---|---|
| 型号 | 小米平板 6S Pro 12.4（`24018RPACC`，`sheng`） |
| SoC | 高通 SM8550（骁龙 8 Gen 2） |
| 内存 / 存储 | 16 GB LPDDR5X / 1 TB UFS 4.0 |
| 系统 | HyperOS `OS4.0.2.0.XPYCNXM`（Android 17） |
| 解锁状态 | Bootloader 已解锁（`unlocked:yes`），KernelSU root |
| UFS 逻辑扇区 | 4096 B（GPT 也是 4K LBA） |
| LUN0 容量 | 257,745,920 × 4 KiB = **983.2 GiB** |

原始 LUN0 分区表（节选，4 KiB LBA）：

```
 26 rescue     0x2B840 .. 0x3383F
 27 super      0x33840 .. 0x2F383F     11.00 GiB
 28 userdata   0x2F3900 .. 0xBD38AFF   745.08 GiB
 29 linux      0xBD38B00 .. 0xF5CE2FF  226.34 GiB   ← 自建分区，本次合并回 userdata
```

---

## 结果

```
LUN0：userdata 833 GiB | winesp 300 MiB | winstage 10 GiB | win11 128 GiB
boot_a：UEFI（Sharky Boot Menu，默认 Windows，可选 HyperOS → 自动切 slot B）
ESP：Windows Boot Manager（bcdboot 重建）
```

开机 → UEFI → 菜单（5 s 倒计时，默认 Windows）→ Windows 11 Pro ARM64。
选 HyperOS → UEFI 改写 A/B 槽标志 → 冷重启进 `boot_b` 的原厂 HyperOS。

> 上游 v1.1.2 的 UEFI 镜像与 v1.1.0 字节相同（7ddf35d3…），本仓库合并的 16 GB 镜像在两个版本上完全一致：
> `sha256 4918fd7418bec71ee6c88930fcb30a3eafe6742c3d5fb78007977cac41e9266c`。

---

## 目录

```
docs/       分步文档（环境、分区、payload、刷写、引导链、16GB、故障）
scripts/    可在 Windows 上直接跑的脚本
patches/    16GB 内存映射的源码补丁（UEFI-sheng / 安装器）
```

建议阅读顺序：

1. [docs/01-environment.md](docs/01-environment.md) — 在 Windows 主机搭出 Linux 等价工具链
2. [docs/02-partition-layout.md](docs/02-partition-layout.md) — 读 GPT、合并 Linux 分区、算 Windows 布局
3. [docs/03-build-payload.md](docs/03-build-payload.md) — 从官方 ISO 生成 `winstage` 镜像
4. [docs/04-flash.md](docs/04-flash.md) — GPT / winstage / UEFI 刷写顺序
5. [docs/05-boot-chain.md](docs/05-boot-chain.md) — 把 UEFI 写进 `boot_a`，双系统菜单
6. [docs/06-16gb-uefi.md](docs/06-16gb-uefi.md) — 16GB 静态映射 + 合并进 v1.1.0
7. [docs/07-troubleshooting.md](docs/07-troubleshooting.md) — 0xc0000185、蓝屏、密码、A/B 槽
8. [docs/08-driver-update.md](docs/08-driver-update.md) — 只更新驱动（pnputil / 离线 DISM）
9. [docs/09-upstream-official-flow.md](docs/09-upstream-official-flow.md) — 上游官方安装器（v1.1.10 `install.bat` / `--flash-uefi`）
10. [docs/10-upstream-repos.md](docs/10-upstream-repos.md) — 上游 17 个仓库索引与构建/刷写相关说明
11. [docs/11-maintenance.md](docs/11-maintenance.md) — 日常维护：上游更新 → 合并 16GB → 跑官方安装器 → 提交仓库
12. [docs/12-kshimc-menu.md](docs/12-kshimc-menu.md) — kShimC 多启动菜单改造（Android + Windows，去掉 HyperOS）

---

## 先用官方安装器（v1.1.10+）

上游从 v1.1.10 起提供 Windows 端的 `installer\install.bat` 与 macOS/Linux 的 `install.sh`，
支持 `--download-iso` 自动下载 ISO、`--flash-uefi yes` 刷到**非活跃槽**（保留原厂 HyperOS）、
`--update-drivers` 原地更新驱动 + UEFI 并回读校验。16GB 机型用 `--uefi` 指定本仓库的合并镜像即可。
详见 [docs/09](docs/09-upstream-official-flow.md)。

下面的手工流程用于理解原理、以及上游不支持 16GB 时的兜底。
## 最小流程（假设工具链已就绪）

```bash
# 1) 先备份当前 GPT（Android root 下）
adb shell su -c 'dd if=/dev/block/sda of=/data/local/tmp/gpt_head.bin bs=4096 count=64'
adb pull /data/local/tmp/gpt_head.bin

# 2) 生成双系统 GPT（userdata 已合并 linux 分区）
python scripts/gen_gpt.py --userdata-size <合并后字节数> --win-gib 128 \
       --stage-gib 10 --userdata-first-lba 0x2F3900 --out gpt_dual.bin

# 3) 生成 payload（需要官方 en-US Windows 11 ARM64 ISO）
python <上游>/installer/generate_payload.py --action install --mode dual \
       --win-gb 128 --index 3 --iso <ISO> --out payload

# 4) 构建 4K 扇区 FAT32 的 winstage 镜像
bash scripts/build_stage.sh payload stage.raw.img 10240

# 5) 刷写
fastboot flash partition:0 gpt_dual.bin
fastboot reboot bootloader
python <上游>/installer/flash_raw_sparse.py --partition winstage --image stage.raw.img
fastboot boot UEFI-sheng-16gb.img        # 进 WinPE 自动安装
```

细节、参数计算、失败处理见 `docs/`。

---

## 已知坑（都是实测踩到的）

| 现象 | 根因 | 处理 |
|---|---|---|
| WinPE 蓝屏 `0xc0000185` | UEFI `ScsiDiskDxe` 单次读 600+ MiB `boot.wim` 时 bounce buffer 溢出 | 升级到上游 **v1.1.0+** |
| 中文 zh-CN WinPE 找不到系统盘 | `diskpart list disk` 首列是「磁盘」，脚本按 `Disk` 匹配失败 | v1.1.0 已修；或换 en-US ISO |
| 安装完重启却回到安卓 | UEFI 是 `fastboot boot` 临时加载的，重启即失效 | 把 UEFI 写进 `boot_a`（见 05） |
| 首次登录提示密码已过期 | unattend 里空密码 | `Shift×5` → SYSTEM cmd → `net user sheng 123456` |
| Windows 只认到 ~10.9 GB | 用了官方 12 GB 静态映射 | 用 16 GB 合并镜像，或等上游动态 SMEM 402 |
| 选 HyperOS 后回不到 Windows | A/B 槽被切到 B，ABL 只认 `boot_b` | `fastboot --set-active=a`，或重刷 `boot_a` |
| 接了磁吸键盘开机后，插充电器不充电 | v1.1.2 之前的 QcomAudio / NanosicKeyboard 驱动问题 | 更新到 v1.1.2 驱动，见 [08](docs/08-driver-update.md) |
| Wi-Fi 持续下载大文件时蓝屏 `0x14B` | v1.1.9 之前 WCN7850 `RecoveryPolicy=1` 直调 `KeBugCheckEx` | 升级 v1.1.10 驱动 + 跑 `FixWcn7850PciePm.ps1`，见 [08](docs/08-driver-update.md) |
| 刷完 UEFI 后两个槽都起不来，`fastboot boot`/`continue` 全报 `Device Error` | **LUN4 的 GPT 被写坏**（UEFI 跨 LUN 改槽属性时几何不匹配） | `fastboot flash partition:4 gpt_both4.bin` + `erase misc` + `continue`，见 [07](docs/07-troubleshooting.md) |

---

## 许可与归属

- 本仓库的文档与脚本：MIT（除注明来源者）。
- `patches/` 针对上游 AGPL-3.0 工程的修改，按 AGPL-3.0 分发。
- 上游分发声明：**请勿转载到酷安、请勿使用国内网盘分发上游文件**。
- Windows ISO 请使用微软官方镜像，本仓库不提供任何微软文件。
