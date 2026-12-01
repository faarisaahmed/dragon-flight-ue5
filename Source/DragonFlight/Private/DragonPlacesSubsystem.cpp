#include "DragonPlacesSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonPawn.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/Paths.h"
#include <string>
#include <vector>

// The M3 bake's settlements, plots and places for the game (IMPL_M3 §1.1, DragonPlacesCore.h). One
// immutable index, built in Initialize and rebuilt only by DF.Places.Reload; every query is const.

namespace
{
	/** The game instance behind any context (as DragonGameInstance.cpp), also while it is shutting down. */
	UGameInstance* DragonPlaces_FindGI(const UObject* Ctx)
	{
		if (!Ctx) return nullptr;
		if (const UGameInstance* GI = Cast<UGameInstance>(Ctx)) return const_cast<UGameInstance*>(GI);
		if (const UGameInstanceSubsystem* S = Cast<UGameInstanceSubsystem>(Ctx)) return S->GetGameInstance();
		UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
		return W ? W->GetGameInstance() : nullptr;
	}

	/** Reads and parses one bake file. Missing: false with bMissing; malformed: false with the parser's error. */
	bool DragonPlaces_ReadJson(const FString& Path, DragonCore::Json& Out, bool& bMissing, std::string& Err)
	{
		bMissing = false;
		std::string Text;
		if (!FPaths::FileExists(Path) || !DragonBridge::ReadFileUtf8(Path, Text))
		{
			bMissing = true;
			return false;
		}
		return DragonCore::Json::Parse(Text, Out, &Err);
	}
}

UDragonPlacesSubsystem* UDragonPlacesSubsystem::Get(const UObject* WorldContext)
{
	UGameInstance* GI = DragonPlaces_FindGI(WorldContext);
	return GI ? GI->GetSubsystem<UDragonPlacesSubsystem>() : nullptr;
}

void UDragonPlacesSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// Same DataDir as the world subsystem (Content/WorldData, else Data/World); loading it first keeps the
	// log in reading order and any future shared state (the patched heights) ready before us.
	Collection.InitializeDependency(UDragonWorldSubsystem::StaticClass());
	Reload();
}

bool UDragonPlacesSubsystem::Reload()
{
	const double T0 = FPlatformTime::Seconds();
	const FString Dir = UDragonWorldSubsystem::DataDir();
	DragonCore::Json World, Settlements, PlacesDoc;
	bool bMissing = false;
	std::string Err;
	if (!DragonPlaces_ReadJson(Dir / TEXT("World.json"), World, bMissing, Err))
	{
		if (bMissing) { UE_LOG(LogDragon, Warning, TEXT("[Places] World.json not found in %s: no places"), *Dir); }
		else { UE_LOG(LogDragon, Error, TEXT("[Places] World.json: %s"), *DragonBridge::ToF(Err)); }
		return false;   // a failed reload keeps the index it had
	}

	bool bSetMissing = false, bPlacesMissing = false;
	const bool bHaveSet = DragonPlaces_ReadJson(Dir / TEXT("Settlements.json"), Settlements, bSetMissing, Err);
	if (!bHaveSet && !bSetMissing) UE_LOG(LogDragon, Error, TEXT("[Places] Settlements.json: %s (ignored)"), *DragonBridge::ToF(Err));
	const bool bHavePlaces = DragonPlaces_ReadJson(Dir / TEXT("Places.json"), PlacesDoc, bPlacesMissing, Err);
	if (!bHavePlaces && !bPlacesMissing) UE_LOG(LogDragon, Error, TEXT("[Places] Places.json: %s (ignored)"), *DragonBridge::ToF(Err));

	DragonCore::Places::Index Fresh;
	std::string LoadErr;
	if (!Fresh.Load(bHaveSet ? &Settlements : nullptr, bHavePlaces ? &PlacesDoc : nullptr, World, &LoadErr))
	{
		UE_LOG(LogDragon, Error, TEXT("[Places] %s"), *DragonBridge::ToF(LoadErr));
		return false;
	}
	Index = MoveTemp(Fresh);
	bLoaded = true;
	bM3 = bHaveSet && bHavePlaces;

	namespace P = DragonCore::Places;
	const double Ms = (FPlatformTime::Seconds() - T0) * 1000.0;
	if (!bM3)
	{
		UE_LOG(LogDragon, Display, TEXT("[Places] %s: %d plots%s%s (a world baked before M3: run settlements.py and places.py), %.1f ms"),
			*Dir, static_cast<int32>(Index.GetPlots().size()), bSetMissing ? TEXT(", no Settlements.json") : TEXT(""),
			bPlacesMissing ? TEXT(", no Places.json") : TEXT(""), Ms);
	}
	else
	{
		UE_LOG(LogDragon, Display, TEXT("[Places] %s: %d plots, %d settlements, %d places (perch %d, viewpoint %d, stone %d, lair %d+%d, cairn %d, landmark %d), %d warnings, %.1f ms"),
			*Dir, static_cast<int32>(Index.GetPlots().size()), static_cast<int32>(Index.GetSettlements().size()),
			static_cast<int32>(Index.GetPlaces().size()), static_cast<int32>(Index.CountOf(P::Kind::Perch)),
			static_cast<int32>(Index.CountOf(P::Kind::Viewpoint)), static_cast<int32>(Index.CountOf(P::Kind::PictureStone)),
			static_cast<int32>(Index.CountOf(P::Kind::StoryLair)), static_cast<int32>(Index.CountOf(P::Kind::LairCandidate)),
			static_cast<int32>(Index.CountOf(P::Kind::Cairn)), static_cast<int32>(Index.CountOf(P::Kind::Landmark)),
			Index.Warnings(), Ms);
	}
	if (Index.Warnings() > 0)
		UE_LOG(LogDragon, Warning, TEXT("[Places] %d bad entries skipped (python3 Tools/WorldBake/validate_places.py says which)"), Index.Warnings());
	return true;
}

FName UDragonPlacesSubsystem::SettlementAt(const FVector& PosM, double MaxExtraM) const
{
	const DragonCore::Places::Settlement* S = Index.SettlementAt(PosM.X, PosM.Y, MaxExtraM);
	return S ? DragonBridge::ToName(S->Id) : NAME_None;
}

void UDragonPlacesSubsystem::QueryPlaces(const FVector& PosM, double RadiusM, uint32 KindMask, TArray<const DragonCore::Places::Place*>& Out) const
{
	Out.Reset();
	std::vector<const DragonCore::Places::Place*> Found;
	Index.Query(PosM.X, PosM.Y, RadiusM, KindMask, Found);
	Out.Reserve(static_cast<int32>(Found.size()));
	for (const DragonCore::Places::Place* P : Found) Out.Add(P);
}

const DragonCore::Places::Place* UDragonPlacesSubsystem::FindPlace(FName Id) const
{
	return Id.IsNone() ? nullptr : Index.FindPlace(DragonBridge::ToStd(Id));
}

const DragonCore::Places::Settlement* UDragonPlacesSubsystem::FindSettlement(FName Id) const
{
	return Id.IsNone() ? nullptr : Index.FindSettlement(DragonBridge::ToStd(Id));
}

void UDragonPlacesSubsystem::GetPlots(FName SettlementId, TArray<const DragonCore::Places::Plot*>& Out) const
{
	Out.Reset();
	if (SettlementId.IsNone()) return;
	std::vector<const DragonCore::Places::Plot*> Found;
	Index.PlotsOf(DragonBridge::ToStd(SettlementId), Found);
	Out.Reserve(static_cast<int32>(Found.size()));
	for (const DragonCore::Places::Plot* P : Found) Out.Add(P);
}

// --- console (not in Shipping: a debugging aid) -----------------------------------------------------

#if !UE_BUILD_SHIPPING

namespace
{
	UDragonPlacesSubsystem* DragonPlaces_For(UWorld* World, const TCHAR* Cmd)
	{
		UDragonPlacesSubsystem* PS = World ? UDragonPlacesSubsystem::Get(World) : nullptr;
		if (!PS) UE_LOG(LogDragon, Warning, TEXT("[Places] %s: only in a running game"), Cmd);
		return PS;
	}

	// DF.Places.Reload
	void DragonPlaces_ReloadCmd(const TArray<FString>& /*Args*/, UWorld* World)
	{
		if (UDragonPlacesSubsystem* PS = DragonPlaces_For(World, TEXT("DF.Places.Reload")))
		{
			if (!PS->Reload()) UE_LOG(LogDragon, Warning, TEXT("[Places] DF.Places.Reload failed: the old index stays"));
		}
	}

	// DF.Places.Near [metres]: what is round the pawn, nearest first
	void DragonPlaces_NearCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonPlacesSubsystem* PS = DragonPlaces_For(World, TEXT("DF.Places.Near"));
		if (!PS) return;
		const double R = (Args.Num() > 0 && Args[0].IsNumeric()) ? FMath::Max(1.0, FCString::Atod(*Args[0])) : 500.0;
		const ADragonPawn* Pawn = Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0));
		if (!Pawn)
		{
			UE_LOG(LogDragon, Warning, TEXT("[Places] DF.Places.Near: no dragon"));
			return;
		}
		const FVector PosM = Pawn->GetPosM();
		const FName Here = PS->SettlementAt(PosM, 0.0);
		TArray<const DragonCore::Places::Place*> Found;
		PS->QueryPlaces(PosM, R, DragonCore::Places::AllKinds, Found);
		UE_LOG(LogDragon, Log, TEXT("[Places] near (%.0f, %.0f, %.0f) m within %.0f m: settlement %s, %d places%s"),
			PosM.X, PosM.Y, PosM.Z, R, *Here.ToString(), Found.Num(), PS->HasM3Data() ? TEXT("") : TEXT(" (no M3 bake)"));
		const DragonCore::Vec3 From = DragonBridge::ToVec3(PosM);
		const int32 Shown = FMath::Min(Found.Num(), 24);
		for (int32 i = 0; i < Shown; ++i)
		{
			const DragonCore::Places::Place* P = Found[i];
			UE_LOG(LogDragon, Log, TEXT("[Places]   %-22s %-14s %6.0f m %-2s  h %6.1f%s%s"),
				*DragonBridge::ToF(P->Id), ANSI_TO_TCHAR(DragonCore::Places::KindName(P->K)), DragonCore::Dist2D(From, P->PosM),
				ANSI_TO_TCHAR(DragonCore::CompassPoint(DragonCore::BearingDegTo(From, P->PosM))), P->PosM.Z,
				P->FireHeightM >= 0.0 ? *FString::Printf(TEXT("  fire %.1f m%s"), P->FireHeightM, P->Has(DragonCore::Places::Flag::Lit) ? TEXT(" lit") : TEXT("")) : TEXT(""),
				P->NameId.empty() ? TEXT("") : *(TEXT("  ") + DragonBridge::ToF(P->NameId)));
		}
		if (Found.Num() > Shown) UE_LOG(LogDragon, Log, TEXT("[Places]   ... %d more"), Found.Num() - Shown);
	}

	FAutoConsoleCommandWithWorldAndArgs GDragonPlacesReloadCmd(TEXT("DF.Places.Reload"),
		TEXT("Re-read Settlements.json, Places.json and World.json's plots (Content/WorldData, else Data/World)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&DragonPlaces_ReloadCmd));
	FAutoConsoleCommandWithWorldAndArgs GDragonPlacesNearCmd(TEXT("DF.Places.Near"),
		TEXT("Log the settlement and the places round the dragon, nearest first: DF.Places.Near [metres] (default 500)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&DragonPlaces_NearCmd));
}

#endif // !UE_BUILD_SHIPPING
