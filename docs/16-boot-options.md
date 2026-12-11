# 16 · 开机方案选择：官方 Sharky 原生菜单 / A/B 切槽 / kShimC

> 三种方案都围绕 **`boot_a`（和备用的 `boot_b`）里放什么** 展开，**同一时间只能生效一种**。
> 选型前先确认：上游基线版本、是否需要电脑切槽、是否要自定义菜单、是否保留回退槽。

---

## 0. 一键刷入 / 安装包（推荐入口）

**下载**：[sheng-installer-v1.7.4-allram-zh.zip](https://github.com/zyc9521/sheng-windows/releases/download/installer-v1.7.4-allram-zh/sheng-installer-v1.7.4-allram-zh.zip)（258.6 MB）
sha256 `4449db12c0ff4e1d94457d19ce6a8dcb66db004cce041c37d1976d8ecd5595ed`（v4：kShimC 使用 Windows-only UEFI，见下）

包含两部分：

1. **开机方案一键刷入**（`INSTALL.bat`，内置 fastboot，只写 `boot_a`/`boot_b`）
2. **官方的 Windows 安装/更新器**（`INSTALL-WINDOWS.bat`，**install.bat 已汉化**，内置 Python）

| 菜单 | 方案 | 产物（按内存版本） |
|---|---|---|
| 1 | **官方 Sharky 原生菜单**（单槽 dualboot） | `boot_sharky_dualboot_{8,12,16}gb.img`（49,827,840 B） |
| 2 | **kShimC 多系统菜单**（Android/Windows） | `boot_kshimc_v1.7.4_{8,12,16}gb.img`（55,582,720 B） |

#### v4：kShimC 使用 Windows-only UEFI（两版 FD）

Sharky 菜单是编译进 UEFI 固件的，配置文件无法隐藏内置项（Fastboot 项无条件添加），
因此为 kShimC 单独编了一版 **Windows-only UEFI**（跳过菜单，直接链式加载第一个 EFI OS）：

| 版本 | 用途 | 8 GB | 12 GB | 16 GB |
|---|---|---|---|---|
| 完整菜单（上游 v1.7.4） | 官方 Sharky 原生菜单（dualboot 镜像） | `085b2c10…`（UEFI-sheng.img） | `953f122c…` | `e5ee4325…` |
| **Windows-only（自编）** | **kShimC 镜像内嵌** | `c43985c9…` | `b177e572…` | `9262e901…` |

对应 kShimC 镜像（已用 Windows-only FD 重建）：

| 内存 | 文件 | sha256 |
|---|---|---|
| 8 GB | `8gb/boot_kshimc_v1.7.4_8gb.img` | `1805e57f50b7df972054f5cebeb9a3fcef5bd8c02c70a10db75b21defc856580` |
| 12 GB | `12gb/boot_kshimc_v1.7.4_12gb.img` | `90d2b080d47d6bfff67fa1338d3b2e3857d583b66ec4b32129dcf7fbf46e9cac` |
| 16 GB | `16gb/boot_kshimc_v1.7.4_16gb.img` | `2afb5c86eb1f2567f8445a0d90ee3b5814ceeed0c428ffc4bec53fdf6db84eb8` |

构建方式：把上游 `UEFI-sheng` v1.7.4 源码（42 文件）覆盖进 Mu 构建树的 `shengPkg`，
应用 [`patches/0006-uefi-skip-dynamic-menu-v174.diff`](../patches/0006-uefi-skip-dynamic-menu-v174.diff)
（`ShengShowDynamicBootMenu` 调用处改为直接选第一个 EFI 项），按 8/12/16 GB 三套内存映射编译出 FD。
包内同时附带 `*/SILICIUM_UEFI_*_winonly.fd` 供核对。

> ⚠️ 这版 FD 为 **DEBUG** 构建（与之前 v1.2.3 已验证的 no-menu FD 相同配置），
> 尚未在本机实机验证；如遇 kShimC → Windows 无法启动，用 `INSTALL.bat` 选 1 恢复官方菜单即可。
| 3 | **官方 UEFI（A/B 槽）** | `UEFI-sheng.img` / `-12gb` / `-16gb`（823,296 B） |
| 4 | 运行汉化 install.bat（全新安装 / 更新驱动+UEFI） | `installer-pack/` |

安装流程里的**引导方案选择只有 2 项**（不再有临时 fastboot / 旧版双槽选项）：

| 选项 | 行为 |
|---|---|
| 1) 官方 Sharky 原生菜单 | 安装器使用 `--flash-uefi dualboot`，WinPE 原地写入单槽双系统菜单 |
| 2) 多系统 kShimC 菜单 | 启动器先把 `payloads/<内存>/boot_kshimc_v1.7.4_<内存>.img` 刷入 `boot_a`（fastboot + YES 确认），再以 `--flash-uefi no` 运行安装器，安装过程不覆盖 `boot_a` |

> 直接运行 `install.bat` 时菜单同样是 2 项；选 2 只使用 `--flash-uefi no`（不覆盖引导），
> kShimC 仍需先用 `INSTALL.bat` 选 2 刷入。

用法：

```text
换菜单：平板进 fastboot → INSTALL.bat → 1/2/3 → 选内存版本(8/12/16) → 输入 YES → 重启
装系统：双击 INSTALL-WINDOWS.bat（自动 UAC → 中文界面，全新安装或更新驱动+UEFI）
```

- 刷入前自动比对 `payloads/SHA256SUMS.txt`，不一致拒绝
- 每次写 boot 前需输入 `YES`，并尝试 `fastboot fetch` 备份
- 只写 `boot_a`/`boot_b`：不改 GPT、不动 Windows 分区与 userdata
- 8/12/16 GB 三套 payload 全部基于 v1.7.4 官方 UEFI FD

### v2 修复（2026-12-12）

| 问题 | 原因 | 修复 |
|---|---|---|
| `安装-Windows.bat` 解压后名字乱码/双击无效 | 7-Zip 把中文文件名按 GBK 写入 zip，解压后变 `��װ-Windows.bat` | 改名 **`INSTALL-WINDOWS.bat`**（纯 ASCII） |
| 安装器报 `Invalid --release-dir` | 汉化后 `install.bat` 变成 GBK，而脚本内嵌的 Python 助手按 UTF-8 读取自身 → 解码失败 | 助手改为按 **GBK** 读取 |
| 没装 Python 的电脑跑不起来 | 上游安装器依赖本机 Python 生成 payload | 包内内置 **`tools\python`（3.12）**，启动器自动加进 PATH |
| UAC 提权后参数丢失（`'elease-dir' 不是内部命令`） | 上游脚本自行提权时参数重新拼接出错 | 启动器**先自行 UAC 提权**，再调用 install.bat |

---

## 1. 一张表看懂

| | **A. 官方 Sharky 原生菜单**（单槽 dualboot） | **B. 官方 Sharky + A/B 切槽** | **C. kShimC 多启动菜单** |
|---|---|---|---|
| 上游支持 | ✅ v1.6.0+ 官方（`BootShim.Dualboot.bin` + `patch_dualboot.py`） | ✅ 官方传统方式 | ⚠️ 本仓库改造（12） |
| `boot_a` 内容 | BootShim + 16 GB UEFI **单镜像** | 纯 UEFI 镜像 | kShimC 自定义镜像（含原厂内核 + UEFI 载荷） |
| 开机菜单 | Windows / HyperOS / FASTBOOT | 跟随活跃槽（UEFI 菜单） | Android / Windows（8 s 倒计时） |
| 切换 Android↔Windows | 菜单直接选 | `fastboot --set-active=a/b` 或 UEFI 菜单 | 菜单直接选 |
| 需要电脑 | ❌ | ✅（切槽） | ❌ |
| 升级方式 | `install.bat --update-drivers --flash-uefi dualboot`（原地） | `fastboot flash boot_a/b <UEFI>` | 重新构建 kShimC 镜像后刷 `boot_a` |
| HyperOS 是否被改 | 否（原厂内核保留在 shim 内） | 否 | 否（原厂内核作为菜单项） |
| 回退难度 | 低（菜单有 HyperOS） | 低（切槽） | 中（需保留原 boot 备份） |
| 大小 | ≈50 MB | ≈0.8 MB/槽 | ≈53 MB |
| 当前设备 | ✅ **正在使用** | 可选 | 曾验证 |

---

## 2. 方案 A：官方 Sharky 原生菜单（推荐）

### 原理

```
boot_a = BootShim.Dualboot.bin + patch 过的 HyperOS 头 + 16 GB UEFI FD
   │
   ├─ 选 Windows  → 跳转内嵌 UEFI → Windows Boot Manager
   ├─ 选 HyperOS  → 交回原厂内核（Android 正常启动）
   └─ 选 FASTBOOT → 进 fastboot
```

- shim 由上游 `patch_dualboot.py` 生成，`boot_a` 仍是合法 Android boot 镜像（保留原厂内核）
- UEFI 以 16 GB 静态表运行（v1.7.4 官方提供 `SILICIUM_UEFI_16GB.fd`）
- **HyperOS 侧无感知**，不会改分区、不会切槽

### 安装 / 升级

```bat
install.bat --update-drivers --ram 16 --flash-uefi dualboot --iso <Win11_ARM64.iso> --non-interactive
```

- `--flash-uefi dualboot`：WinPE 内原地重建 `boot_a`（先 dry-run 校验）
- 只更新驱动、不动引导：`--flash-uefi no`
- 平板本地更新：`Update-OnTablet.bat`（v1.7.4 自带，同样支持 dualboot）

### 验证

```bash
fastboot getvar current-slot            # a
python installer/patch_dualboot.py inspect boot_a.img
```

`inspect` 应输出 `kind=single-slot-dualboot`、`fd_size=0x300000`。

### 适用

- 日常双系统、不想每次切槽
- 需要保留官方升级路径（`--update-drivers` 一条命令）

---

## 3. 方案 B：官方 Sharky + A/B 切槽

### 原理

```
boot_a = UEFI 镜像（16 GB FD + gpt 表）
boot_b = 备用（另一份 UEFI 或原厂 boot）
ABL 只引导活跃槽 → fastboot --set-active 切换
```

### 命令

```bash
# 切到 A（Windows 侧）
fastboot --set-active=a
fastboot reboot

# 切到 B（备用/安卓）
fastboot --set-active=b
fastboot reboot
```

槽内 UEFI 更新：

```bash
fastboot flash boot_a UEFI-sheng-16gb.img
fastboot flash boot_b UEFI-sheng-16gb.img
```

### 适用

- 想保留两个独立引导（一个 Windows、一个安卓/实验）
- 接受切槽需要电脑/另一台设备

### 风险

- 切槽后 ABL 只认活跃槽，忘记切回会以为"安卓丢"。见 [05](05-boot-chain.md)、[07](07-troubleshooting.md)

---

## 4. 方案 C：kShimC 多启动菜单

### 原理

```
boot_a = kShimC（自定义 shim，53 MiB）
   ├─ 内嵌原厂 HyperOS 内核（选 Android 时交回）
   ├─ 内嵌 BootShim + UEFI 载荷（选 Windows 时加载）
   └─ 8 s 倒计时菜单（默认 Android）
```

- 不依赖 ABL 切槽，`fastboot --set-active` 意义变小
- 菜单文字/超时/默认项可改（反编译 + 重编，见 [12](12-kshimc-menu.md)）
- 镜像需与上游 UEFI 同步升级（否则 UEFI 落后）

### 构建与刷入

```bash
# v1.7.4 已重建好（16 GB FD），直接刷：
fastboot flash boot_a boot_kshimc_v1.7.4.img
fastboot reboot

# 下载：https://github.com/zyc9521/sheng-windows/releases/download/kshimc-v1.7.4-16gb/boot_kshimc_v1.7.4.img
# 构建方法见 docs/12 §6.1
```

> 具体参数与反编译细节见 [12](12-kshimc-menu.md)；上游升级后需重新构建。

### 适用

- 不想依赖 A/B 切槽、要自定义菜单
- 能从 Windows 主机完成构建

### 代价

- 每次上游 UEFI 更新都要重建镜像
- 体积大（≈53 MB），`boot_a` 分区需足够（本机 128 MB）

---

## 5. 怎么选（决策树）

```
需要「开机不用电脑就切 Android/Windows」？
├─ 是 → 要官方升级路径、少折腾？
│        ├─ 是 → A（官方单槽 dualboot，推荐）
│        └─ 否 → C（kShimC，自定义菜单）
└─ 否 → 想保留两个独立引导/回退槽？
         ├─ 是 → B（A/B 切槽）
         └─ 否 → A（最省事）
```

---

## 6. 方案间切换

> 本仓库提供一键切换脚本：**`scripts/switch-boot-mode.bat`**（PC 上运行，需 fastboot）
> 菜单：查看状态 / 切 A 槽 / 切 B 槽 / 刷 kShimC 到 boot_a / 刷任意镜像 / 官方 dualboot 更新 / 备份 boot。
> 脚本会在覆盖前尝试 `fastboot fetch` 备份 `boot_a`/`boot_b`，并要求输入 `YES` 确认。


> 切换前**备份当前 `boot_a`**：`fastboot flash boot_a` 会被覆盖。

```bash
# 备份
fastboot fetch boot_a boot_a.backup.img    # 或从已知镜像重建

# A → C
fastboot flash boot_a boot_kshimc.img
fastboot reboot

# C → A
install.bat --update-drivers --flash-uefi dualboot --ram 16 --iso <ISO> --non-interactive

# A/B 互切
fastboot --set-active=b
```

> `fastboot fetch` 并非所有 fastboot 版本支持；更稳妥的方式是保留当初刷入的镜像文件。

---

## 7. 当前设备状态（2026-12-12）

| 项 | 值 |
|---|---|
| 生效方案 | **A. 官方单槽 dualboot** |
| `boot_a` | BootShim.Dualboot + v1.7.4 16 GB UEFI（`SILICIUM_UEFI_16GB.fd`） |
| UEFI sha256 | `1c8afc2eafe05238ae6584615ebb448df1a2106d6b3573e5cb95ed71d9915d3a` |
| 分区 | userdata 583.12 GiB / windata 250 GiB / winesp 300 MiB / winstage 10 GiB / win11 128 GiB |
| 驱动 | v1.7.4 + FPC1553 指纹（Windows Hello 正常） |

---

## 8. 常见问题

| 问题 | 处理 |
|---|---|
| 菜单只有 HyperOS / FASTBOOT，没有 Windows | UEFI 认不到 ESP 里的 `bootmgfw.efi`；检查 winesp 是否被格、分区表是否被 GptGuard/UEFI "修复"过（见 07） |
| 选 Windows 又回菜单 | UEFI 载荷与 FD 不匹配（12 GB FD 配 16 GB 表）；重刷对应版本 |
| 升级后菜单消失 | `--flash-uefi no` 只更新驱动；引导需要 `dualboot` 或重新刷 kShimC |
| `Device Error` 全部 boot 失败 | LUN4 GPT 损坏，`fastboot flash partition:4 gpt_restore4_lun4.bin`（07） |
