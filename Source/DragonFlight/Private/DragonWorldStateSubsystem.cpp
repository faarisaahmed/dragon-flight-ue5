#include "DragonWorldStateSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonPawn.h"
#include "DragonRegistry.h"
#include "DragonSky.h"
#include "Core/DragonCalendar.h"
#include "Core/DragonRegard.h"
#include "Core/DragonSaveBlob.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Stats/Stats.h"
#include <string>

namespace
{
	// EDragonWeather order (Clear .. Fog); the names story data uses.
	const TCHAR* const DragonWS_WeatherNames[] = { TEXT("clear"), TEXT("fair"), TEXT("overcast"), TEXT("rain"), TEXT("storm"), TEXT("fog") };
	constexpr int32 DragonWS_NumWeathers = UE_ARRAY_COUNT(DragonWS_WeatherNames);

	EDragonWeather DragonWS_ToWeather(int32 V)
	{
		return static_cast<EDragonWeather>(FMath::Clamp(V, 0, DragonWS_NumWeathers - 1));
	}

	/** See DragonGameInstance.cpp: the instance behind any context, also while it is shutting down. */
	UGameInstance* DragonWS_FindGI(const UObject* Ctx)
	{
		if (!Ctx) return nullptr;
		if (const UGameInstance* GI = Cast<UGameInstance>(Ctx)) return const_cast<UGameInstance*>(GI);
		if (const UGameInstanceSubsystem* S = Cast<UGameInstanceSubsystem>(Ctx)) return S->GetGameInstance();
		UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
		return W ? W->GetGameInstance() : nullptr;
	}

	/** The player's dragon in World (the registry first; it is a weak cache, so a miss falls back). */
	ADragonPawn* DragonWS_FindPawn(UWorld* World)
	{
		if (!World) return nullptr;
		if (const UDragonRegistry* R = UDragonRegistry::Get(World))
			if (ADragonPawn* P = R->GetPawn()) return P;
		return Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0));
	}
}

// --- lifetime ------------------------------------------------------------------------------------

UDragonWorldStateSubsystem* UDragonWorldStateSubsystem::Get(const UObject* WorldContext)
{
	UGameInstance* GI = DragonWS_FindGI(WorldContext);
	return GI ? GI->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
}

void UDragonWorldStateSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	State = DragonCore::Save::WorldStateData();
	Calendar.Clear();
}

void UDragonWorldStateSubsystem::Deinitialize()
{
	BoundWorld.Reset();
	BoundSky.Reset();
	PinnedSky.Reset();
	Super::Deinitialize();
}

bool UDragonWorldStateSubsystem::IsSagaMode() const
{
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(GetGameInstance());
	return GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
}

// --- world and sky -------------------------------------------------------------------------------

ADragonSky* UDragonWorldStateSubsystem::FindSky(UWorld* InWorld) const
{
	if (ADragonSky* S = BoundSky.Get())
		if (!InWorld || S->GetWorld() == InWorld) return S;
	UWorld* W = InWorld ? InWorld : BoundWorld.Get();
	if (!W)
	{
		const UGameInstance* GI = GetGameInstance();
		W = GI ? GI->GetWorld() : nullptr;
	}
	if (!W || !W->IsGameWorld()) return nullptr;
	return ADragonSky::Get(W);
}

void UDragonWorldStateSubsystem::BindSky(ADragonSky* Sky)
{
	if (!Sky) return;
	UWorld* W = Sky->GetWorld();
	if (!W || !W->IsGameWorld()) return;   // the editor's preview sky is never ours to change

	const bool bNew = BoundSky.Get() != Sky;
	BoundSky = Sky;
	BoundWorld = W;

	// Each of these is a no-op in free flight (no chapter, no lock, no hold), so a free-flight or
	// AutoShot sky is never touched.
	ApplyToSky(Sky);
	if (bNew && IsWeatherLocked())
	{
		// A new sky opens in the held weather rather than blending into it from its default.
		Sky->SetWeather(DragonWS_ToWeather(State.WeatherLock), true);
		Sky->bAutoWeather = false;
	}
	if (bNew && IsClockHeld()) Sky->DayLengthMinutes = 0.f;
}

void UDragonWorldStateSubsystem::OnWorldStarted(UWorld* World)
{
	if (!World || !World->IsGameWorld()) return;
	BoundWorld = World;
	// The sky's BeginPlay usually bound it already (OnSkyBegin); this covers a sky that was placed in
	// the map and began play before this subsystem was asked, and re-applies after a load.
	if (ADragonSky* Sky = FindSky(World)) BindSky(Sky);
}

void UDragonWorldStateSubsystem::OnSkyBegin(ADragonSky* Sky)
{
	BindSky(Sky);
}

void UDragonWorldStateSubsystem::OnDayRolledOver()
{
	// Free flight has no days: its sky just loops.
	if (!IsSagaMode()) return;
	++State.Day;
	State.Regard.DailyDrift();
	UE_LOG(LogDragon, Log, TEXT("[World] day %lld begins"), static_cast<long long>(State.Day));
}

void UDragonWorldStateSubsystem::ResetForNewSaga()
{
	// Give the sky back first (these read State), then forget everything. The calendar's dates are
	// data, not saga state, so they stay.
	if (IsWeatherLocked()) UnlockWeather();
	if (IsClockHeld()) HoldClock(false);
	State = DragonCore::Save::WorldStateData();
	RefreshCalendar();
	WarnedIds.Reset();
}

// --- calendar ------------------------------------------------------------------------------------

void UDragonWorldStateSubsystem::SetCalendar(const DragonCore::Calendar::ChapterCalendar& InCalendar)
{
	Calendar = InCalendar;
	// A save restored before the story data was loaded named a chapter the calendar did not know yet.
	RefreshCalendar();
}

void UDragonWorldStateSubsystem::SetChapter(FName ChapterId)
{
	const std::string Id = DragonBridge::ToStd(ChapterId);
	if (Id == State.ChapterId) { RefreshCalendar(); return; }
	State.ChapterId = Id;
	if (Id.empty()) State.SeasonShift = 0.0;
	else if (const DragonCore::Calendar::ChapterDate* D = Calendar.Find(Id)) State.SeasonShift = D->SeasonShift;
	else if (!Calendar.All().empty())
		UE_LOG(LogDragon, Warning, TEXT("[World] chapter %s has no calendar entry: the sky keeps its own declination"), *ChapterId.ToString());
	RefreshCalendar();
	UE_LOG(LogDragon, Log, TEXT("[World] chapter=%s calendar=%s declination=%.1f"),
		Id.empty() ? TEXT("none") : *ChapterId.ToString(), IsCalendarActive() ? TEXT("on") : TEXT("off"), IsCalendarActive() ? GetDeclination() : 0.f);
}

FName UDragonWorldStateSubsystem::GetChapter() const
{
	return DragonBridge::ToName(State.ChapterId);
}

bool UDragonWorldStateSubsystem::IsCalendarActive() const
{
	return !State.ChapterId.empty() && Calendar.Find(State.ChapterId) != nullptr;
}

float UDragonWorldStateSubsystem::GetDeclination() const
{
	// 18 is ADragonSky's own value: what free flight has always had.
	return static_cast<float>(Calendar.DeclinationFor(State.ChapterId, 18.0));
}

void UDragonWorldStateSubsystem::ApplyToSky(ADragonSky* Sky) const
{
	// Free flight: never write. This is what keeps the AutoShot gallery pixel-stable (IMPL §3.4).
	if (!Sky || !IsCalendarActive()) return;
	if (PinnedSky.Get() != Sky)
	{
		PinnedSky = Sky;
		SkyOwnDeclination = Sky->Declination;
	}
	Sky->Declination = GetDeclination();
}

void UDragonWorldStateSubsystem::RefreshCalendar()
{
	if (IsCalendarActive()) ApplyToSky(FindSky());
	else RestoreSkyDeclination();
}

void UDragonWorldStateSubsystem::RestoreSkyDeclination() const
{
	// Only a sky this class pinned is given back, so a sky the calendar never touched stays untouched.
	if (ADragonSky* S = PinnedSky.Get()) S->Declination = SkyOwnDeclination;
	PinnedSky.Reset();
}

// --- weather and clock ---------------------------------------------------------------------------

void UDragonWorldStateSubsystem::LockWeather(EDragonWeather Weather, bool bInstant)
{
	State.WeatherLock = static_cast<int>(Weather);
	State.Weather = static_cast<int>(Weather);
	State.bAutoWeather = false;
	if (ADragonSky* Sky = FindSky())
	{
		Sky->SetWeather(Weather, bInstant);
		Sky->bAutoWeather = false;
	}
}

void UDragonWorldStateSubsystem::UnlockWeather()
{
	// Nothing held, nothing to give back: an unlock replayed on resume must not switch on the
	// weather wandering of a sky someone else (a test shot) set still.
	if (!IsWeatherLocked()) return;
	State.WeatherLock = -1;
	State.bAutoWeather = true;
	if (ADragonSky* Sky = FindSky()) Sky->bAutoWeather = true;
}

bool UDragonWorldStateSubsystem::ParseWeather(const FString& Name, EDragonWeather& Out)
{
	const FString N = Name.TrimStartAndEnd();
	for (int32 i = 0; i < DragonWS_NumWeathers; ++i)
	{
		if (N.Equals(DragonWS_WeatherNames[i], ESearchCase::IgnoreCase))
		{
			Out = static_cast<EDragonWeather>(i);
			return true;
		}
	}
	return false;
}

FString UDragonWorldStateSubsystem::WeatherName(EDragonWeather Weather)
{
	const int32 i = static_cast<int32>(Weather);
	return (i >= 0 && i < DragonWS_NumWeathers) ? FString(DragonWS_WeatherNames[i]) : FString(TEXT("fair"));
}

void UDragonWorldStateSubsystem::HoldClock(bool bHold)
{
	ADragonSky* Sky = FindSky();
	if (bHold)
	{
		if (IsClockHeld()) return;
		if (!Sky)
		{
			UE_LOG(LogDragon, Warning, TEXT("[World] HoldClock: no sky to hold"));
			return;
		}
		SavedDayLength = FMath::Max(0.f, Sky->DayLengthMinutes);
		Sky->DayLengthMinutes = 0.f;
	}
	else
	{
		if (!IsClockHeld()) return;
		if (Sky) Sky->DayLengthMinutes = SavedDayLength;
		SavedDayLength = -1.f;
	}
}

void UDragonWorldStateSubsystem::SetHour(float Hours)
{
	if (ADragonSky* Sky = FindSky()) Sky->Hours = static_cast<float>(DragonCore::Calendar::WrapHours(Hours));
	else UE_LOG(LogDragon, Warning, TEXT("[World] SetHour(%.2f): no sky"), Hours);
}

// --- regard --------------------------------------------------------------------------------------

int32 UDragonWorldStateSubsystem::PlaceIndex(FName PlaceId) const
{
	const int32 i = DragonCore::SettlementIndex(DragonBridge::ToStd(PlaceId));
	if (i < 0 && !WarnedIds.Contains(PlaceId))
	{
		WarnedIds.Add(PlaceId);
		UE_LOG(LogDragon, Warning, TEXT("[World] regard: unknown settlement id '%s' (ignored)"), *PlaceId.ToString());
	}
	return i;
}

float UDragonWorldStateSubsystem::GetRegard(FName PlaceId) const
{
	const int32 i = PlaceIndex(PlaceId);
	return i < 0 ? 0.f : static_cast<float>(State.Regard.Value(i));
}

void UDragonWorldStateSubsystem::AddRegard(FName PlaceId, float Delta)
{
	const int32 i = PlaceIndex(PlaceId);
	if (i < 0) return;
	State.Regard.Add(i, Delta);
	UE_LOG(LogDragon, Verbose, TEXT("[World] regard %s %+.1f -> %.1f"), *PlaceId.ToString(), Delta, State.Regard.Value(i));
}

EDragonRegardTier UDragonWorldStateSubsystem::GetTier(FName PlaceId) const
{
	const int32 i = PlaceIndex(PlaceId);
	const DragonCore::RegardTier T = i < 0 ? DragonCore::TierOf(0.0) : State.Regard.Tier(i);
	return static_cast<EDragonRegardTier>(static_cast<uint8>(T));
}

int32 UDragonWorldStateSubsystem::CountAtLeast(EDragonRegardTier MinTier) const
{
	return State.Regard.CountAtLeast(static_cast<DragonCore::RegardTier>(static_cast<uint8>(MinTier)));
}

// --- flags, hoard, discoveries -------------------------------------------------------------------

int32 UDragonWorldStateSubsystem::GetFlag(FName Name) const
{
	const auto It = State.Flags.find(DragonBridge::ToStd(Name));
	return It == State.Flags.end() ? 0 : It->second;
}

void UDragonWorldStateSubsystem::SetFlag(FName Name, int32 Value)
{
	if (Name.IsNone()) return;
	const std::string Key = DragonBridge::ToStd(Name);
	// An unset flag reads 0, so 0 is stored as absent: saves stay small and "flags N" counts what is set.
	if (Value == 0) State.Flags.erase(Key);
	else State.Flags[Key] = Value;
}

int32 UDragonWorldStateSubsystem::AddFlag(FName Name, int32 Delta)
{
	const int32 V = GetFlag(Name) + Delta;
	SetFlag(Name, V);
	return V;
}

bool UDragonWorldStateSubsystem::AddHoard(FName ItemId)
{
	if (ItemId.IsNone()) return false;
	return State.Hoard.insert(DragonBridge::ToStd(ItemId)).second;
}

bool UDragonWorldStateSubsystem::HasHoard(FName ItemId) const
{
	return !ItemId.IsNone() && State.Hoard.count(DragonBridge::ToStd(ItemId)) > 0;
}

bool UDragonWorldStateSubsystem::AddDiscovery(FName Id)
{
	if (Id.IsNone()) return false;
	return State.Discovered.insert(DragonBridge::ToStd(Id)).second;
}

bool UDragonWorldStateSubsystem::IsDiscovered(FName Id) const
{
	return !Id.IsNone() && State.Discovered.count(DragonBridge::ToStd(Id)) > 0;
}

// --- save ----------------------------------------------------------------------------------------

DragonCore::Save::WorldStateData UDragonWorldStateSubsystem::CaptureData(UWorld* World) const
{
	DragonCore::Save::WorldStateData Data = State;
	Data.bClockHeld = IsClockHeld();

	if (ADragonSky* Sky = FindSky(World))
	{
		Data.Hours = Sky->Hours;
		Data.Weather = static_cast<int>(Sky->Weather);
		Data.bAutoWeather = Sky->bAutoWeather;
	}

	Data.bHasPose = false;
	Data.Pose = DragonCore::Save::DragonPose();
	if (const ADragonPawn* P = DragonWS_FindPawn(World))
	{
		Data.bHasPose = true;
		Data.Pose.PosM = DragonBridge::ToVec3(P->GetPosM());
		// The actor's yaw is his heading in UE degrees (ADragonPawn::ApplyTransform), the same angle
		// PhotoPose and PhotoGround take back.
		Data.Pose.YawDeg = FRotator::NormalizeAxis(P->GetActorRotation().Yaw);
		Data.Pose.bGrounded = P->IsGrounded();
		Data.Pose.bSwimming = P->IsSwimming();
	}
	return Data;
}

void UDragonWorldStateSubsystem::RestoreData(const DragonCore::Save::WorldStateData& Data, UWorld* World, bool bApplyPose)
{
	// The running game's hold goes first (it gives the sky back its day length); the save's own
	// hold, which may come from a beat before the saved one, is put back once the sky is set.
	if (IsClockHeld()) HoldClock(false);

	State = Data;

	ADragonSky* Sky = FindSky(World);
	if (Sky)
	{
		BoundSky = Sky;
		if (UWorld* W = Sky->GetWorld()) BoundWorld = W;
		Sky->Hours = static_cast<float>(DragonCore::Calendar::WrapHours(Data.Hours));
		if (Data.WeatherLock >= 0)
		{
			Sky->SetWeather(DragonWS_ToWeather(Data.WeatherLock), true);
			Sky->bAutoWeather = false;
		}
		else
		{
			Sky->SetWeather(DragonWS_ToWeather(Data.Weather), true);
			Sky->bAutoWeather = Data.bAutoWeather;
		}
	}
	else UE_LOG(LogDragon, Warning, TEXT("[World] RestoreData: no sky; hour and weather wait for one"));
	if (Data.bClockHeld && Sky) HoldClock(true);

	// Pins the declination when the chapter is in the calendar; if the calendar is not loaded yet,
	// SetCalendar applies it when it arrives.
	RefreshCalendar();

	if (bApplyPose && Data.bHasPose)
	{
		ADragonPawn* P = DragonWS_FindPawn(World);
		if (!P) { UE_LOG(LogDragon, Warning, TEXT("[World] RestoreData: the save has a pose but there is no dragon")); }
		else
		{
			const FVector PosM = DragonBridge::ToFVector(Data.Pose.PosM);
			const float Yaw = static_cast<float>(Data.Pose.YawDeg);
			if (Data.Pose.bGrounded)
			{
				P->PhotoGround(PosM, Yaw);
				// PhotoGround stands him on the solid ground, which under water is the bed; a
				// swimming dragon goes back to the exact height he was saved at (the surface).
				if (Data.Pose.bSwimming) P->TeleportToM(PosM, false);
			}
			else
			{
				P->PhotoPose(PosM, Yaw);
				P->PhotoSpeed(0.f);
			}
		}
	}
}

FString UDragonWorldStateSubsystem::DescribeForReport() const
{
	FString S = FString::Printf(TEXT("day %lld, %s"), static_cast<long long>(State.Day),
		State.ChapterId.empty() ? TEXT("free flight") : *DragonBridge::ToF(State.ChapterId));

	FString Regard;
	for (int32 i = 0; i < DragonCore::NumSettlements; ++i)
	{
		const double V = State.Regard.Value(i);
		if (V == 0.0) continue;
		FString Name = DragonBridge::ToF(DragonCore::SettlementIds[i]);
		Name.RemoveFromStart(TEXT("place_"));
		Regard += FString::Printf(TEXT("%s%s %.0f (%s)"), Regard.IsEmpty() ? TEXT("") : TEXT(", "), *Name, V,
			*DragonBridge::ToF(DragonCore::TierName(DragonCore::TierOf(V))));
	}
	S += Regard.IsEmpty() ? FString(TEXT(", regard all 0")) : TEXT(", regard ") + Regard;
	S += FString::Printf(TEXT(", flags %d, hoard %d, discovered %d"), static_cast<int32>(State.Flags.size()),
		static_cast<int32>(State.Hoard.size()), static_cast<int32>(State.Discovered.size()));
	if (IsWeatherLocked()) S += TEXT(", weather held ") + WeatherName(DragonWS_ToWeather(State.WeatherLock));
	return S;
}

// --- tick ----------------------------------------------------------------------------------------

void UDragonWorldStateSubsystem::Tick(float DeltaTime)
{
	// Unpaused game seconds of the saga (IsTickableWhenPaused is false).
	State.PlaytimeS += DeltaTime;
}

TStatId UDragonWorldStateSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonWorldStateSubsystem, STATGROUP_Tickables);
}

bool UDragonWorldStateSubsystem::IsTickable() const
{
	// The class default object is a tickable too; and free flight has nothing to count.
	return !IsTemplate() && IsSagaMode();
}

UWorld* UDragonWorldStateSubsystem::GetTickableGameObjectWorld() const
{
	const UGameInstance* GI = GetGameInstance();
	if (UWorld* W = GI ? GI->GetWorld() : nullptr) return W;
	return BoundWorld.Get();
}
