#include "DragonSketch.h"
#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "Engine/Texture2D.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "UnrealClient.h"
#include "UObject/StrongObjectPtr.h"

namespace
{
	TMap<FName, TStrongObjectPtr<UTexture2D>>& Cache()
	{
		static TMap<FName, TStrongObjectPtr<UTexture2D>> C;
		return C;
	}

	bool Decode(const FString& Path, TArray64<uint8>& OutBGRA, int32& OutW, int32& OutH)
	{
		TArray<uint8> Bytes;
		if (!FPaths::FileExists(Path) || !FFileHelper::LoadFileToArray(Bytes, *Path) || Bytes.Num() < 8) return false;
		IImageWrapperModule& IW = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
		const EImageFormat Format = IW.DetectImageFormat(Bytes.GetData(), Bytes.Num());
		if (Format != EImageFormat::PNG && Format != EImageFormat::JPEG) return false;
		TSharedPtr<IImageWrapper> Wrapper = IW.CreateImageWrapper(Format);
		if (!Wrapper.IsValid() || !Wrapper->SetCompressed(Bytes.GetData(), Bytes.Num())) return false;
		if (!Wrapper->GetRaw(ERGBFormat::BGRA, 8, OutBGRA)) return false;
		OutW = (int32)Wrapper->GetWidth();
		OutH = (int32)Wrapper->GetHeight();
		return OutW > 0 && OutH > 0 && OutBGRA.Num() == (int64)OutW * OutH * 4;
	}
}

FString DragonSketch::PathFor(const UObject* WorldContext, FName Id)
{
	const UDragonGameInstance* GI = UDragonGameInstance::Get(WorldContext);
	const int32 Saga = GI ? GI->GetActiveSaga() : 0;
	return FPaths::ProjectSavedDir() / TEXT("Sketches") / FString::Printf(TEXT("saga%d"), Saga) / (Id.ToString() + TEXT(".png"));
}

void DragonSketch::Capture(const UObject* WorldContext, FName Id)
{
	if (UDragonGameInstance::IsUnattendedRun()) return;
	const FString Path = PathFor(WorldContext, Id);
	Cache().Remove(Id);
	FScreenshotRequest::RequestScreenshot(Path, false, false);
	UE_LOG(LogDragon, Display, TEXT("[Sketch] %s -> %s"), *Id.ToString(), *Path);
}

void DragonSketch::InkFilter(const TArray64<uint8>& In, int32 W, int32 H, TArray64<uint8>& Out, int32 OW, int32 OH)
{
	// 1) luminance at the output size (box-sampled), 2) Sobel edges -> ink lines, 3) a wash for the shadows,
	// 4) on vellum (the page's own colour, DragonUIStyle Parchment 233,220,192), ink iron-gall brown-black.
	TArray<float> L;
	L.SetNumZeroed(OW * OH);
	for (int32 y = 0; y < OH; ++y)
		for (int32 x = 0; x < OW; ++x)
		{
			const int32 x0 = (int32)((int64)x * W / OW), x1 = FMath::Max(x0 + 1, (int32)((int64)(x + 1) * W / OW));
			const int32 y0 = (int32)((int64)y * H / OH), y1 = FMath::Max(y0 + 1, (int32)((int64)(y + 1) * H / OH));
			double S = 0.0;
			int32 N = 0;
			for (int32 j = y0; j < y1 && j < H; j += FMath::Max(1, (y1 - y0) / 3))
				for (int32 i = x0; i < x1 && i < W; i += FMath::Max(1, (x1 - x0) / 3))
				{
					const uint8* P = &In[((int64)j * W + i) * 4];
					S += (0.0722 * P[0] + 0.7152 * P[1] + 0.2126 * P[2]) / 255.0;
					++N;
				}
			L[y * OW + x] = N ? (float)(S / N) : 0.f;
		}
	auto At = [&](int32 x, int32 y) { return L[FMath::Clamp(y, 0, OH - 1) * OW + FMath::Clamp(x, 0, OW - 1)]; };
	Out.SetNumUninitialized((int64)OW * OH * 4);
	for (int32 y = 0; y < OH; ++y)
		for (int32 x = 0; x < OW; ++x)
		{
			const float Gx = -At(x - 1, y - 1) - 2.f * At(x - 1, y) - At(x - 1, y + 1) + At(x + 1, y - 1) + 2.f * At(x + 1, y) + At(x + 1, y + 1);
			const float Gy = -At(x - 1, y - 1) - 2.f * At(x, y - 1) - At(x + 1, y - 1) + At(x - 1, y + 1) + 2.f * At(x, y + 1) + At(x + 1, y + 1);
			const float Edge = FMath::SmoothStep(0.10f, 0.45f, FMath::Sqrt(Gx * Gx + Gy * Gy));
			const float Shade = FMath::SmoothStep(0.55f, 0.08f, L[y * OW + x]);
			// diagonal hatching in the dark: every fourth diagonal carries the wash
			const float Hatch = ((x + y) % 4 == 0) ? Shade * 0.55f : Shade * 0.18f;
			const float Ink = FMath::Clamp(Edge * 0.95f + Hatch, 0.f, 1.f);
			const FLinearColor Vellum(233 / 255.f, 220 / 255.f, 192 / 255.f), InkC(42 / 255.f, 30 / 255.f, 22 / 255.f);
			const FLinearColor C = FMath::Lerp(Vellum, InkC, Ink);
			uint8* O = &Out[((int64)y * OW + x) * 4];
			O[0] = (uint8)FMath::RoundToInt(C.B * 255.f);
			O[1] = (uint8)FMath::RoundToInt(C.G * 255.f);
			O[2] = (uint8)FMath::RoundToInt(C.R * 255.f);
			O[3] = 255;
		}
}

UTexture2D* DragonSketch::InkTexture(const UObject* WorldContext, FName Id)
{
	if (TStrongObjectPtr<UTexture2D>* Have = Cache().Find(Id)) return Have->Get();
	TArray64<uint8> Raw;
	int32 W = 0, H = 0;
	if (!Decode(PathFor(WorldContext, Id), Raw, W, H)) return nullptr;
	constexpr int32 OW = 480, OH = 270;
	TArray64<uint8> Ink;
	InkFilter(Raw, W, H, Ink, OW, OH);
	UTexture2D* T = UTexture2D::CreateTransient(OW, OH, PF_B8G8R8A8);
	if (!T) return nullptr;
	void* Mip = T->GetPlatformData()->Mips[0].BulkData.Lock(LOCK_READ_WRITE);
	FMemory::Memcpy(Mip, Ink.GetData(), Ink.Num());
	T->GetPlatformData()->Mips[0].BulkData.Unlock();
	T->SRGB = true;
	T->UpdateResource();
	Cache().Add(Id, TStrongObjectPtr<UTexture2D>(T));
	return T;
}
