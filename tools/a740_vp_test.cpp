// a740_vp_test.cpp — D3D11 VideoProcessor rotation smoke test for Adreno740 UMD
// 用法：在平板上运行 a740vptest.exe，观察输出 PASS/FAIL。
// 验证点：
//   1. GetVideoProcessorCaps 是否声明 FEATURE_CAPS_ROTATION (0x40)
//   2. CheckVideoProcessorFormat(NV12) 是否返回 INPUT (0x1)
//   3. VideoProcessorSetStreamRotation(90) + VideoProcessorBlt 后，四角像素
//      是否按顺时针 90° 映射（输入用四象限亮度标记）
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_6.h>
#include <cstdio>
#include <vector>

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")

static const UINT W = 256, H = 256;

static ID3D11Device*        dev = nullptr;
static ID3D11DeviceContext* ctx = nullptr;

static bool initDevice() {
    D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_0;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, &fl, 1, D3D11_SDK_VERSION, &dev, nullptr, &ctx);
    printf("D3D11CreateDevice hr=0x%08lx\n", (unsigned long)hr);
    return SUCCEEDED(hr);
}

static ID3D11Texture2D* makeTex(DXGI_FORMAT fmt, UINT bind) {
    D3D11_TEXTURE2D_DESC d = {};
    d.Width = W; d.Height = H; d.MipLevels = 1; d.ArraySize = 1;
    d.Format = fmt; d.SampleDesc.Count = 1; d.Usage = D3D11_USAGE_DEFAULT;
    d.BindFlags = bind;
    ID3D11Texture2D* t = nullptr;
    HRESULT hr = dev->CreateTexture2D(&d, nullptr, &t);
    printf("CreateTexture2D fmt=%d bind=0x%x hr=0x%08lx\n", (int)fmt, bind, (unsigned long)hr);
    return t;
}

static ID3D11Texture2D* makeStaging(DXGI_FORMAT fmt) {
    D3D11_TEXTURE2D_DESC d = {};
    d.Width = W; d.Height = H; d.MipLevels = 1; d.ArraySize = 1;
    d.Format = fmt; d.SampleDesc.Count = 1; d.Usage = D3D11_USAGE_STAGING;
    d.CPUAccessFlags = D3D11_CPU_ACCESS_READ | D3D11_CPU_ACCESS_WRITE;
    ID3D11Texture2D* t = nullptr;
    HRESULT hr = dev->CreateTexture2D(&d, nullptr, &t);
    printf("CreateStaging fmt=%d hr=0x%08lx\n", (int)fmt, (unsigned long)hr);
    return t;
}

int main() {
    setvbuf(stdout, nullptr, _IONBF, 0);
    if (!initDevice()) return 1;

    ID3D11VideoDevice*  vd = nullptr;
    ID3D11VideoContext* vc = nullptr;
    dev->QueryInterface(__uuidof(ID3D11VideoDevice), (void**)&vd);
    ctx->QueryInterface(__uuidof(ID3D11VideoContext), (void**)&vc);
    if (!vd || !vc) { printf("no ID3D11VideoDevice/Context\n"); return 1; }

    D3D11_VIDEO_PROCESSOR_CONTENT_DESC cd = {};
    cd.InputFrameFormat = D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE;
    cd.InputWidth = W; cd.InputHeight = H;
    cd.OutputWidth = W; cd.OutputHeight = H;
    cd.InputFrameRate.Numerator = 30; cd.InputFrameRate.Denominator = 1;
    cd.OutputFrameRate.Numerator = 30; cd.OutputFrameRate.Denominator = 1;
    cd.Usage = D3D11_VIDEO_USAGE_PLAYBACK_NORMAL;

    ID3D11VideoProcessorEnumerator* en = nullptr;
    HRESULT hr = vd->CreateVideoProcessorEnumerator(&cd, &en);
    printf("CreateVideoProcessorEnumerator hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) return 1;

    UINT nv12Flags = 0;
    hr = en->CheckVideoProcessorFormat(DXGI_FORMAT_NV12, &nv12Flags);
    printf("CheckVideoProcessorFormat(NV12) hr=0x%08lx flags=0x%x (INPUT=0x1 OUTPUT=0x2)\n", (unsigned long)hr, nv12Flags);

    D3D11_VIDEO_PROCESSOR_CAPS caps = {};
    hr = en->GetVideoProcessorCaps(&caps);
    printf("GetVideoProcessorCaps hr=0x%08lx DeviceCaps=0x%x FeatureCaps=0x%x MaxIn=%u MaxStates=%u\n",
        (unsigned long)hr, caps.DeviceCaps, caps.FeatureCaps, caps.MaxInputStreams, caps.MaxStreamStates);
    bool hasRotation = (caps.FeatureCaps & 0x40u) != 0; // D3D11_VIDEO_PROCESSOR_FEATURE_CAPS_ROTATION
    printf("ROTATION advertised: %s\n", hasRotation ? "YES" : "NO");

    ID3D11VideoProcessor* vp = nullptr;
    hr = vd->CreateVideoProcessor(en, 0, &vp);
    printf("CreateVideoProcessor hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) return 1;

    ID3D11Texture2D* inTex = makeTex(DXGI_FORMAT_NV12, D3D11_BIND_RENDER_TARGET);
    ID3D11Texture2D* outTex = makeTex(DXGI_FORMAT_B8G8R8A8_UNORM, D3D11_BIND_RENDER_TARGET);
    ID3D11Texture2D* inStage = makeStaging(DXGI_FORMAT_NV12);
    ID3D11Texture2D* outStage = makeStaging(DXGI_FORMAT_B8G8R8A8_UNORM);

    // 四象限亮度标记 (BT.709 limited range 值)
    D3D11_MAPPED_SUBRESOURCE m = {};
    ctx->Map(inStage, 0, D3D11_MAP_WRITE, 0, &m);
    BYTE* y = (BYTE*)m.pData;
    for (UINT j = 0; j < H; j++) {
        BYTE* row = y + j * m.RowPitch;
        for (UINT i = 0; i < W; i++) {
            BYTE v = 64; // TL
            if (i >= W / 2 && j < H / 2) v = 128;   // TR
            else if (i < W / 2 && j >= H / 2) v = 192; // BL
            else if (i >= W / 2 && j >= H / 2) v = 235; // BR
            row[i] = v;
        }
    }
    BYTE* uv = y + m.RowPitch * H;
    for (UINT j = 0; j < H / 2; j++) {
        BYTE* row = uv + j * m.RowPitch;
        for (UINT i = 0; i < W / 2; i++) { row[i * 2] = 128; row[i * 2 + 1] = 128; }
    }
    ctx->Unmap(inStage, 0);
    ctx->CopyResource(inTex, inStage);

    D3D11_VIDEO_PROCESSOR_INPUT_VIEW_DESC ivd = {};
    ivd.FourCC = 0;
    ivd.ViewDimension = D3D11_VPIV_DIMENSION_TEXTURE2D;
    ivd.Texture2D.MipSlice = 0;
    ivd.Texture2D.ArraySlice = 0;
    ID3D11VideoProcessorInputView* inView = nullptr;
    hr = vd->CreateVideoProcessorInputView(inTex, en, &ivd, &inView);
    printf("CreateVideoProcessorInputView hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) return 1;

    D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC ovd = {};
    ovd.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2D;
    ovd.Texture2D.MipSlice = 0;
    ID3D11VideoProcessorOutputView* outView = nullptr;
    hr = vd->CreateVideoProcessorOutputView(outTex, en, &ovd, &outView);
    printf("CreateVideoProcessorOutputView hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) return 1;

    vc->VideoProcessorSetStreamFrameFormat(vp, 0, D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE);
    vc->VideoProcessorSetStreamRotation(vp, 0, TRUE, D3D11_VIDEO_PROCESSOR_ROTATION_90);

    D3D11_VIDEO_PROCESSOR_STREAM st = {};
    st.Enable = TRUE;
    st.pInputSurface = inView;
    hr = vc->VideoProcessorBlt(vp, outView, 0, 1, &st);
    printf("VideoProcessorBlt(rot90) hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) return 1;

    ctx->CopyResource(outStage, outTex);
    D3D11_MAPPED_SUBRESOURCE mo = {};
    ctx->Map(outStage, 0, D3D11_MAP_READ, 0, &mo);
    BYTE* o = (BYTE*)mo.pData;
    auto lum = [&](UINT x, UINT y) -> int {
        BYTE* p = o + y * mo.RowPitch + x * 4;
        return (p[2] + p[1] + p[0]) / 3; // BGRA
    };
    int TL = lum(8, 8), TR = lum(W - 9, 8), BL = lum(8, H - 9), BR = lum(W - 9, H - 9);
    printf("rot90 corners: TL=%d TR=%d BL=%d BR=%d\n", TL, TR, BL, BR);
    ctx->Unmap(outStage, 0);

    // 90° 顺时针后：输出 TL=输入 BL(192), TR=输入 TL(64), BL=输入 BR(235), BR=输入 TR(128)
    auto closeTo = [](int a, int b) { return a > b - 25 && a < b + 25; };
    bool ok = closeTo(TL, 192) && closeTo(TR, 64) && closeTo(BL, 235) && closeTo(BR, 128);
    printf("RESULT: %s\n", ok ? "PASS (rotation mapping correct)" : "FAIL (mapping mismatch)");
    return ok ? 0 : 2;
}
