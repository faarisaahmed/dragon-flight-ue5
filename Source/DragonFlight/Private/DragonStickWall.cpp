#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonCaptivity.h"
#include "DragonGameInstance.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonIds.h"
#include "DragonLair.h"
#include "DragonPawn.h"
#include "DragonPlaces.h"
#include "DragonSky.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "UI/DragonUISettings.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonStickWallCore.h"
#include "Dom/JsonObject.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include <string>

// M6a (ROADMAP M6, Hunters H2; IMPL_M6 §2): the Tíund's memory of him, wired to the hunt.
//
//   Island Heat, the stick-wall (habit map, flyways, counters), doctrines and Reach are DragonCore::Hunt::Wall
//   (UE-free, Tests/Core/test_stickwall.cpp). This file feeds it the signs he leaves (witnessed by a hood-man
//   aware of him, the islanders of the settlement he is in, a hound or Gauti near), ticks it on absolute game
//   hours, logs what it decides ("[Hunt] doctrine=... threshold/arrived"), raises the arrived doctrines in the
//   world (Lantern Season: chained fire-baskets round the camps, torches on every patrol), and plans the
//   free-roam hunt parties under the fair-play caps (DragonCore::Hunt::Wall::PlanFreeRoam).
//
// Unattended runs (-HuntSelfTest, -HuntAutoplay, -Bench, -AutoShot) keep the wall quiet in the world: no
// free-roam parties, no doctrine hardware (the golden hunt and the benches see exactly M5's camp), unless a
// shot or -HuntWallDemo asks for it.

namespace
{
	namespace HW = DragonCore::Hunt::Wall;

	bool Wall_Cmd(const TCHAR* Name) { return FParse::Param(FCommandLine::Get(), Name); }

	FString Wall_Clock(double T)
	{
		const int64 Day = (int64)FMath::FloorToDouble(T / 24.0);
		const double H = T - Day * 24.0;
		const int32 Hh = FMath::FloorToInt32(H);
		const int32 Mm = FMath::Clamp(FMath::FloorToInt32((H - Hh) * 60.0), 0, 59);
		return FString::Printf(TEXT("day=%lld %02d:%02d"), (long long)Day, Hh, Mm);
	}

	const TCHAR* Wall_Gear(HW::Doctrine D)
	{
		switch (D)
		{
		case HW::Doctrine::LanternSeason: return TEXT("fire-baskets and chain");
		case HW::Doctrine::Curtains: return TEXT("net-curtains (M6b: hung across the gaps)");
		case HW::Doctrine::Bracketing: return TEXT("paired throwers (M6b: the frames)");
		case HW::Doctrine::HidesAndStraw: return TEXT("ox-hides and straw decoys (M6b)");
		case HW::Doctrine::DawnRaid: return TEXT("smoke-pots and climbing ropes");
		case HW::Doctrine::LuresAndSilver: return TEXT("lure-rings and a purse of silver (M6b: the rings)");
		default: return TEXT("-");
		}
	}

	FAutoConsoleCommandWithWorldAndArgs GWallNight(TEXT("Hunt.Wall.Night"), TEXT("Hunt.Wall.Night N: N witnessed night sightings at the camp now (the stick-wall's debug)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			if (UDragonHuntSubsystem* H = UDragonHuntSubsystem::Get(World)) H->DebugNightSightings(Args.Num() ? FCString::Atoi(*Args[0]) : 6);
		}));
	FAutoConsoleCommandWithWorldAndArgs GWallReach(TEXT("Hunt.Reach"), TEXT("Hunt.Reach N: the story's Reach tier (0-4)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			if (UDragonHuntSubsystem* H = UDragonHuntSubsystem::Get(World)) H->SetStoryReach(Args.Num() ? FCString::Atoi(*Args[0]) : 1);
		}));
	FAutoConsoleCommandWithWorldAndArgs GWallDump(TEXT("Hunt.Wall.Dump"), TEXT("Logs the stick-wall: Heat, sticks, doctrines."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>&, UWorld* World)
		{
			const UDragonHuntSubsystem* H = UDragonHuntSubsystem::Get(World);
			if (!H) return;
			const HW::StickWall& W = H->GetWall();
			for (const auto& KV : W.HeatMap()) UE_LOG(LogDragon, Display, TEXT("[Hunt] wall heat %s %.2f (tier %d, reach %d)"), *DragonBridge::ToF(KV.first), KV.second, W.HeatTier(KV.first), H->GetReachAt(FName(DragonBridge::ToF(KV.first))));
			const HW::Reading& R = W.Read();
			UE_LOG(LogDragon, Display, TEXT("[Hunt] wall sticks=%d night=%.2f lowfast=%d flyway=%d rolls=%d sparks=%d roost=%d unseen=%.1f d favoured=%02d:00 reach=%d"),
				R.Sticks, R.NightFrac, R.LowOrFast, R.TopFlywayCount, R.Rolls, R.Sparks, R.RoostSleeps, R.UnseenDays, FMath::Max(0, R.FavouredHour), W.GetStoryReach());
			for (int32 i = 0; i < (int32)HW::Doctrine::Count; ++i)
			{
				const HW::Doctrine D = (HW::Doctrine)i;
				const HW::DoctrineState& S = W.GetDoctrine(D);
				UE_LOG(LogDragon, Display, TEXT("[Hunt] wall doctrine=%s progress=%.2f unlocked=%d held=%d arrived=%d"), *DragonBridge::ToF(HW::DoctrineId(D)),
					W.Progress(D), S.bUnlocked ? 1 : 0, S.bHeld ? 1 : 0, S.bArrived ? 1 : 0);
			}
		}));
}

// --- clock, islands, witnesses -------------------------------------------------------------------

double UDragonHuntSubsystem::GameHoursNow() const
{
	return (double)DayNow() * 24.0 + (double)HoursNow();
}

FName UDragonHuntSubsystem::IslandOf(const FVector& PosM) const
{
	double DistCm = 0.0;
	const FName Id = FDragonIds::IslandAt(this, PosM * DragonUnits::M, &DistCm);
	// More than 1.5 km off any shore is the open sea (no island's watchers saw it).
	if (Id.IsNone() || DistCm > 150000.0) return FName(TEXT("isle_sea"));
	return Id;
}

bool UDragonHuntSubsystem::IsWitnessedNow(FString* OutWho) const
{
	for (const FHuntPerson& P : People)
		if (!P.bInside && P.IsStanding() && P.Mind.Aware >= 0.3)
		{
			if (OutWho) *OutWho = P.Id.ToString();
			return true;
		}
	const ADragonPawn* Pawn = PawnRef.Get();
	if (Pawn && Pawn->GetPlaces() && Pawn->GetPlaces()->GetIslanderLevel() != DragonCore::Approach::Level::Calm)
	{
		if (OutWho) *OutWho = TEXT("islanders");
		return true;
	}
	// M6b: a gyrfalcon waiting on over him is the Tíund's eye (her bells say where he is)
	if (IsFalconMarking(OutWho)) return true;
	if (Pawn && PackState != EPackState::Off)
	{
		const FVector D = Pawn->GetPosM();
		for (int32 i = 0; i < NumHounds; ++i)
			if (Hounds[i].M != DragonCore::Hunt::Scent::Mode::Heel && FVector::Dist2D(D, DragonBridge::ToFVector(Hounds[i].Pos)) < 60.0)
			{
				if (OutWho) *OutWho = TEXT("a hound");
				return true;
			}
		if (HandlerActor && FVector::Dist2D(D, Handler.PosM) < 120.0)
		{
			if (OutWho) *OutWho = TEXT("Gauti");
			return true;
		}
	}
	return false;
}

void UDragonHuntSubsystem::RecordSign(HW::Sign Sign, const FVector& PosM, bool bForceWitness)
{
	const bool bWitnessed = bForceWitness || IsWitnessedNow();
	if (!bWitnessed) return;
	const ADragonSky* Sky = ADragonSky::Get(this);
	const bool bNight = Sky ? Sky->IsNight() : false;
	const ADragonPawn* Pawn = PawnRef.Get();
	const double Agl = Pawn ? (double)Pawn->GetAGL() : 0.0;
	Wall.Record(Sign, GameHoursNow(), PlayS, DragonBridge::ToVec3(PosM), Agl, DragonBridge::ToStd(IslandOf(PosM).ToString()), bNight, true);
}

void UDragonHuntSubsystem::AddIslandHeat(const FVector& PosM, HW::HeatEvent Event)
{
	// Lures and Silver: a purse for sightings: the islanders talk, so a glimpse counts for more.
	Wall.AddHeat(DragonBridge::ToStd(IslandOf(PosM).ToString()), Event, PlayS);
	if (Event == HW::HeatEvent::Glimpse && Wall.Arrived(HW::Doctrine::LuresAndSilver))
		Wall.AddHeat(DragonBridge::ToStd(IslandOf(PosM).ToString()), HW::HeatEvent::LostHim, PlayS);
}

void UDragonHuntSubsystem::SetStoryReach(int32 Tier)
{
	bWallReachSet = true;
	Wall.SetStoryReach(Tier);
}

int32 UDragonHuntSubsystem::GetReachAt(FName Island) const
{
	return Wall.ReachAt(DragonBridge::ToStd(Island.ToString()));
}

void UDragonHuntSubsystem::DebugNightSightings(int32 N)
{
	const FVector At = Def.Camps.Num() ? Def.Camps[0].CentreM + FVector(60.0, 0.0, 30.0) : (PawnRef.IsValid() ? PawnRef->GetPosM() : FVector::ZeroVector);
	const std::string Isle = DragonBridge::ToStd(IslandOf(At).ToString());
	if (Wall.GetStoryReach() < 1) SetStoryReach(1);
	const double T = GameHoursNow();
	for (int32 i = 0; i < N; ++i)
	{
		// one sighting a few minutes apart, each from a different hood-man's watch (the play clock 2 min on)
		PlayS += 120.0;
		Wall.Record(HW::Sign::Sighting, T, PlayS, DragonBridge::ToVec3(At + FVector(25.0 * i, 0.0, 0.0)), 30.0, Isle, true, true);
		Wall.AddHeat(Isle, HW::HeatEvent::Glimpse, PlayS);
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] wall: %d witnessed night sightings at %s (%s)"), N, *DragonBridge::ToF(Isle), *Wall_Clock(T));
	Wall.Tick(T, Isle, true);
	DrainWallEvents();
}

// --- the tick ------------------------------------------------------------------------------------

void UDragonHuntSubsystem::TickWall(float Dt)
{
	PlayS += Dt;
	if (!bWallReachSet)
	{
		bWallReachSet = true;
		bWallUnattended = Wall_Cmd(TEXT("HuntSelfTest")) || Wall_Cmd(TEXT("HuntAutoplay")) || Wall_Cmd(TEXT("Bench")) || Wall_Cmd(TEXT("AutoShot"));
		const UDragonGameInstance* GI = UDragonGameInstance::Get(this);
		const bool bSaga = GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
		int32 Reach = bWallUnattended ? 0 : 1;
		FParse::Value(FCommandLine::Get(), TEXT("HuntReach="), Reach);
		// The saga's Reach is the story's (its save, Ch III's beat); free flight starts where Act I leaves it.
		if (!bSaga || Wall_Cmd(TEXT("HuntWallDemo"))) Wall.SetStoryReach(Reach);
		for (const FHuntCampDef& C : Def.Camps) Wall.MarkPresence(DragonBridge::ToStd(C.Island.ToString()));
		UE_LOG(LogDragon, Log, TEXT("[Hunt] wall: reach=%d%s, %d camps marked, difficulty heat x%.2f thresholds x%.2f"), Wall.GetStoryReach(),
			bWallUnattended ? TEXT(" (unattended: quiet)") : TEXT(""), Def.Camps.Num(), Wall.P.HeatGain, Wall.P.ThresholdMul);
	}
	SenseWallSigns(Dt);
	WallT += Dt;
	if (WallT < 1.f) return;
	WallT = 0.f;
	const ADragonPawn* Pawn = PawnRef.Get();
	const ADragonSky* Sky = ADragonSky::Get(this);
	const FName Isle = Pawn ? IslandOf(Pawn->GetPosM()) : FName(TEXT("isle_sea"));
	Wall.Tick(GameHoursNow(), DragonBridge::ToStd(Isle.ToString()), Sky ? Sky->IsNight() : false);
	DrainWallEvents();
	UpdateLanternSeason();
	TickFreeRoam();
	TickGearRead();
	// The save's old "heat" member mirrors the wall (M2 wrote what it held; the wall is authoritative now).
	SaveState.Heat = Wall.HeatMap();

	// -HuntHoundDemo (IMPL_M6 §3.6): a free-roam party, start to end, in free flight at Lundr by day. He walks the east
	// lane toward the camp (his line laid on foot), the island is made hot (Heat 3.4), the planner sends a party out from
	// the camp, the hounds own his line and bay him; then he steps into the burn and the line is lost; the party goes home.
	static int32 HoundPhase = 0;
	static double HoundT0 = 0.0;
	if (Wall_Cmd(TEXT("HuntHoundDemo")))
	{
		ADragonPawn* P = PawnRef.Get();
		if (HoundPhase == 0 && PlayS > 4.0 && P)
		{
			if (ADragonSky* S = ADragonSky::Get(this)) S->Hours = 11.f;
			HoundPhase = 1;
			HoundT0 = PlayS;
			P->PhotoGround(FVector(4540.0, 7004.0, Terrain.HeightAt(4540.0, 7004.0)), 180.f);
			StoryCommand(TEXT("quiet"));   // the camp itself keeps out of it: this is the hounds' hunt
		}
		else if (HoundPhase == 1 && P)
		{
			// the island made hot once the clock change has settled (free flight counts a midnight when the hour goes back)
			static bool bHeated = false;
			if (!bHeated && PlayS - HoundT0 > 3.0)
			{
				bHeated = true;
				for (int32 k = 0; k < 3; ++k) Wall.AddHeat("isle_lundr", HW::HeatEvent::Sighted, PlayS + 200.0 * k);
				Wall.AddHeat("isle_lundr", HW::HeatEvent::Glimpse, PlayS + 700.0);
				UE_LOG(LogDragon, Display, TEXT("[Hunt] hound demo: on foot in the east lane, Lundr's heat %.1f"), Wall.GetHeat("isle_lundr"));
			}
			// walking west down the lane at ~3 m/s (a step a second: this tick is 1 Hz)
			const double S = PlayS - HoundT0;
			const FVector A(4540.0, 7004.0, 0.0), B(4380.0, 6985.0, 0.0);
			const FVector At = FMath::Lerp(A, B, FMath::Clamp(S / 60.0, 0.0, 1.0));
			P->PhotoGround(FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y)), 185.f);
			if (SinceBayS < 2.0 || S > 120.0) { HoundPhase = 2; HoundT0 = PlayS; }
		}
		else if (HoundPhase == 2 && P && PlayS - HoundT0 > 8.0)
		{
			// into the burn north of the camp: the line ends at the water
			HoundPhase = 3;
			P->PhotoGround(FVector(4290.0, 6282.0, Terrain.HeightAt(4290.0, 6282.0)), 0.f);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] hound demo: he wades the burn at (4290, 6282)"));
			HoundT0 = PlayS;
		}
		else if (HoundPhase == 3 && (PackState == EPackState::Off || PlayS - HoundT0 > 150.0))
		{
			HoundPhase = 4;
			UE_LOG(LogDragon, Display, TEXT("[Hunt] hound demo done: breaks=%d pack=%d"), PackBreaks, (int32)PackState);
			if (Wall_Cmd(TEXT("HuntHoundDemoQuit"))) FPlatformMisc::RequestExit(false);
		}
	}

	// -HuntWallDemo (IMPL_M6 §2.5, the doctrine gate): six night sightings at the camp, then the clock runs on
	// 4 h a second until the news has had its two days, then (with -HuntWallDemoQuit) the game quits.
	static double DemoT0 = -1.0;
	static int32 DemoPhase = 0;
	if (Wall_Cmd(TEXT("HuntWallDemo")))
	{
		if (DemoPhase == 0 && PlayS > 4.0)
		{
			if (ADragonSky* S = ADragonSky::Get(this)) S->Hours = 23.25f;
			DebugNightSightings(6);
			DemoT0 = GameHoursNow();
			DemoPhase = 1;
		}
		else if (DemoPhase == 1)
		{
			if (Wall.Arrived(HW::Doctrine::LanternSeason)) { DemoPhase = 2; DemoT0 = PlayS; }
			else AdvanceClock(this, 4.f);
		}
		else if (DemoPhase == 2 && PlayS - DemoT0 > 6.0)
		{
			DemoPhase = 3;
			UE_LOG(LogDragon, Display, TEXT("[Hunt] wall demo done: lanterns=%d"), LanternBaskets.Num());
			if (Wall_Cmd(TEXT("HuntWallDemoQuit"))) FPlatformMisc::RequestExit(false);
		}
	}
}

void UDragonHuntSubsystem::SenseWallSigns(float Dt)
{
	ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn || Pawn->IsCaptive()) return;
	const FVector P = Pawn->GetPosM();

	// A hood-man has him: a glimpse (aware >= 0.3), the camp roused (anyone Alert: the "Sighted" horn).
	bool bAware = false, bAlertAny = false;
	for (const FHuntPerson& H : People)
	{
		if (H.bInside || !H.IsStanding()) continue;
		bAware |= H.Mind.Aware >= 0.3;
		bAlertAny |= H.Mind.St == EHuntState::Alert;
	}
	if (bAware)
	{
		AddIslandHeat(P, HW::HeatEvent::Glimpse);
		RecordSign(HW::Sign::Sighting, P, true);
	}
	if (bAlertAny && !bPrevAlertAny)
	{
		AddIslandHeat(P, HW::HeatEvent::Sighted);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] wall: sighted on %s, heat %.1f"), *IslandOf(P).ToString(), Wall.GetHeat(DragonBridge::ToStd(IslandOf(P).ToString())));
	}
	bPrevAlertAny = bAlertAny;

	// He rolled while nets were flying at him (Bracketing's habit).
	const int32 RollDir = Pawn->GetFlight().RollDir;
	if (RollDir != 0 && PrevRollDir == 0 && (Projectiles.CountInFlightAtDragon() > 0 || (Encounter && Encounter->IsActive())))
		RecordSign(HW::Sign::Roll, P);
	PrevRollDir = RollDir;

	// Low and flat-out passes, seen (Curtains' habit): the core keeps one stick per 90 s per island.
	if (!Pawn->IsGrounded() && Pawn->GetAGL() < 80.f)
	{
		if (Pawn->GetSpeedMS() > 90.f) RecordSign(HW::Sign::FastPass, P);
		else RecordSign(HW::Sign::LowPass, P);
	}

	// A long perch (20 s), seen.
	if (Pawn->IsPerched())
	{
		PerchHeldS += Dt;
		if (PerchHeldS >= 20.f && !bWasPerched) { bWasPerched = true; RecordSign(HW::Sign::Perch, P); }
	}
	else { PerchHeldS = 0.f; bWasPerched = false; }

	// Fed and slept: the world-state counters the M4/M5 systems keep.
	if (const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this))
	{
		const int64 Fish = WS->GetFlag(TEXT("fish.caught")), Slept = WS->GetFlag(TEXT("lair.slept"));
		if (PrevFishCaught >= 0 && Fish > PrevFishCaught) RecordSign(HW::Sign::Eating, P);
		if (PrevSlept >= 0 && Slept > PrevSlept) RecordSign(HW::Sign::Sleeping, P);
		PrevFishCaught = Fish;
		PrevSlept = Slept;
	}
}

void UDragonHuntSubsystem::DrainWallEvents()
{
	for (const HW::Event& E : Wall.TakeEvents())
	{
		const FString Doc = E.Doc < HW::Doctrine::Count ? DragonBridge::ToF(HW::DoctrineId(E.Doc)) : FString(TEXT("-"));
		switch (E.What)
		{
		case HW::Event::Kind::Threshold:
		{
			const HW::DoctrineState& S = Wall.GetDoctrine(E.Doc);
			const HW::Reading& Rd = Wall.Read();
			UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=%s threshold %s (sticks=%d night=%.0f%% rolls=%d sparks=%d lowfast=%d unseen=%.1fd) arrives %s"),
				*Doc, *Wall_Clock(S.ThresholdT), Rd.Sticks, Rd.NightFrac * 100.0, Rd.Rolls, Rd.Sparks, Rd.LowOrFast, Rd.UnseenDays, *Wall_Clock(S.ArriveT));
			// M6b: the news goes by boat: the supply knarr sails from Kaupangr now and makes harbour as the doctrine arrives
			if (!bWallUnattended || Wall_Cmd(TEXT("HuntWallDemo"))) ScheduleSupplyKnarr(E.Doc, S.ThresholdT, S.ArriveT);
			break;
		}
		case HW::Event::Kind::Arrived:
		{
			const HW::DoctrineState& S = Wall.GetDoctrine(E.Doc);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=%s arrived %s after=%.1fh knarr=kaupangr_supply gear=\"%s\" camps=%d"),
				*Doc, *Wall_Clock(E.T), E.T - S.ThresholdT, Wall_Gear(E.Doc), Def.Camps.Num());
			if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(this))
				SD->PushToast(FName(TEXT("hunt")), FDragonStrings::Get(TEXT("ui.hunt.doctrine.title")),
					FDragonStrings::Get(FName(*(TEXT("ui.hunt.doctrine.") + Doc))));
			UpdateDoctrineHardware();   // M6b: the gear the doctrine calls for goes up
			break;
		}
		case HW::Event::Kind::Held:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=%s threshold %s held (locked until after Ch VIII)"), *Doc, *Wall_Clock(E.T));
			break;
		case HW::Event::Kind::Released:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=%s released %s"), *Doc, *Wall_Clock(E.T));
			break;
		case HW::Event::Kind::Stick:
			UE_LOG(LogDragon, Log, TEXT("[Hunt] stick %s on %s %s"), *DragonBridge::ToF(E.Text), *DragonBridge::ToF(E.Island), *Wall_Clock(E.T));
			break;
		case HW::Event::Kind::HeatTier:
			UE_LOG(LogDragon, Log, TEXT("[Hunt] heat %s tier=%d (%s) h=%.2f"), *DragonBridge::ToF(E.Island), E.Value, *DragonBridge::ToF(E.Text), Wall.GetHeat(E.Island));
			break;
		case HW::Event::Kind::Reach:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] reach=%d"), E.Value);
			break;
		default: break;
		}
	}
}

void UDragonHuntSubsystem::UpdateLanternSeason()
{
	// Lantern Season in the world: fire-baskets on chains round every camp (downwash cannot snuff them: the
	// chain swings, the coals stay in), lit with the camp's braziers; every patrol carries a torch after dark
	// (DragonHuntSubsystem::TickCamp reads the doctrine). Unattended runs keep the M5 camp unless shown.
	const bool bWant = Wall.Arrived(HW::Doctrine::LanternSeason) && (!bWallUnattended || Wall_Cmd(TEXT("HuntWallDemo")) || Wall_Cmd(TEXT("HuntLanterns")));
	if (!bWant || bLanternsUp || !bSpawned) return;
	bLanternsUp = true;
	for (int32 c = 0; c < Def.Camps.Num(); ++c)
	{
		const FHuntCampDef& C = Def.Camps[c];
		const int32 N = 5;
		for (int32 k = 0; k < N; ++k)
		{
			const double A = 2.0 * UE_DOUBLE_PI * (k + 0.5) / N;
			const double Ring = FMath::Max(14.0, C.RadiusM * 0.72);
			FHuntStructureDef S;
			S.Id = FName(*FString::Printf(TEXT("%s_lantern_%d"), *C.Id.ToString(), k));
			S.Kind = EHuntStructureKind::Brazier;
			S.Mesh = FName(TEXT("brazier"));
			S.PosM = C.CentreM + FVector(FMath::Cos(A) * Ring, FMath::Sin(A) * Ring, 0.0);
			S.PosM.Z = Terrain.HeightAt(S.PosM.X, S.PosM.Y);
			S.YawRad = (float)A;
			S.RadiusM = 1.2f;
			S.bLitAtStart = HoursNow() >= 19.5f || HoursNow() < 7.f;
			S.bChained = true;
			const int32 Before = Structures.Num();
			SpawnStructure(c, S);
			if (Structures.Num() > Before) LanternBaskets.Add(Structures.Last());
		}
	}
	UE_LOG(LogDragon, Display, TEXT("[Hunt] doctrine=lantern_season in the world: %d chained fire-baskets round %d camp(s), torches on every patrol after dark"),
		LanternBaskets.Num(), Def.Camps.Num());
}

// --- free-roam hunts -----------------------------------------------------------------------------

void UDragonHuntSubsystem::TickFreeRoam()
{
	const ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn || bWallUnattended) { FreeRoamWhy = TEXT("unattended"); return; }
	if (IsScenarioRunning()) { FreeRoamWhy = TEXT("scenario"); return; }
	// A free-roam party out: go home when the line is lost twice, or after GiveUpS without contact (a bay).
	if (PackState == EPackState::Out && bPartyIsFreeRoam)
	{
		if (SinceBayS < 5.0) PartyContactS = PlayS;
		const bool bGiveUp = PackBreaks >= 2 || PlayS - FMath::Max(PartyStartS, PartyContactS) > 480.0;
		if (bGiveUp)
		{
			RecallPack(PackBreaks >= 2 ? FName(TEXT("lost_the_line")) : FName(TEXT("no_contact")));
			FreeRoamLastPartyS = PlayS;
			if (PackBreaks >= 2) AddIslandHeat(Pawn->GetPosM(), HW::HeatEvent::LostHim);
		}
		return;
	}
	HW::FreeRoamInput In;
	const FName Isle = IslandOf(Pawn->GetPosM());
	In.Reach = GetReachAt(Isle);
	In.Heat = Wall.GetHeat(DragonBridge::ToStd(Isle.ToString()));
	const UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
	In.bStoryOwnsMoment = (SD && SD->IsRunning() && SD->WantsQuietAmbient()) || (Captivity && Captivity->IsActive()) || (Encounter && Encounter->IsActive()) || bPackStory;
	In.bResting = Pawn->IsSleeping();
	In.bAtLair = false;
	if (UWorld* W = GetWorld())
		for (TActorIterator<ADragonLair> It(W); It && !In.bAtLair; ++It)
			In.bAtLair = It->IsBuilt() && FVector::Dist2D(It->GetBedM(), Pawn->GetPosM()) < 30.0;
	In.bPartyOut = PackState == EPackState::Out || PackState == EPackState::Home;   // still walking home counts as out
	In.SinceLastPartyS = PlayS - FreeRoamLastPartyS;
	In.SinceEscapeS = PlayS - FreeRoamLastEscapeS;
	In.Hour = HoursNow();
	In.bLanternSeason = Wall.Arrived(HW::Doctrine::LanternSeason);
	In.bDawnRaid = Wall.Arrived(HW::Doctrine::DawnRaid);
	// The freshest point of his line, and how far it is from a camp the party would set out from.
	FVector Origin = FVector::ZeroVector;
	if (const DragonCore::Hunt::Scent::Point* N = Scent.Newest())
	{
		In.FreshSpoorAgeH = GameHoursNow() - N->T;
		const FVector NM = DragonBridge::ToFVector(N->Pos);
		for (const FHuntCampDef& C : Def.Camps)
		{
			const double D = FVector::Dist2D(C.CentreM, NM);
			if (D < In.FreshSpoorDistM) { In.FreshSpoorDistM = D; Origin = C.CentreM; }
		}
	}
	const HW::FreeRoamDecision D = HW::PlanFreeRoam(In, Wall.P);
	FreeRoamWhy = FString(D.Why);
	if (!D.bLaunch) return;
	StartPack(Origin, FName(TEXT("free_roam")), D.Hounds, false);
	bPartyIsFreeRoam = true;
	PartyStartS = PartyContactS = PlayS;
	UE_LOG(LogDragon, Display, TEXT("[Hunt] free-roam party out from (%.0f, %.0f): %d hounds, reach=%d heat=%.1f spoor %.0f m / %.0f min old"),
		Origin.X, Origin.Y, D.Hounds, In.Reach, In.Heat, In.FreshSpoorDistM, In.FreshSpoorAgeH * 60.0);
}
