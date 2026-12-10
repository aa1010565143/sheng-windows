# 14 · 视频解码栈（Android vs Windows）与 D3D11VideoProcessor 补齐

> 设备：sheng / SM8550；硬件解码统一走 **Iris VPU**，Adreno 740 不参与解码。

## 1. 两边差异一览

| 层 | Android | Windows |
|---|---|---|
| 应用 API | `MediaCodec` / Codec2（`c2.qti.*`） | **D3D11VA** + Media Foundation（`WinQcomIrisMft.dll`） |
| 内核接口 | 原厂 `msm_video`（V4L2/HFI） | 社区 `QcomIris.sys`（`\\.\QcomIris` + IOCTL） |
| 缓冲 | gralloc（DMA-BUF） | WDDM allocation（`IRIS_ATTACH_GPU_BUFS` 零拷贝） |
| 合成 | SurfaceFlinger + HWC | DWM + Adreno KMD（DPU 9.0 MPO3/iFlip） |
| DRM | ✅ Widevine L1/L3（TEE 安全通路） | ❌ 无（`CryptoSession` 等为 stub） |
| codec 覆盖 | 原厂全量 | H.264 / HEVC Main10 / VP9 / AV1 的 D3D11VA profile |

## 2. Windows 侧 D3D11VideoProcessor 现状

DXVK（`anonymix007/dxvk`，`umd` 分支）里 `src/d3d11/d3d11_video.cpp` **已经实现了**视频处理器：

```
D3D11VideoContext::VideoProcessorBlt()
  └─ BlitStream()：全屏三角形 + 片元着色器
       着色器 d3d11_video_blit_frag.frag：
         texcoord = mat3x2(coord_matrix_c1, c2, c3) * vec3(i_texcoord, 1)
         color    = color_matrix * sample(...)
```

也就是说 **YCbCr→RGB 的色彩矩阵、源矩形、缩放** 都是 GPU 着色器做的（没有任何 CPU 像素拷贝）。

缺的部分（本次补齐）：

| 项 | 原状态 | 处理 |
|---|---|---|
| **旋转 90/180/270** | `VideoProcessorSetStreamRotation()` 直接 `Logger::err("Unsupported rotation")` | ✅ 编进 `coordMatrix`，复用现有着色器 |
| **`GetVideoProcessorCaps`** | semi-stub，不报 ROTATION | ✅ 声明 `FEATURE_CAPS_ROTATION`，`MaxInputStreams/StreamStates=1` |
| **`CheckVideoProcessorFormat`** | stub，任何格式都返回 INPUT+OUTPUT | ✅ 按 NV12/P010/P016/YUY2/AYUV 只给 INPUT，RGBA/BGRA/R10G10B10A2/RGBA16F 给 INPUT+OUTPUT |
| 滤波器 / 加密 / 受保护内容 | stub | 保持 stub（不声明对应 caps） |

## 3. 旋转的实现（为什么不用改着色器）

着色器只做 `coord = M * (u,v,1)`，所以旋转就是一个 2×3 仿射矩阵：

| 旋转（顺时针） | dest(u,v) → src |
|---|---|
| IDENTITY | `(u, v)` |
| 90° | `(v, 1-u)` |
| 180° | `(1-u, 1-v)` |
| 270° | `(1-v, u)` |

再叠加 `srcRect` 的缩放/偏移即可。`BlitStream()` 里把原来的四行

```cpp
uboData.coordMatrix[0][0] = float(srcRect.extent.width)  / float(viewExtent.width);
uboData.coordMatrix[1][1] = float(srcRect.extent.height) / float(viewExtent.height);
uboData.coordMatrix[2][0] = float(srcRect.offset.x)      / float(viewExtent.width);
uboData.coordMatrix[2][1] = float(srcRect.offset.y)      / float(viewExtent.height);
```

替换成"旋转矩阵 × 源矩形缩放"的组合（见补丁）。收益：**0 额外 draw call、0 额外带宽、不改管线**。

## 4. 文件

| 文件 | 用途 |
|---|---|
| `patches/apply_dxvk_videoprocessor_rotation.py` | 幂等补丁脚本（按锚点替换，可重复跑） |
| `patches/0004-dxvk-videoprocessor-rotation.diff` | 参考 diff（71 行新增 / 12 行删除） |

应用方式（在 DXVK 源码根目录）：

```bash
python3 patches/apply_dxvk_videoprocessor_rotation.py <dxvk-root>
# 或并入 Adreno740-D3D11-DXVK 的 apply_dxvk_adreno740.py，作为第 5 步
```

然后按原有流程构建 DXVK（meson）→ 构建 UMD（`Makefile`）→ 替换 `adreno740_d3d11umd.dll`。

## 5. 测试建议

1. **单元级**：写一个小程序创建 D3D11 设备 → `CreateVideoProcessor` → NV12 输入视图 → `VideoProcessorSetStreamRotation(90)` → `VideoProcessorBlt` 到 RGBA 输出 → 读回检查 4 个角像素的映射。
2. **真实播放器**：mpv（`--vo=gpu --hwdec=d3d11va`）播放一个带旋转元数据的视频，或在播放器里手动旋转 90/270，观察画面方向与宽高比。
3. **回归**：确认不设旋转时输出与补丁前逐像素一致（`coordMatrix` 应退化为原值）。

## 6. 仍然补不了的

- **HDR10 元数据直通**：需要 `D3D11VideoProcessor` 的 HDR 输入/输出色彩空间 + DWM HDR 通路，工作量更大。
- **DRM / 受保护内容**：需要 OPM/IoC + QTEE 安全视频通路，社区无法合法实现。
- **滤波器（去噪/锐化/去隔行）**：可以后续用 shader 补，但绝大多数播放器不用 D3D11VA filter。

## 6.5 本地构建验证（2026-12-10）

工具链（WSL1 Ubuntu 24.04）：

```bash
# 1) MinGW 头（apt）+ glslang
apt-get install -y --no-install-recommends mingw-w64 glslang-tools xz-utils

# 2) llvm-mingw（aarch64-w64-mingw32-clang），从 GitHub release API 资产下载
#    llvm-mingw-<ver>-ucrt-ubuntu-22.04-x86_64.tar.xz → /tmp/llvm

# 3) WDK / SDK 头（NuGet，免管理员）
#    Microsoft.Windows.WDK.ARM64 10.0.28000.3231 → /tmp/wdk/c/Include/10.0.28000.0/{um,km,shared}
#    Microsoft.Windows.SDK.CPP  10.0.28000.3231 → 合并进去（补 d3dkmthk.h 等）

# 4) DXVK 源码 + 子模块（codeload：Vulkan-Headers / SPIRV-Headers / dxbc-spirv）
```

已验证：

| 检查 | 结果 |
|---|---|
| 补丁脚本幂等应用 | ✅ 4 处锚点全部替换 |
| 旋转矩阵数学（4 角点 × 4 旋转） | ✅ 16/16 正确 |
| 打补丁后的 `d3d11_video.cpp` 编译（x86_64-w64-mingw32-g++，真实 DXVK 头） | ✅ 生成 169,906 B 目标文件 |
| 完整 UMD（aarch64-w64-mingw32-clang） | ⚠️ 卡在 **DXVK 版本漂移** |

**完整构建：成功**（2026-12-10，aarch64 + i686 两个变体）

关键条件（缺一不可）：

1. 源码要放在**monorepo 目录结构**下：`<root>/adreno740/umd/d3d11` + `<root>/adreno740/kmd/src/adreno740_escape.h`
   （`a740_d11_abi.h` 会 `#include "../../kmd/src/adreno740_escape.h"`）
2. 头文件 = **MinGW sysroot**（llvm-mingw）+ **WDK/SDK NuGet 头**（`Microsoft.Windows.WDK.ARM64` + `Microsoft.Windows.SDK.CPP`，
   后者补 `d3dkmt*.h`）
3. `DXVK_PATH` 指向打了本补丁的 `anonymix007/dxvk`（`umd` 分支 HEAD，含 `DxvkDevice::trimMemory()` 与
   public `WaitForResource`）
4. 着色器头先由 `glslangValidator -V --vn ...` 生成

```bash
# ARM64
make -j4 PREFIX=aarch64-w64-mingw32 DXVK_PATH=/tmp/dxvk-umd \
     WDK_INC=/tmp/wdk/c/Include/10.0.28000.0 BUILD_DIR=/tmp/build-arm64 \
     UMD_NAME=adreno740_d3d11umd
# x86 WOW64
make -j4 PREFIX=i686-w64-mingw32 EXTRA_LDFLAGS=-Wl,--kill-at DXVK_PATH=/tmp/dxvk-umd \
     WDK_INC=/tmp/wdk/c/Include/10.0.28000.0 BUILD_DIR=/tmp/build-x86 \
     UMD_NAME=adreno740_d3d11umd_x86
```

产物（已含 VideoProcessor 旋转补丁）：

```
adreno740_d3d11umd.dll      6,412,288 B  sha256 0eafc05d63af4d6f5552a5d302d913aecaf2dfcbf00cfee4961b0a4016318c86
adreno740_d3d11umd_x86.dll  7,889,408 B  sha256 91387404dbb15e26d9c007faf13ca68538bf38a54905205737c4fa364c0498f2
```

> ⚠️ 这两个 DLL **没有签名**（上游用 `CN=WinShengTest2026` 测试证书）。装到平板前先备份
> `C:\Windows\System32\adreno740_d3d11umd*.dll`，出问题直接还原；UMD 是用户态 DLL，
> 测试签名模式下通常可以加载，但需要实机确认。

### 6.5.1 最终构建：上游补丁 + 访问兼容补丁（可发布路径）

结论：**不需要找 DXVK 的 pin**。`Adreno740-D3D11-DXVK` 自带 `apply_dxvk_adreno740.py`，
它会给 DXVK 补上 `DxvkDevice::trimMemory()`（真实实现：`m_objects.memoryManager().trim()`）、
UMA 内存池、D2D/WinUI 修复等。唯一缺的是 **UMD 直接访问 DXVK 内部成员的权限**——
上游 DXVK 后来把 `m_csThread` / `WaitForResource` / `GetCurrentSequenceNumber` /
`TrackTextureSequenceNumber` 改成 private、`EmitCs()` 改成 protected。

本仓库新增 `patches/apply_dxvk_compat.py`：只放宽这两处访问级别（不改任何运行语义）。

完整流水线（WSL1）：

```bash
# 1) DXVK HEAD + 子模块（Vulkan-Headers / SPIRV-Headers / dxbc-spirv）
# 2) 上游 DXVK 补丁（容错版：dxbc eMinF10 已在上游修复，会跳过）
python3 apply_tolerant.py /tmp/dxvk-build
# 3) 我们的 VideoProcessor 旋转补丁
python3 patches/apply_dxvk_videoprocessor_rotation.py /tmp/dxvk-build
# 4) 访问兼容补丁
python3 patches/apply_dxvk_compat.py /tmp/dxvk-build
# 5) 构建
cd /tmp/mono/adreno740/umd/d3d11
make -j4 PREFIX=aarch64-w64-mingw32 DXVK_PATH=/tmp/dxvk-build \
  WDK_INC=/tmp/wdk/c/Include/10.0.28000.0 BUILD_DIR=/tmp/build-final \
  UMD_NAME=adreno740_d3d11umd
```

结果（2026-12-10）：

```
adreno740_d3d11umd.dll   6,430,720 B (strip)
Machine: IMAGE_FILE_MACHINE_ARM64 (0xAA64)
sha256 dcd9361d2156b9ce4d01a00796a974cba008a29186d8dca5a65cc65513b195bc
```

- 上游补丁全部应用（`trimMemory` 为真实实现，不是空壳）
- 我们的旋转补丁已编译进 DLL（`BlitStream` 的 coordMatrix 旋转路径）
- 与之前"test-only"构建的区别：不再有空实现，只剩两处访问级别放宽

> 仍需注意：该 DLL 基于 `anonymix007/dxvk` 的 `umd` 分支 HEAD，与官方发布 DLL 的
> DXVK 基线可能有细微差异；上线前建议在真机做回归（见 §5）。
## 7. 上游提交建议

- `Adreno740-D3D11-DXVK`：把本补丁并入 `apply_dxvk_adreno740.py`（第 5 步），这样构建时自动应用
- 或直接给 `anonymix007/dxvk`（`umd` 分支）提 PR：`d3d11: implement VideoProcessor rotation via coordMatrix`
