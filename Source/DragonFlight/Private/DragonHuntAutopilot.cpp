#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCaptivity.h"
#include "DragonCoreBridge.h"
#include "DragonFlightModel.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntStructure.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonHuntSafety.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITypes.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// The scripted M2 encounter (-HuntAutoplay; DragonHuntVerify.h has the step list, IMPL_M2 §8.4). It flies
// the dragon only through ADragonPawn::SetScript (the photo director's scripted-input hook) plus the few
// public calls a player's keys or the Taken card reach (PhotoFire for the one aimed spark, Break Free on
// the card). Everything it checks is read from public state: the restraint component, the captivity, the
// people's records, the safety ensure count.

namespace
{
	namespace HS = DragonCore::Hunt::Safety;
	using FScript = ADragonPawn::FDragonScript;

	/** Per-step time limits (s). The whole loop must also stay under 600 s of game time. */
	float Auto_Limit(FDragonHuntAutopilot::EStep S)
	{
		using E = FDragonHuntAutopilot::EStep;
		switch (S)
		{
		case E::Setup: return 60.f;
		case E::Approach: return 90.f;
		case E::Spark: return 25.f;
		case E::Netted: return 150.f;
		case E::Pinned: return 150.f;
		case E::Struggle: return 30.f;
		case E::Taken: return 45.f;
		case E::Cart: return 600.f;          // the night route: ~135 s to the ford, 85 s to the road's end, then the steps
		case E::Escape: return 200.f;
		case E::Dodge: return 200.f;
		default: return 1e9f;
		}
	}
	constexpr float AutoLoopLimitS = 900.f;       // run under DF_MAXSEC >= 1100 for the night route
	constexpr float AutoRollAtTti = 0.55f;       // evade: the roll starts this long before a net arrives (it opens at 0.45 s)
	constexpr float AutoDefendHoldS = 20.f;      // defend: on the ground this long, burning every net, before taking off
	constexpr float AutoDefendReactS = 0.3f;     // ... reacting to a net within 0.5 s (the burn itself is 1.5 s)
	constexpr float AutoKnockSlackS = 1.5f;      // frame granularity and the 0.1 s hunt-tick clamp
	constexpr float AutoShoveSettleS = 0.6f;     // a shove slides 0.4 s (DragonHuntMove.cpp); read the end after this

	/**
	 * The autopilot's working state that the header leaves out (the header is the shared contract, so the
	 * working set lives here; there is only ever one autopilot, owned by UDragonHuntVerify).
	 */
	struct FAutoState
	{
		TWeakObjectPtr<UWorld> World;
		TWeakObjectPtr<ADragonPawn> Pawn;
		TWeakObjectPtr<ADragonNetRack> Rack;
		FVector RackM = FVector::ZeroVector;
		FName CampId;
		FScript Script;
		int32 EnsuresAtStart = 0;

		// step locals
		bool bSetupDone = false;
		int32 SparkMan = INDEX_NONE;
		bool bFired = false;
		float FiredT = 0.f;
		int32 SparkTries = 0;
		bool bSparkStaggerOnly = false;
		bool bForcedAlert = false;
		int32 StruggleTries = 0;
		float HeaveArmT = 0.f;
		bool bHeaveFlipped = false;
		int32 StruggleLean = 0;            // the last struggle's lean side (+1 / -1; 0 not yet armed)
		bool bWasOnBeat = false;
		float WrenchT = 0.f;
		float UpPulseT = 0.f;
		bool bThrewOff = false;
		bool bCaptured = false;
		FVector AwayM = FVector::ZeroVector;
		ECaptivityPhase LastPhase = ECaptivityPhase::None;
		float LoopT = 0.f;
		int32 Fallbacks = 0;

		// setup flags and the variant's own state
		FDragonHuntAutopilot::EVariant Variant = FDragonHuntAutopilot::EVariant::Capture;
		float Hour = 11.f;
		EDragonWeather Weather = EDragonWeather::Fair;
		float Agl = 60.f;
		bool bFreeEnd = false;             // ends as a chase he got away from (Fallback), not a captivity
		float RollT = -1.f;                // the double-tap's clock (0 .. 0.26 s: tap, gap, tap), -1 idle
		int32 RollDir = 1;
		float RollCool = 0.f;
		int32 HitsAt = 0, MissesAt = 0;    // the projectiles' counters when the step began
		int32 Phase = 0;                   // rate: 0 hover passes, 1 straight passes
		int32 PhaseHits[2] = { 0, 0 }, PhaseThrows[2] = { 0, 0 };
		int32 PassLeg = 0;
		float BoundT = 0.f;
		float DefendT = 0.f;
		float NetT = 0.f;
		int32 Burns = 0, Bites = 0;
		bool bLanded = false;
		bool bBurnHeld = false;

		// the watch over people (S2, S4)
		struct FSeen
		{
			EHuntState St = EHuntState::Calm;
			FVector PosM = FVector::ZeroVector;
			float KnockT = -1.f;            // seconds measured in Knocked (game time), -1 when not knocked
			float ShoveT = -1.f;            // seconds since a shove began, -1 when none is pending
			FVector ShoveFrom = FVector::ZeroVector;
		};
		TArray<FSeen> Seen;
		int32 Knocks = 0, KnocksBad = 0, KnocksTimed = 0;
		float KnockMin = 1e9f, KnockMax = 0.f;
		int32 Shoves = 0, ShovesBad = 0;

		void ResetWatch(const TArray<FHuntPerson>& People)
		{
			Seen.SetNum(People.Num());
			for (int32 i = 0; i < People.Num(); ++i)
			{
				Seen[i] = FSeen();
				Seen[i].St = People[i].Mind.St;
				Seen[i].PosM = People[i].PosM;
			}
		}
	};
	FAutoState GAuto;

	ADragonPawn* Auto_FindPawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	float Auto_Dist2D(const FVector& A, const FVector& B) { return (float)FVector::Dist2D(A, B); }

	FString Auto_StageName(const UDragonHuntSubsystem* Hunt)
	{
		return Hunt ? FString(ANSI_TO_TCHAR(DragonCore::Hunt::StageName(Hunt->GetStage()))) : FString(TEXT("-"));
	}

	/**
	 * S2 and S4 over the whole run, from the records alone: every knock-down is a legal 45-75 s (its drawn
	 * total, and the time it actually lasted), and every knock or stagger's shove ended on ground no more
	 * than 2.2 m below where it began (Safety::IsSafeShove on the hunt's own terrain).
	 */
	void Auto_Watch(UDragonHuntSubsystem* Hunt, float Dt, bool bPaused)
	{
		const TArray<FHuntPerson>& People = Hunt->GetPeople();
		if (GAuto.Seen.Num() != People.Num()) GAuto.ResetWatch(People);   // the roster changed (reset, bench crowd)
		const FHuntTerrain& T = Hunt->GetTerrain();
		const float HuntDt = bPaused || Hunt->IsFrozen() ? 0.f : FMath::Min(Dt, 0.1f);   // the hunt clamps its own tick the same way
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			FAutoState::FSeen& S = GAuto.Seen[i];
			const EHuntState St = P.Mind.St;
			const bool bKnockNow = St == EHuntState::Knocked;
			const bool bKnockWas = S.St == EHuntState::Knocked;
			if (bKnockNow && !bKnockWas)
			{
				++GAuto.Knocks;
				const float Total = (float)P.Mind.KnockTotal;
				GAuto.KnockMin = FMath::Min(GAuto.KnockMin, Total);
				GAuto.KnockMax = FMath::Max(GAuto.KnockMax, Total);
				if (!HS::IsLegalKnock(Total))
				{
					++GAuto.KnocksBad;
					UE_LOG(LogDragon, Error, TEXT("[HuntAuto] S4 %s knocked for %.1f s (outside 45-75)"), *P.Id.ToString(), Total);
				}
				S.KnockT = 0.f;
				UE_LOG(LogDragon, Display, TEXT("[HuntAuto] knock %s total=%.1f s"), *P.Id.ToString(), Total);
			}
			if (bKnockNow && S.KnockT >= 0.f) S.KnockT += HuntDt;
			if (!bKnockNow && bKnockWas && S.KnockT >= 0.f)
			{
				const float Lasted = S.KnockT;
				++GAuto.KnocksTimed;
				if (Lasted < DragonCore::Hunt::KnockMinS - AutoKnockSlackS || Lasted > DragonCore::Hunt::KnockMaxS + AutoKnockSlackS || St != EHuntState::GettingUp)
				{
					++GAuto.KnocksBad;
					UE_LOG(LogDragon, Error, TEXT("[HuntAuto] S4 %s was down %.1f s and then %s (want 45-75 s, then a get-up)"), *P.Id.ToString(), Lasted,
						ANSI_TO_TCHAR(DragonCore::Hunt::StateName(St)));
				}
				S.KnockT = -1.f;
			}

			// Every knock and stagger comes with a (safe) shove: read where it ended once it has slid.
			if ((bKnockNow && !bKnockWas) || (St == EHuntState::Staggered && S.St != EHuntState::Staggered))
			{
				S.ShoveFrom = S.PosM;
				S.ShoveT = 0.f;
			}
			if (S.ShoveT >= 0.f)
			{
				S.ShoveT += HuntDt;
				if (S.ShoveT >= AutoShoveSettleS)
				{
					S.ShoveT = -1.f;
					if (Auto_Dist2D(S.ShoveFrom, P.PosM) > 0.05f)
					{
						++GAuto.Shoves;
						const DragonCore::Vec3 From = DragonBridge::ToVec3(FVector(S.ShoveFrom.X, S.ShoveFrom.Y, T.HeightAt(S.ShoveFrom.X, S.ShoveFrom.Y)));
						const DragonCore::Vec3 To = DragonBridge::ToVec3(FVector(P.PosM.X, P.PosM.Y, T.HeightAt(P.PosM.X, P.PosM.Y)));
						const bool bOnGround = FMath::Abs(P.PosM.Z - T.HeightAt(P.PosM.X, P.PosM.Y)) <= 0.3;
						if (!HS::IsSafeShove(T, T, From, To) || !bOnGround)
						{
							++GAuto.ShovesBad;
							UE_LOG(LogDragon, Error, TEXT("[HuntAuto] S2 %s shoved %s -> %s unsafe (on ground %d)"), *P.Id.ToString(), *S.ShoveFrom.ToString(), *P.PosM.ToString(), bOnGround ? 1 : 0);
						}
					}
				}
			}
			S.St = St;
			S.PosM = P.PosM;
		}
	}

	/**
	 * The last struggle: win (a wrench crossing on every heave, or the hold in HoldAssist) or lose (nothing
	 * held at all). Auto mode decides by its own seeded dice and is only logged.
	 */
	void Auto_DriveStruggle(UDragonRestraintComponent* Rc, bool bWin, float Dt)
	{
		FScript& S = GAuto.Script;
		S.Turn = 0.f;
		S.bInteract = false;
		if (!bWin || !Rc) return;
		const FRestraintStruggleView& V = Rc->GetStruggleView();
		switch (FDragonUISettings::Get().Struggle)
		{
		case EDragonStruggle::HoldAssist:
			// A hold covering 1.2 s that ends inside each window: hold throughout.
			S.bInteract = true;
			S.Turn = 0.9f;
			break;
		case EDragonStruggle::Auto:
			break;
		default:
		{
			// Alternate. The first crossing only arms (as SNARE_SHAKE), so lean one way at once; then reverse
			// once per heave, a few frames before it, so the reversal lands inside the +-0.15 s window.
			if (GAuto.StruggleLean == 0) GAuto.StruggleLean = 1;
			GAuto.HeaveArmT += Dt;
			if (V.NextHeaveS <= 0.08f && V.NextHeaveS > -0.1f && !GAuto.bHeaveFlipped && GAuto.HeaveArmT > 0.2f)
			{
				GAuto.bHeaveFlipped = true;
				GAuto.StruggleLean = -GAuto.StruggleLean;
			}
			if (V.NextHeaveS > 0.3f) GAuto.bHeaveFlipped = false;
			S.Turn = 0.9f * (float)GAuto.StruggleLean;
			break;
		}
		}
	}
}

namespace
{
	/** Starts a barrel roll (a double tap of the knife key, as a player's: tap 0.08 s, gap 0.08 s, tap 0.08 s). */
	void Auto_Roll(int32 Dir)
	{
		if (GAuto.RollT >= 0.f || GAuto.RollCool > 0.f) return;
		GAuto.RollT = 0.f;
		GAuto.RollDir = Dir;
	}

	/** Feeds the roll's taps into this frame's script (call every frame, after the step set its steering). */
	void Auto_RollTick(float Dt)
	{
		GAuto.RollCool = FMath::Max(0.f, GAuto.RollCool - Dt);
		if (GAuto.RollT < 0.f) return;
		const float T = GAuto.RollT;
		GAuto.Script.Knife = (T < 0.08f || (T >= 0.16f && T < 0.24f)) ? GAuto.RollDir : 0;
		GAuto.RollT += Dt;
		if (GAuto.RollT >= 0.26f) { GAuto.RollT = -1.f; GAuto.RollCool = 0.9f; }
	}

	/** The nearest net coming at him (not a wind-up): its Tti and which side of him it is on (+1 left). */
	bool Auto_NextNet(UDragonHuntSubsystem* Hunt, const ADragonPawn* Pawn, float& OutTti, int32& OutSide)
	{
		TArray<FHuntThreat> Threats;
		Hunt->GetThreats(Threats);
		OutTti = 99.f;
		OutSide = 1;
		bool bAny = false;
		const FVector Fw = Pawn->GetActorForwardVector().GetSafeNormal2D();
		const FVector Left(Fw.Y, -Fw.X, 0.0);   // UE axes: +Y is right of +X, so his left is (y, -x)
		for (const FHuntThreat& T : Threats)
		{
			if (T.bWindingUp || T.Tti >= OutTti) continue;
			OutTti = T.Tti;
			// Roll AWAY from the side the net comes from.
			const double Side = FVector::DotProduct(T.PosM - Pawn->GetPosM(), Left);
			OutSide = Side > 0.0 ? -1 : 1;
			bAny = true;
		}
		return bAny;
	}
}

// --- FDragonHuntAutopilot ------------------------------------------------------------------------

const TCHAR* FDragonHuntAutopilot::StepName(EStep S)
{
	switch (S)
	{
	case EStep::Setup: return TEXT("Setup");
	case EStep::Approach: return TEXT("Approach");
	case EStep::Spark: return TEXT("Spark");
	case EStep::Netted: return TEXT("Netted");
	case EStep::Pinned: return TEXT("Pinned");
	case EStep::Struggle: return TEXT("Struggle");
	case EStep::Taken: return TEXT("Taken");
	case EStep::Cart: return TEXT("Cart");
	case EStep::Escape: return TEXT("Escape");
	case EStep::Verdict: return TEXT("Verdict");
	case EStep::Dodge: return TEXT("Dodge");
	case EStep::Done: return TEXT("Done");
	default: return TEXT("?");
	}
}

FDragonHuntAutopilot::EVariant FDragonHuntAutopilot::ParseVariant(const FString& Name)
{
	for (int32 V = 0; V <= (int32)EVariant::Rate; ++V)
		if (Name.Equals(VariantName((EVariant)V), ESearchCase::IgnoreCase)) return (EVariant)V;
	return EVariant::Capture;
}

const TCHAR* FDragonHuntAutopilot::VariantName(EVariant V)
{
	switch (V)
	{
	case EVariant::Struggle: return TEXT("struggle");
	case EVariant::Night: return TEXT("night");
	case EVariant::Evade: return TEXT("evade");
	case EVariant::Defend: return TEXT("defend");
	case EVariant::Rate: return TEXT("rate");
	default: return TEXT("capture");
	}
}

void FDragonHuntAutopilot::Start(UWorld* World, EVariant InVariant)
{
	Variant = InVariant;
	Loops = 1;
	FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplayLoops="), Loops);
	Loops = FMath::Clamp(Loops, 1, 20);
	Loop = 0;
	TotalT = 0.f;
	bPassed = false;
	Failure.Reset();
	LastBeatCross = 0;
	GAuto = FAutoState();
	GAuto.World = World;
	GAuto.Variant = Variant;
	// The setup's hour, weather and approach height (playtest round 2: 11:00 Fair, the camp's weakest
	// hour, was the only case the autopilot could fly).
	FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplayHour="), GAuto.Hour);
	GAuto.Hour = FMath::Fmod(FMath::Max(0.f, GAuto.Hour), 24.f);
	FString W;
	if (FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplayWeather="), W))
	{
		static const TCHAR* const Names[] = { TEXT("clear"), TEXT("fair"), TEXT("overcast"), TEXT("rain"), TEXT("storm"), TEXT("fog") };
		for (int32 k = 0; k < 6; ++k) if (W.Equals(Names[k], ESearchCase::IgnoreCase)) GAuto.Weather = (EDragonWeather)k;
	}
	FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplayAgl="), GAuto.Agl);
	GAuto.Agl = FMath::Clamp(GAuto.Agl, 10.f, 400.f);
	UE_LOG(LogDragon, Display, TEXT("[HuntAuto] start variant=%s loops=%d hour=%.1f weather=%d agl=%.0f difficulty=%d"), VariantName(Variant), Loops,
		GAuto.Hour, (int32)GAuto.Weather, GAuto.Agl, (int32)FDragonUISettings::Get().Difficulty);
	Enter(EStep::Setup);
}

void FDragonHuntAutopilot::Enter(EStep S)
{
	Step = S;
	StepT = 0.f;
	UWorld* W = GAuto.World.Get();
	UDragonHuntSubsystem* Hunt = W ? UDragonHuntSubsystem::Get(W) : nullptr;
	ADragonPawn* Pawn = GAuto.Pawn.Get();
	UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	if (S != EStep::Done)
	{
		UE_LOG(LogDragon, Display, TEXT("[HuntAuto] step=%d %s t=%.1f loop=%d/%d bind=%.0f wear=%.0f strain=%.0f stage=%s people=%d knocks=%d shoves=%d"),
			(int32)S + 1, StepName(S), TotalT, Loop + 1, Loops, Rc ? Rc->GetBind() : 0.f, Rc ? Rc->GetWeariness() : 0.f, Rc ? Rc->GetStrain() : 0.f,
			*Auto_StageName(Hunt), Hunt ? Hunt->GetPeople().Num() : 0, GAuto.Knocks, GAuto.Shoves);
	}

	// Step entry work.
	GAuto.bHeaveFlipped = false;
	GAuto.StruggleLean = 0;
	GAuto.HeaveArmT = 0.f;
	GAuto.bWasOnBeat = false;
	GAuto.WrenchT = 0.f;
	GAuto.UpPulseT = 0.f;
	LastBeatCross = 0;
	if (S == EStep::Setup) GAuto.bSetupDone = false;
	if (S == EStep::Spark) { GAuto.bFired = false; GAuto.SparkTries = 0; GAuto.SparkMan = INDEX_NONE; GAuto.bSparkStaggerOnly = false; }
	if (S == EStep::Dodge || S == EStep::Pinned)
	{
		const UDragonHuntSubsystem* H = W ? UDragonHuntSubsystem::Get(W) : nullptr;
		GAuto.HitsAt = H ? H->GetProjectiles().GetHitCount() : 0;
		GAuto.MissesAt = H ? H->GetProjectiles().GetMissCount() : 0;
		GAuto.Phase = 0;
		GAuto.PhaseHits[0] = GAuto.PhaseHits[1] = GAuto.PhaseThrows[0] = GAuto.PhaseThrows[1] = 0;
		GAuto.PassLeg = 0;
		GAuto.BoundT = 0.f;
		GAuto.RollT = -1.f;
		GAuto.RollCool = 0.f;
		GAuto.bBurnHeld = false;
		GAuto.DefendT = 0.f;
		GAuto.NetT = 0.f;
		GAuto.bLanded = false;
	}
	if (S == EStep::Escape && Pawn)
	{
		FVector Out = (Pawn->GetPosM() - CampM).GetSafeNormal2D();
		if (Out.IsNearlyZero()) Out = FVector(1.0, 0.0, 0.0);
		GAuto.AwayM = CampM + Out * 2500.0;
	}

	if (S == EStep::Verdict)
	{
		const int32 Ensures = Hunt ? Hunt->GetEnsureCount() : 0;
		const bool bOk = Failure.IsEmpty() && Ensures == 0 && GAuto.KnocksBad == 0 && GAuto.ShovesBad == 0;
		const FString KnockRange = GAuto.Knocks > 0 ? FString::Printf(TEXT("(%.1f-%.1f)"), GAuto.KnockMin, GAuto.KnockMax) : FString(TEXT("(none)"));
		UE_LOG(LogDragon, Display, TEXT("[HuntAuto] loop %d/%d %s t=%.0fs ensures=%d knocks=%d %s timed=%d bad=%d shoves=%d bad=%d fallbacks=%d method=%s"),
			Loop + 1, Loops, bOk ? TEXT("ok") : TEXT("FAIL"), TotalT, Ensures, GAuto.Knocks, *KnockRange, GAuto.KnocksTimed, GAuto.KnocksBad, GAuto.Shoves, GAuto.ShovesBad,
			GAuto.Fallbacks, GAuto.bThrewOff ? TEXT("struggle") : GAuto.bFreeEnd ? VariantName(Variant) : (Hunt && Hunt->GetCaptivity() ? *Hunt->GetCaptivity()->GetEscapeMethod().ToString() : TEXT("-")));
		if (!bOk && Failure.IsEmpty())
			Failure = FString::Printf(TEXT("step=10 Verdict: ensures=%d bad knocks=%d unsafe shoves=%d"), Ensures, GAuto.KnocksBad, GAuto.ShovesBad);
		if (bOk && Loop + 1 < Loops)
		{
			++Loop;
			Enter(EStep::Setup);
			return;
		}
		bPassed = bOk;
		if (bOk)
		{
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] PASS t=%.0fs ensures=%d knocks=%d %s shoves=%d safe"), TotalT, Ensures, GAuto.Knocks, *KnockRange, GAuto.Shoves);
		}
		else
		{
			UE_LOG(LogDragon, Error, TEXT("[HuntAuto] FAIL t=%.0fs ensures=%d knocks=%d %s shoves=%d %s"), TotalT, Ensures, GAuto.Knocks, *KnockRange, GAuto.Shoves, *Failure);
		}
		Enter(EStep::Done);
		return;
	}
	if (S == EStep::Done && Pawn) Pawn->SetScript(FScript());   // the keys are the player's again
}

void FDragonHuntAutopilot::Fail(const FString& Why)
{
	if (!Failure.IsEmpty()) return;
	Failure = FString::Printf(TEXT("step=%d %s t=%.1f: %s"), (int32)Step + 1, StepName(Step), StepT, *Why);
	UE_LOG(LogDragon, Error, TEXT("[HuntAuto] %s"), *Failure);
	Enter(EStep::Verdict);
}

void FDragonHuntAutopilot::SteerTo(UWorld* World, const FVector& TargetM, float WantAgl, float WantSpeed)
{
	(void)World;
	const ADragonPawn* Pawn = GAuto.Pawn.Get();
	if (!Pawn) return;
	FScript& S = GAuto.Script;
	const FDragonFlightModel& F = Pawn->GetFlight();
	const FVector P = Pawn->GetPosM();
	// Heading error in the flight model's convention (forward(h) = (sin h, cos h), + turns left). The turn is
	// held under the 0.55 axis threshold so steering never counts as a wrench crossing or a snare shake.
	const float Want = FMath::Atan2((float)(TargetM.X - P.X), (float)(TargetM.Y - P.Y));
	const float Err = FDragonFlightModel::AngleDelta(F.Heading, Want);
	S.Turn = FMath::Clamp(Err * 1.2f, -0.5f, 0.5f);
	// Height by an analog stick under the same threshold: proportional climb, and the vertical tap gate
	// (zoom / dive double-taps) never sees a press.
	S.Vertical = FMath::Clamp((WantAgl - Pawn->GetAGL()) * 0.06f, -0.5f, 0.5f);
	S.Knife = 0;
	const float Cruise = FMath::Max(F.CurrentForwardSpeed, 1.f);
	if (WantSpeed > Cruise + 1.f)
	{
		S.bSprint = true;
		S.Move = FMath::Clamp(WantSpeed / FMath::Max(Cruise, FDragonFlightModel::PEDAL_MAX), 0.f, 1.f);
	}
	else
	{
		S.bSprint = false;
		S.Move = FMath::Clamp(WantSpeed / Cruise, 0.f, 1.f);
	}
}

void FDragonHuntAutopilot::Tick(UWorld* World, float Dt)
{
	if (Step == EStep::Done || !World) return;
	GAuto.World = World;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = Auto_FindPawn(World);
	GAuto.Pawn = Pawn;
	const bool bPaused = World->IsPaused();
	StepT += Dt;
	if (!bPaused) { TotalT += Dt; GAuto.LoopT += Dt; }

	if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled()) { Fail(TEXT("no hunt (-NoHunt?)")); return; }
	if (!Pawn)
	{
		if (StepT > 30.f) Fail(TEXT("no dragon pawn"));
		return;
	}
	UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	if (!Rc) { Fail(TEXT("the pawn has no restraint component (integrator edit F)")); return; }
	UDragonCaptivity* Cap = Hunt->GetCaptivity();

	if (Step != EStep::Setup || GAuto.bSetupDone) Auto_Watch(Hunt, Dt, bPaused);
	if (Hunt->GetEnsureCount() > GAuto.EnsuresAtStart) { Fail(FString::Printf(TEXT("safety ensure fired (%d)"), Hunt->GetEnsureCount())); return; }
	if (StepT > Auto_Limit(Step)) { Fail(FString::Printf(TEXT("time limit %.0f s"), Auto_Limit(Step))); return; }
	if (GAuto.LoopT > AutoLoopLimitS) { Fail(TEXT("the loop ran past 600 s")); return; }

	// Each frame starts from nothing held; the step sets what it needs.
	FScript& S = GAuto.Script;
	S = FScript();
	S.bOn = true;

	switch (Step)
	{
	case EStep::Setup:
	{
		// The world, the camp and (with -SkipTitle) free flight must be up.
		const UGameInstance* GI = World->GetGameInstance();
		const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		const bool bFlying = !UI || UI->IsFlying() || StepT > 30.f;
		if (StepT < 2.f || !WS || !WS->IsLoaded() || Hunt->GetWorldDef().Camps.Num() == 0 || Hunt->GetPeople().Num() == 0 || !bFlying)
		{
			S = FScript();   // hands off until then
			break;
		}
		const FHuntCampDef& Camp = Hunt->GetWorldDef().Camps[0];
		GAuto.CampId = Camp.Id;
		CampM = Camp.CentreM;
		GAuto.Rack = nullptr;
		for (const TWeakObjectPtr<ADragonHuntStructure>& St : Hunt->GetStructures())
			if (ADragonNetRack* R = Cast<ADragonNetRack>(St.Get()))
				if (R->GetCamp() == 0) { GAuto.Rack = R; GAuto.RackM = R->GetDef().PosM; break; }
		if (!GAuto.Rack.IsValid()) { Fail(TEXT("no net rack in the camp")); return; }

		// 11:00, Fair by default (-HuntAutoplayHour / -HuntAutoplayWeather); the dragon clean and fresh.
		if (ADragonSky* Sky = ADragonSky::Get(World))
		{
			Sky->Hours = GAuto.Hour;
			Sky->bAutoWeather = false;
			Sky->SetWeather(GAuto.Weather, true);
		}
		if (Pawn->IsCaptive()) Pawn->ReleaseCaptive(Pawn->GetPosM(), 0.f, false);
		Hunt->SetFrozen(false);
		Hunt->ResetCamp();
		Rc->ClearAll();
		Rc->SetHooded(false);
		Rc->DebugSetCondition(0.f, 0.f);

		// 600 m south of the camp (UE +Y), AGL 60 (-HuntAutoplayAgl), facing it (yaw -90: north), 35 m/s.
		const FHuntTerrain& T = Hunt->GetTerrain();
		const FVector Start = CampM + FVector(0.0, 600.0, 0.0);
		const double G = FMath::Max(T.HeightAt(Start.X, Start.Y), 0.0);
		Pawn->PhotoPose(FVector(Start.X, Start.Y, G + GAuto.Agl), -90.f);
		Pawn->PhotoSpeed(35.f);

		GAuto.EnsuresAtStart = Hunt->GetEnsureCount();
		GAuto.ResetWatch(Hunt->GetPeople());
		GAuto.LoopT = 0.f;
		GAuto.bThrewOff = GAuto.bCaptured = false;
		GAuto.bFreeEnd = Variant == EVariant::Evade || Variant == EVariant::Defend || Variant == EVariant::Rate;
		GAuto.bForcedAlert = false;
		GAuto.StruggleTries = 0;
		GAuto.LastPhase = ECaptivityPhase::None;
		GAuto.bSetupDone = true;
		if (GAuto.EnsuresAtStart > 0) { Fail(FString::Printf(TEXT("%d safety ensure(s) fired before the run"), GAuto.EnsuresAtStart)); return; }
		S.Move = 1.f;
		Enter(EStep::Approach);
		break;
	}

	case EStep::Approach:
	{
		// Fly at the camp, sinking from AGL 60 to 30 (the flag's height to half of it) over its last 400 m.
		const float D = Auto_Dist2D(Pawn->GetPosM(), GAuto.RackM);
		const float WantAgl = GAuto.Agl * (0.5f + 0.5f * FMath::Clamp((D - 100.f) / 400.f, 0.f, 1.f));
		SteerTo(World, GAuto.RackM, WantAgl, 35.f);
		if (D <= 140.f)
		{
			// The counterplay runs fly no spark (it would knock the camp flat and prove nothing about nets).
			if (Variant == EVariant::Evade || Variant == EVariant::Rate) Enter(EStep::Dodge);
			else if (Variant == EVariant::Defend) Enter(EStep::Netted);
			else Enter(EStep::Spark);
		}
		break;
	}

	case EStep::Spark:
	{
		SteerTo(World, GAuto.RackM, 30.f, 12.f);   // slow, still coming in
		TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
		if (!GAuto.bFired)
		{
			// A crew man 2 m in front of the rack's near face, a metre off the line of fire: the bolt aimed at
			// the rack passes him inside the 3.5 m fuse, so it must air-burst >= 3 m clear of him (C9, S1).
			int32 Best = INDEX_NONE;
			float BestD = 1e9f;
			for (int32 i = 0; i < People.Num(); ++i)
			{
				const FHuntPerson& P = People[i];
				if (P.Camp != 0 || !P.IsStanding() || P.Role == EHuntRole::Watch || P.Role == EHuntRole::HornMan) continue;
				const float D = Auto_Dist2D(P.PosM, GAuto.RackM) + (P.Role == EHuntRole::Crew ? 0.f : 500.f);
				if (D < BestD) { BestD = D; Best = i; }
			}
			if (Best == INDEX_NONE) { Fail(TEXT("no standing crew man to stand by the rack")); return; }
			const FVector Line = (GAuto.RackM - Pawn->GetPosM()).GetSafeNormal2D();
			const FVector Side(-Line.Y, Line.X, 0.0);
			const float R = GAuto.Rack.IsValid() ? GAuto.Rack->GetDef().RadiusM : 2.5f;
			const FVector ManM = GAuto.RackM - Line * (R + 2.0) + Side * 1.0;
			const float Yaw = FMath::Atan2((float)(GAuto.RackM.Y - ManM.Y), (float)(GAuto.RackM.X - ManM.X));
			Hunt->StagePerson(Best, ManM, Yaw, EHuntState::Calm, EHuntAct::Work);
			GAuto.SparkMan = Best;
			// Re-read the watch for him: a staging is a placement, not a shove.
			if (GAuto.Seen.IsValidIndex(Best)) { GAuto.Seen[Best] = FAutoState::FSeen(); GAuto.Seen[Best].PosM = People[Best].PosM; GAuto.Seen[Best].St = People[Best].Mind.St; }
			Pawn->PhotoFire(GAuto.RackM + FVector(0.0, 0.0, 1.2));
			Hunt->NotifyDragonEvent(EHuntDragonEvent::SparkFired, Pawn->GetPosM());
			GAuto.bFired = true;
			GAuto.FiredT = StepT;
			++GAuto.SparkTries;
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] spark at the rack from %.0f m, %s standing 2 m in front of it, 1 m off the line"),
				Auto_Dist2D(Pawn->GetPosM(), GAuto.RackM), *People[Best].Id.ToString());
			break;
		}
		if (!People.IsValidIndex(GAuto.SparkMan)) { Fail(TEXT("the staged crew man vanished")); return; }
		const FHuntPerson& Man = People[GAuto.SparkMan];
		if (Man.Mind.St == EHuntState::Knocked)
		{
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] mercy fuse: %s knocked %.1f s, ensures=%d"), *Man.Id.ToString(), (float)Man.Mind.KnockTotal, Hunt->GetEnsureCount());
			Enter(EStep::Netted);
			break;
		}
		if (Man.Mind.St == EHuntState::Staggered) GAuto.bSparkStaggerOnly = true;
		if (StepT - GAuto.FiredT > 6.f)
		{
			if (GAuto.SparkTries < 2) { GAuto.bFired = false; break; }   // once more, closer in
			if (GAuto.bSparkStaggerOnly)
			{
				UE_LOG(LogDragon, Warning, TEXT("[HuntAuto] spark: %s only staggered (burst 10-25 m from him); going on"), *Man.Id.ToString());
				Enter(EStep::Netted);
				break;
			}
			Fail(FString::Printf(TEXT("the spark at the rack knocked nobody (%s still %s)"), *Man.Id.ToString(), ANSI_TO_TCHAR(DragonCore::Hunt::StateName(Man.Mind.St))));
			return;
		}
		break;
	}

	case EStep::Netted:
	{
		const bool bBound = Rc->GetBind() > 0.f;
		const UDragonHuntEncounter* Enc = Hunt->GetEncounter();
		if (!bBound)
		{
			// A slow pass round the camp, 22 m out and 22 m up, no rolls, no wrenches (|turn| < 0.55).
			const FVector P = Pawn->GetPosM();
			const float A = FMath::Atan2((float)(P.Y - CampM.Y), (float)(P.X - CampM.X)) - 0.8f;
			SteerTo(World, CampM + FVector(FMath::Cos(A) * 22.0, FMath::Sin(A) * 22.0, 0.0), 22.f, 12.f);
			if (StepT > 20.f && !GAuto.bForcedAlert && !(Enc && Enc->IsActive()))
			{
				// The spark's noise should have roused them long ago; say so and start it, so the rest is still tested.
				GAuto.bForcedAlert = true;
				++GAuto.Fallbacks;
				UE_LOG(LogDragon, Warning, TEXT("[HuntAuto] no encounter 20 s after the spark: ForceAlert (fallback)"));
				Hunt->ForceAlert(GAuto.CampId);
			}
			break;
		}
		// Netted: come straight down inside the camp (Land held; no turning, so nothing is shed).
		S.bLand = true;
		S.Vertical = -0.5f;
		if (Pawn->IsGrounded()) Enter(EStep::Pinned);
		break;
	}

	case EStep::Pinned:
	{
		if (Variant == EVariant::Defend)
		{
			// Down in the camp: every net burnt (2 spark charges, 1.5 s) or, with no charges, bitten, started
			// within 0.5 s of it landing; after 20 s of it, up and away. The last struggle must never start.
			if (Rc->IsStruggling()) { Fail(FString::Printf(TEXT("defend: the last struggle began (burns=%d bites=%d shots=%d)"), GAuto.Burns, GAuto.Bites, Pawn->GetShots())); return; }
			if (!Pawn->IsGrounded() && !GAuto.bLanded)
			{
				S.bLand = true;
				S.Vertical = -0.5f;
				break;
			}
			GAuto.bLanded = true;
			GAuto.DefendT += Dt;
			const bool bNet = Rc->GetBind() > 0.f;
			GAuto.NetT = bNet ? GAuto.NetT + Dt : 0.f;
			if (bNet && GAuto.NetT >= AutoDefendReactS)
			{
				if (GAuto.bBurnHeld || Pawn->GetShots() >= 2)
				{
					if (!GAuto.bBurnHeld) ++GAuto.Burns;
					GAuto.bBurnHeld = true;
					S.bFireHeld = true;
					S.AimPitch = 0.7f;      // CamPitch: GetAimPitch() = -CamPitch < -0.35 is "spark down"
				}
				else
				{
					if (GAuto.NetT - Dt < AutoDefendReactS + 1e-3f) ++GAuto.Bites;
					S.bInteract = true;
				}
			}
			if (!bNet) GAuto.bBurnHeld = false;
			if (GAuto.DefendT >= AutoDefendHoldS && !bNet)
			{
				FText Why;
				if (Rc->CanTakeOff(&Why))
				{
					GAuto.UpPulseT -= Dt;
					if (GAuto.UpPulseT <= 0.f) { S.bUpPressed = true; GAuto.UpPulseT = 0.75f; }
				}
				if (!Pawn->IsGrounded())
				{
					UE_LOG(LogDragon, Display, TEXT("[HuntAuto] defend: up after %.0f s on the ground, burns=%d bites=%d shots=%d"), GAuto.DefendT, GAuto.Burns, GAuto.Bites, Pawn->GetShots());
					Enter(EStep::Escape);
				}
			}
			break;
		}
		// On the ground: no biting, no burning, no walking. Wait for the throw-nets and the capture clock.
		if (!Hunt->IsCaptureAllowed()) { Fail(TEXT("capture is not allowed here (Saga before Ch V? run with -SkipTitle)")); return; }
		if (!Pawn->IsGrounded())
		{
			if (Rc->GetBind() <= 0.f) { Enter(EStep::Netted); break; }
			S.bLand = true;
			S.Vertical = -0.5f;
		}
		if (Rc->IsStruggling()) Enter(EStep::Struggle);
		break;
	}

	case EStep::Struggle:
	{
		const bool bWin = Variant == EVariant::Struggle;
		if (Rc->IsStruggling())
		{
			Auto_DriveStruggle(Rc, bWin, Dt);
			break;
		}
		const bool bCaptured = Cap && Cap->IsActive();
		const EDragonStruggle Mode = FDragonUISettings::Get().Struggle;
		if (bCaptured)
		{
			GAuto.bCaptured = true;
			if (bWin && Mode != EDragonStruggle::Auto) { Fail(TEXT("won every heave and was still captured")); return; }
			if (bWin) UE_LOG(LogDragon, Warning, TEXT("[HuntAuto] struggle mode Auto lost the throw-off by its own dice: going on as a capture"));
			Enter(EStep::Taken);
			break;
		}
		// Threw them off.
		if (bWin)
		{
			GAuto.bThrewOff = true;
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] threw them off (bind=%.0f)"), Rc->GetBind());
			Enter(EStep::Escape);
			break;
		}
		if (++GAuto.StruggleTries > 3) { Fail(TEXT("never captured: thrown off 4 times without trying (Bind < 85 at the end?)")); return; }
		UE_LOG(LogDragon, Warning, TEXT("[HuntAuto] thrown off without trying (bind=%.0f wear=%.0f): pinned again"), Rc->GetBind(), Rc->GetWeariness());
		Enter(EStep::Pinned);
		break;
	}

	case EStep::Taken:
	{
		// The card pauses the game; this ticks anyway (IsTickableWhenPaused). Press Break Free on it, as the
		// card's own handler does (SDragonTakenCard, integrator edit N): ChooseBreakFree, then pop.
		if (!Cap || !Cap->IsActive()) { Fail(TEXT("the captivity ended before the card")); return; }
		UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		const ECaptivityPhase Ph = Cap->GetPhase();
		const bool bCardUp = UI && UI->GetTop() == EDragonScreen::Taken;
		if (Ph == ECaptivityPhase::Card || bCardUp)
		{
			if (UI && !bCardUp && StepT < 4.f) break;   // the captivity is at the card: give the screen a moment to show
			Cap->ChooseBreakFree();
			if (UI && UI->GetTop() == EDragonScreen::Taken) UI->Pop();
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] Break Free (taken %d time(s), card %s)"), Cap->GetTimesTaken(), bCardUp ? TEXT("up") : TEXT("not shown"));
			Enter(EStep::Cart);
		}
		else if (Ph > ECaptivityPhase::Card) Enter(EStep::Cart);
		break;
	}

	case EStep::Cart:
	{
		if (!Cap) { Fail(TEXT("no captivity")); return; }
		const ECaptivityPhase Ph = Cap->GetPhase();
		if (Ph != GAuto.LastPhase)
		{
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] captivity phase=%s t=%.1f"), UDragonCaptivity::PhaseName(Ph), TotalT);
			GAuto.LastPhase = Ph;
			LastBeatCross = 0;
			GAuto.bWasOnBeat = false;
			// Lean once at once: the first crossing of a run only arms (as SNARE_SHAKE), so the heaves all count.
			if (Ph == ECaptivityPhase::Ford || Ph == ECaptivityPhase::Tipped || Ph == ECaptivityPhase::Hood) LastBeatCross = 1;
		}
		auto WrenchOnBeat = [this, Cap]()
		{
			const bool bOn = Cap->IsOnBeat();
			if (bOn && !GAuto.bWasOnBeat) LastBeatCross = LastBeatCross > 0 ? -1 : 1;   // throw the weight the other way on the heave
			GAuto.bWasOnBeat = bOn;
			GAuto.Script.Turn = 0.9f * (float)LastBeatCross;
		};
		const bool bNight = Variant == EVariant::Night;
		auto Thrash = [this, Dt]()
		{
			GAuto.WrenchT += Dt;
			if (GAuto.WrenchT >= 0.35f) { GAuto.WrenchT = 0.f; LastBeatCross = LastBeatCross > 0 ? -1 : 1; }
			GAuto.Script.Turn = 0.9f * (float)LastBeatCross;
		};
		switch (Ph)
		{
		case ECaptivityPhase::Riding:
		{
			// The capture run plays the road: the hood rubbed off, then the jesses bitten, only while no
			// escort looks at the cage (the night run leaves the hood for the night).
			bool bJessed = false;
			for (const DragonCore::Hunt::Bind::Restraint& R : Rc->GetModel().GetAll()) bJessed |= R.Kind == ERestraintKind::Jesses;
			if (!bNight && !Cap->IsWatched() && (Rc->IsHooded() || bJessed))
			{
				S.bInteract = true;
				if (Rc->IsHooded()) Thrash();
			}
			break;
		}
		case ECaptivityPhase::Ford:
			if (!bNight) WrenchOnBeat();   // night: let the cart roll on past the ford
			break;
		case ECaptivityPhase::Tipped:
			// In the water, door sprung: duck the escorts' casts (thrash in the swing), bite their nets off,
			// shake the hood if it is still on, then bite the hobble and the jesses. (The chant stops once
			// the cart is over, so the hood is thrashed on a clock, not the beat.)
			if (Cap->GetIncomingCast01() > 0.3f) { Thrash(); break; }
			if (Cap->GetNetsOnHim() > 0) { S.Turn = 0.f; S.bInteract = true; break; }
			if (Rc->IsHooded())
			{
				GAuto.WrenchT += Dt;
				if (GAuto.WrenchT >= 0.35f) { GAuto.WrenchT = 0.f; LastBeatCross = LastBeatCross > 0 ? -1 : 1; }
				S.Turn = 0.9f * (float)LastBeatCross;
			}
			else { S.Turn = 0.f; S.bInteract = true; }
			break;
		case ECaptivityPhase::Hood:
			// The night route: rub the hood on the bars (Interact held + alternating turns) while the guard
			// looks away.
			if (!Cap->IsWatched()) { S.bInteract = true; Thrash(); }
			break;
		case ECaptivityPhase::Pin:
			if (!Cap->IsWatched()) S.bInteract = true;
			break;
		case ECaptivityPhase::SlipOut:
			S.bInteract = true;   // at an edge or a lit brazier it frays; else the fail-forward (120 s) frees him
			break;
		case ECaptivityPhase::Free:
		case ECaptivityPhase::Done:
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] free (method=%s)"), *Cap->GetEscapeMethod().ToString());
			Enter(EStep::Escape);
			break;
		case ECaptivityPhase::None:
			Fail(TEXT("the captivity was cancelled"));
			return;
		default:
			break;   // Waking, Riding, Night: ride and wait
		}
		break;
	}

	case EStep::Escape:
	{
		if (Rc->IsStruggling())
		{
			if (Variant == EVariant::Defend) { Fail(TEXT("defend: caught on the way out (the last struggle began)")); return; }
			Auto_DriveStruggle(Rc, true, Dt);   // caught again on the way out: throw them off
			break;
		}
		// Free is a live chase: a getaway that was too slow ends in a new capture. Round again.
		if (Cap && Cap->IsCaptive() && !GAuto.bFreeEnd)
		{
			UE_LOG(LogDragon, Warning, TEXT("[HuntAuto] taken again on the way out (phase %s): round again"), UDragonCaptivity::PhaseName(Cap->GetPhase()));
			GAuto.LastPhase = ECaptivityPhase::None;
			Enter(EStep::Taken);
			break;
		}
		// Netted in the air on the way out: a roll sheds a hand net (Bind < 35).
		if (!Pawn->IsGrounded() && Rc->GetBind() > 0.f && Rc->GetBind() < 35.f) Auto_Roll(GAuto.RollDir);
		if (Pawn->IsCaptive()) break;
		if (Pawn->IsGrounded() || Pawn->IsSwimming())
		{
			FText Why;
			if (Rc->CanTakeOff(&Why))
			{
				GAuto.UpPulseT -= Dt;
				if (GAuto.UpPulseT <= 0.f) { S.bUpPressed = true; GAuto.UpPulseT = 0.75f; }   // Space, pressed (not held)
			}
			else S.bInteract = true;   // bite through what still holds him
		}
		else SteerTo(World, GAuto.AwayM, 120.f, 60.f);

		const bool bAwayDone = (GAuto.bThrewOff || GAuto.bFreeEnd)
			? (Hunt->GetStage() == EHuntStage::Fallback || !(Hunt->GetEncounter() && Hunt->GetEncounter()->IsActive())) && Auto_Dist2D(Pawn->GetPosM(), CampM) > 300.f
			: (Cap && (Cap->GetPhase() == ECaptivityPhase::Done || (Cap->GetPhase() == ECaptivityPhase::None && !Pawn->IsCaptive())));
		if (bAwayDone)
		{
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] away: %.0f m from the camp, stage=%s"), Auto_Dist2D(Pawn->GetPosM(), CampM), *Auto_StageName(Hunt));
			Enter(EStep::Verdict);
		}
		break;
	}

	case EStep::Dodge:
	{
		// Evade: slow passes round the camp (as the capture's hover pass), a roll on every net that is about
		// to arrive. Rate: the same passes with no dodging (70 s), then straight passes at 45 m/s, AGL 25
		// (70 s); after a hit he sheds it with a roll and goes on.
		const FDragonHuntProjectiles& Nets = Hunt->GetProjectiles();
		const int32 Hits = Nets.GetHitCount() - GAuto.HitsAt;
		const int32 Throws = Hits + Nets.GetMissCount() - GAuto.MissesAt;
		const bool bEvade = Variant == EVariant::Evade;
		const FVector P = Pawn->GetPosM();
		if (Pawn->IsGrounded())
		{
			// Brought down (two nets): burn or bite free and go up again.
			if (Rc->IsStruggling()) { Fail(TEXT("dodge: pinned and the last struggle began")); return; }
			if (Rc->GetBind() > 0.f)
			{
				if (Pawn->GetShots() >= 2 || GAuto.bBurnHeld) { S.bFireHeld = true; S.AimPitch = 0.7f; GAuto.bBurnHeld = true; }
				else S.bInteract = true;
			}
			else
			{
				GAuto.bBurnHeld = false;
				GAuto.UpPulseT -= Dt;
				if (GAuto.UpPulseT <= 0.f) { S.bUpPressed = true; GAuto.UpPulseT = 0.75f; }
			}
			break;
		}
		if (bEvade)
		{
			const float A = FMath::Atan2((float)(P.Y - CampM.Y), (float)(P.X - CampM.X)) - 0.8f;
			SteerTo(World, CampM + FVector(FMath::Cos(A) * 22.0, FMath::Sin(A) * 22.0, 0.0), 22.f, 12.f);
		}
		else if (GAuto.Phase == 0)
		{
			// A HOVER pass: hanging over the camp's south edge, drifting slowly between two points 24 m apart.
			const FVector Goal = CampM + FVector(GAuto.PassLeg % 2 == 0 ? -12.0 : 12.0, 25.0, 0.0);
			SteerTo(World, Goal, 18.f, 5.f);
			if (Auto_Dist2D(P, Goal) < 4.f) ++GAuto.PassLeg;
		}
		else
		{
			// Straight through the camp and 300 m out, then back.
			const FVector Axis(0.0, 1.0, 0.0);
			const FVector Goal = CampM + Axis * (GAuto.PassLeg % 2 == 0 ? -300.0 : 300.0);
			SteerTo(World, Goal, 25.f, 45.f);
			if (Auto_Dist2D(P, Goal) < 60.f) ++GAuto.PassLeg;
		}
		if (bEvade)
		{
			float Tti;
			int32 Side;
			if (Auto_NextNet(Hunt, Pawn, Tti, Side) && Tti <= AutoRollAtTti) Auto_Roll(Side);
		}
		// Shed a net with a roll (Bind < 35), as a player would.
		if (Rc->GetBind() > 0.f)
		{
			GAuto.BoundT += Dt;
			if (GAuto.BoundT > 0.6f && Rc->GetBind() < 35.f) Auto_Roll(GAuto.RollDir);
		}
		else GAuto.BoundT = 0.f;

		const int32 Ph = FMath::Clamp(GAuto.Phase, 0, 1);
		GAuto.PhaseHits[Ph] = Hits - (Ph == 1 ? GAuto.PhaseHits[0] : 0);
		GAuto.PhaseThrows[Ph] = Throws - (Ph == 1 ? GAuto.PhaseThrows[0] : 0);
		if (bEvade)
		{
			if ((Throws >= 8 && StepT > 20.f) || StepT > 150.f)
			{
				const float Rate = Throws > 0 ? (float)Hits / Throws : 0.f;
				UE_LOG(LogDragon, Display, TEXT("[HuntAuto] evade: %d of %d nets caught (%.0f %%) in %.0f s"), Hits, Throws, Rate * 100.f, StepT);
				if (Throws == 0) { Fail(TEXT("evade: nothing was thrown at him")); return; }
				if (Rate > 0.10f) { Fail(FString::Printf(TEXT("evade: %d of %d nets caught (> 10 %%) rolling on every chevron"), Hits, Throws)); return; }
				Enter(EStep::Escape);
			}
		}
		else if (GAuto.Phase == 0 && StepT > 70.f)
		{
			GAuto.Phase = 1;
			GAuto.PassLeg = 0;
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] rate: hover phase %d/%d, now straight passes"), GAuto.PhaseHits[0], GAuto.PhaseThrows[0]);
		}
		else if (GAuto.Phase == 1 && StepT > 140.f)
		{
			auto Pct = [](int32 H, int32 N) { return N > 0 ? 100.f * H / N : 0.f; };
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] rate hover=%d/%d (%.0f %%, target 55-70) pass=%d/%d (%.0f %%, target < 25) difficulty=%d"),
				GAuto.PhaseHits[0], GAuto.PhaseThrows[0], Pct(GAuto.PhaseHits[0], GAuto.PhaseThrows[0]),
				GAuto.PhaseHits[1], GAuto.PhaseThrows[1], Pct(GAuto.PhaseHits[1], GAuto.PhaseThrows[1]), (int32)FDragonUISettings::Get().Difficulty);
			Enter(EStep::Escape);
		}
		break;
	}

	default:
		break;
	}

	Auto_RollTick(Dt);
	if (Step != EStep::Done) Pawn->SetScript(GAuto.Script);
}
