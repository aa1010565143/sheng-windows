# 08 · 只更新驱动（不重装系统）

上游每个版本除了 UEFI，还会更新 `dist/drivers` 下的签名驱动。典型例子是 **v1.1.2**：

> 修复：连接磁吸键盘并开机时，新插入充电器无法充电。

v1.1.2 相对 v1.1.0 只改了这些文件（UEFI 镜像**字节相同**）：

```
drivers/QcomAudio/{QcomAudio.sys,QcomAudio.inf,QcomAudio.cat}
drivers/NanosicKeyboard/{NanosicKeyboard.sys,NanosicKeyboard.inf,NanosicKeyboard.cat}
```

对应地，只更新驱动有两种做法。

## A. 在运行中的 Windows 里更新（最快）

1. 把新版驱动目录拷到平板（USB/MTP/网盘都行），例如 `C:\drv-v1.1.2\`
2. **管理员** PowerShell / cmd：

```cmd
certutil -addstore -f ROOT            C:\drv-v1.1.2\QcomAudio\winsheng_test.cer
certutil -addstore -f TrustedPublisher C:\drv-v1.1.2\QcomAudio\winsheng_test.cer

pnputil /add-driver C:\drv-v1.1.2\QcomAudio\QcomAudio.inf /install
pnputil /add-driver C:\drv-v1.1.2\NanosicKeyboard\NanosicKeyboard.inf /install
```

3. 重启（音频/充电相关的状态机需要重新初始化）。

检查是否生效：

```cmd
pnputil /enum-drivers | findstr /i "qcomaudio nanosic"
```

> 驱动是 `winsheng_test.cer` 签名的测试签名驱动，BCD 里已开 `testsigning`（安装时写入），
> 所以 `pnputil` 能装；若提示签名不受信任，先做上面两条 `certutil`。

回滚：`pnputil /delete-driver oemXX.inf /uninstall`（编号从 `pnputil /enum-drivers` 里找），
再从旧版安装包里把 `dist/drivers/...` 覆盖回去。

## B. 离线注入（系统进不去时的通用做法）

与上游 `install.sh --update-drivers` 等价，只是用 WinPE 手工做：

1. 进 WinPE（把 UEFI 写进 `boot_a` 时，菜单里选 Windows 进不去可用 `fastboot boot UEFI-*.img`）
2. WinPE 里：

```cmd
diskpart
  list volume
  select volume <WIN11 卷号>
  assign letter=W
exit

dism /English /Image:W:\ /ScratchDir:W:\WinSheng\PeScratch ^
     /Add-Driver /Driver:X:\drivers /Recurse /ForceUnsigned
```

3. 重启。

## C. 上游脚本（Linux/macOS 主机）

```bash
./installer/install.sh --update-drivers --ram 12
```

它会构建一个 ~650 MiB 的轻量 WinPE，离线更新 12 个驱动 + UMD + 固件，不动用户数据。

## 版本对照

| 上游版本 | UEFI 镜像 sha256（12gb） | 主要变化 |
|---|---|---|
| v1.0.2 | `587407f6…` | 首个 8GB/12GB 双镜像版本 |
| v1.1.0 | `7ddf35d3…` | 修 `0xc0000185`（ScsiDiskDxe 分片 2 MiB）、SMEM 402 动态内存表、安装器支持 `--flash-uefi` |
| v1.1.2 | `7ddf35d3…`（相同） | QcomAudio + NanosicKeyboard 驱动更新：磁吸键盘开机时插充电器不充电 |

因此本仓库的 16GB 合并镜像在 v1.1.0 与 v1.1.2 上**完全相同**：
`sha256 4918fd7418bec71ee6c88930fcb30a3eafe6742c3d5fb78007977cac41e9266c`。
