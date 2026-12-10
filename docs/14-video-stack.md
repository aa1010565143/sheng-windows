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

## 7. 上游提交建议

- `Adreno740-D3D11-DXVK`：把本补丁并入 `apply_dxvk_adreno740.py`（第 5 步），这样构建时自动应用
- 或直接给 `anonymix007/dxvk`（`umd` 分支）提 PR：`d3d11: implement VideoProcessor rotation via coordMatrix`
