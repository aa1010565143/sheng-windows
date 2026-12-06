# 05 · 把 UEFI 写进 boot 链（双系统菜单）

## 原理

这套 UEFI 是设计成**放在 `boot_a` 里**的：

```
ABL → boot_a (UEFI) → Sharky Boot Menu
                       ├─ Windows（默认，5 s 倒计时）
                       │    → ESP 里的 bootmgfw.efi → Windows
                       └─ HyperOS
                            → 把全部 *_a/_b 分区的 GPT 属性切到 slot B
                            → 清 misc BCB → PSCI SYSTEM_RESET
                            → ABL 启动 boot_b = 原厂 HyperOS
```

要点：

- **UEFI 占 slot A**，HyperOS 留在 **slot B**（原厂 A/B 双槽，出厂两边都有 HyperOS）。
- 选 Windows 时，UEFI 还会顺手把 `boot_a` 的 `tries_remaining` 刷成 7、`successful` 刷成 1（`ShengRefreshActiveSlotABootAttrs`），防止 ABL 因反复重启把 slot A 判死。
- 选 HyperOS 时对 GPT 的改动是**原地**改属性 + CRC，跨所有 4K LUN，然后冷重启，不依赖 fastboot。

## 刷入

```bash
fastboot flash boot_a UEFI-sheng-16gb.img
fastboot --set-active=a
fastboot reboot
```

`boot_a` 大小 0xC000000（192 MiB），UEFI 镜像只有 772 KiB，写在前部即可，尾部残留数据不影响 ABL 解析（按 boot image 头里的 `kernel_size` 读）。

> v1.1.0 的安装器新增了 `--flash-uefi yes|no`：选 yes 时它会自动刷到**非活跃**槽位并切过去，
> 从而完整保留原厂 HyperOS。手动刷 `boot_a` 会覆盖 A 槽里的原厂内核，
> 之后安卓只能走 B 槽 —— 这是本机实际做法。

## 开机表现

- 每次上电都会先起 UEFI，出现 Project Silicium 开机图 → Sharky 菜单。
- 菜单 5 秒倒计时；按任意键停止倒计时，`音量+/-` 切换，`电源/回车` 确认。
- 菜单在 `HasWin11 || HasWinPe` 时显示；只有 WinPE 时直接进 WinPE。

## 注意：切到 HyperOS 之后

选 HyperOS 会切到 slot B 并重启，之后 **ABL 默认启动 `boot_b`**，不再进 UEFI。
要回 Windows：

```bash
# 关机后 音量减 + 电源 进 fastboot
fastboot --set-active=a
fastboot reboot
```

或者重新 `fastboot flash boot_a <UEFI>`（`set-active` 更轻）。

## 回退到纯 Android

`boot_a` 里的原厂 HyperOS 内核已被覆盖，回退需要官方 OS4 fastboot 包里的 `boot.img`：

```bash
fastboot flash boot_a boot.img      # 来自 OS4.0.2.0.XPYCNXM fastboot ROM
fastboot --set-active=a
```

如果要彻底恢复原厂分区表，再用第 02 篇的 `gpt_restore.bin`。
