#!/usr/bin/env python3
"""
apply_dxvk_videoprocessor_rotation.py — shader-side D3D11 VideoProcessor 补齐

Target: anonymix007/dxvk (branch: umd), file src/d3d11/d3d11_video.cpp
用法:   python apply_dxvk_videoprocessor_rotation.py <dxvk-root>

做的事：
  1. VideoProcessorSetStreamRotation()：不再报 "Unsupported rotation"
  2. GetVideoProcessorCaps()：宣告 ROTATION 能力，MaxInputStreams/StreamStates = 1
  3. CheckVideoProcessorFormat()：按格式返回真实的 INPUT/OUTPUT 标志
  4. BlitStream()：把旋转（0/90/180/270）编进 coordMatrix，复用现有
     d3d11_video_blit_vert/frag（顶点着色器生成全屏三角形，片元着色器用
     mat3x2 coord_matrix 采样），因此**不需要改着色器/管线**，只是在 CPU 侧
     换一个 2x3 仿射矩阵，零额外 draw call、零额外带宽。

D3D11 旋转语义（顺时针）：dest(u,v) -> src(...)
  IDENTITY : (u, v)
  90       : (v, 1-u)
  180      : (1-u, 1-v)
  270      : (1-v, u)
再叠加源矩形 srcRect（scale = sw/vw、sh/vh，offset = ox/vw、oy/vh）。
"""
from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str, label: str) -> None:
    # Read/write as bytes and decode with newline='' semantics preserved so the
    # patch does not rewrite CRLF/LF line endings of untouched lines.
    data = path.read_bytes().decode("utf-8")
    if new in data:
        print(f"  [already applied] {label}")
        return
    if old not in data:
        raise RuntimeError(f"Patch anchor not found: {label} in {path}")
    path.write_bytes(data.replace(old, new, 1).encode("utf-8"))
    print(f"  [ok] {label}")


ROTATION_SETTER_OLD = """    state->rotationEnabled = Enable;
    state->rotation = Rotation;

    if (Enable && Rotation != D3D11_VIDEO_PROCESSOR_ROTATION_IDENTITY)
      Logger::err(str::format("D3D11VideoContext: Unsupported rotation: ", Rotation));
  }
"""

ROTATION_SETTER_NEW = """    state->rotationEnabled = Enable;
    state->rotation = Rotation;
  }
"""

CAPS_OLD = """    *pCaps = {};
    pCaps->RateConversionCapsCount = 1;
    pCaps->MaxInputStreams = 52;
    pCaps->MaxStreamStates = 52;
    return S_OK;
"""

CAPS_NEW = """    *pCaps = {};
    pCaps->RateConversionCapsCount = 1;
    pCaps->MaxInputStreams = 1;
    pCaps->MaxStreamStates = 1;
    pCaps->FeatureCaps = D3D11_VIDEO_PROCESSOR_FEATURE_CAPS_ROTATION;
    return S_OK;
"""

FORMAT_OLD = """    Logger::warn(str::format("D3D11VideoProcessorEnumerator::CheckVideoProcessorFormat: stub, format ", Format));

    if (!pFlags)
      return E_INVALIDARG;

    *pFlags = D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_INPUT | D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_OUTPUT;
    return S_OK;
"""

FORMAT_NEW = """    if (!pFlags)
      return E_INVALIDARG;

    UINT Flags = 0;

    switch (Format) {
      case DXGI_FORMAT_NV12:
      case DXGI_FORMAT_P010:
      case DXGI_FORMAT_P016:
      case DXGI_FORMAT_YUY2:
      case DXGI_FORMAT_AYUV:
        Flags = D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_INPUT;
        break;

      case DXGI_FORMAT_B8G8R8A8_UNORM:
      case DXGI_FORMAT_R8G8B8A8_UNORM:
      case DXGI_FORMAT_R10G10B10A2_UNORM:
      case DXGI_FORMAT_R16G16B16A16_FLOAT:
        Flags = D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_INPUT
              | D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_OUTPUT;
        break;

      default:
        break;
    }

    *pFlags = Flags;
    return S_OK;
"""

COORD_OLD = """      uboData.coordMatrix[0][0] = float(srcRect.extent.width) / float(viewExtent.width);
      uboData.coordMatrix[1][1] = float(srcRect.extent.height) / float(viewExtent.height);
      uboData.coordMatrix[2][0] = float(srcRect.offset.x) / float(viewExtent.width);
      uboData.coordMatrix[2][1] = float(srcRect.offset.y) / float(viewExtent.height);
"""

COORD_NEW = """      // Rotation: map destination UV back to source UV (D3D11 rotates clockwise).
      //   IDENTITY : (u, v)
      //   90       : (v, 1-u)
      //   180      : (1-u, 1-v)
      //   270      : (1-v, u)
      float r11 = 1.0f, r12 = 0.0f;
      float r21 = 0.0f, r22 = 1.0f;
      float r31 = 0.0f, r32 = 0.0f;

      if (cStreamState.rotationEnabled) {
        switch (cStreamState.rotation) {
          case D3D11_VIDEO_PROCESSOR_ROTATION_90:
            r11 = 0.0f; r12 = -1.0f;
            r21 = 1.0f; r22 =  0.0f;
            r31 = 0.0f; r32 =  1.0f;
            break;
          case D3D11_VIDEO_PROCESSOR_ROTATION_180:
            r11 = -1.0f; r12 =  0.0f;
            r21 =  0.0f; r22 = -1.0f;
            r31 =  1.0f; r32 =  1.0f;
            break;
          case D3D11_VIDEO_PROCESSOR_ROTATION_270:
            r11 =  0.0f; r12 =  1.0f;
            r21 = -1.0f; r22 =  0.0f;
            r31 =  1.0f; r32 =  0.0f;
            break;
          default:
            break;
        }
      }

      float fSrcW = float(srcRect.extent.width);
      float fSrcH = float(srcRect.extent.height);
      float fSrcX = float(srcRect.offset.x);
      float fSrcY = float(srcRect.offset.y);
      float fViewW = float(viewExtent.width);
      float fViewH = float(viewExtent.height);

      uboData.coordMatrix[0][0] = r11 * fSrcW / fViewW;
      uboData.coordMatrix[0][1] = r12 * fSrcH / fViewH;
      uboData.coordMatrix[1][0] = r21 * fSrcW / fViewW;
      uboData.coordMatrix[1][1] = r22 * fSrcH / fViewH;
      uboData.coordMatrix[2][0] = (r31 * fSrcW + fSrcX) / fViewW;
      uboData.coordMatrix[2][1] = (r32 * fSrcH + fSrcY) / fViewH;
"""


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} <dxvk-root>")

    video = Path(sys.argv[1]) / "src/d3d11/d3d11_video.cpp"
    if not video.is_file():
        raise SystemExit(f"d3d11_video.cpp not found under {sys.argv[1]}")

    print(f"Patching {video}")
    replace_once(video, ROTATION_SETTER_OLD, ROTATION_SETTER_NEW, "VideoProcessorSetStreamRotation: enable rotation")
    replace_once(video, CAPS_OLD, CAPS_NEW, "GetVideoProcessorCaps: advertise ROTATION, single input/stream")
    replace_once(video, FORMAT_OLD, FORMAT_NEW, "CheckVideoProcessorFormat: real per-format support")
    replace_once(video, COORD_OLD, COORD_NEW, "BlitStream: rotation in coordMatrix")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
