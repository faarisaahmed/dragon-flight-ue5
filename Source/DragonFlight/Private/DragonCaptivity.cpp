#include "DragonCaptivity.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntEncounter.h"
#include "DragonDialogue.h"
#include "DragonGameInstance.h"
#include "DragonHuntStructure.h"
#include "DragonHuntSfx.h"
#include "DragonLightSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSky.h"
#include "DragonIds.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonSaveGame.h"
#include "UI/DragonInput.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITypes.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonPerception.h"
#include "Containers/Ticker.h"
#include "Engine/World.h"
#include <cmath>

// Capture -> Taken -> the cage cart -> escape (ROADMAP C12, C13; SYS_Hunters §7; IMPL_M2 §4.6). The
// header comment is the spec; this file is its clock.
//
// Who writes what: while captivity is active it owns the duty people of its camp (State Duty: the
// brain and the encounter leave them alone) — the four haulers and two escorts walk at their slots
// round the cart (ADragonCageCart::GetHaulSlotM, written here every frame as DutyTargetM and walked
// here too, so the cart's tip-clear rule never waits on another system), and the night guard's eyes
// are this file's (DragonPerception's ordinary sight with the bars at trans 0.5).
//
// Input: ADragonPawn::TickCaptive hands CaptiveInput the turn and Interact while he rides in the cage;
// on foot (the night's slip-out) UDragonRestraintComponent::TickRestraint forwards the same.
//
// NOTHING SOFT-LOCKS: no cart or road -> free at once; the cart rolls past the ford -> the night route;
// two failures -> the guard dozes; four -> a squall snaps the pin; a long slip-out -> any ground will
// do for the strap; and the straps work loose by themselves once nobody is within 60 m (the Model).

namespace
{
	namespace CapP = DragonCore::Hunt::Perception;

	constexpr float CapBeatS = 0.9f;                // the haul chant (DragonBindModel's Struggle::BeatS)
	constexpr float CapBeatWindowS = 0.15f;
	constexpr int32 CapTipHoodCrossings = 5;        // in the water, still hooded: shake it off blind (worked off on the
	                                                // road, it is already gone: the ride's reward)
	constexpr int32 CapHaulers = 4;
	constexpr int32 CapEscorts = 2;
	constexpr float CapCrewWalkMS = 2.2f;           // keeping up with a 1.3 m/s cart, catching up after a stop
	constexpr float CapCrewRunMS = 4.5f;            // "Hold it!": clear of the cart before it goes
	constexpr float CapGuardWalkMS = 1.4f;
	constexpr float CapSeenShowS = 4.f;             // ".seen" stays up, progress cannot build
	constexpr float CapSeenAware = 1.0f;            // the guard's meter at "Alert": he has seen him
	constexpr float CapBarsTrans = 0.5f;            // the cage's slats (SYS_Hunters §7.3)
	constexpr float CapDozeAttention = 0.3f;
	constexpr int32 CapDozeAfter = 2;
	constexpr int32 CapSquallAfter = 4;
	constexpr float CapGuardLookS = 14.f;           // the guard's round: he looks at the cage, then about him
	constexpr float CapGuardWatchS = 5.f;           // of which this long at the cage (dozing: 2 s)
	constexpr float CapNightHour = 23.f;
	constexpr float CapWakeHour = 21.f;             // he comes to at dusk (WakeSkipFor)
	constexpr float CapEscapeGraceS = 1.f;          // after the tip, the escorts' nets wait this long (3 s: the water held no threat, round 2)
	constexpr float CapLookCycleS = 13.f;           // the ride: each escort looks at the cage 3.5 s of every 13 s
	constexpr float CapLookS = 3.5f;
	constexpr float CapLookWarnS = 1.2f;            // ... and his eye on the HUD fills this long before he turns
	constexpr float CapRideSeenWear = 10.f;
	constexpr float CapRideSeenShowS = 3.f;
	constexpr float CapCastWindUpS = 1.4f;          // the water: an escort's cast (the throw-net's Gentle swing: readable)
	constexpr float CapCastReachM = 9.f;            // he wades to within this (the throw-net's 14 m, closer in the water)
	constexpr float CapCastEveryS = 4.f;
	constexpr float CapDuckWindowS = 1.0f;          // a thrash in the swing's last second ducks the net
	constexpr float CapNetBiteS = 1.5f;             // a cast net bitten off him in the water
	constexpr int32 CapNetVisualBase = 90000;       // fake restraint ids for the cast nets' drapes (never a Model id)
	constexpr int32 CapBanterLines = 6;             // ui.hunt.banter.1..6, the haulers on the road
	constexpr float CapEdgeSlope = 0.6f;            // a sharp rock edge: 1.8 m of rise within 3 m
	constexpr float CapBrazierReachM = 4.f;
	constexpr float CapSlipAnywhereS = 120.f;       // fail-forward: after this the strap is frayed enough for any stone
	constexpr float CapCardGraceS = 1.f;
	constexpr float CapEscapeSaveWaitS = 120.f;

	const FName CapFlagTaken(TEXT("hunt_taken"));
	const FName CapFlagEscaped(TEXT("hunt_escaped"));
	const FName CapMethodFord(TEXT("ford"));
	const FName CapMethodNight(TEXT("night"));

	/** A side push packed in one int (LastCross): bits 0-1 the raw side now, bits 2-3 the last side pushed. 0 = none. */
	int32 Cap_SideCode(int32 S) { return S > 0 ? 1 : (S < 0 ? 2 : 0); }
	int32 Cap_SideOf(int32 Code) { return Code == 1 ? 1 : (Code == 2 ? -1 : 0); }

	int32 Cap_CrewRank(EHuntRole R)
	{
		// The cart's haulers come from the crew first (DragonHuntCore.h Role::Crew), the lag-leader last.
		switch (R)
		{
		case EHuntRole::Crew: return 0;
		case EHuntRole::ThrowNetter: return 1;
		case EHuntRole::NetThrower: return 2;
		case EHuntRole::Watch: return 3;
		case EHuntRole::HornMan: return 4;
		default: return 5;
		}
	}

	bool Cap_IsCaptivityDuty(EHuntDuty D)
	{
		return D == EHuntDuty::Haul || D == EHuntDuty::Escort || D == EHuntDuty::Guard;
	}

	TArray<int32>& Cap_Scratch()
	{
		static TArray<int32> S;   // game thread; reused
		return S;
	}

	/** Walks a duty person toward a point on the heightfield (people have no collision; the road is clear). */
	void Cap_Walk(FHuntPerson& P, const FVector& TargetM, float Speed, float Dt, const FHuntTerrain& T)
	{
		FVector D = TargetM - P.PosM;
		D.Z = 0.0;
		const double Dist = D.Size();
		if (Dist < 0.05 || Dt <= 0.f)
		{
			P.bMoving = false;
			P.VelM = FVector::ZeroVector;
			return;
		}
		const FVector Dir = D / Dist;
		const double Step = FMath::Min<double>(Dist, (double)Speed * Dt);
		P.PosM += Dir * Step;
		P.PosM.Z = T.HeightAt(P.PosM.X, P.PosM.Y);
		P.VelM = Dir * (Step / Dt);
		P.bMoving = Step > 0.01;
		P.YawRad = (float)FMath::Atan2(Dir.Y, Dir.X);
		P.HeadYawRad = P.YawRad;
	}

	/** The camp's drag-road (nullptr when the data has none). */
	const FHuntRoadDef* Cap_Road(const UDragonHuntSubsystem* Hunt, int32 Camp)
	{
		if (!Hunt || !Hunt->GetWorldDef().Camps.IsValidIndex(Camp)) return nullptr;
		return Hunt->GetWorldDef().FindRoad(Hunt->GetWorldDef().Camps[Camp].Road);
	}

	FName Cap_CampId(const UDragonHuntSubsystem* Hunt, int32 Camp)
	{
		return (Hunt && Hunt->GetWorldDef().Camps.IsValidIndex(Camp)) ? Hunt->GetWorldDef().Camps[Camp].Id : NAME_None;
	}

	ADragonPawn* Cap_Pawn(const UDragonHuntSubsystem* Hunt)
	{
		return Hunt ? Hunt->GetPawn() : nullptr;
	}

	UDragonRestraintComponent* Cap_Restraint(const UDragonHuntSubsystem* Hunt)
	{
		ADragonPawn* Pawn = Cap_Pawn(Hunt);
		return Pawn ? Pawn->GetRestraint() : nullptr;
	}

	/** The Model id of the first restraint of a kind on him (0 when none). */
	int32 Cap_FindRestraint(const UDragonRestraintComponent* Rc, ERestraintKind K)
	{
		if (!Rc) return 0;
		for (const DragonCore::Hunt::Bind::Restraint& R : Rc->GetModel().GetAll())
			if (R.Kind == K) return R.Id;
		return 0;
	}

	/** A sharp edge to fray the strap on: the ground drops or rises 1.8 m within 3 m of him. */
	bool Cap_AtEdge(const FHuntTerrain& T, const FVector& PosM)
	{
		const double H0 = T.HeightAt(PosM.X, PosM.Y);
		for (int32 k = 0; k < 8; ++k)
		{
			const double A = k * PI / 4.0;
			const double H = T.HeightAt(PosM.X + FMath::Cos(A) * 3.0, PosM.Y + FMath::Sin(A) * 3.0);
			if (FMath::Abs(H - H0) > CapEdgeSlope * 3.0) return true;
		}
		return false;
	}

	bool Cap_AtLitBrazier(const UDragonHuntSubsystem* Hunt, const FVector& PosM)
	{
		for (const TWeakObjectPtr<ADragonHuntStructure>& W : Hunt->GetStructures())
			if (const ADragonBrazier* B = Cast<ADragonBrazier>(W.Get()))
				if (B->IsLit() && FVector::Dist2D(B->GetDef().PosM, PosM) < CapBrazierReachM + B->GetDef().RadiusM) return true;
		return false;
	}

	// --- text (formatted once per key and glyph device: GetObjectiveLine is read every frame) -------

	struct FCapTextCache
	{
		uint32 Serial = MAX_uint32;
		int32 Device = -1;
		TMap<FName, FText> Texts;
	};

	FText Cap_KeyText(EDragonAction Action, EUiInputDevice Device)
	{
		const FKey Key = FDragonActions::Get().PrimaryKey(Action, Device);
		return Key.IsValid() ? FDragonActions::KeyLabel(Key) : FText::FromString(TEXT("?"));
	}

	FText Cap_Text(const UObject* Ctx, const TCHAR* Key)
	{
		static FCapTextCache C;
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(Ctx);
		const EUiInputDevice Device = UI ? UI->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
		const uint32 Serial = FDragonActions::Get().GetSerial();
		if (C.Serial != Serial || C.Device != (int32)Device)
		{
			C.Texts.Reset();
			C.Serial = Serial;
			C.Device = (int32)Device;
		}
		const FName K(Key);
		if (const FText* T = C.Texts.Find(K)) return *T;
		FFormatNamedArguments Args;
		Args.Add(TEXT("left"), Cap_KeyText(EDragonAction::TurnLeft, Device));
		Args.Add(TEXT("right"), Cap_KeyText(EDragonAction::TurnRight, Device));
		Args.Add(TEXT("interact"), Cap_KeyText(EDragonAction::Interact, Device));
		return C.Texts.Add(K, FDragonStrings::Format(K, Args));
	}

	/** The one escape-save waiter (UDragonCaptivity::StopEscapeSave removes it on a load or a new saga). */
	FTSTicker::FDelegateHandle GCapSaveTicker;

	/**
	 * The escape's autosave ("Escaped", C28). Saving is still blocked while the lag is roused (the
	 * chase he just slipped), so it waits for the hunt to calm, up to two minutes, on the core ticker.
	 * It belongs to the game it was started in: loads and new sagas happen in place in the same world,
	 * so the waiter is removed by them (StopEscapeSave), and it gives up by itself if the active saga is
	 * no longer the one he escaped in.
	 */
	void Cap_SaveWhenCalm(UWorld* World)
	{
		UDragonCaptivity::StopEscapeSave();
		auto TryNow = [](UWorld* W) -> bool
		{
			const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(W);
			if (Hunt && Hunt->IsSaveBlocked()) return false;
			if (UDragonSaveSubsystem* Save = UDragonSaveSubsystem::Get(W))
				Save->RequestSave(EDragonSaveKind::Auto, EDragonSaveReason::Checkpoint, -1, TEXT("Escaped"));
			return true;
		};
		if (!World || TryNow(World)) return;
		const TWeakObjectPtr<UWorld> Weak(World);
		const UDragonGameInstance* GI0 = UDragonGameInstance::Get(World);
		const int32 Saga = GI0 ? GI0->GetActiveSaga() : 0;
		const TSharedRef<float> Left = MakeShared<float>(CapEscapeSaveWaitS);
		GCapSaveTicker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([Weak, Left, TryNow, Saga](float Dt) -> bool
		{
			UWorld* W = Weak.Get();
			const UDragonGameInstance* GI = W ? UDragonGameInstance::Get(W) : nullptr;
			const bool bSameGame = W && (!GI || GI->GetActiveSaga() == Saga);
			bool bMore = false;
			if (bSameGame)
			{
				*Left -= Dt;
				if (!TryNow(W))
				{
					if (*Left > 0.f) bMore = true;
					// Two minutes and still roused: ask anyway (the save system logs why it was refused).
					else if (UDragonSaveSubsystem* Save = UDragonSaveSubsystem::Get(W))
						Save->RequestSave(EDragonSaveKind::Auto, EDragonSaveReason::Checkpoint, -1, TEXT("Escaped"));
				}
			}
			if (!bMore) GCapSaveTicker.Reset();
			return bMore;
		}), 1.f);
	}
}

void UDragonCaptivity::StopEscapeSave()
{
	if (!GCapSaveTicker.IsValid()) return;
	FTSTicker::RemoveTicker(GCapSaveTicker);
	GCapSaveTicker.Reset();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] the escape's waiting autosave is dropped (a load, a new saga or the world ended)"));
}

// --- lifetime ------------------------------------------------------------------------------------

void UDragonCaptivity::Init(UDragonHuntSubsystem* InOwner)
{
	Owner = InOwner;
	Phase = ECaptivityPhase::None;
	PhaseT = 0.f;
}

const TCHAR* UDragonCaptivity::PhaseName(ECaptivityPhase P)
{
	switch (P)
	{
	case ECaptivityPhase::None: return TEXT("none");
	case ECaptivityPhase::Taking: return TEXT("taking");
	case ECaptivityPhase::Card: return TEXT("card");
	case ECaptivityPhase::Waking: return TEXT("waking");
	case ECaptivityPhase::Riding: return TEXT("riding");
	case ECaptivityPhase::Ford: return TEXT("ford");
	case ECaptivityPhase::Tipped: return TEXT("tipped");
	case ECaptivityPhase::Night: return TEXT("night");
	case ECaptivityPhase::Hood: return TEXT("hood");
	case ECaptivityPhase::Pin: return TEXT("pin");
	case ECaptivityPhase::SlipOut: return TEXT("slipout");
	case ECaptivityPhase::Free: return TEXT("free");
	case ECaptivityPhase::Done: return TEXT("done");
	default: return TEXT("?");
	}
}

float UDragonCaptivity::WakeSkipFor(float HoursNow)
{
	const float ToDusk = FMath::Fmod(CapWakeHour - HoursNow + 48.f, 24.f);
	return (ToDusk >= 6.f && ToDusk <= 14.f) ? ToDusk : WakeSkipHours;
}

void UDragonCaptivity::SetPhase(ECaptivityPhase P)
{
	if (P == Phase) return;
	Phase = P;
	PhaseT = 0.f;
	Progress = 0.f;
	LastCross = 0;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] captivity phase=%s"), PhaseName(P));

	if (P == ECaptivityPhase::SlipOut)
	{
		// Out of the sprung door on foot, behind the cart; the hood is off, the strap and jesses stay
		// (no take-off: the hobble), so it is ground stealth to an edge or a fire.
		UDragonHuntSubsystem* Hunt = Owner;
		ADragonCageCart* C = Cart.Get();
		ADragonPawn* Pawn = Cap_Pawn(Hunt);
		if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->SetHooded(false);
		if (C) C->OpenDoor();
		if (Hunt && Pawn && Pawn->IsCaptive())
		{
			const FTransform Base = C ? C->GetActorTransform() : FTransform(Pawn->GetPosM() * DragonUnits::M);
			FVector At = Base.TransformPosition(FVector(-4.8, 0.0, 0.0) * DragonUnits::M) / DragonUnits::M;
			At.Z = Hunt->GetTerrain().HeightAt(At.X, At.Y);
			const float Yaw = (float)Base.Rotator().Yaw + 180.f;
			Pawn->ReleaseCaptive(At, Yaw, Hunt->GetTerrain().DepthAt(At.X, At.Y) > 0.8);
		}
	}
}

// --- capture -----------------------------------------------------------------------------------------

void UDragonCaptivity::BeginCapture(int32 InCamp, const FVector& AtM)
{
	if (IsCaptive())
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] BeginCapture while already taken (%s): ignored"), PhaseName(Phase));
		return;
	}
	Camp = InCamp;
	TakenAtM = AtM;
	Failures = 0;
	BeatT = 0.f;
	UnseenT = 0.f;
	SeenCooldown = 0.f;
	bHobbleOff = false;
	bJessesOff = false;
	Method = NAME_None;
	Cart = nullptr;

	// "Times taken this saga" (the card): the world-state flag carries it through saves.
	if (UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(Owner)) TimesTaken = WSS->AddFlag(CapFlagTaken, 1);
	else ++TimesTaken;

	SetPhase(ECaptivityPhase::Taking);

	// The sound goes on over the fade: the chant (Tick's drum), and the horn's three shorts ("Down")
	// from the horn-man where he stands, else from beside him.
	if (UDragonHuntSubsystem* Hunt = Owner)
	{
		FVector HornAt = AtM + FVector(0.0, 0.0, 1.6);
		for (const FHuntPerson& P : Hunt->GetPeople())
			if (P.Camp == Camp && P.Role == EHuntRole::HornMan && !P.IsDown() && !P.bInside) { HornAt = P.EyeM(); break; }
		DragonHuntSfx::Horn(Hunt, HornAt * DragonUnits::M, EHornCall::Down);
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] taken at %s (camp %s, times taken %d)"), *AtM.ToString(), *Cap_CampId(Owner, Camp).ToString(), TimesTaken);
}

void UDragonCaptivity::ChooseBreakFree()
{
	if (Phase != ECaptivityPhase::Taking && Phase != ECaptivityPhase::Card)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] ChooseBreakFree in phase %s: ignored"), PhaseName(Phase));
		return;
	}
	UDragonHuntSubsystem* Hunt = Owner;
	if (!Hunt) return;

	// Time passes while he is out (C12): the sky jumps, the saga day rolls if it must.
	{
		const ADragonSky* Sky = ADragonSky::Get(Hunt);
		const float Skip = WakeSkipFor(Sky ? Sky->Hours : 11.f);
		UDragonHuntSubsystem::AdvanceClock(Hunt, Skip);
	}

	const FHuntRoadDef* Road = Cap_Road(Hunt, Camp);
	ADragonCageCart* C = Hunt->GetCart(Cap_CampId(Hunt, Camp));
	ADragonPawn* Pawn = Cap_Pawn(Hunt);
	UDragonRestraintComponent* Rc = Cap_Restraint(Hunt);
	if (!Road || !C || !Pawn || !Rc)
	{
		// No cart to wake in (data or a missing structure): he comes to where he lay, the nets cut by the
		// lag who could not carry him. Never a soft-lock.
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] captivity: no %s for camp %s: freed where he lay"),
			!Road ? TEXT("road") : !C ? TEXT("cart") : TEXT("pawn"), *Cap_CampId(Hunt, Camp).ToString());
		Free(CapMethodNight);
		return;
	}
	Cart = C;
	TippedAtT = -1.f;
	bWatched = false;
	bJessesOffRide = false;
	RideProgress = 0.f;
	RideSeen = 0;
	Caster = INDEX_NONE;
	CastT = 0.f;
	CastCool = 0.f;
	bDucked = false;
	NetsOnHim = 0;
	NetBiteT = 0.f;
	NetVisuals.Reset();

	// The cart on its drag-road, WakeBeforeFordM short of the ford (a road without a ford: its start).
	const float S0 = Road->CumM.IsValidIndex(Road->FordIndex) ? FMath::Max(0.f, Road->FordDistance() - Road->WakeBeforeFordM) : 0.f;
	C->PlaceOnRoad(Road, S0);

	// The lag becomes its crew: four on the rope, two beside the cage; the rest are back at the camp's
	// routine (8 hours on, whoever was knocked flat is long up: only the standing are re-staged).
	TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
	TArray<int32>& Pick = Cap_Scratch();
	Pick.Reset();
	// Only men on their feet: a knocked man lies out his 45-75 s and gets up (S4), never staged onto the rope.
	for (int32 i = 0; i < People.Num(); ++i)
		if (People[i].Camp == Camp && !People[i].IsDown()) Pick.Add(i);
	Pick.Sort([&People](int32 A, int32 B)
	{
		const int32 RA = Cap_CrewRank(People[A].Role), RB = Cap_CrewRank(People[B].Role);
		return RA != RB ? RA < RB : A < B;
	});
	// The two escorts: a throw-net man (he wades in and casts after the tip) and a hand-net man (the getaway's
	// one long, telegraphed throw), each with one net (playtest round 2: two throw-nets meant thrown=0 once he
	// was airborne a second after Free). The lag-leader stands in for either. After the four haulers.
	{
		TArray<int32> Esc;
		for (const int32 i : Pick)
			if (Esc.Num() < 1 && People[i].Role == EHuntRole::ThrowNetter) Esc.Add(i);
		for (const int32 i : Pick)
			if (Esc.Num() < CapEscorts && People[i].Role == EHuntRole::NetThrower) { Esc.Add(i); break; }
		for (const int32 i : Pick)
			if (Esc.Num() < CapEscorts && !Esc.Contains(i) && (People[i].Role == EHuntRole::LagLeader || People[i].Role == EHuntRole::ThrowNetter)) Esc.Add(i);
		if (Pick.Num() > CapHaulers + Esc.Num())
		{
			for (const int32 i : Esc) Pick.Remove(i);
			for (int32 e = 0; e < Esc.Num(); ++e) Pick.Insert(Esc[e], FMath::Min(CapHaulers + e, Pick.Num()));
		}
	}
	const float CartYaw = FMath::DegreesToRadians((float)C->GetActorRotation().Yaw);
	int32 K = 0;
	for (const int32 i : Pick)
	{
		if (K < CapHaulers + CapEscorts)
		{
			const bool bHaul = K < CapHaulers;
			const FVector Slot = C->GetHaulSlotM(K);
			Hunt->StagePerson(i, Slot, CartYaw, EHuntState::Duty, bHaul ? EHuntAct::CartHaul : EHuntAct::Walk);
			FHuntPerson& P = People[i];
			P.Duty = bHaul ? EHuntDuty::Haul : EHuntDuty::Escort;
			P.DutyTargetM = Slot;
			if (!bHaul && (P.Role == EHuntRole::ThrowNetter || P.Role == EHuntRole::LagLeader)) P.ThrowNets = FMath::Max(P.ThrowNets, 1);
			if (!bHaul && P.Role == EHuntRole::NetThrower) P.HandNets = FMath::Max(P.HandNets, 1);
			++K;
		}
		else
		{
			FHuntPerson& P = People[i];
			P.Duty = EHuntDuty::None;
			P.WindUp = 0.f;
			if (!P.IsDown())
			{
				P.Mind.St = EHuntState::Calm;
				P.Mind.Aware = 0.0;
				P.Mind.StateT = 0.0;
				P.Mind.bHasPoi = false;
			}
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] cart crew: %d hauler(s), %d escort(s)"), FMath::Min(K, CapHaulers), FMath::Max(0, K - CapHaulers));

	// Him: in the cage, hooded, hobbled, jessed.
	Rc->ApplyCaptiveRestraints();
	Pawn->SetCaptive(C);
	Wake();
}

void UDragonCaptivity::Wake()
{
	BeatT = 0.f;
	SetPhase(ECaptivityPhase::Waking);
}

void UDragonCaptivity::Cancel()
{
	if (Phase == ECaptivityPhase::None) return;
	UDragonHuntSubsystem* Hunt = Owner;
	ADragonPawn* Pawn = Cap_Pawn(Hunt);
	// Everything he was taken in or strapped with goes (the card's load restores the saved world).
	if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->ClearAll();
	if (Pawn && Pawn->IsCaptive())
	{
		// Beside the cart on the ground: a load that follows puts him where the save says.
		ADragonCageCart* C = Cart.Get();
		const FVector At = C ? C->GetActorLocation() / DragonUnits::M + FVector(0.0, 6.0, 0.0) : Pawn->GetPosM();
		const FVector Ground(At.X, At.Y, Hunt ? Hunt->GetTerrain().HeightAt(At.X, At.Y) : At.Z);
		Pawn->ReleaseCaptive(Ground, C ? (float)C->GetActorRotation().Yaw : 0.f, Hunt && Hunt->GetTerrain().DepthAt(At.X, At.Y) > 0.8);
	}
	if (Hunt)
		for (FHuntPerson& P : Hunt->GetPeopleMutable())
			if (P.Camp == Camp && Cap_IsCaptivityDuty(P.Duty))
			{
				P.Duty = EHuntDuty::None;
				if (P.Mind.St == EHuntState::Duty) { P.Mind.St = EHuntState::Calm; P.Mind.StateT = 0.0; P.Act = EHuntAct::Walk; }
			}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] captivity cancelled in phase %s (no consequences)"), PhaseName(Phase));
	Phase = ECaptivityPhase::None;
	PhaseT = 0.f;
	Progress = 0.f;
	Cart = nullptr;
}

// --- the clock ---------------------------------------------------------------------------------------

void UDragonCaptivity::Tick(float Dt)
{
	if (Phase == ECaptivityPhase::None || Phase == ECaptivityPhase::Done || !Owner) return;
	Dt = FMath::Clamp(Dt, 0.f, 0.1f);
	UDragonHuntSubsystem* Hunt = Owner;
	PhaseT += Dt;
	ClockT += Dt;
	SeenCooldown = FMath::Max(0.f, SeenCooldown - Dt);
	ADragonCageCart* C = Cart.Get();

	// The haul chant: a drum every 0.9 s, the heave accented (every other beat). It drives the HUD's
	// ring and the ford's weight throws.
	const bool bChant = Phase == ECaptivityPhase::Taking || Phase == ECaptivityPhase::Riding || Phase == ECaptivityPhase::Ford
		|| (Phase == ECaptivityPhase::Night && C && C->GetPhase() != ECartPhase::Stopped);
	if (bChant)
	{
		const int32 B0 = (int32)std::floor(BeatT / CapBeatS);
		BeatT += Dt;
		const int32 B1 = (int32)std::floor(BeatT / CapBeatS);
		if (B1 != B0) DragonHuntSfx::HaulDrum(Hunt, (B1 & 1) == 1);
	}

	// A cart that went away (the camp was reset under us) leaves him free rather than in nowhere.
	const bool bNeedsCart = Phase == ECaptivityPhase::Waking || Phase == ECaptivityPhase::Riding || Phase == ECaptivityPhase::Ford
		|| Phase == ECaptivityPhase::Tipped || Phase == ECaptivityPhase::Night || Phase == ECaptivityPhase::Hood || Phase == ECaptivityPhase::Pin;
	if (bNeedsCart && !C)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] captivity: the cart is gone in phase %s: freed"), PhaseName(Phase));
		Free(CapMethodNight);
		return;
	}

	// The crew walk at their slots (they step clear on "Hold it!" and when it tips: S3).
	if (C && (Phase == ECaptivityPhase::Waking || Phase == ECaptivityPhase::Riding || Phase == ECaptivityPhase::Ford
		|| Phase == ECaptivityPhase::Tipped || Phase == ECaptivityPhase::Night))
	{
		const FHuntTerrain& T = Hunt->GetTerrain();
		const bool bRun = C->GetPhase() == ECartPhase::Tipping || C->GetPhase() == ECartPhase::Tipped || C->GetRockStreak() >= 3;
		const bool bHauling = C->GetPhase() == ECartPhase::Hauling || C->GetPhase() == ECartPhase::AtFord || C->GetPhase() == ECartPhase::Rocking;
		int32 KHaul = 0, KEsc = 0;
		TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
		for (FHuntPerson& P : People)
		{
			if (P.Camp != Camp || P.IsDown()) continue;
			int32 Slot = INDEX_NONE;
			if (P.Duty == EHuntDuty::Haul) Slot = KHaul++;
			else if (P.Duty == EHuntDuty::Escort) Slot = CapHaulers + KEsc++;
			if (Slot == INDEX_NONE || Slot >= CapHaulers + CapEscorts) continue;
			// In the water the escorts are the casts' (TickEscortCasts walks them in).
			if (Phase == ECaptivityPhase::Tipped && P.Duty == EHuntDuty::Escort && TippedAtT >= 0.f && ClockT - TippedAtT >= CapEscapeGraceS) continue;
			P.DutyTargetM = C->GetHaulSlotM(Slot);
			Cap_Walk(P, P.DutyTargetM, bRun ? CapCrewRunMS : CapCrewWalkMS, Dt, T);
			if (P.Duty == EHuntDuty::Haul) P.Act = bHauling ? EHuntAct::CartHaul : (bRun ? EHuntAct::Run : EHuntAct::Brace);
			else P.Act = P.bMoving ? EHuntAct::Walk : EHuntAct::Guard;
		}
	}

	TickEscortEyes(Dt);
	if (Phase == ECaptivityPhase::Tipped) TickEscortCasts(Dt);

	switch (Phase)
	{
	case ECaptivityPhase::Taking:
		if (PhaseT >= TakingS)
		{
			SetPhase(ECaptivityPhase::Card);
			// C13: the Taken card (it pauses). Without the Slate UI (-LegacyHud) there is no card:
			// Break Free is the default, so it is played out at once.
			UDragonUISubsystem* UI = UDragonUISubsystem::Get(Hunt);
			if (UI) UI->Push(EDragonScreen::Taken);
			if (!UI || !UI->IsOpen(EDragonScreen::Taken))
			{
				UE_LOG(LogDragon, Log, TEXT("[Hunt] no Taken card: break free"));
				ChooseBreakFree();
			}
		}
		break;

	case ECaptivityPhase::Card:
		{
			// The card pauses the game, so this ticks only if it never opened or closed without a
			// choice (or a shot mode that does not pause): break free rather than wait for ever.
			const UDragonUISubsystem* UI = UDragonUISubsystem::Get(Hunt);
			if (PhaseT > CapCardGraceS && !(UI && UI->IsOpen(EDragonScreen::Taken)))
			{
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the Taken card is not up: break free"));
				ChooseBreakFree();
			}
		}
		break;

	case ECaptivityPhase::Waking:
		if (PhaseT >= WakingS)
		{
			C->StartHauling();
			SetPhase(ECaptivityPhase::Riding);
			BanterT = 3.f;
		}
		break;

	case ECaptivityPhase::Riding:
	case ECaptivityPhase::Ford:
		{
			const FHuntRoadDef* Road = Cap_Road(Hunt, Camp);
			const bool bHasFord = Road && Road->CumM.IsValidIndex(Road->FordIndex);
			const bool bPastFord = !bHasFord || (C->GetRoadS() > Road->FordDistance() + Road->FordRadiusM);
			if (C->GetPhase() == ECartPhase::Tipping) break;
			if (C->GetPhase() == ECartPhase::Tipped)
			{
				// It went over AWAY from the haulers (the cart's own S3 rule) into the ford; the door is
				// sprung and the hood snagged half off on the bars.
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the cart is over in the ford"));
				SetPhase(ECaptivityPhase::Tipped);
				TippedAtT = ClockT;
				break;
			}
			if (Phase == ECaptivityPhase::Riding && C->IsAtFord()) { SetPhase(ECaptivityPhase::Ford); break; }
			// The haulers talk on the road (subtitles, a line every 8-11 s): the ride is a scene, not a wait.
			if (Phase == ECaptivityPhase::Riding)
			{
				BanterT -= Dt;
				if (BanterT <= 0.f)
				{
					if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(Hunt))
					{
						const FString Key = FString::Printf(TEXT("ui.hunt.banter.%d"), BanterNext % CapBanterLines + 1);
						Dlg->SayText(FName(TEXT("hunt_hood")), Cap_Text(Hunt, *Key), 4.f);
					}
					++BanterNext;
					BanterT = 8.f + 3.f * FMath::Frac(BanterNext * 0.618f);
				}
			}
			if (bPastFord || C->GetPhase() == ECartPhase::Stopped)
			{
				UE_LOG(LogDragon, Log, TEXT("[Hunt] past the ford untipped: the night route"));
				SetPhase(ECaptivityPhase::Night);
			}
		}
		break;

	case ECaptivityPhase::Night:
		if (C->GetPhase() == ECartPhase::Stopped)
		{
			// The road's end above the shore: the sky runs on to 23:00; one guard by the cart, the rest
			// walk back to their beds.
			if (ADragonSky* Sky = ADragonSky::Get(Hunt))
			{
				const float H = Sky->Hours;
				const bool bNightAlready = H >= CapNightHour - 0.5f || H < 4.f;
				if (!bNightAlready) UDragonHuntSubsystem::AdvanceClock(Hunt, FMath::Fmod(CapNightHour - H + 24.f, 24.f));
			}
			int32 Guard = INDEX_NONE;
			TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
			for (int32 i = 0; i < People.Num() && Guard == INDEX_NONE; ++i)
				if (People[i].Camp == Camp && People[i].Duty == EHuntDuty::Escort && !People[i].IsDown()) Guard = i;
			for (int32 i = 0; i < People.Num() && Guard == INDEX_NONE; ++i)
				if (People[i].Camp == Camp && Cap_IsCaptivityDuty(People[i].Duty) && !People[i].IsDown()) Guard = i;
			for (int32 i = 0; i < People.Num(); ++i)
			{
				FHuntPerson& P = People[i];
				if (P.Camp != Camp || !Cap_IsCaptivityDuty(P.Duty)) continue;
				if (i == Guard) continue;
				P.Duty = EHuntDuty::None;
				P.Mind.St = EHuntState::Calm;
				P.Mind.StateT = 0.0;
				P.Mind.Aware = 0.0;
				P.Act = EHuntAct::Walk;
			}
			if (Guard != INDEX_NONE)
			{
				FHuntPerson& G = People[Guard];
				G.Duty = EHuntDuty::Guard;
				G.Mind.St = EHuntState::Duty;
				G.Mind.Aware = 0.0;
				G.Act = EHuntAct::Guard;
				G.LosT = 0.f;
				G.DutyTargetM = C->GetActorTransform().TransformPosition(FVector(-1.0, 4.5, 0.0) * DragonUnits::M) / DragonUnits::M;
				G.DutyTargetM.Z = Hunt->GetTerrain().HeightAt(G.DutyTargetM.X, G.DutyTargetM.Y);
				UE_LOG(LogDragon, Log, TEXT("[Hunt] night by the cart: guard %s"), *G.Id.ToString());
			}
			else
			{
				UE_LOG(LogDragon, Warning, TEXT("[Hunt] night by the cart: nobody to stand guard"));
			}
			const UDragonRestraintComponent* RcN = Cap_Restraint(Hunt);
			SetPhase((C->IsDoorOpen() || !(RcN && RcN->IsHooded())) ? ECaptivityPhase::Pin : ECaptivityPhase::Hood);
		}
		break;

	case ECaptivityPhase::Hood:
	case ECaptivityPhase::Pin:
	case ECaptivityPhase::SlipOut:
		{
			// The guard's round and his eyes (ordinary perception; the bars while he is in the cage).
			TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
			FHuntPerson* G = nullptr;
			for (FHuntPerson& P : People)
				if (P.Camp == Camp && P.Duty == EHuntDuty::Guard) { G = &P; break; }
			const bool bInCage = Phase != ECaptivityPhase::SlipOut;
			if (G && !G->IsDown())
			{
				const bool bDozing = Failures >= CapDozeAfter;
				const FHuntTerrain& T = Hunt->GetTerrain();
				if (C)
				{
					// Back to his place by the cage, then the round: the cage for a while, then about him.
					const FVector Cage = C->GetActorLocation() / DragonUnits::M;
					if (FVector::Dist2D(G->PosM, G->DutyTargetM) > 0.3) Cap_Walk(*G, G->DutyTargetM, CapGuardWalkMS, Dt, T);
					else
					{
						G->bMoving = false;
						G->VelM = FVector::ZeroVector;
						const float ToCage = (float)FMath::Atan2(Cage.Y - G->PosM.Y, Cage.X - G->PosM.X);
						const float Cycle = FMath::Fmod(PhaseT + 3.f * (float)Failures, CapGuardLookS);
						const float Watch = bDozing ? 2.f : CapGuardWatchS;
						const float Yaw = Cycle < Watch ? ToCage : ToCage + PI + 0.7f * FMath::Sin(PhaseT * 0.45f);
						bWatched = Cycle < Watch;
						G->YawRad = Yaw;
						G->HeadYawRad = Yaw;
					}
					G->Act = bDozing ? EHuntAct::Sit : EHuntAct::Guard;
					G->Sit = bDozing ? 1.f : 0.f;
				}

				const ADragonPawn* Pawn = Cap_Pawn(Hunt);
				const UDragonLightSubsystem* L = UDragonLightSubsystem::Get(Hunt);
				if (Pawn)
				{
					const FHuntEnvironment Env = L ? L->GetEnvironment() : FHuntEnvironment();
					CapP::Observer O;
					O.EyeM = DragonBridge::ToVec3(G->EyeM());
					O.FacingYaw = G->HeadYawRad;
					O.Attention = DragonCore::Hunt::AttentionFor(G->Act) * (bDozing ? CapDozeAttention : 1.0);
					O.bKeen = false;
					O.OwnLight = L ? L->AmbientAt(G->EyeM()) : CapP::Daylight(Env);
					const FDragonStealthSample& S = Hunt->GetSample();
					// The line is re-cast four times a second (as a tier-A watcher's); the bars halve it.
					G->LosT -= Dt;
					if (G->LosT <= 0.f)
					{
						const CapP::LosResult Fresh = CapP::MarchLos(T, Env, O.EyeM, S.PosM, true);
						G->Trans = (float)Fresh.Trans;
						if (Fresh.Trans > 0.0) { G->bBgSky = Fresh.bBgSky; G->BgLum = (float)Fresh.BgLum; }
						G->LosT = 0.25f;
					}
					CapP::LosResult Los;
					Los.Trans = G->Trans * (bInCage ? CapBarsTrans : 1.f);
					Los.bBgSky = G->bBgSky;
					Los.BgLum = G->BgLum;
					const CapP::SightTerms Terms = CapP::Sight(O, S, Los, Env, Hunt->GetTuning());
					G->Vis = (float)Terms.Vis;
					CapP::StepAwareness(G->Mind.Aware, Terms.Vis, Dt, false, Hunt->GetTuning());
				}
				if (SeenCooldown <= 0.f && GuardSeesHim()) FailStep();
			}

			if (Phase == ECaptivityPhase::SlipOut)
			{
				const UDragonRestraintComponent* Rc = Cap_Restraint(Hunt);
				// The strap is off (bitten, burnt, or worked loose with nobody near): wings free.
				if (!Rc || !Rc->IsHobbled()) Free(CapMethodNight);
			}
		}
		break;

	case ECaptivityPhase::Free:
		{
			// "Away": more than 300 m from every person and nobody has had sight of him for 14 s.
			const ADragonPawn* Pawn = Cap_Pawn(Hunt);
			if (!Pawn) { Finish(); break; }
			const FVector At = Pawn->GetPosM();
			double Nearest2 = 1e18;
			bool bSeen = false;
			for (const FHuntPerson& P : Hunt->GetPeople())
			{
				if (P.bInside) continue;
				Nearest2 = FMath::Min(Nearest2, FVector::DistSquared(P.PosM, At));
				if (!P.IsDown() && P.Mind.LostT < 0.3) bSeen = true;
			}
			const bool bFar = Nearest2 > (double)AwayM * AwayM;
			UnseenT = (bFar && !bSeen) ? UnseenT + Dt : 0.f;
			if (UnseenT >= AwayUnseenS) Finish();
		}
		break;

	default:
		break;
	}
}

// --- input -------------------------------------------------------------------------------------------

void UDragonCaptivity::CaptiveInput(const FCaptiveInput& In)
{
	if (!IsActive() || !Owner) return;
	UDragonHuntSubsystem* Hunt = Owner;
	const float Dt = FMath::Clamp(In.Dt, 0.f, 0.1f);
	ADragonCageCart* C = Cart.Get();
	UDragonRestraintComponent* Rc = Cap_Restraint(Hunt);

	// A push to a side now, and whether it alternates with the last one (the SNARE_SHAKE crossing).
	const int32 Raw = In.Turn > 0.55f ? 1 : (In.Turn < -0.55f ? -1 : 0);
	const int32 PrevRaw = Cap_SideOf(LastCross & 3);
	const int32 PrevSide = Cap_SideOf((LastCross >> 2) & 3);
	const bool bPush = Raw != 0 && Raw != PrevRaw;
	const bool bAlternate = bPush && PrevSide != 0 && Raw == -PrevSide;
	LastCross = Cap_SideCode(Raw) | (Cap_SideCode(Raw != 0 ? Raw : PrevSide) << 2);
	const bool bUnseen = SeenCooldown <= 0.f;

	switch (Phase)
	{
	case ECaptivityPhase::Riding:
		// On the road: the hood rubbed off on the bars (Interact + alternate turns), then the jesses bitten
		// (Interact held), while nobody looks at the cage. Caught at it: the bars are banged, start again.
		// (The straps stay for the water: on the road only the hood, or the ford had no threat left in it.)
		if (In.bInteractHeld && Rc && bUnseen && Rc->IsHooded())
		{
			if (bAlternate && bWatched) { SeenOnRide(); break; }
			if (bAlternate) RideProgress += 1.f;
			if (RideProgress >= (float)HoodCrossings)
			{
				Rc->SetHooded(false);
				RideProgress = 0.f;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the hood rubbed off on the bars, on the road"));
			}
			break;
		}
		if (bPush && C) C->Rock(Raw > 0 ? -1 : 1, false);   // only a sway on the road
		break;

	case ECaptivityPhase::Ford:
		// A weight throw (+ left turn = throw to the left): four on the beat in a row and it goes over
		// (ADragonCageCart::Rock / CanTip).
		if (bPush && C) C->Rock(Raw > 0 ? -1 : 1, IsOnBeat());
		if (C) Progress = (float)C->GetRockStreak();
		break;

	case ECaptivityPhase::Tipped:
		if (!Rc) break;
		// A cast swinging at him: a thrash (alternate turns) in its last second ducks it.
		if (Caster != INDEX_NONE && bAlternate && CastT >= CapCastWindUpS - CapDuckWindowS) bDucked = true;
		if (NetsOnHim > 0)
		{
			// A net over him first: bitten off (the strap's bite waits).
			if (In.bInteractHeld) NetBiteT += Dt;
			if (NetBiteT >= CapNetBiteS)
			{
				NetBiteT = 0.f;
				--NetsOnHim;
				if (NetVisuals.Num() > 0)
				{
					Hunt->GetProjectiles().Release(CapNetVisualBase + NetVisuals.Last(), false);
					NetVisuals.Pop();
				}
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the escort's net bitten off (%d left)"), NetsOnHim);
			}
			break;
		}
		if (Rc->IsHooded())
		{
			if (bAlternate) Progress += 1.f;
			if (Progress >= (float)CapTipHoodCrossings)
			{
				Rc->SetHooded(false);
				Progress = 0.f;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the hood shaken off in the water"));
			}
		}
		else if (!bHobbleOff)
		{
			if (In.bInteractHeld) Progress += Dt;
			if (Progress >= BiteHobbleS)
			{
				if (const int32 Id = Cap_FindRestraint(Rc, ERestraintKind::Hobble)) Rc->RemoveRestraint(Id, false);
				bHobbleOff = true;
				Progress = 0.f;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the wing-hobble bitten through"));
				if (bJessesOff) Free(CapMethodFord);   // the jesses went on the road
			}
		}
		else if (!bJessesOff)
		{
			if (In.bInteractHeld) Progress += Dt;
			if (Progress >= BiteJessesS)
			{
				if (const int32 Id = Cap_FindRestraint(Rc, ERestraintKind::Jesses)) Rc->RemoveRestraint(Id, false);
				bJessesOff = true;
				Progress = 0.f;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the jesses bitten through"));
				Free(CapMethodFord);
			}
		}
		break;

	case ECaptivityPhase::Hood:
		// Rubbing the hood off on the bars: Interact held and the head worked side to side, unseen.
		if (In.bInteractHeld && bAlternate && bUnseen) Progress += 1.f;
		if (Progress >= (float)HoodCrossings)
		{
			if (Rc) Rc->SetHooded(false);
			UE_LOG(LogDragon, Log, TEXT("[Hunt] the hood rubbed off on the bars"));
			SetPhase((C && C->IsDoorOpen()) ? ECaptivityPhase::SlipOut : ECaptivityPhase::Pin);
		}
		break;

	case ECaptivityPhase::Pin:
		// Biting the door-pin while the guard looks away.
		if (In.bInteractHeld && bUnseen) Progress += Dt;
		if (Progress >= PinBiteS || (C && C->IsDoorOpen()))
		{
			if (C) C->OpenDoor();
			UE_LOG(LogDragon, Log, TEXT("[Hunt] the door-pin bitten out"));
			SetPhase(ECaptivityPhase::SlipOut);
		}
		break;

	case ECaptivityPhase::SlipOut:
		// Fray the strap on a sharp rock (4 s, quiet) or burn it at a lit brazier (2 s, lights him up).
		if (In.bInteractHeld && bUnseen && Rc && Rc->IsHobbled())
		{
			const ADragonPawn* Pawn = Cap_Pawn(Hunt);
			const FVector At = Pawn ? Pawn->GetPosM() : FVector::ZeroVector;
			float Need = 0.f;
			if (Pawn && Cap_AtLitBrazier(Hunt, At)) Need = StrapBurnS;
			else if (Pawn && (Cap_AtEdge(Hunt->GetTerrain(), At) || Failures >= CapSquallAfter || PhaseT > CapSlipAnywhereS)) Need = PinBiteS;
			if (Need > 0.f) Progress += Dt / Need;
			if (Progress >= 1.f)
			{
				if (const int32 Id = Cap_FindRestraint(Rc, ERestraintKind::Hobble)) Rc->RemoveRestraint(Id, Need == StrapBurnS);
				bHobbleOff = true;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] the wing-strap %s"), Need == StrapBurnS ? TEXT("burnt through at the brazier") : TEXT("frayed through on the rock"));
				Free(CapMethodNight);
			}
		}
		break;

	default:
		break;
	}
}

// --- the ride and the water: the escorts ---------------------------------------------------------------

void UDragonCaptivity::TickEscortEyes(float Dt)
{
	// The night route's guard sets bWatched in his own round (Tick); here only the ride's escorts.
	const bool bRide = Phase == ECaptivityPhase::Waking || Phase == ECaptivityPhase::Riding || Phase == ECaptivityPhase::Ford;
	if (!bRide)
	{
		if (Phase != ECaptivityPhase::Hood && Phase != ECaptivityPhase::Pin && Phase != ECaptivityPhase::SlipOut) bWatched = false;
		return;
	}
	UDragonHuntSubsystem* Hunt = Owner;
	const ADragonCageCart* C = Cart.Get();
	if (!Hunt || !C) { bWatched = false; return; }
	const FVector Cage = C->GetActorLocation() / DragonUnits::M;
	bool bAny = false;
	int32 K = 0;
	for (FHuntPerson& P : Hunt->GetPeopleMutable())
	{
		if (P.Camp != Camp || P.Duty != EHuntDuty::Escort || P.IsDown()) continue;
		// Each escort's round: mostly the road and the moor, then a long look at the cage. The two are
		// offset half a round, so there are always two gaps a cycle to work in.
		const float Cycle = FMath::Fmod(ClockT + K * (CapLookCycleS * 0.5f), CapLookCycleS);
		const bool bLook = Cycle >= CapLookCycleS - CapLookS;
		const float ToLook = (CapLookCycleS - CapLookS) - Cycle;     // > 0 until he turns
		const float ToCage = (float)FMath::Atan2(Cage.Y - P.PosM.Y, Cage.X - P.PosM.X);
		if (bLook) P.HeadYawRad = ToCage;
		else P.HeadYawRad = P.YawRad + 0.6f * FMath::Sin(ClockT * 0.37f + K * 2.f);   // the moor, not the cage
		// His eye on the HUD (by awareness in a duty: DragonHudHuntModel ShapeFor): a dot, an iris filling
		// in the last 1.2 s before he turns, the open eye while he looks.
		P.Mind.Aware = bLook ? 1.0 : (ToLook < CapLookWarnS ? FMath::Lerp(0.95, 0.3, ToLook / CapLookWarnS) : 0.0);
		P.Trans = 1.f;
		bAny |= bLook && Phase == ECaptivityPhase::Riding;
		++K;
	}
	bWatched = bAny;
}

void UDragonCaptivity::SeenOnRide()
{
	UDragonHuntSubsystem* Hunt = Owner;
	if (!Hunt) return;
	++RideSeen;
	RideProgress = 0.f;
	SeenCooldown = CapRideSeenShowS;
	if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->AddWeariness(CapRideSeenWear);
	if (ADragonCageCart* C = Cart.Get()) DragonHuntSfx::Bars(Hunt, C->GetActorLocation() + FVector(0.0, 0.0, 150.0));
	UE_LOG(LogDragon, Log, TEXT("[Hunt] captivity: seen working at the bars on the road (%d)"), RideSeen);
}

void UDragonCaptivity::TickEscortCasts(float Dt)
{
	UDragonHuntSubsystem* Hunt = Owner;
	ADragonPawn* Pawn = Cap_Pawn(Hunt);
	if (!Hunt || !Pawn || TippedAtT < 0.f || ClockT - TippedAtT < CapEscapeGraceS) return;
	TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
	const FHuntTerrain& T = Hunt->GetTerrain();
	const FVector Him = Pawn->GetPosM();
	CastCool = FMath::Max(0.f, CastCool - Dt);

	// A swing in progress: 1.4 s, then the net goes (ducked: it flies over him and falls in the water).
	if (People.IsValidIndex(Caster))
	{
		FHuntPerson& P = People[Caster];
		if (P.IsDown()) { P.WindUp = 0.f; Caster = INDEX_NONE; return; }
		CastT += Dt;
		P.WindUp = FMath::Max(KINDA_SMALL_NUMBER, CastT);
		P.Act = EHuntAct::Cast;
		P.YawRad = P.HeadYawRad = (float)FMath::Atan2(Him.Y - P.PosM.Y, Him.X - P.PosM.X);
		if (CastT < CapCastWindUpS) return;
		const FVector From = P.ChestM() + FVector(0.0, 0.0, 0.6);
		const FVector Target = Him + FVector(0.0, 0.0, bDucked ? 4.0 : 2.4);
		const float Tti = (float)FMath::Max(0.25, FVector::Dist2D(From, Target) / FDragonHuntProjectiles::ThrowNetSpeed);
		FVector Vel = (Target - From) / Tti;
		Vel.Z += 0.5 * FDragonHuntProjectiles::Gravity * Tti;
		const int32 Id = Hunt->GetProjectiles().Launch(EHuntGear::ThrowNet, From, Vel, Tti, Caster, false);
		P.ThrowNets = FMath::Max(0, P.ThrowNets - 1);
		P.WindUp = 0.f;
		P.ThrowT = KINDA_SMALL_NUMBER;
		DragonHuntSfx::NetWhoosh(Hunt, From * DragonUnits::M);
		DragonHuntSfx::Grunt(Hunt, (P.PosM + FVector(0.0, 0.0, 1.6)) * DragonUnits::M);
		if (bDucked)
		{
			UE_LOG(LogDragon, Log, TEXT("[Hunt] escort %s casts: ducked"), *P.Id.ToString());
		}
		else
		{
			// Over him: the bite in progress is lost, a net to bite off first, and it tires him.
			++NetsOnHim;
			Progress = 0.f;
			NetBiteT = 0.f;
			if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->AddWeariness(6.f);
			if (Id != INDEX_NONE)
			{
				Hunt->GetProjectiles().Drape(Id, ERestraintAttach::Body, CapNetVisualBase + Id);
				NetVisuals.Add(Id);
			}
			UE_LOG(LogDragon, Log, TEXT("[Hunt] escort %s casts: a net over him in the water (%d)"), *P.Id.ToString(), NetsOnHim);
		}
		Caster = INDEX_NONE;
		CastT = 0.f;
		bDucked = false;
		CastCool = CapCastEveryS;
		return;
	}

	// Escorts with a throw-net wade in to cast reach; the first one there swings when the last cast is
	// 4 s gone. (Water to the knees: the ford is shallow where the cart went over.)
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.Camp != Camp || P.Duty != EHuntDuty::Escort || P.IsDown() || P.ThrowNets <= 0) continue;
		FVector Away = P.PosM - Him;
		Away.Z = 0.0;
		const double D = Away.Size();
		if (D > CapCastReachM)
		{
			const FVector To = Him + (D > 0.1 ? Away / D : FVector(1.0, 0.0, 0.0)) * (CapCastReachM - 1.0);
			Cap_Walk(P, To, CapCrewWalkMS, Dt, T);
			P.Act = EHuntAct::Walk;
			continue;
		}
		P.bMoving = false;
		P.VelM = FVector::ZeroVector;
		P.Act = EHuntAct::Guard;
		P.YawRad = P.HeadYawRad = (float)FMath::Atan2(Him.Y - P.PosM.Y, Him.X - P.PosM.X);
		if (CastCool > 0.f || Caster != INDEX_NONE) continue;
		Caster = i;
		CastT = 0.f;
		bDucked = false;
		P.WindUp = KINDA_SMALL_NUMBER;
		P.Act = EHuntAct::Cast;
		DragonHuntSfx::NetCast(Hunt, (P.PosM + FVector(0.0, 0.0, 1.4)) * DragonUnits::M);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] escort %s winds up a cast at %.1f m"), *P.Id.ToString(), D);
	}
}

float UDragonCaptivity::GetIncomingCast01() const
{
	return (Phase == ECaptivityPhase::Tipped && Caster != INDEX_NONE) ? FMath::Clamp(CastT / CapCastWindUpS, 0.f, 1.f) : 0.f;
}

// --- the night route's failures ------------------------------------------------------------------------

bool UDragonCaptivity::GuardSeesHim() const
{
	if (!Owner) return false;
	for (const FHuntPerson& P : Owner->GetPeople())
		if (P.Camp == Camp && P.Duty == EHuntDuty::Guard)
			return !P.IsDown() && P.Mind.Aware >= CapSeenAware;
	return false;
}

void UDragonCaptivity::FailStep()
{
	UDragonHuntSubsystem* Hunt = Owner;
	if (!Hunt) return;
	++Failures;
	Progress = 0.f;
	SeenCooldown = CapSeenShowS;
	// Seen: he bangs the bars (Weariness +20) and that step starts again.
	if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->AddWeariness(20.f);
	ADragonCageCart* C = Cart.Get();
	for (FHuntPerson& P : Hunt->GetPeopleMutable())
		if (P.Camp == Camp && P.Duty == EHuntDuty::Guard) { P.Mind.Aware = 0.2; break; }
	if (C) DragonHuntSfx::Bars(Hunt, C->GetActorLocation() + FVector(0.0, 0.0, 150.0));
	UE_LOG(LogDragon, Log, TEXT("[Hunt] captivity: seen in %s (failures %d)"), PhaseName(Phase), Failures);
	if (Failures == CapDozeAfter) UE_LOG(LogDragon, Log, TEXT("[Hunt] the guard has been up too long: he dozes"));

	if (Failures >= CapSquallAfter && (Phase == ECaptivityPhase::Hood || Phase == ECaptivityPhase::Pin))
	{
		// FAIL-FORWARD: a squall comes through, the cart rocks on its wheels and the pin snaps (the
		// hood, half rubbed, goes with the jolt).
		UE_LOG(LogDragon, Log, TEXT("[Hunt] a squall: the door-pin snaps"));
		if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->SetHooded(false);
		if (C)
		{
			C->OpenDoor();
			DragonHuntSfx::CartCreak(Hunt, C->GetActorLocation() + FVector(0.0, 0.0, 150.0), 1.f);
		}
		SetPhase(ECaptivityPhase::SlipOut);
		SeenCooldown = 0.f;
	}
}

// --- free and done -----------------------------------------------------------------------------------

void UDragonCaptivity::Free(FName InMethod)
{
	UDragonHuntSubsystem* Hunt = Owner;
	Method = InMethod;
	ADragonPawn* Pawn = Cap_Pawn(Hunt);
	if (UDragonRestraintComponent* Rc = Cap_Restraint(Hunt)) Rc->ClearAll();
	// Whatever the escorts cast over him comes away with him; a swing in progress is lowered.
	if (Hunt)
	{
		for (const int32 Id : NetVisuals) Hunt->GetProjectiles().Release(CapNetVisualBase + Id, false);
		if (Hunt->GetPeople().IsValidIndex(Caster)) Hunt->GetPeopleMutable()[Caster].WindUp = 0.f;
	}
	NetVisuals.Reset();
	NetsOnHim = 0;
	Caster = INDEX_NONE;
	bWatched = false;
	ADragonCageCart* C = Cart.Get();
	if (Pawn && Pawn->IsCaptive())
	{
		// Out where the cage put him (in the ford, behind the sprung door), facing away from it.
		FTransform T = C ? C->GetCaptiveTransformM() : FTransform(Pawn->GetPosM());
		FVector At = T.GetLocation();
		bool bWater = false;
		if (Hunt)
		{
			At.Z = Hunt->GetTerrain().HeightAt(At.X, At.Y);
			bWater = Hunt->GetTerrain().DepthAt(At.X, At.Y) > 0.3;
		}
		Pawn->ReleaseCaptive(At, (float)T.Rotator().Yaw, bWater);
	}

	// The escape is noisy: the crew let go of their duties and the lag comes after him (Close/Pin
	// against a fresh dragon; the capture clock needs three standing within 25 m as ever).
	if (Hunt)
	{
		for (FHuntPerson& P : Hunt->GetPeopleMutable())
			if (P.Camp == Camp && Cap_IsCaptivityDuty(P.Duty))
			{
				P.Duty = EHuntDuty::None;
				if (P.Mind.St == EHuntState::Duty) { P.Mind.St = EHuntState::Calm; P.Mind.StateT = 0.0; }
				P.Sit = 0.f;
			}
		const FName CampId = Cap_CampId(Hunt, Camp);
		if (!CampId.IsNone()) Hunt->ForceAlert(CampId);
		// The escorts' nets wait 3 s from the tip (the grace is spent while he bites the straps in the
		// water: once he is free, they cast at once and he must be quick off the water).
		const float Grace = TippedAtT >= 0.f ? FMath::Max(0.f, CapEscapeGraceS - (ClockT - TippedAtT)) : CapEscapeGraceS;
		if (UDragonHuntEncounter* Enc = Hunt->GetEncounter())
		{
			Enc->HoldThrows(Grace);
			// He is about to go up: the hand-net escort swings at once (the getaway's one long, telegraphed
			// throw; round 2 logged thrown=0 after every Free).
			Enc->NoteTakeOffAttempt();
		}
	}
	UnseenT = 0.f;
	SeenCooldown = 0.f;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] free (method=%s): fly"), *Method.ToString());
	SetPhase(ECaptivityPhase::Free);
}

void UDragonCaptivity::Finish()
{
	UDragonHuntSubsystem* Hunt = Owner;
	const FName CampId = Cap_CampId(Hunt, Camp);
	const FName M = Method.IsNone() ? CapMethodNight : Method;
	// Done first: saving is allowed again from here (UDragonHuntSubsystem::IsSaveBlocked "taken").
	SetPhase(ECaptivityPhase::Done);
	Cart = nullptr;
	if (UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(Hunt)) WSS->AddFlag(CapFlagEscaped, 1);
	// The Hunt blob's counters (escapes, last escape) follow this broadcast (HandleEscaped), and the
	// story hooks it.
	if (Hunt) Hunt->OnEscaped.Broadcast(CampId, M);
	Cap_SaveWhenCalm(Hunt ? Hunt->GetWorld() : nullptr);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] away: captivity done (camp %s, method %s, failures %d)"), *CampId.ToString(), *M.ToString(), Failures);
}

// --- reads --------------------------------------------------------------------------------------------

float UDragonCaptivity::GetBeatPhase01() const
{
	return FMath::Fmod(BeatT, CapBeatS) / CapBeatS;
}

bool UDragonCaptivity::IsOnBeat() const
{
	// The drum falls at the start of each beat: on beat within +-0.15 s of it.
	const float T = FMath::Fmod(BeatT, CapBeatS);
	return T <= CapBeatWindowS || T >= CapBeatS - CapBeatWindowS;
}

float UDragonCaptivity::GetStepProgress01() const
{
	const ADragonCageCart* C = Cart.Get();
	switch (Phase)
	{
	case ECaptivityPhase::Taking: return FMath::Clamp(PhaseT / TakingS, 0.f, 1.f);
	case ECaptivityPhase::Waking: return FMath::Clamp(PhaseT / WakingS, 0.f, 1.f);
	case ECaptivityPhase::Riding:
		{
			const UDragonRestraintComponent* RcR = Cap_Restraint(Owner);
			if (RcR && RcR->IsHooded()) return FMath::Clamp(RideProgress / (float)HoodCrossings, 0.f, 1.f);
			const FHuntRoadDef* Road = Cap_Road(Owner, Camp);
			if (!C || !Road || !Road->CumM.IsValidIndex(Road->FordIndex) || Road->WakeBeforeFordM <= 0.f) return 0.f;
			return FMath::Clamp(1.f - (Road->FordDistance() - C->GetRoadS()) / Road->WakeBeforeFordM, 0.f, 1.f);
		}
	case ECaptivityPhase::Ford: return C ? FMath::Clamp(C->GetRockStreak() / 4.f, 0.f, 1.f) : 0.f;
	case ECaptivityPhase::Tipped:
		{
			if (Caster != INDEX_NONE) return GetIncomingCast01();
			if (NetsOnHim > 0) return FMath::Clamp(NetBiteT / CapNetBiteS, 0.f, 1.f);
			const UDragonRestraintComponent* Rc = Cap_Restraint(Owner);
			if (Rc && Rc->IsHooded()) return FMath::Clamp(Progress / (float)CapTipHoodCrossings, 0.f, 1.f);
			return FMath::Clamp(Progress / (bHobbleOff ? BiteJessesS : BiteHobbleS), 0.f, 1.f);
		}
	case ECaptivityPhase::Hood: return FMath::Clamp(Progress / (float)HoodCrossings, 0.f, 1.f);
	case ECaptivityPhase::Pin: return FMath::Clamp(Progress / PinBiteS, 0.f, 1.f);
	case ECaptivityPhase::SlipOut: return FMath::Clamp(Progress, 0.f, 1.f);
	case ECaptivityPhase::Free: return FMath::Clamp(UnseenT / AwayUnseenS, 0.f, 1.f);
	default: return 0.f;
	}
}

FText UDragonCaptivity::GetObjectiveLine() const
{
	const bool bNightStep = Phase == ECaptivityPhase::Hood || Phase == ECaptivityPhase::Pin || Phase == ECaptivityPhase::SlipOut;
	if (bNightStep && SeenCooldown > 0.f) return Cap_Text(Owner, TEXT("ui.hunt.cap.seen"));
	switch (Phase)
	{
	case ECaptivityPhase::Waking: return Cap_Text(Owner, TEXT("ui.hunt.cap.waking"));
	case ECaptivityPhase::Riding:
		{
			if (SeenCooldown > 0.f) return Cap_Text(Owner, TEXT("ui.hunt.cap.ride_seen"));
			const UDragonRestraintComponent* Rc = Cap_Restraint(Owner);
			if (Rc && Rc->IsHooded()) return Cap_Text(Owner, bWatched ? TEXT("ui.hunt.cap.watched") : TEXT("ui.hunt.cap.ride_hood"));
			return Cap_Text(Owner, TEXT("ui.hunt.cap.riding"));
		}
	case ECaptivityPhase::Ford: return Cap_Text(Owner, TEXT("ui.hunt.cap.ford"));
	case ECaptivityPhase::Tipped:
		{
			if (Caster != INDEX_NONE) return Cap_Text(Owner, TEXT("ui.hunt.cap.cast"));
			if (NetsOnHim > 0) return Cap_Text(Owner, TEXT("ui.hunt.cap.tipped_net"));
			const UDragonRestraintComponent* Rc = Cap_Restraint(Owner);
			return Cap_Text(Owner, (Rc && Rc->IsHooded()) ? TEXT("ui.hunt.cap.tipped_hood") : (bHobbleOff ? TEXT("ui.hunt.cap.tipped_jesses") : TEXT("ui.hunt.cap.tipped_hobble")));
		}
	case ECaptivityPhase::Hood: return Cap_Text(Owner, TEXT("ui.hunt.cap.night_hood"));
	case ECaptivityPhase::Pin: return Cap_Text(Owner, TEXT("ui.hunt.cap.night_pin"));
	case ECaptivityPhase::SlipOut: return Cap_Text(Owner, TEXT("ui.hunt.cap.night_slip"));
	case ECaptivityPhase::Free: return Cap_Text(Owner, TEXT("ui.hunt.cap.free"));
	default: return FText::GetEmpty();
	}
}
