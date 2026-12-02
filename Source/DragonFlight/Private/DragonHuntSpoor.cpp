#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonPawn.h"
#include "DragonScatter.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonPerception.h"
#include "Core/DragonScentCore.h"
#include "Dom/JsonObject.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// Spoor and scent (SYS_Hunters §3.5; IMPL_M6 §3.1). M2 laid a ring the trackers never read; M6a lays his line
// into DragonCore::Hunt::Scent::Trail, which the hounds run (DragonHound.cpp) and sense mode draws (DragonSense):
//   - on his feet (not swimming): a point every 4 m on the ground under him, with that ground's kind (moor,
//     grass, sand, snow, rock: scent x0.25, bracken) and his wetness (x0.4 when Wet > 0.5);
//   - in the water (a burn waded, a lake dived, the sea): nothing, and the run is broken;
//   - in the air: nothing; the take-off and the landing break the run (the hounds lose him where he went up).
// Lundr's bracken lanes and patches (Data/Sites/lundr.json) are read here too: ground cover for a crouched
// dragon (FHuntTerrain::ForestAt) and the bracken ground kind.

namespace
{
	constexpr double HuntSpoor_StepM = DragonCore::Hunt::Scent::LayStepM;
}

void UDragonHuntSubsystem::TickSpoor(float Dt)
{
	const ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn) return;
	(void)Dt;
	namespace Sc = DragonCore::Hunt::Scent;
	const bool bOnFeet = Pawn->IsGrounded() && !Pawn->IsCaptive();
	const FVector Feet = Pawn->GetPosM();
	const FVector OnGround(Feet.X, Feet.Y, Terrain.HeightAt(Feet.X, Feet.Y));
	const double T = GameHoursNow();
	// Whether he was on his feet last frame lives in LastSpoorM.Z (-1e9 while he is off the ground).
	const bool bWasOnFeet = LastSpoorM.Z > -1e8;
	if (bOnFeet != bWasOnFeet)
	{
		if (bOnFeet)
		{
			// The landing: a strong pad where his feet met the ground, starting a new run.
			Scent.Break();
			Scent.Lay(DragonBridge::ToVec3(OnGround), T, Pawn->IsSwimming() ? Sc::Ground::Water : ScentGroundAt(OnGround), Pawn->GetWet01() > 0.5f, Sc::PointKind::Pad);
			LastSpoorM = OnGround;
		}
		else
		{
			Scent.Break();
			LastSpoorM.Z = -1e9;
		}
		return;
	}
	if (!bOnFeet) return;
	if (FVector::Dist2D(OnGround, LastSpoorM) < HuntSpoor_StepM) return;
	const Sc::Ground G = Pawn->IsSwimming() ? Sc::Ground::Water : ScentGroundAt(OnGround);
	Scent.Lay(DragonBridge::ToVec3(OnGround), T, G, Pawn->GetWet01() > 0.5f);
	LastSpoorM = OnGround;
}

float UDragonHuntSubsystem::GetRain01() const
{
	const ADragonSky* Sky = ADragonSky::Get(this);
	return Sky ? FMath::Clamp(Sky->GetWeatherState().Rain, 0.f, 1.f) : 0.f;
}

FVector UDragonHuntSubsystem::GetWindToM(float* OutSpeed) const
{
	const ADragonSky* Sky = ADragonSky::Get(this);
	// ADragonSky::GetWind is the air's velocity in cm/s on UE axes (the direction it blows TO).
	const FVector W = Sky ? Sky->GetWind() / DragonUnits::M : FVector(4.0, 0.0, 0.0);
	const FVector Flat(W.X, W.Y, 0.0);
	if (OutSpeed) *OutSpeed = (float)Flat.Size();
	return Flat.IsNearlyZero() ? FVector(1.0, 0.0, 0.0) : Flat.GetSafeNormal();
}

DragonCore::Hunt::Scent::Ground UDragonHuntSubsystem::ScentGroundAt(const FVector& PosM) const
{
	namespace Sc = DragonCore::Hunt::Scent;
	namespace HP = DragonCore::Hunt::Perception;
	if (Terrain.DepthAt(PosM.X, PosM.Y) > 0.25) return Sc::Ground::Water;
	if (BrackenAt(PosM.X, PosM.Y) > 0.4f) return Sc::Ground::Bracken;
	switch (Terrain.GroundAt(PosM.X, PosM.Y))
	{
	case HP::GroundKind::Snow: return Sc::Ground::Snow;
	case HP::GroundKind::Sand: return Sc::Ground::Sand;
	case HP::GroundKind::Rock: return Sc::Ground::Rock;
	case HP::GroundKind::Sea: case HP::GroundKind::SeaGlitter: return Sc::Ground::Water;
	case HP::GroundKind::Forest: return Sc::Ground::Moor;   // the forest floor holds scent like the moor
	default: return Sc::Ground::Grass;
	}
}

float UDragonHuntSubsystem::BrackenAt(double X, double Y) const
{
	float B = 0.f;
	for (const FBrackenPatch& P : Patches)
	{
		const double D = FVector2D::Distance(P.C, FVector2D(X, Y));
		if (D < P.R) B = FMath::Max(B, (float)FMath::Clamp(1.0 - D / P.R, 0.0, 1.0) * 1.4f);
	}
	for (const FBrackenLane& L : Lanes)
		for (int32 i = 0; i + 1 < L.Pts.Num(); ++i)
		{
			const FVector2D A = L.Pts[i], Bp = L.Pts[i + 1], Pt(X, Y);
			const FVector2D AB = Bp - A;
			const double Tt = FMath::Clamp(FVector2D::DotProduct(Pt - A, AB) / FMath::Max(AB.SizeSquared(), 1e-6), 0.0, 1.0);
			const double D = FVector2D::Distance(A + AB * Tt, Pt);
			// the lane's edges: bracken knee-high along both sides of the cut, the middle trodden
			if (D < L.HalfW * 1.8) B = FMath::Max(B, D > L.HalfW * 0.55 ? 0.7f : 0.25f);
		}
	return FMath::Min(B, 1.f);
}

void UDragonHuntSubsystem::LoadSiteLanes()
{
	// Data/Sites/lundr.json "lanes" (polylines + half width) and "bracken" (patches): the forced wood's cut
	// lanes and the bracken a 14.8 m quadruped can lie flat in (STORY_BIBLE §14). The scatter keeps trees out
	// of the lanes (ADragonScatter::AddLane) and the hunt's perception counts the bracken as cover.
	Lanes.Reset();
	Patches.Reset();
	const FString Rel = TEXT("Data/Sites/lundr.json");
	FString Text;
	FString Path = FPaths::ProjectDir() / Rel;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		Path = FPaths::ProjectContentDir() / TEXT("WorldData/Sites/lundr.json");
		if (!FFileHelper::LoadFileToString(Text, *Path)) { UE_LOG(LogDragon, Log, TEXT("[Hunt] no %s: no bracken lanes"), *Rel); return; }
	}
	TSharedPtr<FJsonObject> J;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J.IsValid()) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] %s: not JSON"), *Rel); return; }
	const TArray<TSharedPtr<FJsonValue>>* LaneArr = nullptr;
	if (J->TryGetArrayField(TEXT("lanes"), LaneArr))
		for (const TSharedPtr<FJsonValue>& V : *LaneArr)
		{
			const TSharedPtr<FJsonObject>* O = nullptr;
			if (!V->TryGetObject(O)) continue;
			FBrackenLane L;
			L.HalfW = (float)(*O)->GetNumberField(TEXT("halfWidth"));
			const TArray<TSharedPtr<FJsonValue>>* Pts = nullptr;
			if ((*O)->TryGetArrayField(TEXT("points"), Pts))
				for (const TSharedPtr<FJsonValue>& P : *Pts)
				{
					const TArray<TSharedPtr<FJsonValue>>& XY = P->AsArray();
					if (XY.Num() >= 2) L.Pts.Add(FVector2D(XY[0]->AsNumber(), XY[1]->AsNumber()));
				}
			if (L.Pts.Num() >= 2 && L.HalfW > 0.f) Lanes.Add(L);
		}
	const TSharedPtr<FJsonObject>* Wood = nullptr;
	if (J->TryGetObjectField(TEXT("wood"), Wood))
	{
		const FVector2D C((*Wood)->GetNumberField(TEXT("x")), (*Wood)->GetNumberField(TEXT("y")));
		const float WoodR = (float)(*Wood)->GetNumberField(TEXT("r")), Dn = (float)(*Wood)->GetNumberField(TEXT("density"));
		const FVector2D Open((*Wood)->GetNumberField(TEXT("openX")), (*Wood)->GetNumberField(TEXT("openY")));
		ADragonScatter::AddForcedWood(C, WoodR, Dn, Open, (float)(*Wood)->GetNumberField(TEXT("openR")));
		UE_LOG(LogDragon, Log, TEXT("[Hunt] lundr site: the forced wood at (%.0f, %.0f) r=%.0f m, density %.2f"), C.X, C.Y, WoodR, Dn);
	}
	const TArray<TSharedPtr<FJsonValue>>* PatchArr = nullptr;
	if (J->TryGetArrayField(TEXT("bracken"), PatchArr))
		for (const TSharedPtr<FJsonValue>& V : *PatchArr)
		{
			const TArray<TSharedPtr<FJsonValue>>& A = V->AsArray();
			if (A.Num() >= 3) Patches.Add({ FVector2D(A[0]->AsNumber(), A[1]->AsNumber()), (float)A[2]->AsNumber() });
		}
	// The wood's own owners: the hunt's perception (trees gone from a lane, bracken as cover) and the scatter (no tree
	// planted in a lane; ferns thick along its edges and in the patches).
	for (const FBrackenLane& L : Lanes) Terrain.AddLane(L.Pts, L.HalfW);
	for (const FBrackenPatch& P : Patches) Terrain.AddBracken(P.C, P.R);
	for (const FBrackenLane& L : Lanes) ADragonScatter::AddLane(L.Pts, L.HalfW);
	for (const FBrackenPatch& P : Patches) ADragonScatter::AddBracken(P.C, P.R);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] lundr site: %d bracken lanes, %d bracken patches (bracken %.2f at the first patch)"), Lanes.Num(), Patches.Num(),
		Patches.Num() ? ADragonScatter::BrackenFactor(Patches[0].C.X, Patches[0].C.Y) : -1.f);
}
