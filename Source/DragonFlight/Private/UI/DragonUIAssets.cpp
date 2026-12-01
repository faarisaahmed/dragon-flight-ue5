#include "UI/DragonUIAssets.h"
#include "DragonFlight.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "ImageUtils.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "TextureResource.h"
#include "UObject/Package.h"
#include "UObject/UObjectGlobals.h"

// The UI's textures (SYS_UI §14.2). Loose PNGs are decoded here and given a CPU-built mip chain:
// a runtime import has none, and the atlases are drawn at a quarter of their size or less (a 64 px
// glyph in a 19 px prompt), where a single mip shimmers. The relief chart keeps the plain import
// ADragonHUD has always used, so the chart page looks as it did.

namespace
{
	/** The one live instance: the painter asks for it from inside OnPaint, where a world lookup per call would add up. */
	TWeakObjectPtr<UDragonUIAssets> GAssets;

	struct FTexInfo
	{
		const TCHAR* File;
		const TCHAR* Cooked;    // /Game/UI/T_<Name>
		bool bMips;
	};

	const FTexInfo GTexInfo[(int32)EDragonTex::Count] =
	{
		{ TEXT("Knot.png"), TEXT("T_Knot"), true },
		{ TEXT("KnotDraw.png"), TEXT("T_KnotDraw"), true },
		{ TEXT("Rule.png"), TEXT("T_Rule"), true },
		{ TEXT("Corner.png"), TEXT("T_Corner"), true },
		{ TEXT("Ring.png"), TEXT("T_Ring"), true },
		{ TEXT("Map_4096.jpg"), TEXT("T_Map"), false },
		{ TEXT("Glyphs.png"), TEXT("T_Glyphs"), true },
		{ TEXT("Icons.png"), TEXT("T_Icons"), true },
		{ TEXT("RopeEdge.png"), TEXT("T_RopeEdge"), true },
		{ TEXT("Keyhole.png"), TEXT("T_Keyhole"), true },
		{ TEXT("Beast.png"), TEXT("T_Beast"), true },
		{ TEXT("Map_Ink_4096.jpg"), TEXT("T_MapInk"), false },
		{ TEXT("Map_Charcoal_2048.jpg"), TEXT("T_MapCharcoal"), false },
		{ TEXT("Map_Blank_1024.png"), TEXT("T_MapBlank"), false },
		{ TEXT("ChartIcons.png"), TEXT("T_ChartIcons"), true },
	};

	FString UiDir()
	{
		return FPaths::ProjectContentDir() / TEXT("UI");
	}

	/** PNG or JPEG bytes -> BGRA8. False (logged by the caller) when the bytes are not an image we know. */
	bool DecodeBGRA(const TArray<uint8>& Bytes, TArray64<uint8>& OutBGRA, int32& OutW, int32& OutH)
	{
		if (Bytes.Num() < 8) return false;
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

	/** One 2x2 box step (odd sizes clamp the last row/column). RGB is white under transparency in our art, so a plain average never darkens edges. */
	void Downsample(const TArray64<uint8>& Src, int32 W, int32 H, TArray64<uint8>& Dst, int32& OutW, int32& OutH)
	{
		OutW = FMath::Max(1, W / 2);
		OutH = FMath::Max(1, H / 2);
		Dst.SetNumUninitialized((int64)OutW * OutH * 4);
		for (int32 Y = 0; Y < OutH; ++Y)
		{
			const int32 Y0 = FMath::Min(Y * 2, H - 1), Y1 = FMath::Min(Y * 2 + 1, H - 1);
			for (int32 X = 0; X < OutW; ++X)
			{
				const int32 X0 = FMath::Min(X * 2, W - 1), X1 = FMath::Min(X * 2 + 1, W - 1);
				const uint8* A = &Src[((int64)Y0 * W + X0) * 4];
				const uint8* B = &Src[((int64)Y0 * W + X1) * 4];
				const uint8* C = &Src[((int64)Y1 * W + X0) * 4];
				const uint8* D = &Src[((int64)Y1 * W + X1) * 4];
				uint8* O = &Dst[((int64)Y * OutW + X) * 4];
				for (int32 Ch = 0; Ch < 4; ++Ch)
				{
					O[Ch] = (uint8)(((uint32)A[Ch] + B[Ch] + C[Ch] + D[Ch] + 2) / 4);
				}
			}
		}
	}

	/** A transient texture from BGRA8 pixels, with a full mip chain when asked. */
	UTexture2D* MakeTexture(const TArray64<uint8>& BGRA, int32 W, int32 H, bool bMips, const FString& Name)
	{
		UTexture2D* T = UTexture2D::CreateTransient(W, H, PF_B8G8R8A8, MakeUniqueObjectName(GetTransientPackage(), UTexture2D::StaticClass(), FName(*Name)));
		if (!T) return nullptr;
		FTexturePlatformData* PD = T->GetPlatformData();
		if (!PD || PD->Mips.Num() == 0) return nullptr;
		{
			FTexture2DMipMap& Mip0 = PD->Mips[0];
			void* Dst = Mip0.BulkData.Lock(LOCK_READ_WRITE);
			FMemory::Memcpy(Dst, BGRA.GetData(), BGRA.Num());
			Mip0.BulkData.Unlock();
		}
		if (bMips)
		{
			TArray64<uint8> Level = BGRA, Next;
			int32 LW = W, LH = H;
			while (LW > 1 || LH > 1)
			{
				int32 NW = 0, NH = 0;
				Downsample(Level, LW, LH, Next, NW, NH);
				FTexture2DMipMap* Mip = new FTexture2DMipMap(NW, NH, 1);
				PD->Mips.Add(Mip);
				Mip->BulkData.Lock(LOCK_READ_WRITE);
				void* Dst = Mip->BulkData.Realloc(Next.Num());
				FMemory::Memcpy(Dst, Next.GetData(), Next.Num());
				Mip->BulkData.Unlock();
				Swap(Level, Next);
				LW = NW;
				LH = NH;
			}
		}
		T->SRGB = true;
		T->Filter = bMips ? TF_Trilinear : TF_Bilinear;
		T->LODGroup = TEXTUREGROUP_UI;
		T->NeverStream = true;
		T->AddressX = TA_Clamp;
		T->AddressY = TA_Clamp;
		T->UpdateResource();
		return T;
	}

	void FillBrush(FSlateBrush& B, UTexture2D* Tex)
	{
		B = FSlateBrush();
		if (!Tex)
		{
			B.DrawAs = ESlateBrushDrawType::NoDrawType;
			return;
		}
		B.DrawAs = ESlateBrushDrawType::Image;
		B.Tiling = ESlateBrushTileType::NoTile;
		B.SetResourceObject(Tex);
		B.ImageSize = FVector2D(Tex->GetSizeX(), Tex->GetSizeY());
		B.TintColor = FSlateColor(FLinearColor::White);
	}

	double ReadNumber(const TSharedPtr<FJsonValue>& V, double Default)
	{
		double D = Default;
		return (V.IsValid() && V->TryGetNumber(D)) ? D : Default;
	}
}

UDragonUIAssets* UDragonUIAssets::Get(const UObject* WorldContext)
{
	if (UDragonUIAssets* A = GAssets.Get()) return A;
	// Before Initialize ran (or after a game instance was replaced): find it the long way.
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	if (!GI && GEngine && GEngine->GameViewport) GI = GEngine->GameViewport->GetGameInstance();
	if (!GI && GEngine)
	{
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if (Ctx.OwningGameInstance && (Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE))
			{
				GI = Ctx.OwningGameInstance;
				break;
			}
		}
	}
	return GI ? GI->GetSubsystem<UDragonUIAssets>() : nullptr;
}

void UDragonUIAssets::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	GAssets = this;
	Textures.SetNum((int32)EDragonTex::Count);
	Brushes.SetNum((int32)EDragonTex::Count);
	Tried.Init(false, (int32)EDragonTex::Count);
	EmptyBrush = FSlateBrush();
	EmptyBrush.DrawAs = ESlateBrushDrawType::NoDrawType;
	for (FSlateBrush& B : Brushes) FillBrush(B, nullptr);
	// Loaded now, not on first paint: the MoviePlayer boot screen is built right after
	// UDragonGameInstance::Init and copies these brushes on the game thread.
	EnsureLoaded();
}

void UDragonUIAssets::Deinitialize()
{
	if (GAssets.Get() == this) GAssets.Reset();
	// Brushes hold raw resource pointers; clear them before the textures can go.
	for (FSlateBrush& B : Brushes) FillBrush(B, nullptr);
	LooseBrushes.Reset();
	ThumbBrushes.Reset();
	Textures.Reset();
	Loose.Reset();
	Thumbs.Reset();
	Super::Deinitialize();
}

FString UDragonUIAssets::FileFor(EDragonTex Tex)
{
	const int32 I = (int32)Tex;
	return (I >= 0 && I < (int32)EDragonTex::Count) ? UiDir() / GTexInfo[I].File : FString();
}

void UDragonUIAssets::EnsureLoaded()
{
	if (!FApp::CanEverRender()) return;     // commandlets, -nullrhi: nothing to draw with
	const double T0 = FPlatformTime::Seconds();
	int32 Loaded = 0;
	for (int32 I = 0; I < (int32)EDragonTex::Count; ++I)
	{
		if (Tried.IsValidIndex(I) && Tried[I]) continue;
		if (LoadOne((EDragonTex)I)) ++Loaded;
	}
	if (GlyphCells.Num() == 0) LoadAtlas(UiDir() / TEXT("Glyphs.json"), GlyphCells, TextureSize(EDragonTex::Glyphs));
	if (IconCells.Num() == 0) LoadAtlas(UiDir() / TEXT("Icons.json"), IconCells, TextureSize(EDragonTex::Icons));
	if (ChartIconCells.Num() == 0) LoadAtlas(UiDir() / TEXT("ChartIcons.json"), ChartIconCells, TextureSize(EDragonTex::ChartIcons));
	if (Loaded > 0)
	{
		UE_LOG(LogDragon, Log, TEXT("[UI] assets: %d textures, %d glyphs, %d icons in %.1f ms"),
			Loaded, GlyphCells.Num(), IconCells.Num(), (FPlatformTime::Seconds() - T0) * 1000.0);
	}
}

UTexture2D* UDragonUIAssets::LoadOne(EDragonTex Tex)
{
	const int32 I = (int32)Tex;
	if (I < 0 || I >= (int32)EDragonTex::Count) return nullptr;
	Tried[I] = true;
	const FTexInfo& Info = GTexInfo[I];
	UTexture2D* T = nullptr;

	// 1. a cooked asset, once the builder imports the UI art (BuildArchipelago -UiOnly, later)
	const FString Package = FString(TEXT("/Game/UI/")) + Info.Cooked;
	if (FPackageName::DoesPackageExist(Package))
	{
		T = Cast<UTexture2D>(StaticLoadObject(UTexture2D::StaticClass(), nullptr, *(Package + TEXT(".") + Info.Cooked)));
	}

	// 2. the loose file (Content/UI is staged NonUFS and synced to the mini)
	if (!T)
	{
		const FString Path = UiDir() / Info.File;
		TArray<uint8> Bytes;
		if (!IFileManager::Get().FileExists(*Path) || !FFileHelper::LoadFileToArray(Bytes, *Path))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] assets: %s missing; it draws nothing (Tools/WorldBake/ui_art_m1c.py makes it)"), *Path);
		}
		else if (Info.bMips && !FParse::Param(FCommandLine::Get(), TEXT("UiNoMips")))
		{
			// -UiNoMips: the engine's plain import for everything (a fallback if CPU-built mips misbehave on a GPU)
			TArray64<uint8> BGRA;
			int32 W = 0, H = 0;
			if (DecodeBGRA(Bytes, BGRA, W, H)) T = MakeTexture(BGRA, W, H, true, FString(TEXT("UI_")) + Info.Cooked);
			else UE_LOG(LogDragon, Warning, TEXT("[UI] assets: %s is not a PNG/JPEG we can read"), *Path);
		}
		if (!T && Bytes.Num() > 0)
		{
			// The relief chart (and anything the decoder refused): the engine's own import, as ADragonHUD did.
			T = FImageUtils::ImportFileAsTexture2D(Path);
			if (T)
			{
				T->Filter = TF_Trilinear;
				T->LODGroup = TEXTUREGROUP_UI;
				T->SRGB = true;
				T->UpdateResource();
			}
		}
	}
	Textures[I] = T;
	FillBrush(Brushes[I], T);
	return T;
}

UTexture2D* UDragonUIAssets::Texture(EDragonTex Tex)
{
	const int32 I = (int32)Tex;
	if (I < 0 || I >= (int32)EDragonTex::Count || !Textures.IsValidIndex(I)) return nullptr;
	if (!Tried[I]) LoadOne(Tex);
	return Textures[I];
}

const FSlateBrush* UDragonUIAssets::Brush(EDragonTex Tex)
{
	const int32 I = (int32)Tex;
	if (I < 0 || I >= (int32)EDragonTex::Count || !Brushes.IsValidIndex(I)) return &EmptyBrush;
	if (!Tried[I]) LoadOne(Tex);
	return &Brushes[I];
}

FVector2f UDragonUIAssets::TextureSize(EDragonTex Tex)
{
	const UTexture2D* T = Texture(Tex);
	return T ? FVector2f((float)T->GetSizeX(), (float)T->GetSizeY()) : FVector2f(0.f, 0.f);
}

bool UDragonUIAssets::LoadAtlas(const FString& JsonFile, TMap<FName, FDragonAtlasCell>& Out, FVector2f AtlasSize) const
{
	Out.Reset();
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *JsonFile))
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] assets: %s missing; glyphs fall back to keycap text"), *JsonFile);
		return false;
	}
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] assets: %s is not valid JSON"), *JsonFile);
		return false;
	}
	const double Cell = Root->HasField(TEXT("cell")) ? Root->GetNumberField(TEXT("cell")) : 64.0;
	// UVs come from the size the table was written for, so a cooked copy at another resolution still lines up.
	FVector2f Size = AtlasSize;
	const TArray<TSharedPtr<FJsonValue>>* SizeArr = nullptr;
	if (Root->TryGetArrayField(TEXT("size"), SizeArr) && SizeArr->Num() == 2)
	{
		const FVector2f JsonSize((float)ReadNumber((*SizeArr)[0], 0.0), (float)ReadNumber((*SizeArr)[1], 0.0));
		if (AtlasSize.X > 0.f && !JsonSize.Equals(AtlasSize, 0.5f))
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] assets: %s written for %.0fx%.0f, texture is %.0fx%.0f (UVs follow the table)"),
				*FPaths::GetCleanFilename(JsonFile), JsonSize.X, JsonSize.Y, AtlasSize.X, AtlasSize.Y);
		}
		if (JsonSize.X > 0.f && JsonSize.Y > 0.f) Size = JsonSize;
	}
	if (Size.X <= 0.f || Size.Y <= 0.f || Cell <= 0.0) return false;

	const TSharedPtr<FJsonObject>* Cells = nullptr;
	if (!Root->TryGetObjectField(TEXT("cells"), Cells)) return false;
	const TSharedPtr<FJsonObject>* Labels = nullptr;
	Root->TryGetObjectField(TEXT("labels"), Labels);

	for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Cells)->Values)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!Pair.Value.IsValid() || !Pair.Value->TryGetArray(A) || A->Num() != 4) continue;
		const double Col = ReadNumber((*A)[0], 0.0), Row = ReadNumber((*A)[1], 0.0);
		const double WC = ReadNumber((*A)[2], 1.0), HC = ReadNumber((*A)[3], 1.0);
		FDragonAtlasCell C;
		C.bValid = true;
		C.SizePx = FVector2f((float)(WC * Cell), (float)(HC * Cell));
		C.UV0 = FVector2f((float)(Col * Cell) / Size.X, (float)(Row * Cell) / Size.Y);
		C.UV1 = FVector2f((float)((Col + WC) * Cell) / Size.X, (float)((Row + HC) * Cell) / Size.Y);
		const TArray<TSharedPtr<FJsonValue>>* L = nullptr;
		if (Labels && (*Labels)->TryGetArrayField(Pair.Key, L) && L->Num() == 4)
		{
			// label rects are in the cap's own pixels; the painter wants them as fractions of the cap
			C.LabelUV0 = FVector2f((float)ReadNumber((*L)[0], 0.0) / C.SizePx.X, (float)ReadNumber((*L)[1], 0.0) / C.SizePx.Y);
			C.LabelUV1 = FVector2f((float)ReadNumber((*L)[2], C.SizePx.X) / C.SizePx.X, (float)ReadNumber((*L)[3], C.SizePx.Y) / C.SizePx.Y);
		}
		Out.Add(FName(*Pair.Key), C);
	}
	return Out.Num() > 0;
}

bool UDragonUIAssets::Glyph(FName Name, FDragonAtlasCell& Out) const
{
	if (const FDragonAtlasCell* C = GlyphCells.Find(Name))
	{
		Out = *C;
		return Textures.IsValidIndex((int32)EDragonTex::Glyphs) && Textures[(int32)EDragonTex::Glyphs] != nullptr;
	}
	return false;
}

const FDragonAtlasCell* UDragonUIAssets::ChartIconCell(FName Name) const
{
	const FDragonAtlasCell* C = ChartIconCells.Find(Name);
	return C && Textures.IsValidIndex((int32)EDragonTex::ChartIcons) && Textures[(int32)EDragonTex::ChartIcons] != nullptr ? C : nullptr;
}

bool UDragonUIAssets::Icon(FName Name, FDragonAtlasCell& Out) const
{
	if (const FDragonAtlasCell* C = IconCells.Find(Name))
	{
		Out = *C;
		return Textures.IsValidIndex((int32)EDragonTex::Icons) && Textures[(int32)EDragonTex::Icons] != nullptr;
	}
	return false;
}

UTexture2D* UDragonUIAssets::LoadLoose(const FString& RelativePath)
{
	if (RelativePath.IsEmpty() || !FApp::CanEverRender()) return nullptr;
	if (const TObjectPtr<UTexture2D>* Found = Loose.Find(RelativePath)) return Found->Get();
	// Remember misses too: a chapter without art is asked for every time its card paints.
	const FString Path = FPaths::IsRelative(RelativePath) ? UiDir() / RelativePath : RelativePath;
	UTexture2D* T = nullptr;
	TArray<uint8> Bytes;
	if (IFileManager::Get().FileExists(*Path) && FFileHelper::LoadFileToArray(Bytes, *Path))
	{
		TArray64<uint8> BGRA;
		int32 W = 0, H = 0;
		if (DecodeBGRA(Bytes, BGRA, W, H)) T = MakeTexture(BGRA, W, H, true, TEXT("UI_Loose"));
	}
	Loose.Add(RelativePath, T);
	return T;
}

const FSlateBrush* UDragonUIAssets::LooseBrush(const FString& RelativePath)
{
	if (const TSharedPtr<FSlateBrush>* Found = LooseBrushes.Find(RelativePath)) return Found->Get();
	TSharedPtr<FSlateBrush> B = MakeShared<FSlateBrush>();
	FillBrush(*B, LoadLoose(RelativePath));
	LooseBrushes.Add(RelativePath, B);
	return B.Get();
}

const FSlateBrush* UDragonUIAssets::ThumbnailBrush(const FString& Key, const TArray<uint8>& Jpeg)
{
	if (const TSharedPtr<FSlateBrush>* Found = ThumbBrushes.Find(Key)) return Found->Get();
	if (Jpeg.Num() == 0 || !FApp::CanEverRender()) return &EmptyBrush;
	// Never evicted: a saga holds at most 13 slots (about 0.5 MB each decoded) and a widget may keep
	// the pointer for as long as the Slots screen lives.
	UTexture2D* T = nullptr;
	TArray64<uint8> BGRA;
	int32 W = 0, H = 0;
	if (DecodeBGRA(Jpeg, BGRA, W, H)) T = MakeTexture(BGRA, W, H, true, TEXT("UI_Thumb"));
	else UE_LOG(LogDragon, Warning, TEXT("[UI] assets: thumbnail %s does not decode"), *Key);
	Thumbs.Add(Key, T);
	TSharedPtr<FSlateBrush> B = MakeShared<FSlateBrush>();
	FillBrush(*B, T);
	ThumbBrushes.Add(Key, B);
	return B.Get();
}
