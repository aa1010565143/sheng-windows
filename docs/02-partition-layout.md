# 02 · 分区表：读真机 GPT、合并 Linux 分区、规划 Windows 布局


## 0. 当前本机布局（2026-12-12 实测）

> 下文 3–5 节记录的是 **v1.7.4 之前**「合并 linux 分区 + 手工 GPT」的历史流程；
> 现在官方单槽 dualboot 安装器会自己处理 GPT，本机已按下表运行。

| 分区 | LBA（4K） | 大小 | 用途 |
|---|---|---|---|
| `userdata` | 3,094,784 – 155,956,991 | **583.12 GiB** | Android /data（曾擦除重建） |
| `windata` | 155,956,992 – 221,492,991 | **250.00 GiB** | Windows 数据盘（NTFS，`D:`） |
| `winesp` | 221,492,992 – 221,568,767 | 300 MiB | Windows ESP（FAT32） |
| `winstage` | 221,568,768 – 224,190,463 | 10 GiB | WinPE 安装介质 |
| `win11` | 224,190,464 – 257,745,914 | 128 GiB | Windows 系统盘（`C:`） |

- 磁盘尾 `257,745,915..257,745,918` 为备份 GPT 条目区，`257,745,919` 为备份头
- `windata` 由原 `mtdblk` 条目改造而来（保持 `npe=32`；`npe=64` 会被 UEFI 的 GPT 修复逻辑破坏，见 07）
- 隐藏分区：`winesp` / `winstage` 不分配盘符（`Set-Partition -NoDefaultDriveLetter $true`）


## 1. 为什么不能直接用上游的 `gen_dual_gpt.py`

上游脚本内嵌的是**官方 ROM 里的静态表**，其中：

- `USERDATA_FIRST_LBA = 3094592`（= `0x2F3840`），但零售机 ABL 对齐后实际是 **`0x2F3900`**（差 0xC0 个 4K 扇区，约 768 KiB）；
- 它假设 userdata 到磁盘末尾，不会处理「中间被切出一个 linux 分区」的情况。

直接用会把 userdata 起点前移，并且只覆盖原来的 745 GiB，把 226 GiB 的 linux 分区留在表外。

## 2. 读真机 GPT（Android root）

```bash
adb shell su -c 'dd if=/dev/block/sda of=/data/local/tmp/gpt_head.bin bs=4096 count=64'
adb pull /data/local/tmp/gpt_head.bin
```

设备是 **4096 B 逻辑扇区**，所以：

- LBA0 = 保护性 MBR（偏移 `0x0000`）
- LBA1 = 主 GPT 头（`0x1000`，`EFI PART`）
- LBA2 起 = 分区项数组（`0x2000`，128 B/项）
- 备份 GPT 在磁盘末尾 5 个扇区（条目 4 + 头 1）

解析结果（本机）：

```
 28 userdata  0x2F3900 .. 0xBD38AFF   745.08 GiB
 29 linux     0xBD38B00 .. 0xF5CE2FF  226.34 GiB   ← 紧邻 userdata，可整段合并
    磁盘最后 LBA 0xF5CE3FF，最后可用 0xF5CE3FA（末尾 5 扇区留给备份 GPT）
```

`linux.first == userdata.last + 1` —— 这是能「直接延长 userdata」的前提。

## 3. 合并与 Windows 布局

合并后 userdata 应覆盖 `0x2F3900 .. 0xF5CE3FA`：

```
sectors = 0xF5CE3FA - 0x2F3900 + 1 = 254,651,131
bytes   = 254,651,131 × 4096      = 1,043,051,032,576   (971.42 GiB)
```

再从**尾部**切出 Windows 用的三个分区（`scripts/gen_gpt.py`）：

| 分区号 | 名称 | 大小 | 用途 |
|---|---|---|---|
| 29 | `userdata` | 余下 ≈833 GiB | Android /data |
| 30 | `winesp` | 300 MiB | Windows ESP（FAT32） |
| 31 | `winstage` | 10 GiB | WinPE 安装介质（4K FAT32） |
| 32 | `win11` | 128 GiB | Windows 系统盘（NTFS） |

```bash
python scripts/gen_gpt.py \
  --userdata-size 1043051032576 \
  --userdata-first-lba 0x2F3900 \
  --win-gib 128 --stage-gib 10 \
  --out gpt_dual.bin
```

`gen_gpt.py` 会把 `userdata` 的结束 LBA 做 256 扇区对齐，并把最后可用 LBA 精确落在 `0xF5CE3FA`。

产物是 **11 个 4K 扇区** 的 `gpt_both0` 格式（`0xB000` 字节）：

```
LBA0 保护性 MBR | LBA1 主头 | LBA2..5 主分区项 | ... | LBA9 备份分区项 | LBA10 备份头
```

## 4. 刷写与校验

```bash
fastboot flash partition:0 gpt_dual.bin
fastboot reboot bootloader
fastboot getvar partition-size:winesp    # 0x12C00000
fastboot getvar partition-size:winstage  # 0x280000000
fastboot getvar partition-size:win11     # 0x20000F9000
fastboot getvar partition-size:userdata  # 0xD047E00000
```

## 5. 回滚：先备份，再动手

刷 GPT **之前**按第 2 节把 `LBA0..5` 与末尾 `最后 5 个 LBA + 1` 都 dump 下来，拼成 11 扇区的 `gpt_restore.bin`：

```
restore = head6[0x0000:0x6000] + tail6[0x1000:0x6000]
```

校验方法：把拼好的文件当 GPT 解析，确认主头 `my=1 alt=最后LBA`、备份头 `my=最后LBA alt=1`，分区项数量与原表一致（本机 30 项）。
需要回滚时 `fastboot flash partition:0 gpt_restore.bin` 即可（只改元数据，不动数据区）。
