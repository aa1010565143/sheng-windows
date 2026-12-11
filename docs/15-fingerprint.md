# 指纹驱动（FpcFingerprint / WinShengFpc）

> 2026-12-12：已把 **WinShengFpc v1.0.46.0（test-signed）** 合并进本地安装包
> `dist/drivers/FpcFingerprint/`，并接入 `WinShengInit.ps1` 首次开机自动安装。
> 上游 `SharkyWoA-sheng` 的 v1.7.4 安装包本身仍**不含**该驱动（只有子模块声明）。

## 1. 合并来源

| 项 | 内容 |
|---|---|
| 包名 | `WinShengFpc_v1.0.46.0_test.zip` |
| 驱动版本 | `1.0.46.0`（INF `DriverVer = 12/07/2026,1.0.46.0`） |
| 签名 | 测试证书 `winsheng_fpc_test.cer`（`CN=WinShengTest2026` 体系，需 testsigning） |
| 设备 | `ROOT\SHENG_FPC`，Class=Biometric，FPC1553 侧边指纹 |
| 上游源码 | [`SharkyWoA/FpcFingerprint`](https://github.com/SharkyWoA/FpcFingerprint)（无 Release 资产，需 `build_fpc.py` 自建） |

## 2. 打包进 `dist/drivers/FpcFingerprint/`

| 文件 | 去向 / 作用 |
|---|---|
| `WinShengFpc.sys` | `System32\drivers\`（WBDI 驱动） |
| `WinShengFpcEngine.dll` | `System32\WinBioPlugins\`（WBF Engine Adapter） |
| `WinShengFpc.inf` + `.cat` | DISM 注入 / `pnputil` 安装 |
| `winsheng_fpc_test.cer` | 信任到 ROOT + TrustedPublisher |
| `install_on_tablet.bat` | 平板上手动安装（管理员） |
| `create_root_dev.ps1` | 用 SetupAPI 创建 `ROOT\SHENG_FPC` |
| `reload_driver.bat` / `grab_logs.bat` | 热重载 / 抓日志 |
| `optional_kbd_rpmb_fix/NanosicKeyboard.sys` | 键盘与指纹争用 RPMB listener `0x2000` 时替换 |

## 3. 自动安装流程（`WinShengInit.ps1` 新增 STEP5G_FPC）

`WinShengInit.ps1` 由 WinPE 在目标系统首次开机时以 LocalSystem 执行，新增步骤：

1. `certutil` 信任 `winsheng_fpc_test.cer`（ROOT + TrustedPublisher）
2. 复制 `WinShengFpcEngine.dll` → `System32\WinBioPlugins\`
3. 若 `dist/Firmware/fpcsheng.elf` 或 `drivers/FpcFingerprint/fpcsheng.elf` 存在则复制到 `System32\drivers\`
4. `pnputil /add-driver WinShengFpc.inf /install`
5. `create_root_dev.ps1` 创建 `ROOT\SHENG_FPC`
6. `net start WbioSrvc`

日志：`C:\WinSheng\logs\winsheng_fpc.txt`；检查点：`STEP5G_FPC_OK / _SKIP / _ERR`。

## 4. 固件依赖（必须）

`fpcsheng.elf`（或 `fpcsheng.mbn`）是专有固件，**不在安装包里**：

- 安卓侧提取：`adb pull /vendor/firmware/fpcsheng.elf`
- 或放 `dist/Firmware/fpcsheng.elf`（随包分发），首次开机自动复制
- 缺固件时设备能创建、Windows Hello 会报错

## 5. 验证

```powershell
Get-PnpDevice -Class Biometric | Format-Table Status,FriendlyName,InstanceId
Get-Service WbioSrvc
Get-Content C:\WinSheng\logs\winsheng_fpc.txt -Tail 20
```

然后在 **设置 → 账户 → 登录选项 → 指纹识别 (Windows Hello)** 录入。

## 6. 已知限制

- 测试签名：依赖 `testsigning on`（本仓库安装流程已设置）
- 与 `NanosicKeyboard` 共享 RPMB listener：如遇 `0x2000` 冲突，替换
  `drivers/NanosicKeyboard/NanosicKeyboard.sys` 为 `optional_kbd_rpmb_fix/` 内的版本
- 损坏模板库可删除 `C:\Windows\System32\drivers\winsheng_fpc.db`（会丢已录入指纹）
