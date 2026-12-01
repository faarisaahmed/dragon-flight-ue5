// The encounter director (SYS_Hunters §5.2; IMPL_M2 §5.4). Thin over DragonCore::Hunt::Director, which
// holds the rules and is unit-tested (Tests/Core/test_director_rules.cpp): this file turns the lag's
// records into the Core's views, hands out duties, runs the throws through the fair-play scheduler, and
// keeps the lag's heart (morale) with its flight and regroup.
//
// Ownership of record fields (so DragonHuntBrain.cpp and this file never fight over one): while an
// encounter is active it writes Duty and DutyTargetM for its camp, runs WindUp, ThrowT and HornT, the
// gear counts (HandNets, ThrowNets) and the Fleeing/Regroup states (their timers and targets). The brain
// reads them; it never advances them.

#include "DragonHuntEncounter.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntStructure.h"
#include "DragonHuntSfx.h"
#include "DragonPerson.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonCaptivity.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonPerception.h"
#include <vector>

namespace
{
	namespace DH = DragonCore::Hunt;
	namespace Dir = DragonCore::Hunt::Director;
	constexpr double M = DragonUnits::M;

	constexpr float EvalEveryS = 0.5f;
	constexpr float RingM = 60.f;               // SYS_Hunters §5.2: the Pin ring (40-80 m)
	constexpr float GroundRingM = 42.f;         // ... at its near edge once he is down: from 60 m a 55 m hand net never
	                                            // reached a grounded dragon, so an armed lag stood and the Bind stage stalled
	constexpr int32 RingSlots = 12;
	constexpr float HoldM = 26.f;               // 20-40 m off, facing him (22-30: some inside the capture's 25 m)
	constexpr float BindHoldM = 20.f;           // the Bind stage's ring: inside the capture's 25 m, so the clock can run
	                                            // the moment he is held (from 30 m the walk-in took 10 s)
	constexpr float BraceM = 9.f;               // Secure: close round him on the ropes
	constexpr float BraceClearRad = 0.70f;      // ... but never within 40 deg of his face (loom, and his bite)
	constexpr float ApproachM = 11.f;           // inside the throw-net's 14 m
	constexpr float ApproachFlankRad = 0.75f;   // behind him, off to a flank: 137 deg off his facing
	constexpr float HeadTurnedCos = 0.342f;     // cos(70 deg): his head is turned away from the netter
	constexpr float PinSettleS = 2.f;           // the ring forms (and the "Converge" horn is heard) before the first wind-up
	constexpr double LoomBindOff = 70.0;        // bound this far he is no threat to the men on the ropes: no loom
	constexpr float RegroupS = 14.f;            // after "Away" before the encounter ends
	constexpr float LoomM = 10.f;
	constexpr float BurnMoraleM = 20.f;
	constexpr float RackReachM = 2.2f;

	bool IsEncounterDuty(EHuntDuty D)
	{
		return D == EHuntDuty::Ring || D == EHuntDuty::Approach || D == EHuntDuty::Hold || D == EHuntDuty::Horn
			|| D == EHuntDuty::Watch || D == EHuntDuty::Rearm;
	}

	EHuntGear GearOf(const FHuntPerson& P)
	{
		return P.Role == EHuntRole::NetThrower ? EHuntGear::HandNet : EHuntGear::ThrowNet;
	}

	float TuneOf(const UDragonHuntSubsystem& H, const TCHAR* Key, float Default)
	{
		return H.GetWorldDef().Tune(FName(Key), Default);
	}

	float WindUpFor(const UDragonHuntSubsystem& H, EHuntGear G)
	{
		// The 0.8 s wind-up is THE tell (C4); a playtest may lengthen it, never drop it below half a second.
		// The throw-net's spread-and-cast is the difficulty's (1.0 s, Gentle 1.4): at 0.5 s from behind
		// him it was the worst-telegraphed and most punishing tool in the lag.
		if (G == EHuntGear::HandNet) return FMath::Max(0.5f, TuneOf(H, TEXT("WindUpS"), 0.8f));
		return FMath::Max(0.6f, TuneOf(H, TEXT("CastWindUpS"), (float)H.GetTuning().CastWindUpS));
	}

	float RangeFor(const UDragonHuntSubsystem& H, EHuntGear G)
	{
		return G == EHuntGear::HandNet ? FMath::Max(5.f, TuneOf(H, TEXT("HandNetRangeM"), 55.f)) : FMath::Max(3.f, TuneOf(H, TEXT("ThrowNetRangeM"), 14.f));
	}

	const TCHAR* RefusalName(Dir::Refusal R)
	{
		switch (R)
		{
		case Dir::Refusal::None: return TEXT("none");
		case Dir::Refusal::Cap: return TEXT("cap");
		case Dir::Refusal::Stagger: return TEXT("stagger");
		case Dir::Refusal::FreshSnare: return TEXT("fresh");
		case Dir::Refusal::Mercy: return TEXT("mercy");
		case Dir::Refusal::Struggle: return TEXT("struggle");
		case Dir::Refusal::Captive: return TEXT("captive");
		case Dir::Refusal::NotPinStage: return TEXT("stage");
		case Dir::Refusal::Full: return TEXT("full");
		default: return TEXT("?");
		}
	}

	FString Lower(const char* S) { return FString(ANSI_TO_TCHAR(S)).ToLower(); }

	FVector OnGround(const FHuntTerrain& T, double X, double Y)
	{
		return FVector(X, Y, T.HeightAt(X, Y));
	}

	/** His facing as a UE yaw in radians (the pawn's actor yaw is his heading, on the ground and in the air). */
	double FacingRad(const ADragonPawn* Pawn)
	{
		return FMath::DegreesToRadians((double)Pawn->GetActorRotation().Yaw);
	}

	FVector DragonTarget(const UDragonHuntSubsystem& H, const ADragonPawn* Pawn)
	{
		const FHuntDragonGeometry& G = H.GetGeometry();
		return G.bValid ? G.BodyM : Pawn->GetPosM() + FVector(0.0, 0.0, 1.45);
	}

	const FHuntCampDef* CampDefOf(const UDragonHuntSubsystem& H, int32 Camp)
	{
		return H.GetWorldDef().Camps.IsValidIndex(Camp) ? &H.GetWorldDef().Camps[Camp] : nullptr;
	}

	/** The camp's net rack (with stock when bNeedStock). */
	ADragonNetRack* FindRack(const UDragonHuntSubsystem& H, int32 Camp, bool bNeedStock)
	{
		for (const TWeakObjectPtr<ADragonHuntStructure>& W : H.GetStructures())
		{
			ADragonHuntStructure* S = W.Get();
			if (!S || S->GetCamp() != Camp || S->GetKind() != EHuntStructureKind::NetRack) continue;
			ADragonNetRack* Rack = Cast<ADragonNetRack>(S);
			if (Rack && (!bNeedStock || Rack->GetStock() > 0)) return Rack;
		}
		return nullptr;
	}

	/** Who sounds the lag's calls: the horn-man if he is on his feet, else the lag-leader (a shout). */
	int32 FindCaller(const UDragonHuntSubsystem& H, int32 Camp)
	{
		const TArray<FHuntPerson>& People = H.GetPeople();
		int32 Leader = INDEX_NONE;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.Camp != Camp || !P.IsStanding() || P.Mind.St == EHuntState::Fleeing) continue;
			if (P.Role == EHuntRole::HornMan) return i;
			if (P.Role == EHuntRole::LagLeader) Leader = i;
		}
		return Leader;
	}

	FVector SpotOr(const FHuntCampDef& C, FName SpotId, const FVector& Fallback)
	{
		const FHuntSpot* S = SpotId.IsNone() ? nullptr : C.FindSpot(SpotId);
		return S ? S->PosM : Fallback;
	}
}

// ---------------------------------------------------------------------------------------------
// Life
// ---------------------------------------------------------------------------------------------

void UDragonHuntEncounter::Begin(UDragonHuntSubsystem* InOwner, int32 InCamp, const FVector& FirstSeenM)
{
	Owner = InOwner;
	Camp = InCamp;
	bActive = Owner != nullptr && CampDefOf(*Owner, Camp) != nullptr;
	if (!bActive) return;

	Stage = EHuntStage::Shadow;
	StageT = 0.f;
	PendingT = 0.0;
	EvalT = 0.f;
	Now = 0.0;
	LastSeen = 0.0;
	bPriorityThrow = false;
	WindingUp = 0;
	Thrown = 0;
	Hits = 0;
	LastRefusal = Dir::Refusal::None;
	EndT = -1.f;
	LastThrowAt = 0.0;
	RearmPerson = INDEX_NONE;
	HoldUntil = -1.0;
	FirstNetAt = -1.0;
	Scheduler.SetTuning(Owner->GetTuning());
	Scheduler.Reset();
	Duties.Reset();

	UE_LOG(LogDragon, Log, TEXT("[Hunt] encounter begin camp=%s at=%s"), *CampDefOf(*Owner, Camp)->Id.ToString(), *FirstSeenM.ToCompactString());

	// The watch (or whoever saw him) has him: "Sighted", from the horn if the horn-man stands.
	const int32 Caller = FindCaller(*Owner, Camp);
	if (Caller != INDEX_NONE) Owner->SoundHorn(Caller, EHornCall::Sighted);
	AssignDuties();
}

void UDragonHuntEncounter::End()
{
	if (Owner)
	{
		for (FHuntPerson& P : Owner->GetPeopleMutable())
		{
			if (P.Camp != Camp) continue;
			P.WindUp = 0.f;
			// Captivity's duties (haul, escort, guard) stay; the encounter's own go.
			if (IsEncounterDuty(P.Duty)) P.Duty = EHuntDuty::None;
			// Nobody is left running or regrouping with no encounter to come back to: a short search, then
			// the routine takes them home.
			if (P.Mind.St == EHuntState::Fleeing || P.Mind.St == EHuntState::Regroup)
			{
				P.Mind.St = EHuntState::Search;
				P.Mind.StateT = 0.0;
				P.Mind.SearchFor = 5.0;
			}
		}
		if (bActive)
			UE_LOG(LogDragon, Log, TEXT("[Hunt] encounter end camp=%d t=%.0f thrown=%d hits=%d"), Camp, Now, Thrown, Hits);
	}
	Duties.Reset();
	WindingUp = 0;
	RearmPerson = INDEX_NONE;
	bActive = false;
	Stage = EHuntStage::None;
	StageT = 0.f;
	EndT = -1.f;
}

void UDragonHuntEncounter::Tick(float Dt)
{
	if (!bActive || !Owner || Dt <= 0.f) return;

	// Captivity has the lag now (haulers, escorts): the encounter is over without an "Away".
	if (const UDragonCaptivity* Cap = Owner->GetCaptivity())
		if (Cap->IsCaptive()) { NoteCaptured(); return; }   // (Free is the escape chase: the lag hunts him again)

	ADragonPawn* Pawn = Owner->GetPawn();
	if (!Pawn) { End(); return; }

	Now += Dt;
	StageT += Dt;

	TArray<FHuntPerson>& People = Owner->GetPeopleMutable();
	const FVector DragonM = Pawn->GetPosM();
	const double Facing = FacingRad(Pawn);
	const FVector FacingDir(FMath::Cos(Facing), FMath::Sin(Facing), 0.0);
	const FHuntCampDef* CampDef = CampDefOf(*Owner, Camp);
	const FHuntTerrain& Terrain = Owner->GetTerrain();

	// Seen by anyone this frame (the Fallback rule's "unseen 14 s").
	for (const FHuntPerson& P : People)
		if (P.Camp == Camp && P.IsStanding() && P.Vis > DH::Perception::SeesThreshold) { LastSeen = Now; break; }

	// Nets that went on him since last frame (telemetry: the projectiles mark a fresh drape with StateT 0
	// and tick after the encounter).
	{
		const FHuntNet* Pool = Owner->GetProjectiles().GetPool();
		for (int32 k = 0; k < FDragonHuntProjectiles::PoolSize; ++k)
			if (Pool[k].State == EHuntNetState::Drape && Pool[k].StateT <= 0.f && People.IsValidIndex(Pool[k].Thrower) && People[Pool[k].Thrower].Camp == Camp)
				++Hits;
	}

	// Morale (Hunt::Morale, SYS_Hunters §5.1): looming, a fire in camp, recovery out of contact; below
	// zero a man runs 40-80 m, then comes back. A dragon bound to the Bind stage does not loom: the men
	// on his ropes are where they must be, and a man who ran from a netted dragon mid-capture read as a bug.
	const UDragonRestraintComponent* LoomRc = Pawn->GetRestraint();
	const bool bLoomOff = LoomRc && LoomRc->GetBind() >= LoomBindOff;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.Camp != Camp || P.bInside || P.IsDown()) continue;

		if (P.Mind.St == EHuntState::Fleeing)
		{
			P.Mind.StateT += Dt;
			if (FVector::Dist2D(P.PosM, P.DutyTargetM) < 4.0 || P.Mind.StateT > 25.0)
			{
				P.Mind.St = EHuntState::Regroup;
				P.Mind.StateT = 0.0;
				P.Mind.Morale = FMath::Max(P.Mind.Morale, 0.2);
				P.Duty = EHuntDuty::Hold;
				P.DutyTargetM = CampDef ? OnGround(Terrain, CampDef->CentreM.X, CampDef->CentreM.Y) : P.PosM;
				P.Act = EHuntAct::Walk;
			}
			continue;
		}
		if (P.Mind.St == EHuntState::Regroup)
		{
			P.Mind.StateT += Dt;
			if (FVector::Dist2D(P.PosM, P.DutyTargetM) < 8.0 || P.Mind.StateT > 40.0)
			{
				// Back with the lag: he looks for the dragon again (the brain makes him Alert when he sees him).
				P.Mind.St = EHuntState::Search;
				P.Mind.StateT = 0.0;
				P.Mind.SearchFor = 5.0;
				P.Mind.Aware = FMath::Max(P.Mind.Aware, 0.5);
			}
			continue;
		}

		FVector Rel = P.PosM - DragonM;
		Rel.Z = 0.0;
		const double D = Rel.Size();
		const bool bLoom = !bLoomOff && D < LoomM && (D < 0.5 || FVector::DotProduct(FacingDir, Rel / D) > 0.7);
		if (bLoom) P.Mind.Morale += DH::Morale::LoomPerS * Dt;
		// A burning structure close by: the -0.2 spread over the 20 s burn, so it never stacks per frame.
		for (const TWeakObjectPtr<ADragonHuntStructure>& W : Owner->GetStructures())
		{
			const ADragonHuntStructure* S = W.Get();
			if (S && S->IsBurning() && FVector::Dist2D(S->GetReactorPosM(), P.PosM) < BurnMoraleM) { P.Mind.Morale += DH::Morale::Burning / 20.0 * Dt; break; }
		}
		if (!bLoom && P.Mind.LostT > 3.0 && P.Mind.Morale < DH::Morale::Base)
			P.Mind.Morale = FMath::Min(DH::Morale::Base, P.Mind.Morale + DH::Morale::RecoverPerS * Dt);

		if (P.Mind.Morale < 0.0 && P.Mind.St != EHuntState::Duty)
		{
			// He has had enough: drop everything and run, away from the dragon (seeded distance).
			DH::Rng Rr(P.Seed * 2246822519u + (uint32)(Now * 10.0));
			FVector Away = D > 0.5 ? Rel / D : FVector(FMath::Cos(P.YawRad), FMath::Sin(P.YawRad), 0.0);
			const double Run = Rr.Range(40.0, 80.0);
			const FVector To = P.PosM + Away * Run;
			P.Mind.St = EHuntState::Fleeing;
			P.Mind.StateT = 0.0;
			P.WindUp = 0.f;
			P.HornT = 0.f;
			P.Duty = EHuntDuty::Hold;
			P.DutyTargetM = OnGround(Terrain, To.X, To.Y);
			P.Act = EHuntAct::Run;
			UE_LOG(LogDragon, Log, TEXT("[Hunt] flee %s %.0fm"), *P.Id.ToString(), Run);
			for (FHuntPerson& Q : People)
				if (&Q != &P && Q.Camp == Camp && !Q.IsDown() && FVector::Dist2D(Q.PosM, P.PosM) < 30.0) Q.Mind.Morale += DH::Morale::MateFled;
		}
	}

	// A netted dragon lying in their camp is the lag's whole attention: a man who lost sight of him for a
	// moment does not wander back to his mending (playtest round 1: the brace took 10 s to form because
	// men had gone Calm and left their duties). They know where he is; they keep at him.
	if (EndT < 0.f && LoomRc && LoomRc->GetBind() >= 40.f
		&& (Stage == EHuntStage::Close || Stage == EHuntStage::Bind || Stage == EHuntStage::Secure))
	{
		const DragonCore::Vec3 At = DragonBridge::ToVec3(DragonM);
		for (FHuntPerson& P : People)
		{
			if (P.Camp != Camp || P.bInside || !P.IsStanding() || FVector::Dist2D(P.PosM, DragonM) > 120.0) continue;
			const EHuntState St = P.Mind.St;
			if (St == EHuntState::Calm || St == EHuntState::Search || St == EHuntState::Investigate)
				DH::Brain::Notice(P.Mind, At, 1.0);
		}
	}

	if (EndT >= 0.f)
	{
		// After "Away": everyone walks home; the encounter ends when the regroup time is up.
		EndT -= Dt;
		TickThrows(Dt);
		if (EndT <= 0.f) End();
		return;
	}

	EvalT -= Dt;
	if (EvalT <= 0.f)
	{
		EvalT = FMath::Max(EvalT + EvalEveryS, 0.f);
		Evaluate(EvalEveryS);
	}
	TickThrows(Dt);
}

// ---------------------------------------------------------------------------------------------
// Stages and duties
// ---------------------------------------------------------------------------------------------

DragonCore::Hunt::Director::DragonView UDragonHuntEncounter::MakeDragonView() const
{
	Dir::DragonView D;
	const ADragonPawn* Pawn = Owner ? Owner->GetPawn() : nullptr;
	if (!Pawn) return D;
	const FVector Vel = Pawn->GetVelocityM();
	D.PosM = DragonBridge::ToVec3(Pawn->GetPosM());
	D.VelM = DragonBridge::ToVec3(Vel);
	D.SpeedMS = Vel.Size();
	D.AglM = Pawn->GetAGL();
	D.bSwimming = Pawn->IsSwimming();
	D.bGrounded = Pawn->IsGrounded() && !D.bSwimming;
	const UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	D.Bind = Rc ? Rc->GetBind() : 0.0;
	D.SinceSeenS = Now - LastSeen;
	const FHuntCampDef* C = CampDefOf(*Owner, Camp);
	D.DistToCampM = C ? FVector::Dist2D(Pawn->GetPosM(), C->CentreM) : 0.0;
	D.SinceThrowS = BindStallS();
	D.bCaptureClock = Rc && (Rc->IsCaptureClockRunning() || Rc->IsStruggling());
	return D;
}

double UDragonHuntEncounter::BindStallS() const
{
	if (Stage != EHuntStage::Bind) return 0.0;
	return FMath::Min(Now - LastThrowAt, (double)StageT);
}

DragonCore::Hunt::Director::SquadView UDragonHuntEncounter::MakeSquadView() const
{
	Dir::SquadView S;
	const ADragonPawn* Pawn = Owner ? Owner->GetPawn() : nullptr;
	if (!Pawn) return S;
	const FVector DragonM = Pawn->GetPosM();
	for (const FHuntPerson& P : Owner->GetPeople())
	{
		// Members are the lag's waking people; a sleeper in the lean-to neither fights nor counts as fled.
		if (P.Camp != Camp || P.bInside) continue;
		++S.Members;
		if (P.IsDown()) ++S.Down;
		else if (P.Mind.St == EHuntState::Fleeing) ++S.Fled;
		else if (P.IsStanding())
		{
			++S.Standing;
			if (P.Role == EHuntRole::NetThrower) S.NearestThrowerM = FMath::Min(S.NearestThrowerM, FVector::Dist(P.PosM, DragonM));
		}
	}
	S.StandingWithin25 = Owner->CountStandingWithin(DragonM, 25.f);
	const UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	// The capture clock lives in the restraint component; once it completed, the last struggle runs.
	S.bCaptureConditions = Rc && Rc->IsStruggling();
	S.bCaptureAllowed = Owner->IsCaptureAllowed();
	return S;
}

void UDragonHuntEncounter::Evaluate(float Dt)
{
	if (!Owner || !Owner->GetPawn()) return;
	const Dir::DragonView D = MakeDragonView();
	const Dir::SquadView S = MakeSquadView();
	const EHuntStage Prev = Stage;
	const EHuntStage Next = Dir::Evaluate(Stage, StageT, PendingT, D, S, Dt);
	if (Next != Prev)
	{
		Stage = Next;
		StageT = 0.f;
		UE_LOG(LogDragon, Log, TEXT("[Hunt] stage %s -> %s bind=%.0f agl=%.0f speed=%.0f down=%d fled=%d"),
			*Lower(DH::StageName(Prev)), *Lower(DH::StageName(Next)), D.Bind, D.AglM, D.SpeedMS, S.Down, S.Fled);
		bool bSound = false;
		const EHornCall Call = Dir::HornOnEnter(Prev, Next, bSound);
		if (bSound)
		{
			const int32 Caller = FindCaller(*Owner, Camp);
			if (Caller != INDEX_NONE) Owner->SoundHorn(Caller, Call);
		}
		if (Next == EHuntStage::Fallback) EndT = RegroupS + DragonHuntSfx::HornSeconds(EHornCall::Away);
	}
	if (Stage != EHuntStage::Bind) RearmPerson = INDEX_NONE;
	else if (RearmPerson == INDEX_NONE && D.Bind < 100.0 && !D.bCaptureClock && BindStallS() > Dir::BindRearmS)
	{
		// Nobody has thrown for 15 s and he is not held: if every hand is empty, the nearest man who
		// can throw goes for a net (Director::Evaluate gives the whole thing up at 25 s).
		const TArray<FHuntPerson>& People = Owner->GetPeople();
		const ADragonNetRack* Rk = FindRack(*Owner, Camp, false);
		bool bArmed = false;
		int32 Best = INDEX_NONE;
		double BestD = 1e18;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.Camp != Camp || P.bInside || !P.IsStanding() || P.Mind.St == EHuntState::Regroup) continue;
			const bool bThrower = P.Role == EHuntRole::NetThrower || P.Role == EHuntRole::ThrowNetter || P.Role == EHuntRole::LagLeader;
			if (!bThrower) continue;
			if ((P.Role == EHuntRole::NetThrower && P.HandNets > 0) || (P.Role != EHuntRole::NetThrower && P.ThrowNets > 0)) { bArmed = true; break; }
			const double Dd = Rk ? FVector::DistSquared2D(P.PosM, Rk->GetReactorPosM()) : 0.0;
			if (Dd < BestD) { BestD = Dd; Best = i; }
		}
		if (!bArmed && Best != INDEX_NONE && Rk && Rk->GetStock() > 0)
		{
			RearmPerson = Best;
			UE_LOG(LogDragon, Log, TEXT("[Hunt] bind stalled %.0f s at %.0f: %s goes to re-arm"), BindStallS(), D.Bind, *People[Best].Id.ToString());
		}
	}
	AssignDuties();
}

void UDragonHuntEncounter::AssignDuties()
{
	Duties.Reset();
	if (!Owner) return;
	const FHuntCampDef* CampDef = CampDefOf(*Owner, Camp);
	if (!CampDef) return;
	ADragonPawn* Pawn = Owner->GetPawn();
	TArray<FHuntPerson>& People = Owner->GetPeopleMutable();
	const FHuntTerrain& Terrain = Owner->GetTerrain();
	const FVector CampC = CampDef->CentreM;
	const FVector DragonM = Pawn ? Pawn->GetPosM() : CampC;
	const double Facing = Pawn ? FacingRad(Pawn) : 0.0;
	const ADragonNetRack* Rack = FindRack(*Owner, Camp, true);
	const ADragonNetRack* AnyRack = FindRack(*Owner, Camp, false);
	// Bound past taking on the ground (SYS_Hunters §7.1: Bind 100, or 60 once he is spent), the ring has to
	// come in to the ropes: nobody can take him from 30 m, and the capture needs three within 25 m.
	const UDragonRestraintComponent* BindRc = Pawn ? Pawn->GetRestraint() : nullptr;
	const bool bCloseIn = Stage == EHuntStage::Bind && Pawn && BindRc && Pawn->IsGrounded() && !Pawn->IsSwimming()
		&& BindRc->GetBind() >= (BindRc->GetWeariness() >= 100.f ? 60.f : 99.5f);

	// How many will hold, so the Bind-stage ring spreads them evenly round him (no free direction).
	int32 NumAwake = 0;
	for (const FHuntPerson& P : People)
		if (P.Camp == Camp && !P.bInside && !P.IsDown() && P.Mind.St != EHuntState::Fleeing && P.Mind.St != EHuntState::Regroup) ++NumAwake;
	NumAwake = FMath::Max(1, NumAwake);

	// The camp's edge toward him (Shadow), and a sideways step so they don't stand in one heap.
	FVector ToDragon = DragonM - CampC;
	ToDragon.Z = 0.0;
	ToDragon = ToDragon.GetSafeNormal2D();
	if (ToDragon.IsNearlyZero()) ToDragon = FVector(1.0, 0.0, 0.0);
	const FVector Side(-ToDragon.Y, ToDragon.X, 0.0);

	// Pin ring slots: built once per evaluation, scored per thrower (rear-ness, cover, his own walk).
	static std::vector<Dir::SlotCandidate> Slots;   // game thread; keeps its capacity
	bool bRingMade = false;
	FVector Chosen[8];
	int32 NumChosen = 0;

	int32 k = 0, Approachers = 0;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.Camp != Camp) continue;
		if (P.Duty == EHuntDuty::Haul || P.Duty == EHuntDuty::Escort || P.Duty == EHuntDuty::Guard) continue;

		FHuntDutyAssign A;
		A.Person = i;
		A.TargetM = P.PosM;
		if (P.bInside || P.IsDown())
		{
			A.Duty = EHuntDuty::None;
		}
		else if (P.Mind.St == EHuntState::Fleeing || P.Mind.St == EHuntState::Regroup)
		{
			// Running or coming back: the morale tick set where; keep it.
			A.Duty = P.Duty;
			A.TargetM = P.DutyTargetM;
		}
		else
		{
			const int32 Idx = k++;
			auto EdgeHold = [&]() -> FVector
			{
				const FVector At = CampC + ToDragon * (CampDef->RadiusM * 0.8) + Side * (double)((Idx % 5) - 2) * 3.0;
				return OnGround(Terrain, At.X, At.Y);
			};
			auto RingHold = [&](double R, bool bEven) -> FVector
			{
				// Bind: an even 360-degree ring; otherwise keep his own side of the dragon, fanned a little.
				double Ang;
				if (bEven) Ang = Facing + PI + 2.0 * PI * Idx / NumAwake;
				else
				{
					const FVector Rel = P.PosM - DragonM;
					Ang = FMath::Atan2(Rel.Y, Rel.X) + ((Idx % 3) - 1) * 0.25;
				}
				return OnGround(Terrain, DragonM.X + FMath::Cos(Ang) * R, DragonM.Y + FMath::Sin(Ang) * R);
			};
			auto RackHoldOf = [&](const ADragonNetRack* Rk) -> FVector
			{
				const FVector RP = Rk->GetReactorPosM();
				FVector Off = P.PosM - RP;
				Off.Z = 0.0;
				Off = Off.GetSafeNormal2D();
				if (Off.IsNearlyZero()) Off = FVector(1.0, 0.0, 0.0);
				const FVector At = RP + Off * (Rk->GetReactorRadiusM() + 1.0);
				return OnGround(Terrain, At.X, At.Y);
			};
			auto RackHold = [&]() -> FVector { return RackHoldOf(Rack); };
			auto BraceHold = [&]() -> FVector
			{
				// An even ring on the ropes that leaves his face clear (+-40 deg): nobody braces where he looms.
				const double Span = 2.0 * PI - 2.0 * BraceClearRad;
				const double Ang = Facing + BraceClearRad + Span * (Idx + 0.5) / NumAwake;
				return OnGround(Terrain, DragonM.X + FMath::Cos(Ang) * BraceM, DragonM.Y + FMath::Sin(Ang) * BraceM);
			};

			const bool bThrowStage = Stage == EHuntStage::Pin || Stage == EHuntStage::Close || Stage == EHuntStage::Bind;
			const EHuntRole Role = P.Role;
			if (Stage == EHuntStage::Fallback)
			{
				A.Duty = EHuntDuty::None;
				A.TargetM = OnGround(Terrain, CampC.X, CampC.Y);
			}
			else if (Role == EHuntRole::Watch)
			{
				// The watch never leaves his post (SYS_Hunters §2): he points.
				A.Duty = EHuntDuty::Watch;
				const FHuntPersonDef* PD = CampDef->People.IsValidIndex(P.DefIndex) ? &CampDef->People[P.DefIndex] : nullptr;
				A.TargetM = PD ? SpotOr(*CampDef, PD->Post, P.PosM) : P.PosM;
			}
			else if (Role == EHuntRole::HornMan)
			{
				A.Duty = EHuntDuty::Horn;
				const FHuntPersonDef* PD = CampDef->People.IsValidIndex(P.DefIndex) ? &CampDef->People[P.DefIndex] : nullptr;
				A.TargetM = PD ? SpotOr(*CampDef, PD->Post, P.PosM) : P.PosM;
			}
			else if (Stage == EHuntStage::Secure || bCloseIn)
			{
				// The last struggle: everyone close on the ropes, bracing round him.
				A.Duty = EHuntDuty::Hold;
				A.TargetM = BraceHold();
			}
			else if (i == RearmPerson && AnyRack)
			{
				// The Bind stage stalled with every hand empty: he goes to the rack (or what is left of it).
				A.Duty = EHuntDuty::Rearm;
				A.TargetM = RackHoldOf(AnyRack);
			}
			else if (Stage == EHuntStage::Shadow || Stage == EHuntStage::None)
			{
				A.Duty = EHuntDuty::Hold;
				A.TargetM = EdgeHold();
			}
			else if (Role == EHuntRole::NetThrower && bThrowStage)
			{
				if (P.HandNets <= 0)
				{
					A.Duty = Rack ? EHuntDuty::Rearm : EHuntDuty::Hold;
					A.TargetM = Rack ? RackHold() : RingHold(Stage == EHuntStage::Bind ? BindHoldM : HoldM, Stage == EHuntStage::Bind);
				}
				else
				{
					if (!bRingMade)
					{
						Dir::MakeRing(DragonBridge::ToVec3(DragonM), Stage == EHuntStage::Pin ? RingM : GroundRingM, RingSlots, Slots);
						for (Dir::SlotCandidate& C : Slots)
						{
							C.Cover = Terrain.ForestAt(C.PosM.X, C.PosM.Y);
							C.PosM.Z = Terrain.HeightAt(C.PosM.X, C.PosM.Y);
						}
						bRingMade = true;
					}
					Dir::ScoreSlots(DragonBridge::ToVec3(DragonM), Facing, DragonBridge::ToVec3(P.PosM), Stage == EHuntStage::Pin ? RingM : GroundRingM, Slots);
					int32 Best = INDEX_NONE;
					double BestScore = -1e9;
					for (int32 s = 0; s < (int32)Slots.size(); ++s)
					{
						const FVector SP = DragonBridge::ToFVector(Slots[s].PosM);
						// People never wade past 0.8 m (IMPL_M2 §5.7) and two throwers never share a slot.
						if (Terrain.DepthAt(SP.X, SP.Y) > 0.8) continue;
						bool bTaken = false;
						for (int32 c = 0; c < NumChosen; ++c) bTaken |= FVector::Dist2D(Chosen[c], SP) < 5.0;
						if (bTaken || Slots[s].Score <= BestScore) continue;
						BestScore = Slots[s].Score;
						Best = s;
					}
					A.Duty = EHuntDuty::Ring;
					if (Best != INDEX_NONE)
					{
						A.Slot = Best;
						A.TargetM = DragonBridge::ToFVector(Slots[Best].PosM);
						if (NumChosen < (int32)UE_ARRAY_COUNT(Chosen)) Chosen[NumChosen++] = A.TargetM;
					}
					else
					{
						// The ring is all water or taken: the camp's own ready slot nearest him.
						double BestD = 1e18;
						for (const FHuntSpot& Sp : CampDef->Spots)
							if (Sp.Kind == EHuntSpotKind::Slot && FVector::DistSquared(Sp.PosM, DragonM) < BestD) { BestD = FVector::DistSquared(Sp.PosM, DragonM); A.TargetM = Sp.PosM; }
					}
				}
			}
			else if ((Role == EHuntRole::ThrowNetter || Role == EHuntRole::LagLeader) && (Stage == EHuntStage::Close || Stage == EHuntStage::Bind)
				&& (Role == EHuntRole::ThrowNetter || P.ThrowNets > 0))
			{
				if (P.ThrowNets <= 0)
				{
					A.Duty = Rack ? EHuntDuty::Rearm : EHuntDuty::Hold;
					A.TargetM = Rack ? RackHold() : RingHold(Stage == EHuntStage::Bind ? BindHoldM : HoldM, Stage == EHuntStage::Bind);
				}
				else
				{
					// From behind, off a flank (> 70 deg off his facing), to inside the 14 m cast.
					const double Ang = Facing + PI + ((Approachers++ % 2) ? ApproachFlankRad : -ApproachFlankRad);
					A.Duty = EHuntDuty::Approach;
					A.TargetM = OnGround(Terrain, DragonM.X + FMath::Cos(Ang) * ApproachM, DragonM.Y + FMath::Sin(Ang) * ApproachM);
				}
			}
			else
			{
				// Everyone else keeps 20-40 m off, facing him; in Bind a full ring.
				A.Duty = EHuntDuty::Hold;
				A.TargetM = Stage == EHuntStage::Bind ? RingHold(BindHoldM + (Idx % 3) * 1.5 - 1.5, true)
					: RingHold(HoldM + (Idx % 3) * 4.0 - 4.0, false);
			}
		}
		P.Duty = A.Duty;
		P.DutyTargetM = A.TargetM;
		Duties.Add(A);
	}
}

const FHuntDutyAssign* UDragonHuntEncounter::FindDuty(int32 Person) const
{
	for (const FHuntDutyAssign& A : Duties)
		if (A.Person == Person) return &A;
	return nullptr;
}

// ---------------------------------------------------------------------------------------------
// Throws
// ---------------------------------------------------------------------------------------------

void UDragonHuntEncounter::TickThrows(float Dt)
{
	if (!Owner) return;
	TArray<FHuntPerson>& People = Owner->GetPeopleMutable();
	ADragonPawn* Pawn = Owner->GetPawn();
	const UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	const UDragonCaptivity* Cap = Owner->GetCaptivity();
	const bool bStruggle = Rc && Rc->IsStruggling();
	const bool bCaptive = (Cap && Cap->IsCaptive()) || (Rc && Rc->IsHooded());
	// C10: before capture is allowed (Saga before Ch V) being spotted is a chase, never a capture: no nets.
	const bool bThrowStage = bActive && EndT < 0.f && (Stage == EHuntStage::Pin || Stage == EHuntStage::Close || Stage == EHuntStage::Bind)
		&& Owner->IsCaptureAllowed();
	ADragonNetRack* AnyRack = FindRack(*Owner, Camp, false);
	// He is held (Bind 100, or the capture clock counting): a swing in progress is lowered, not thrown.
	const bool bFull = Rc && (Rc->GetBind() >= 100.f || Rc->IsCaptureClockRunning());
	if (People.IsValidIndex(RearmPerson) && !People[RearmPerson].IsStanding()) RearmPerson = INDEX_NONE;
	// Grounded, a cast is held while the newest net on him is younger than the chain-lock: two men could
	// start their casts together and land them half a second apart (round 2's checks: a 20 s Watchful capture).
	// A net already in the air at him counts as the newest too: two casts started 0.55 s apart (the stagger)
	// both topped before the first landed and put 60 Bind on him within half a second (InAirAtHim, counted
	// up as each swing here is released).
	const bool bOnGroundNow = Pawn && Rc && Pawn->IsGrounded() && !Pawn->IsSwimming();
	const bool bGroundLockedByAge = bOnGroundNow && Rc->GetModel().YoungestAge() < Owner->GetTuning().GroundChainLockS;
	int32 InAirAtHim = Owner->GetProjectiles().CountInFlightAtDragon();
	// The mercy window (Tuning::MercyS after any shed) and HoldThrows hold a swing already under way at the
	// top too: Check only gates the START of a swing, and a net released half a second into the window
	// landed on a dragon still shaking the last one off.
	const bool bMercyHold = Now - Scheduler.GetLastShed() < Owner->GetTuning().MercyS || Now < HoldUntil;

	// Wind-ups, follow-throughs, horn calls, and the rack. Recounted every frame so a man knocked out of
	// his swing frees his place under the cap at once.
	WindingUp = 0;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		if (P.Camp != Camp) continue;
		if (P.ThrowT > 0.f) { P.ThrowT += Dt; if (P.ThrowT > 30.f) P.ThrowT = 0.f; }
		// (HornT is counted down by the brain, every person every frame: counting it here as well halved
		// every call while an encounter ran.)
		if (P.WindUp > 0.f)
		{
			const bool bOk = bThrowStage && Pawn && !bStruggle && !bCaptive && !bFull && P.IsStanding() && !P.bInside
				&& P.Mind.St != EHuntState::Staggered && P.Mind.St != EHuntState::Fleeing;
			if (!bOk) { P.WindUp = 0.f; continue; }
			const EHuntGear G = GearOf(P);
			// Held at the top of the swing (not lowered: the tell stays up) until the lock and the mercy are past.
			const bool bGroundLocked = bOnGroundNow && (bGroundLockedByAge || InAirAtHim > 0);
			if ((bGroundLocked || bMercyHold) && P.WindUp + Dt >= WindUpFor(*Owner, G)) { ++WindingUp; continue; }
			P.WindUp += Dt;
			if (P.WindUp >= WindUpFor(*Owner, G)) { Release(i, G); ++InAirAtHim; }
			else ++WindingUp;
		}
		if (P.Duty == EHuntDuty::Rearm && AnyRack && P.IsStanding()
			&& FVector::Dist2D(P.PosM, AnyRack->GetReactorPosM()) <= AnyRack->GetReactorRadiusM() + RackReachM)
		{
			if (i == RearmPerson ? AnyRack->TakeScattered() : AnyRack->Take())
			{
				if (P.Role == EHuntRole::NetThrower) ++P.HandNets;
				else ++P.ThrowNets;
				P.Act = EHuntAct::Stoop;
			}
			if (i == RearmPerson) RearmPerson = INDEX_NONE;
			P.Duty = EHuntDuty::Hold;   // the next evaluation sends him back out (or to hold, if the rack was bare)
		}
	}

	if (!bThrowStage || !Pawn) { LastRefusal = Dir::Refusal::NotPinStage; return; }

	const int32 InFlight = Owner->GetProjectiles().CountInFlightAtDragon() + WindingUp;
	const double Youngest = Rc ? Rc->GetModel().YoungestAge() : 99.0;
	const bool bOnGround = Pawn->IsGrounded() && !Pawn->IsSwimming();
	LastRefusal = Scheduler.Check(Now, InFlight, Youngest, bStruggle, bCaptive, Rc ? (double)Rc->GetBind() : 0.0,
		Rc && Rc->IsCaptureClockRunning(), bOnGround);
	if (LastRefusal != Dir::Refusal::None) return;
	if (Now < HoldUntil) { LastRefusal = Dir::Refusal::Mercy; return; }
	// The ring forms before the first net flies, unless he is trying to get away (priority throw).
	if (!bPriorityThrow && Thrown == 0 && WindingUp == 0 && Stage == EHuntStage::Pin && StageT < PinSettleS) return;
	// The first net waits for the horn calls to end (the lag is still forming up to them) and then the
	// difficulty's beat (Gentle 2 s, Watchful 1 s, Relentless none): playtest round 2 had the first hit
	// 5.3-6.2 s after "Sighted" on every difficulty.
	if (!bPriorityThrow && Thrown == 0 && WindingUp == 0)
	{
		if (Owner->GetHornBusyS() > 0.f) { FirstNetAt = -1.0; return; }
		if (FirstNetAt < 0.0) FirstNetAt = Now + Owner->GetTuning().FirstNetDelayS;
		if (Now < FirstNetAt) return;
	}

	int32 Who = INDEX_NONE;
	EHuntGear Gear = EHuntGear::HandNet;
	if (!PickThrower(EHuntGear::HandNet, Who))
	{
		if (!PickThrower(EHuntGear::ThrowNet, Who)) return;
		Gear = EHuntGear::ThrowNet;
	}
	FHuntPerson& P = People[Who];
	// The tell starts: the swing round the head (pose, whirr, the HUD's eye with its line).
	P.WindUp = KINDA_SMALL_NUMBER;
	P.Act = Gear == EHuntGear::HandNet ? EHuntAct::WindUp : EHuntAct::Cast;
	++WindingUp;
	Scheduler.NoteThrow(Now);
	LastThrowAt = Now;
	bPriorityThrow = false;
	// Every net has its sound tell from the first moment of the wind-up: the whirr of the pole, or the
	// throw-net shaken out with its sinkers knocking (it comes from behind him: the ear has to carry it).
	if (Gear == EHuntGear::HandNet) DragonHuntSfx::NetWhirr(Owner.Get(), (P.PosM + FVector(0.0, 0.0, 2.2)) * M);
	else DragonHuntSfx::NetCast(Owner.Get(), (P.PosM + FVector(0.0, 0.0, 1.4)) * M);
}

bool UDragonHuntEncounter::PickThrower(EHuntGear Gear, int32& OutPerson) const
{
	OutPerson = INDEX_NONE;
	const ADragonPawn* Pawn = Owner ? Owner->GetPawn() : nullptr;
	if (!Pawn) return false;
	const FVector Target = DragonTarget(*Owner, Pawn);
	const FVector DragonM = Pawn->GetPosM();
	const double Speed = Pawn->GetVelocityM().Size();
	const bool bSwim = Pawn->IsSwimming();
	const bool bGround = Pawn->IsGrounded() && !bSwim;
	const double Agl = Pawn->GetAGL();
	const double Facing = FacingRad(Pawn);
	const FVector FacingDir(FMath::Cos(Facing), FMath::Sin(Facing), 0.0);
	const UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	// "Busy": biting a line or heaving in the struggle, his eyes are on the net, not the men.
	const bool bBusy = Rc && (Rc->IsStruggling() || Rc->GetStruggleView().bBiting);
	const float Range = RangeFor(*Owner, Gear);
	const float CoolS = (float)Owner->GetTuning().OwnCooldownS / FMath::Max(0.25f, TuneOf(*Owner, TEXT("RateMul"), 1.f));
	// Netted and down, he is not hard to find: a man who knows where he is (aware) and has any line to him
	// throws, without first having to "see" a still, netted shape again (the pace is the chain-lock's).
	const bool bBoundDown = bGround && Rc && Rc->GetBind() >= 20.f;

	double BestVis = -1.0;
	const TArray<FHuntPerson>& People = Owner->GetPeople();
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.Camp != Camp || P.bInside || !P.IsStanding() || P.WindUp > 0.f) continue;
		if (P.Mind.St == EHuntState::Staggered || P.Mind.St == EHuntState::Fleeing || P.Mind.St == EHuntState::Regroup) continue;
		if (Gear == EHuntGear::HandNet)
		{
			if (P.Role != EHuntRole::NetThrower || P.HandNets <= 0) continue;
		}
		else if ((P.Role != EHuntRole::ThrowNetter && P.Role != EHuntRole::LagLeader) || P.ThrowNets <= 0) continue;
		// Only a man who has him throws; on a take-off attempt anyone who can see him at all goes.
		const bool bKnows = bBoundDown && P.Mind.Aware >= 1.0;
		if (!bPriorityThrow && P.Mind.St != EHuntState::Alert && !bKnows) continue;
		if (!bPriorityThrow && P.ThrowT > 0.f && P.ThrowT < CoolS) continue;
		if (P.Vis <= ((bPriorityThrow || bKnows) ? 0.0 : DH::Perception::SeesThreshold)) continue;

		const double D = FVector::Dist(P.ChestM(), Target);
		if (Gear == EHuntGear::HandNet)
		{
			// The window is the Core's (55 m, < 60 m/s); a playtest range scales the distance into it.
			if (!Dir::HandNetWindow(D * 55.0 / Range, Speed)) continue;
			// And he can actually reach him: a dragon running away faster than a flung net is not thrown
			// at (round 2: throws with a 40-60 s "time to impact" fell 40 m short and were counted as tries).
			DH::Rng Probe(1u);
			double ProbeTti = 99.0;
			Dir::LeadThrow(DragonBridge::ToVec3(P.ChestM() + FVector(0.0, 0.0, 0.8)), FDragonHuntProjectiles::HandNetSpeed, DragonBridge::ToVec3(Target),
				DragonBridge::ToVec3(Pawn->GetVelocityM()), 1.0, Probe, ProbeTti);
			if (ProbeTti > 3.0) continue;
		}
		else
		{
			if (!Dir::ThrowNetWindow(D * 14.0 / Range, bGround, bSwim, Agl)) continue;
			// The netter casts when the dragon's head is turned from him (> 70 deg), or he is busy.
			FVector Rel = P.PosM - DragonM;
			Rel.Z = 0.0;
			const FVector RelN = Rel.GetSafeNormal2D();
			if (!bPriorityThrow && !bBusy && FVector::DotProduct(FacingDir, RelN) > HeadTurnedCos) continue;
		}
		if (P.Vis > BestVis)
		{
			BestVis = P.Vis;
			OutPerson = i;
		}
	}
	return OutPerson != INDEX_NONE;
}

void UDragonHuntEncounter::Release(int32 Person, EHuntGear Gear)
{
	TArray<FHuntPerson>& People = Owner->GetPeopleMutable();
	if (!People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	P.WindUp = 0.f;
	ADragonPawn* Pawn = Owner->GetPawn();
	if (!Pawn) return;

	// From his right hand (the pole's fork); with no actor bound (tier C), from where it would be.
	FVector From;
	const ADragonPerson* Actor = Owner->GetActorFor(Person);
	if (!Actor || !Actor->GetJointM(EPersonJoint::HandR, From)) From = P.ChestM() + FVector(0.0, 0.0, 0.8);

	const FHuntDragonGeometry& G = Owner->GetGeometry();
	FVector Target = DragonTarget(*Owner, Pawn);
	if (Gear == EHuntGear::ThrowNet) Target.Z += 1.0;   // cast to come down over his back, not into his chest
	const FVector TVel = G.bValid ? G.VelM : Pawn->GetVelocityM();
	const double D = FVector::Dist(From, Target);
	// The thrower's OWN vis (SYS_Hunters §3.2 fix): a man who barely sees him throws wide.
	const double Acc = Dir::Accuracy(P.Vis, D, RangeFor(*Owner, Gear), TVel.Size() / 335.0, Owner->GetTuning().AimMul);
	DH::Rng Rr(P.Seed * 977u + (uint32)Thrown * 7919u + 13u);
	double Tti = 0.0;
	const double Speed = Gear == EHuntGear::HandNet ? FDragonHuntProjectiles::HandNetSpeed : FDragonHuntProjectiles::ThrowNetSpeed;
	const FVector Vel = DragonBridge::ToFVector(Dir::LeadThrow(DragonBridge::ToVec3(From), Speed, DragonBridge::ToVec3(Target), DragonBridge::ToVec3(TVel), Acc, Rr, Tti));

	const int32 Id = Owner->GetProjectiles().Launch(Gear, From, Vel, (float)Tti, Person, true);
	if (Id == INDEX_NONE)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] net pool full: %s keeps his net"), *P.Id.ToString());
		return;
	}
	if (Gear == EHuntGear::HandNet) P.HandNets = FMath::Max(0, P.HandNets - 1);
	else P.ThrowNets = FMath::Max(0, P.ThrowNets - 1);
	P.ThrowT = KINDA_SMALL_NUMBER;
	P.Act = Gear == EHuntGear::HandNet ? EHuntAct::Throw : EHuntAct::Cast;
	++Thrown;
	DragonHuntSfx::NetWhoosh(Owner.Get(), From * M);
	if (Gear == EHuntGear::ThrowNet) DragonHuntSfx::Grunt(Owner.Get(), (P.PosM + FVector(0.0, 0.0, 1.6)) * M);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] throw %s by %s d=%.0f acc=%.2f tti=%.1f"),
		Gear == EHuntGear::HandNet ? TEXT("handnet") : TEXT("thrownet"), *P.Id.ToString(), D, Acc, Tti);
}

// ---------------------------------------------------------------------------------------------
// Notes from the dragon side
// ---------------------------------------------------------------------------------------------

void UDragonHuntEncounter::NoteTakeOffAttempt()
{
	if (bActive) bPriorityThrow = true;
}

void UDragonHuntEncounter::NoteShed()
{
	// The mercy window (2 s at Watchful): no new net while he is shaking the last one off.
	Scheduler.NoteShed(Now);
}

void UDragonHuntEncounter::NoteThrewOff()
{
	if (!bActive) return;
	Scheduler.NoteShed(Now);
	for (FHuntPerson& P : Owner->GetPeopleMutable())
		if (P.Camp == Camp) P.WindUp = 0.f;
	WindingUp = 0;
	Stage = EHuntStage::Close;
	StageT = 0.f;
	PendingT = 0.0;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] threw off: stage close"));
	AssignDuties();
}

void UDragonHuntEncounter::NoteCaptured()
{
	if (!bActive) return;
	// The subsystem logs "[Hunt] capture"; the end line below records the encounter's tally.
	End();
}

FString UDragonHuntEncounter::Describe() const
{
	int32 N[(int32)EHuntDuty::Count] = {};
	for (const FHuntDutyAssign& A : Duties) ++N[(int32)A.Duty];
	FString Out = FString::Printf(TEXT("stage=%s t=%.1f duties="), *Lower(DH::StageName(Stage)), StageT);
	struct FLetter { EHuntDuty D; const TCHAR* L; };
	static const FLetter Letters[] = {
		{ EHuntDuty::Ring, TEXT("R") }, { EHuntDuty::Approach, TEXT("A") }, { EHuntDuty::Hold, TEXT("H") },
		{ EHuntDuty::Watch, TEXT("W") }, { EHuntDuty::Horn, TEXT("O") }, { EHuntDuty::Rearm, TEXT("E") } };
	bool bAny = false;
	for (const FLetter& L : Letters)
	{
		if (N[(int32)L.D] == 0) continue;
		Out += FString::Printf(TEXT("%s%s%d"), bAny ? TEXT(" ") : TEXT(""), L.L, N[(int32)L.D]);
		bAny = true;
	}
	if (!bAny) Out += TEXT("-");
	Out += FString::Printf(TEXT(" thrown=%d hits=%d wind=%d refused=%s"), Thrown, Hits, WindingUp, RefusalName(LastRefusal));
	return Out;
}
