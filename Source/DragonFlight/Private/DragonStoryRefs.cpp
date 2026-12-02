#include "DragonStoryRefs.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonLair.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonLairCore.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

namespace
{
	const UWorld* WorldOf(const UObject* Ctx)
	{
		return (Ctx && GEngine) ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	}

	const ADragonPawn* PawnOf(const UObject* Ctx)
	{
		const UWorld* W = WorldOf(Ctx);
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
}

bool DragonStoryRefs::IsWorldRef(const FString& Ref)
{
	return (Ref.StartsWith(TEXT("lair:")) && Ref.Len() > 5) || (Ref.StartsWith(TEXT("place:")) && Ref.Len() > 6);
}

double DragonStoryRefs::GroundM(const UObject* WorldContext, double XM, double YM)
{
	const UWorld* W = WorldOf(WorldContext);
	const UGameInstance* GI = W ? W->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS || !WS->IsLoaded()) return 0.0;
	return FMath::Max(0.0, WS->HeightAt(XM * DragonUnits::M, YM * DragonUnits::M) / DragonUnits::M);
}

FName DragonStoryRefs::ResolveLairId(const UObject* WorldContext, const FString& IdOrAlias)
{
	namespace L = DragonCore::Lair;
	if (IdOrAlias == TEXT("home"))
	{
		const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(WorldContext);
		const L::LairDef* D = L::FromFlag(WS ? WS->GetFlag(TEXT("lair.home")) : 0);
		return FName(ANSI_TO_TCHAR(D ? D->Id : L::All()[0].Id));
	}
	if (IdOrAlias == TEXT("near"))
	{
		const ADragonPawn* P = PawnOf(WorldContext);
		FName Best = FName(ANSI_TO_TCHAR(L::All()[0].Id));
		double BestD = TNumericLimits<double>::Max();
		for (const L::LairDef& D : L::All())
		{
			FVector O;
			float Yaw = 0.f;
			const FName Id(ANSI_TO_TCHAR(D.Id));
			if (const ADragonLair* A = ADragonLair::Find(WorldContext, Id); A && A->IsBuilt()) O = A->GetBedM();
			else if (!ADragonLair::ResolveSite(WorldContext, Id, O, Yaw)) continue;
			const double Dd = P ? FVector::Dist2D(P->GetPosM(), O) : 0.0;
			if (Dd < BestD) { BestD = Dd; Best = Id; }
		}
		return Best;
	}
	return FName(*IdOrAlias);
}

bool DragonStoryRefs::Resolve(const UObject* WorldContext, const FString& Ref, FVector& OutM, float* OutYawDeg)
{
	if (Ref.StartsWith(TEXT("place:")))
	{
		const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(WorldContext);
		const DragonCore::Places::Place* P = PS ? PS->FindPlace(FName(*Ref.Mid(6))) : nullptr;
		if (!P) return false;
		OutM = FVector(P->PosM.X, P->PosM.Y, P->PosM.Z);
		if (OutYawDeg) *OutYawDeg = (float)P->YawDeg;
		return true;
	}
	if (!Ref.StartsWith(TEXT("lair:"))) return false;
	FString Id = Ref.Mid(5), Part;
	Id.Split(TEXT("."), &Id, &Part);
	if (Id.IsEmpty()) Id = Ref.Mid(5);
	const FName LairId = ResolveLairId(WorldContext, Id);
	if (!DragonCore::Lair::Find(DragonBridge::ToStd(LairId))) return false;

	FVector Origin = FVector::ZeroVector, Bed, Shelf;
	float OpenYaw = 0.f, BedYaw = 0.f;
	const ADragonLair* A = ADragonLair::Find(WorldContext, LairId);
	if (A && A->IsBuilt())
	{
		Origin = A->GetOriginM();
		OpenYaw = A->GetOpenYawDeg();
		Bed = A->GetBedM();
		BedYaw = A->GetBedYawDeg();
		Shelf = A->GetShelfM();
	}
	else
	{
		if (!ADragonLair::ResolveSite(WorldContext, LairId, Origin, OpenYaw)) return false;
		Bed = Shelf = Origin;
		BedYaw = OpenYaw;
	}
	const FRotator Open(0.f, OpenYaw, 0.f);
	FVector At = Origin;
	float Yaw = OpenYaw;
	if (Part == TEXT("bed")) { At = Bed; Yaw = BedYaw; }
	else if (Part == TEXT("shelf")) At = Shelf;
	// The shelter's floor is level (FitSite's pad; Kistan's table spot): the lip and the seep stand on it.
	else if (Part == TEXT("mouth")) At = Origin + Open.RotateVector(FVector(6.0, 0.0, 0.0));
	else if (Part == TEXT("seep")) At = Origin + Open.RotateVector(FVector(3.0, -5.0, 0.0));
	else if (!Part.IsEmpty()) return false;
	OutM = At;
	if (OutYawDeg) *OutYawDeg = Yaw;
	return true;
}
