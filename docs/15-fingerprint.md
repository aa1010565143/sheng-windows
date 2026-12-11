# 指纹驱动（FpcFingerprint）现状

> 2026-12-12 核实：**v1.7.4 安装包不含指纹驱动二进制**。`components.toml` / README 中
> `FpcFingerprint` 只是子模块声明，`dist/drivers/` 下没有该目录。

## 1. 上游提供什么

| 项 | 位置 | 说明 |
|---|---|---|
| 源码仓 | [`SharkyWoA/FpcFingerprint`](https://github.com/SharkyWoA/FpcFingerprint) | `src/WinShengFpc.c`、`src/WinShengFpcEngine.c`、`src/QteeFpc.c`、`src/QcomRpmh.c` 等 |
| 构建脚本 | `build_fpc.py` | 产出 `out/WinShengFpc_pkg/`（`WinShengFpc.sys`、`WinShengFpcEngine.dll`、`WinShengFpc.inf`、`WinShengFpc.cat`、`install_on_tablet.bat`） |
| Release 资产 | 无 | 仓库没有 tag / Release，只能自行构建 |
| 子模块声明 | 上游主仓库 `drivers/FpcFingerprint` | 但**官方安装包未打包**，v1.7.4 `dist` 里查无此目录 |

## 2. 驱动结构

- **`WinShengFpc.sys`**：ARM64 WDM / WBDI 驱动（`ROOT\SHENG_FPC`），向 `WbioSrvc` 暴露
  `GUID_DEVINTERFACE_BIOMETRIC_READER`
  - 控制 `GPIO 40`（IRQ）/ `GPIO 41`（低有效 RESET），`ldob9`（3.3 V，NPM）走 AOP `cmd-db` + `APPS_RSC` RPMh
  - 通过 **SMCInvoke + SHMBridge** 直连 QTEE（`fpcsheng` TA + `keymaster64` Gatekeeper）
  - 仅在校验/录入授权期间短暂占用 RPMB listener `0x2000`（避免与 `NanosicKeyboard` 冲突）
  - 加密模板库原子落盘 `C:\Windows\System32\drivers\winsheng_fpc.db`（`.bak` 回退）
- **`WinShengFpcEngine.dll`**：WBF Engine Adapter（`C:\Windows\System32\WinBioPlugins\`，`FORCE_INTEGRITY`）

## 3. 构建与安装前置条件

1. **`SM8550Kit`**：设 `SM8550KIT_DIR` 或放在 `../SM8550Kit`
2. **Zig / Clang** 工具链（freestanding ARM64）
3. **签名证书**：`CN=WinShengTest2026`（安装包 `winsheng_test.cer` 只含公钥，签名需要私钥）
4. **设备固件 `fpcsheng.elf`**：专有固件，**不在仓库里**，需从设备 vendor 分区提取后放到
   `C:\Windows\System32\drivers\fpcsheng.elf`
5. 运行 `python build_fpc.py`，再用 `install_on_tablet.bat` 安装

## 4. 结论

- 想让指纹可用：需要（a）能拿到 `WinShengTest2026` 签名私钥，或关闭驱动签名强制；
  （b）从本机 vendor 分区提取 `fpcsheng.elf`；（c）构建并安装。
- 这三个条件里 **签名私钥** 和 **固件** 是主要门槛；纯逆向/自签在开启 Secure Boot 的
  量产机上不可行。
- 本仓库暂不打包指纹驱动；若上游后续发布带 `FpcFingerprint` 的安装包，再按 `docs/11` 升级。
