#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "DragonSky.h"
#include "Core/DragonCalendar.h"
#include "Core/DragonRegard.h"
#include "Core/DragonSaveBlob.h"
#include "DragonWorldStateSubsystem.generated.h"

/** UE mirror of DragonCore::RegardTier (same order). */
UENUM(BlueprintType)
enum class EDragonRegardTier : uint8
{
	Fear,
	Wary,
	Tolerant,
	Kin
};

/**
 * The saga's state of the world, which every later system reads and the World save blob holds
 * (ROADMAP M1A): the day index and playtime, the chapter calendar that sets ADragonSky::Declination,
 * the held weather, Regard for the 12 settlements (with floors), story flags, the Hoard and the
 * discoveries. A game-instance subsystem, so it survives map loads.
 *
 * The data lives in one DragonCore::Save::WorldStateData (UE-free, unit-tested); this class adds
 * the UE plumbing: names, the sky, the pawn.
 *
 * Free flight rule: with no chapter set the calendar is INACTIVE and this class never writes to
 * the sky. Only Saga mode (a chapter) pins the declination.
 *
 * Ticks (game time, not while paused) only to accumulate playtime in Saga mode.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonWorldStateSubsystem : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	static UDragonWorldStateSubsystem* Get(const UObject* WorldContext);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** From UDragonGameInstance::OnWorldStarted: binds this world's sky and applies the calendar if active. */
	void OnWorldStarted(UWorld* World);
	/** ADragonSky::BeginPlay calls this (a sky spawned after the world started still gets the calendar). */
	void OnSkyBegin(ADragonSky* Sky);
	/** ADragonSky::Tick calls this when its clock passes midnight: Day + 1, Regard's daily drift. */
	void OnDayRolledOver();

	/** Clears everything to a fresh saga's start (day 0, regard 0, no flags...). */
	void ResetForNewSaga();

	// --- clock ---------------------------------------------------------------------------------
	int64 GetDay() const { return State.Day; }
	double GetPlaytimeSeconds() const { return State.PlaytimeS; }

	// --- calendar ------------------------------------------------------------------------------
	/** The chapter dates (UDragonStoryDirector::LoadAll hands over story.json's). */
	void SetCalendar(const DragonCore::Calendar::ChapterCalendar& InCalendar);
	/** Sets the current chapter (NAME_None: free flight, calendar inactive) and applies it to the sky. */
	void SetChapter(FName ChapterId);
	FName GetChapter() const;
	bool IsCalendarActive() const;
	/** The declination the calendar wants (only meaningful when active). */
	float GetDeclination() const;
	float GetSeasonShift() const { return static_cast<float>(State.SeasonShift); }
	/** Pushes the calendar's declination to Sky when active; does nothing in free flight. */
	void ApplyToSky(ADragonSky* Sky) const;

	// --- weather held by the story --------------------------------------------------------------
	/** Sets the weather now (blended unless bInstant) and turns the sky's auto weather off until UnlockWeather. */
	void LockWeather(EDragonWeather Weather, bool bInstant = false);
	void UnlockWeather();
	bool IsWeatherLocked() const { return State.WeatherLock >= 0; }
	/** "clear", "fair", "overcast", "rain", "storm", "fog" (case-insensitive). */
	static bool ParseWeather(const FString& Name, EDragonWeather& Out);
	static FString WeatherName(EDragonWeather Weather);
	/** A beat's sky "hold": freezes the clock (the sky's DayLengthMinutes 0) or gives back the previous day length. Not saved. */
	void HoldClock(bool bHold);
	bool IsClockHeld() const { return SavedDayLength >= 0.f; }
	/** Sets the sky's hour now (a beat's or a scene's "hour"). */
	void SetHour(float Hours);

	// --- regard --------------------------------------------------------------------------------
	/** PlaceId: one of FDragonIds::Settlements(). Unknown ids return 0 / are ignored with a warning. */
	float GetRegard(FName PlaceId) const;
	void AddRegard(FName PlaceId, float Delta);
	EDragonRegardTier GetTier(FName PlaceId) const;
	int32 CountAtLeast(EDragonRegardTier MinTier) const;

	// --- flags, hoard, discoveries ------------------------------------------------------------
	int32 GetFlag(FName Name) const;
	void SetFlag(FName Name, int32 Value);
	/** Returns the new value. */
	int32 AddFlag(FName Name, int32 Delta);
	/** True if newly added. */
	bool AddHoard(FName ItemId);
	bool HasHoard(FName ItemId) const;
	bool AddDiscovery(FName Id);
	bool IsDiscovered(FName Id) const;

	// --- save ----------------------------------------------------------------------------------
	/**
	 * The World blob's data now: State plus the sky's hours and weather and the pawn's pose
	 * (when World has a dragon). Game thread.
	 */
	DragonCore::Save::WorldStateData CaptureData(UWorld* World) const;
	/**
	 * Replaces State with Data and pushes it to World: sky hours, weather (and lock), calendar;
	 * with bApplyPose and a pose, the dragon is put back exactly (on his feet or hovering).
	 */
	void RestoreData(const DragonCore::Save::WorldStateData& Data, UWorld* World, bool bApplyPose);
	const DragonCore::Save::WorldStateData& GetData() const { return State; }

	/** One line for F8 reports: "day 3, ch00_test, regard vardvik 12 (wary), flags 4". */
	FString DescribeForReport() const;

	// FTickableGameObject
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual UWorld* GetTickableGameObjectWorld() const override;

private:
	DragonCore::Save::WorldStateData State;     // State.Pose / Hours / Weather are only filled by CaptureData
	DragonCore::Calendar::ChapterCalendar Calendar;
	TWeakObjectPtr<UWorld> BoundWorld;
	TWeakObjectPtr<ADragonSky> BoundSky;
	float SavedDayLength = -1.f;                // the sky's day length before a "hold" (-1: not held)

	// Implementers (package P2) may add private members and helpers.

	/** The sky whose Declination the calendar overwrote, and what it was before, so free flight gets it back. */
	mutable TWeakObjectPtr<ADragonSky> PinnedSky;
	mutable float SkyOwnDeclination = 18.f;
	/** Place ids already warned about (conditions ask every tick; one warning each is enough). */
	mutable TSet<FName> WarnedIds;

	/** Saga mode (UDragonGameInstance): the only mode in which days and playtime count. */
	bool IsSagaMode() const;
	/** The bound sky when it lives in InWorld (or InWorld is null), else InWorld's (or the game's current world's) sky. */
	ADragonSky* FindSky(UWorld* InWorld = nullptr) const;
	/** Remembers Sky and gives it the calendar, a held weather and a held clock (a new sky after a map load). */
	void BindSky(ADragonSky* Sky);
	/** After the chapter or calendar changed: pins the declination when active, gives it back when not. */
	void RefreshCalendar();
	void RestoreSkyDeclination() const;
	/** DragonCore::SettlementIndex of a place id; -1 (warned once) when unknown. */
	int32 PlaceIndex(FName PlaceId) const;
};
