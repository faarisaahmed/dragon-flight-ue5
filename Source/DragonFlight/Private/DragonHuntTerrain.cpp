#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonRegistry.h"
#include "DragonScatter.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonPerception.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/FileManager.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"

// FHuntTerrain: perception's and the safety rules' view of the world, on the game's own CPU data
// (SYS_Hunters §3.3). Everything is a bilinear lookup: the heightfield (UDragonWorldSubsystem::HeightAt),
// the scatter's forest mask, lakes and the sea. NEVER the pawn's SolidAtM (a 4.8 km multi-trace).

namespace
{
	using EGround = DragonCore::Hunt::Perception::GroundKind;

	/** Sand reaches this high above the sea, and only this close to it (m). */
	constexpr double HuntTerrain_SandMaxM = 3.0;
	constexpr double HuntTerrain_SandReachM = 25.0;
	/** Sea (or the shallows) at or below this height (m); the sea level is 0. */
	constexpr double HuntTerrain_SeaM = 0.3;
	/** Steeper than this (rise/run over 3 m either way) reads as bare rock. */
	constexpr double HuntTerrain_RockSlope = 0.8;
	/** The glitter lane: within this of the sun's bearing from the dragon (rad), sun 1..30 degrees up. */
	constexpr double HuntTerrain_GlitterHalfRad = 0.14;
}

void FHuntTerrain::Bind(UWorld* World)
{
	WS = nullptr;
	Forest = nullptr;
	if (!World) return;
	if (UGameInstance* GI = World->GetGameInstance())
	{
		UDragonWorldSubsystem* W = GI->GetSubsystem<UDragonWorldSubsystem>();
		if (W && !W->IsLoaded()) W->Load();
		WS = W;
		if (W) WorldSizeM = W->GetTerrainSize() / DragonUnits::M;
	}
	// The scatter actor is the forest's owner (kept for its world and for M3's rock cover); the mask
	// itself is read once here, because ADragonScatter::ForestAt reloads its PNGs on every call.
	if (const UDragonRegistry* Reg = UDragonRegistry::Get(World))
	{
		const TArray<ADragonScatter*> All = Reg->GetScatters();
		if (All.Num() > 0) Forest = All[0];
	}
	if (!Forest.IsValid())
		if (TActorIterator<ADragonScatter> It(World); It) Forest = *It;
	if (MaskRes == 0) LoadForestMask();
	if (!bRiversBuilt) BuildRivers();
}

namespace
{
	constexpr double HuntTerrain_RiverCellM = 64.0;
	int64 HuntTerrain_CellKey(int32 CX, int32 CY) { return ((int64)CX << 32) ^ (int64)(uint32)CY; }
}

void FHuntTerrain::BuildRivers()
{
	const UDragonWorldSubsystem* W = WS.Get();
	if (!W || !W->IsLoaded()) return;
	bRiversBuilt = true;
	RiverSegs.Reset();
	RiverCells.Reset();
	const double Cm = DragonUnits::M;
	for (const FDragonRiver& Rv : W->GetRivers())
	{
		const int32 NP = Rv.Points.Num();
		if (NP < 2 || Rv.Widths.Num() != NP) continue;
		// The surface as ADragonSea::BuildRivers lays it: each point a hand below the bank to 0.8 m under
		// it, never running uphill (so the stream reads as deep as it is drawn).
		TArray<double> Z;
		Z.SetNum(NP);
		for (int32 i = 0; i < NP; ++i)
		{
			const double G = W->HeightAt(Rv.Points[i].X, Rv.Points[i].Y);
			Z[i] = FMath::Clamp(Rv.Points[i].Z, G - 80.0, G + 25.0);
			if (i > 0) Z[i] = FMath::Min(Z[i], Z[i - 1]);
		}
		for (int32 i = 0; i + 1 < NP; ++i)
		{
			FRiverSeg S;
			S.A = FVector2D(Rv.Points[i].X, Rv.Points[i].Y) / Cm;
			S.B = FVector2D(Rv.Points[i + 1].X, Rv.Points[i + 1].Y) / Cm;
			// The drawn ribbon is a little wider than the channel: take the wider end, plus a metre.
			S.HalfW = 0.5 * FMath::Max(Rv.Widths[i], Rv.Widths[i + 1]) / Cm + 1.0;
			S.ZA = Z[i] / Cm;
			S.ZB = Z[i + 1] / Cm;
			const int32 Idx = RiverSegs.Add(S);
			const FVector2D Lo(FMath::Min(S.A.X, S.B.X) - S.HalfW, FMath::Min(S.A.Y, S.B.Y) - S.HalfW);
			const FVector2D Hi(FMath::Max(S.A.X, S.B.X) + S.HalfW, FMath::Max(S.A.Y, S.B.Y) + S.HalfW);
			for (int32 CX = FMath::FloorToInt(Lo.X / HuntTerrain_RiverCellM); CX <= FMath::FloorToInt(Hi.X / HuntTerrain_RiverCellM); ++CX)
				for (int32 CY = FMath::FloorToInt(Lo.Y / HuntTerrain_RiverCellM); CY <= FMath::FloorToInt(Hi.Y / HuntTerrain_RiverCellM); ++CY)
					RiverCells.FindOrAdd(HuntTerrain_CellKey(CX, CY)).Add(Idx);
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] terrain: %d river segments in %d cells"), RiverSegs.Num(), RiverCells.Num());
}

double FHuntTerrain::RiverDepthAt(double X, double Y, double GroundM) const
{
	const TArray<int32>* Cell = RiverCells.Find(HuntTerrain_CellKey(FMath::FloorToInt(X / HuntTerrain_RiverCellM), FMath::FloorToInt(Y / HuntTerrain_RiverCellM)));
	if (!Cell) return 0.0;
	const FVector2D P(X, Y);
	double Best = 0.0;
	for (const int32 Idx : *Cell)
	{
		const FRiverSeg& S = RiverSegs[Idx];
		const FVector2D Ab = S.B - S.A;
		const double L2 = Ab.SizeSquared();
		const double T = L2 > 1e-9 ? FMath::Clamp(FVector2D::DotProduct(P - S.A, Ab) / L2, 0.0, 1.0) : 0.0;
		if (FVector2D::DistSquared(P, S.A + Ab * T) > S.HalfW * S.HalfW) continue;
		Best = FMath::Max(Best, FMath::Lerp(S.ZA, S.ZB, T) - GroundM);
	}
	return Best;
}

void FHuntTerrain::AddFord(const FVector& AtM, float RadiusM, float DepthM)
{
	FFord F;
	F.C = FVector2D(AtM.X, AtM.Y);
	F.R = FMath::Max(1.f, RadiusM);
	F.Depth = FMath::Max(0.f, DepthM);
	Fords.Add(F);
}

bool FHuntTerrain::LoadForestMask()
{
	// The same file and the same bilinear lookup as ADragonScatter::SampleMask's R (forest) channel.
	const FString Dir = UDragonWorldSubsystem::DataDir();
	TArray<FString> Found;
	IFileManager::Get().FindFiles(Found, *(Dir / TEXT("Masks_*.png")), true, false);
	Found.RemoveAll([](const FString& F) { return F.Contains(TEXT("_web")); });
	if (Found.Num() == 0)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] terrain: no Masks_*.png in %s: no forest cover for perception"), *Dir);
		return false;
	}
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *(Dir / Found[0])))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] terrain: could not read %s"), *Found[0]);
		return false;
	}
	IImageWrapperModule& IW = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
	const TSharedPtr<IImageWrapper> Img = IW.CreateImageWrapper(EImageFormat::PNG);
	TArray<uint8> Raw;
	if (!Img.IsValid() || !Img->SetCompressed(Bytes.GetData(), Bytes.Num()) || !Img->GetRaw(ERGBFormat::RGBA, 8, Raw))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] terrain: %s is not a readable PNG"), *Found[0]);
		return false;
	}
	const int32 N = (int32)Img->GetWidth();
	if (N < 2 || (int32)Img->GetHeight() != N || Raw.Num() < N * N * 4) return false;
	ForestMask.SetNumUninitialized(N * N);
	for (int32 i = 0; i < N * N; ++i) ForestMask[i] = Raw[i * 4];
	MaskRes = N;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] terrain: forest mask %d px (%s)"), N, *Found[0]);
	return true;
}

double FHuntTerrain::MaskForest(double X, double Y) const
{
	if (MaskRes < 2) return 0.0;
	const double U = (X / WorldSizeM + 0.5) * MaskRes - 0.5;
	const double V = (Y / WorldSizeM + 0.5) * MaskRes - 0.5;
	const int32 X0 = FMath::Clamp((int32)FMath::FloorToDouble(U), 0, MaskRes - 2);
	const int32 Y0 = FMath::Clamp((int32)FMath::FloorToDouble(V), 0, MaskRes - 2);
	const double TX = FMath::Clamp(U - X0, 0.0, 1.0), TY = FMath::Clamp(V - Y0, 0.0, 1.0);
	auto P = [this](int32 PX, int32 PY) { return ForestMask[PY * MaskRes + PX] / 255.0; };
	return FMath::Lerp(FMath::Lerp(P(X0, Y0), P(X0 + 1, Y0), TX), FMath::Lerp(P(X0, Y0 + 1), P(X0 + 1, Y0 + 1), TX), TY);
}

double FHuntTerrain::HeightAt(double X, double Y) const
{
	const UDragonWorldSubsystem* W = WS.Get();
	return W ? W->HeightAt(X * DragonUnits::M, Y * DragonUnits::M) / DragonUnits::M : 0.0;
}

double FHuntTerrain::ForestAt(double X, double Y) const
{
	// The mask's cover thinned by the camp clearings, as the scatter plants it (IMPL_M2 §10 S).
	const double C = MaskForest(X, Y);
	double F = C > 0.0 ? C * ClearingFactor(X, Y) : 0.0;
	// M6a: Lundr's lanes are cut (no trunks, no canopy), and bracken there and in its patches is low cover.
	if (LaneSegs.Num() || BrackenPatches.Num())
	{
		if (F > 0.0) F *= LaneFactor(X, Y);
		F = FMath::Max(F, 0.6 * (double)BrackenCover(X, Y));
	}
	return F;
}

void FHuntTerrain::AddLane(const TArray<FVector2D>& PtsM, float HalfW)
{
	for (int32 i = 0; i + 1 < PtsM.Num(); ++i) LaneSegs.Add({ PtsM[i], PtsM[i + 1], HalfW });
}

void FHuntTerrain::AddBracken(const FVector2D& CentreM, float RadiusM)
{
	BrackenPatches.Add(FVector3f((float)CentreM.X, (float)CentreM.Y, RadiusM));
}

float FHuntTerrain::LaneFactor(double X, double Y) const
{
	float F = 1.f;
	const FVector2D P(X, Y);
	for (const FLaneSeg& S : LaneSegs)
	{
		const FVector2D AB = S.B - S.A;
		const double T = FMath::Clamp(FVector2D::DotProduct(P - S.A, AB) / FMath::Max(AB.SizeSquared(), 1e-6), 0.0, 1.0);
		const double D = FVector2D::Distance(S.A + AB * T, P);
		F = FMath::Min(F, (float)FMath::SmoothStep((double)S.HalfW, S.HalfW * 1.6, D));
	}
	return F;
}

float FHuntTerrain::BrackenCover(double X, double Y) const
{
	float B = 0.f;
	for (const FVector3f& P : BrackenPatches)
	{
		const double D = FVector2D::Distance(FVector2D(P.X, P.Y), FVector2D(X, Y));
		if (D < P.Z) B = FMath::Max(B, (float)FMath::Clamp(1.4 * (1.0 - D / P.Z), 0.0, 1.0));
	}
	for (const FLaneSeg& S : LaneSegs)
	{
		const FVector2D AB = S.B - S.A, Pt(X, Y);
		const double T = FMath::Clamp(FVector2D::DotProduct(Pt - S.A, AB) / FMath::Max(AB.SizeSquared(), 1e-6), 0.0, 1.0);
		const double D = FVector2D::Distance(S.A + AB * T, Pt);
		if (D < S.HalfW * 1.8 && D > S.HalfW * 0.55) B = FMath::Max(B, 0.7f);
	}
	return B;
}

DragonCore::Hunt::Perception::GroundKind FHuntTerrain::GroundAt(double X, double Y) const
{
	const UDragonWorldSubsystem* W = WS.Get();
	const double H = HeightAt(X, Y);
	if (H <= HuntTerrain_SeaM)
	{
		// The sea, or the glitter lane: the sea in the low sun's direction from him (the eye ray passes
		// him, so the bearing from the dragon to the point is the observer's view of it).
		if (bGlitter)
		{
			const double Az = FMath::Atan2(Y - GlitterFromM.Y, X - GlitterFromM.X);
			if (FMath::Abs(DragonCore::Hunt::WrapAngle(Az - GlitterAzRad)) < HuntTerrain_GlitterHalfRad) return EGround::SeaGlitter;
		}
		return EGround::Sea;
	}
	if (W && W->IsInLake(X * DragonUnits::M, Y * DragonUnits::M, H * DragonUnits::M)) return EGround::Sea;
	if (W && H * DragonUnits::M > W->SnowLineAt(X * DragonUnits::M, Y * DragonUnits::M)) return EGround::Snow;
	if (ForestAt(X, Y) > 0.5) return EGround::Forest;
	if (H < HuntTerrain_SandMaxM)
	{
		const double R = HuntTerrain_SandReachM;
		if (HeightAt(X + R, Y) <= 0.0 || HeightAt(X - R, Y) <= 0.0 || HeightAt(X, Y + R) <= 0.0 || HeightAt(X, Y - R) <= 0.0) return EGround::Sand;
	}
	const double Sx = (HeightAt(X + 3.0, Y) - HeightAt(X - 3.0, Y)) / 6.0;
	const double Sy = (HeightAt(X, Y + 3.0) - HeightAt(X, Y - 3.0)) / 6.0;
	if (FMath::Sqrt(Sx * Sx + Sy * Sy) > HuntTerrain_RockSlope) return EGround::Rock;
	return EGround::Grass;
}

double FHuntTerrain::DepthAt(double X, double Y) const
{
	const UDragonWorldSubsystem* W = WS.Get();
	const double H = HeightAt(X, Y);
	double Depth = H < 0.0 ? -H : 0.0;   // the sea (level 0)
	if (W)
	{
		const double LakeCm = W->LakeLevelAt(X * DragonUnits::M, Y * DragonUnits::M);
		if (LakeCm > -1e8) Depth = FMath::Max(Depth, LakeCm / DragonUnits::M - H);
	}
	// The rivers (not in the heightfield's water), and the roads' fords (the cart's water, tapering out
	// over the last 2 m of the ford's reach).
	if (RiverSegs.Num() > 0) Depth = FMath::Max(Depth, RiverDepthAt(X, Y, H));
	for (const FFord& F : Fords)
	{
		const double D = FVector2D::Distance(F.C, FVector2D(X, Y));
		if (D < F.R) Depth = FMath::Max(Depth, F.Depth * FMath::Clamp((F.R - D) / 2.0, 0.0, 1.0));
	}
	return FMath::Max(0.0, Depth);
}

void FHuntTerrain::AddClearing(const FVector& CentreM, float InnerM, float OuterM)
{
	FClearing C;
	C.C = FVector2D(CentreM.X, CentreM.Y);
	C.In = InnerM;
	C.Out = FMath::Max(OuterM, InnerM + 1.f);
	Clearings.Add(C);
	// The scatter plants by the same clearing (integrator edit S), so trees and perception agree.
	ADragonScatter::AddClearing(C.C, C.In, C.Out, /*bFelledRing*/ true);
}

float FHuntTerrain::ClearingFactor(double X, double Y) const
{
	float F = 1.f;
	for (const FClearing& C : Clearings)
	{
		const double D = FVector2D::Distance(FVector2D(X, Y), C.C);
		if (D >= C.Out) continue;
		const float T = FMath::Clamp((float)((D - C.In) / (C.Out - C.In)), 0.f, 1.f);
		F = FMath::Min(F, T * T * (3.f - 2.f * T));
	}
	return F;
}
