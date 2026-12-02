#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonLightSubsystem.h"
#include "DragonPawn.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonHuntSafety.h"

// How people move (IMPL_M2 §5.7; SYS_Hunters §9.5: no navmesh, no CMC). Feet follow the CPU
// heightfield; local steering tries the straight way first, then 8 headings scored by the goal and
// refusing steep ground, ledges (web walkToward: a 2.2 m drop within 2.5 m), deep water and structure
// footprints, with a soft separation of 1.2 m. Routine walks follow the camp's spot links (BFS).
// Knock-backs are applied here, always through DragonCore::Hunt::Safety (S2).

namespace
{
	namespace HuntB = DragonCore::Hunt::Brain;
	namespace HuntS = DragonCore::Hunt::Safety;

	constexpr double HuntMove_MaxRise = 0.7;     // rise over run across the next metre
	constexpr double HuntMove_SeparationM = 1.2;
	constexpr float HuntMove_RunMS = 4.5f;
	constexpr float HuntMove_ShoveS = 0.4f;      // a shove slides, it does not teleport
	constexpr float HuntMove_CartClearM = 3.f;   // nobody within this of the cart's tip box while it rocks (S3)

	/** Movement interval by tier (§5.1): A every frame (>= 30 Hz), B 15 Hz, C and D 2 Hz. */
	float HuntMove_Interval(uint8 Tier) { return Tier == 0 ? 0.f : Tier == 1 ? 1.f / 15.f : 0.5f; }

	FVector HuntMove_Rotate2D(const FVector& D, double A)
	{
		const double C = FMath::Cos(A), S = FMath::Sin(A);
		return FVector(D.X * C - D.Y * S, D.X * S + D.Y * C, 0.0);
	}

	bool HuntMove_IsCaptivityDuty(EHuntDuty D) { return D == EHuntDuty::Haul || D == EHuntDuty::Escort || D == EHuntDuty::Guard; }

	/** Inside a rocking cart's tip box grown by ClearM (S3); OutAway: straight out from its centre. */
	bool HuntMove_InCartDanger(const TArray<TWeakObjectPtr<ADragonHuntStructure>>& Structures, const FVector& PosM, FVector* OutAway)
	{
		for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
		{
			const ADragonCageCart* Cart = Cast<ADragonCageCart>(S.Get());
			if (!Cart || (Cart->GetPhase() != ECartPhase::Rocking && Cart->GetPhase() != ECartPhase::Tipping)) continue;
			FVector C; FVector2D Half; float Yaw = 0.f;
			Cart->GetTipBox(C, Half, Yaw);
			const FVector L = HuntMove_Rotate2D(PosM - C, -Yaw);
			if (FMath::Abs(L.X) < Half.X + HuntMove_CartClearM && FMath::Abs(L.Y) < Half.Y + HuntMove_CartClearM)
			{
				if (OutAway)
				{
					const FVector A = (PosM - C).GetSafeNormal2D();
					*OutAway = A.IsNearlyZero() ? HuntMove_Rotate2D(FVector(0, 1, 0), Yaw) : A;
				}
				return true;
			}
		}
		return false;
	}
}

void UDragonHuntSubsystem::TickMovement(float Dt)
{
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPersonRt& T = Rt[i];
		if (T.Script != EHuntScript::None)
		{
			// people_* shots: held as staged, or walked straight at a fixed speed (IMPL_People2 §8.1)
			FHuntPerson& P = People[i];
			if (T.Script == EHuntScript::Walk && T.ScriptSpeed > 0.f)
			{
				const FVector At = T.ScriptFromM + T.ScriptDirM * (T.ScriptSpeed * (Clock - T.ScriptT0));
				P.PosM = FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y));
				P.VelM = T.ScriptDirM * T.ScriptSpeed;
				P.Speed = T.ScriptSpeed;
				P.bMoving = true;
				P.YawRad = P.HeadYawRad = FMath::Atan2((float)T.ScriptDirM.Y, (float)T.ScriptDirM.X);
				P.Act = T.ScriptSpeed > 2.5f ? EHuntAct::Run : EHuntAct::Walk;
			}
			continue;
		}
		T.MoveAcc += Dt;
		if (T.MoveAcc < HuntMove_Interval(People[i].Tier)) continue;
		// Far tiers step at 2 Hz with the time they are owed: they keep walking off-screen, no teleports.
		const float Step = FMath::Min(T.MoveAcc, 0.6f);
		T.MoveAcc = 0.f;
		MovePerson(i, Step);
	}
}

void UDragonHuntSubsystem::MovePerson(int32 Person, float Dt)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	P.bMoving = false;
	P.VelM = FVector::ZeroVector;

	if (T.ShoveT >= 0.f)
	{
		// A safe shove sliding to its end (the line was checked whole by IsSafeShove).
		T.ShoveT += Dt;
		const float A = FMath::Clamp(T.ShoveT / HuntMove_ShoveS, 0.f, 1.f);
		const float E = 1.f - FMath::Square(1.f - A);
		P.PosM = FMath::Lerp(T.ShoveFrom, T.ShoveTo, E);
		P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
		if (A >= 1.f) T.ShoveT = -1.f;
		return;
	}
	if (P.bInside) { P.Act = EHuntAct::Sleep; return; }

	switch (P.Mind.St)
	{
	case EHuntState::Knocked:
	case EHuntState::Sprawled:
		P.Act = EHuntAct::Lying;
		P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
		return;
	case EHuntState::GettingUp:
		P.Act = EHuntAct::GetUp;
		return;
	case EHuntState::Staggered:
		P.Act = EHuntAct::Stagger;
		return;
	default:
		break;
	}

	// The encounter's own poses (the wind-up, the horn, the throw's follow-through) hold their ground;
	// he only turns to keep the dragon in front of him.
	const bool bWinding = P.WindUp > 0.f;
	const bool bBlowing = P.HornT > 0.f && P.Act == EHuntAct::HornBlow;
	bool bThrowing = false;
	if (P.Act == EHuntAct::Throw || P.Act == EHuntAct::Cast)
	{
		P.ThrowT += Dt;
		bThrowing = P.ThrowT < 0.5f;
	}
	if (bWinding || bBlowing || bThrowing)
	{
		if (PawnRef.IsValid()) T.WantYaw = FMath::Atan2(Sample.PosM.Y - P.PosM.Y, Sample.PosM.X - P.PosM.X);
		FaceAndSit(Person, Dt);
		return;
	}

	// S3: nobody stands by a rocking cart; whoever is in its reach steps well clear first.
	FVector Away;
	if (P.Mind.St != EHuntState::Calm || P.Duty != EHuntDuty::None)
		if (HuntMove_InCartDanger(Structures, P.PosM, &Away))
		{
			WalkToward(P, P.PosM + Away * 6.0, Dt, HuntMove_RunMS);
			P.Act = EHuntAct::Run;
			FaceAndSit(Person, Dt);
			return;
		}

	switch (P.Mind.St)
	{
	case EHuntState::Duty:
		DoDuty(Person, Dt);
		break;
	case EHuntState::Fleeing:
		P.Mind.StateT += Dt;
		P.Act = EHuntAct::Run;
		if (!WalkToward(P, T.FleeTo, Dt, HuntMove_RunMS * (float)Tune.PursuitMul) || P.Mind.StateT > 20.0)
		{
			P.Mind.St = EHuntState::Regroup;
			P.Mind.StateT = 0.0;
		}
		break;
	case EHuntState::Regroup:
	{
		// Back toward the lag-leader if he is standing, else the camp's centre.
		P.Mind.StateT += Dt;
		FVector To = Def.Camps.IsValidIndex(P.Camp) ? Def.Camps[P.Camp].CentreM : P.PosM;
		for (const FHuntPerson& O : People)
			if (O.Camp == P.Camp && O.Role == EHuntRole::LagLeader && O.IsStanding() && &O != &P) { To = O.PosM; break; }
		P.Act = EHuntAct::Walk;
		if (!WalkToward(P, To, Dt, P.Speed * 1.2f) || FVector::Dist2D(P.PosM, To) < 6.0 || P.Mind.StateT > 60.0)
		{
			P.Mind.St = EHuntState::Calm;
			P.Mind.StateT = 0.0;
			P.Mind.Morale = FMath::Max(P.Mind.Morale, 0.1);
			T.NumSteps = 0;
		}
		break;
	}
	case EHuntState::Calm:
		if (P.Duty != EHuntDuty::None && !HuntMove_IsCaptivityDuty(P.Duty)) P.Duty = EHuntDuty::None;
		LiveRoutine(Person, Dt);
		break;
	default:
	{
		// Roused: stop everything and look (web live(roused)); the encounter's duty if he has one.
		if (T.NumSteps > 0 || P.SpotTaken != INDEX_NONE)
		{
			ReleaseSpot(P);
			T.NumSteps = 0;
			P.Path.Reset();
		}
		if (P.Duty != EHuntDuty::None) DoDuty(Person, Dt);
		else if (P.Mind.St == EHuntState::Investigate)
		{
			// Walk (x1.2) to where it WAS; there, or blocked, he has arrived (web walkToward).
			P.Act = EHuntAct::Roused;
			const FVector Poi = DragonBridge::ToFVector(P.Mind.Poi);
			P.Mind.bArrived = !WalkToward(P, FVector(Poi.X, Poi.Y, P.PosM.Z), Dt, P.Speed * 1.2f);
			if (P.bMoving) P.Act = EHuntAct::Walk;
		}
		else if (P.Mind.St == EHuntState::Search)
		{
			// Turns this way and that (web).
			P.Act = EHuntAct::Roused;
			T.WantYaw = (float)(P.Mind.SearchYaw + FMath::Sin(P.Mind.StateT * 1.25 + P.Phase) * 1.5);
		}
		else
		{
			const bool bPoint = P.Mind.St == EHuntState::Alert && T.bSees && (P.Role == EHuntRole::Watch || P.Role == EHuntRole::LagLeader);
			P.Act = bPoint ? EHuntAct::Point : EHuntAct::Roused;
		}
		break;
	}
	}
	FaceAndSit(Person, Dt);
}

void UDragonHuntSubsystem::FaceAndSit(int32 Person, float Dt)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	double Want = T.WantYaw;
	// Suspicious or alert and standing: he looks at it (at him while he can see him, else where it
	// was) (web). Running to a duty he looks where he is going.
	if (!P.bMoving && (P.Mind.St == EHuntState::Suspicious || P.Mind.St == EHuntState::Alert))
	{
		const DragonCore::Vec3 Look = (P.Mind.St == EHuntState::Alert && T.bSees) ? Sample.PosM : P.Mind.Poi;
		if (P.Mind.bHasPoi || T.bSees) Want = FMath::Atan2(Look.Y - P.PosM.Y, Look.X - P.PosM.X);
	}
	const double Dy = DragonCore::Hunt::WrapAngle(Want - P.YawRad);
	P.YawRad = (float)DragonCore::Hunt::WrapAngle(P.YawRad + Dy * FMath::Min(1.0, Dt * HuntB::TurnRate(P.Mind)));
	// Calm and still, his head wanders a little; otherwise it follows the body. A sentry sweeps his
	// quarter (+-1.1 rad); a man at work looks up and round every 10-20 s for 1.5 s (+-1.5 rad): every
	// approach has someone's eyes on it some of the time.
	const bool bCalmStill = !P.bMoving && P.Mind.St == EHuntState::Calm;
	float HeadOff = 0.f;
	if (bCalmStill && P.Act == EHuntAct::Guard)
		HeadOff = FMath::Sin((float)Clock * 0.45f + P.Phase) * 1.1f;
	else if (bCalmStill && P.Act != EHuntAct::Sleep)
	{
		HeadOff = FMath::Sin((float)Clock * 0.3f + P.Phase) * 0.35f;
		if ((float)Clock >= T.LookNextT)
		{
			DragonCore::Hunt::Rng Rr(P.Seed * 69069u + (uint32)(Clock * 4.0));
			T.GlanceYaw = (float)Rr.Range(0.9, 1.5) * (Rr.U() < 0.5 ? -1.f : 1.f);
			T.GlanceEndT = (float)Clock + 1.5f;
			T.LookNextT = (float)Clock + (float)Rr.Range(10.0, 20.0);
		}
		if ((float)Clock < T.GlanceEndT)
		{
			// Ease in and out over a quarter second each side so it reads as a look, not a twitch.
			const float In = FMath::Clamp((T.GlanceEndT - (float)Clock) / 0.25f, 0.f, 1.f) * FMath::Clamp((1.5f - (T.GlanceEndT - (float)Clock)) / 0.25f, 0.f, 1.f);
			HeadOff = FMath::Lerp(HeadOff, T.GlanceYaw, In);
		}
	}
	P.HeadYawRad = P.YawRad + HeadOff;
	const bool bSitting = !P.bMoving && (P.Act == EHuntAct::Eat || P.Act == EHuntAct::Sit);
	P.Sit += ((bSitting ? 1.f : 0.f) - P.Sit) * FMath::Min(1.f, Dt * 3.f);
}

void UDragonHuntSubsystem::LiveRoutine(int32 Person, float Dt)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	const float H = HoursNow();
	const bool bNight = H >= 22.f || H < 5.5f;
	// The day-meal (dagverðr) is late morning, 10:45-12:00 (it was the web's 12:00, so at 11:00 nobody sat
	// at the fire: playtest round 1); the evening meal from 18:30.
	const bool bMeal = (H >= 6.f && H < 7.2f) || (H >= 10.75f && H < 12.f) || (H >= 18.5f && H < 22.f);
	const uint8 Part = bNight ? ((H >= 22.f || H < 1.f) ? 3 : 2) : (bMeal ? 1 : 0);

	// The bell (supper, or bed): whatever he was doing can wait (web).
	if (T.NumSteps > 0 && T.PlanPart != Part) { T.NumSteps = 0; ReleaseSpot(P); P.Path.Reset(); }
	if (T.NumSteps == 0)
	{
		PlanRoutine(P);
		if (T.NumSteps == 0) { P.Act = EHuntAct::Sit; return; }
		RouteTo(Person, T.Steps[0].ToM, T.Steps[0].Spot);
		P.StepT = 0.f;
	}
	FHuntStep& S = T.Steps[0];
	if (P.Path.Num() > 0)
	{
		P.Act = S.bCarry ? EHuntAct::Haul : EHuntAct::Walk;
		if (!WalkPath(P, Dt, P.Speed, S.NearM)) return;
	}

	// There. Do the thing.
	P.Act = S.Act;
	P.StepT += Dt;
	P.bGroundSeat = S.bGroundSeat;
	if (S.Act == EHuntAct::Sleep)
	{
		P.bInside = true;
		T.WakeIn = -1.f;
		T.NumSteps = 0;
		return;
	}
	if (S.Face != INDEX_NONE && People.IsValidIndex(S.Face))
		T.WantYaw = FMath::Atan2(People[S.Face].PosM.Y - P.PosM.Y, People[S.Face].PosM.X - P.PosM.X);
	else if (S.bLook) T.WantYaw = FMath::Atan2(S.LookM.Y - P.PosM.Y, S.LookM.X - P.PosM.X);
	else if (S.bYaw)
	{
		T.WantYaw = S.YawRad;
		// A sentry does not stare at one spot: he steps his watch round the four quarters every 8-12 s
		// (a camp watched one way only was blind to the other: playtest round 1); his head sweeps the
		// quarter (FaceAndSit).
		if (S.Act == EHuntAct::Guard)
		{
			if ((float)Clock >= T.LookNextT)
			{
				DragonCore::Hunt::Rng Rr(P.Seed * 40503u + (uint32)(Clock * 4.0));
				T.WatchHeading = (T.WatchHeading + 1) % 4;
				T.LookNextT = (float)Clock + (float)Rr.Range(8.0, 12.0);
			}
			T.WantYaw += T.WatchHeading * UE_HALF_PI;
		}
	}

	// Time up (or, for a meal, the meal is over) and on to the next thing.
	const bool bOwl = Def.Camps.IsValidIndex(P.Camp) && Def.Camps[P.Camp].People.IsValidIndex(P.DefIndex) && Def.Camps[P.Camp].People[P.DefIndex].bOwl;
	const bool bMealOver = S.Act == EHuntAct::Eat && !bMeal && !(bOwl && bNight) && P.StepT > 10.f;
	if (P.StepT > S.DurS || bMealOver)
	{
		for (int32 k = 0; k + 1 < T.NumSteps; ++k) T.Steps[k] = T.Steps[k + 1];
		--T.NumSteps;
		if (T.NumSteps > 0)
		{
			RouteTo(Person, T.Steps[0].ToM, T.Steps[0].Spot);
			P.StepT = 0.f;
		}
		else ReleaseSpot(P);
	}
}

void UDragonHuntSubsystem::DoDuty(int32 Person, float Dt)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	const FVector DragonM = DragonBridge::ToFVector(Sample.PosM);
	const bool bDragon = PawnRef.IsValid();
	const double DistT = FVector::Dist2D(P.PosM, P.DutyTargetM);
	auto FaceDragon = [&]() { if (bDragon) T.WantYaw = FMath::Atan2(DragonM.Y - P.PosM.Y, DragonM.X - P.PosM.X); };

	switch (P.Duty)
	{
	case EHuntDuty::Haul:
	case EHuntDuty::Escort:
	case EHuntDuty::Guard:
	{
		// Captivity: keep the slot by the cart (the cart moves at 1.3 m/s; they catch up at a trot).
		const float Speed = DistT > 3.0 ? 2.6f : 1.4f;
		const bool bMoving = WalkToward(P, P.DutyTargetM, Dt, Speed);
		if (P.Duty == EHuntDuty::Haul) P.Act = EHuntAct::CartHaul;
		else if (P.Duty == EHuntDuty::Guard) P.Act = bMoving ? EHuntAct::Walk : EHuntAct::Guard;
		else P.Act = bMoving ? EHuntAct::Walk : EHuntAct::Guard;
		break;
	}
	case EHuntDuty::Horn:
	case EHuntDuty::Watch:
	{
		const bool bMoving = WalkToward(P, P.DutyTargetM, Dt, DistT > 6.0 ? HuntMove_RunMS : P.Speed);
		if (!bMoving) FaceDragon();
		P.Act = bMoving ? (DistT > 6.0 ? EHuntAct::Run : EHuntAct::Walk) : (P.Duty == EHuntDuty::Watch && T.bSees ? EHuntAct::Point : EHuntAct::Roused);
		break;
	}
	default:
	{
		// Ring, Approach, Hold, Rearm: run to it when far, walk the last of it, then face him.
		const float Run = HuntMove_RunMS * (float)Tune.PursuitMul;
		// Closing on a bound dragon (Bind, Secure) they run all the way in: the capture waits on them.
		const EHuntStage Stg = GetStage();
		const bool bHurry = (Stg == EHuntStage::Bind || Stg == EHuntStage::Secure) && DistT > 2.0;
		const float Speed = (DistT > 8.0 || bHurry) ? Run : P.Speed * 1.2f * (float)Tune.PursuitMul;
		const bool bMoving = WalkToward(P, P.DutyTargetM, Dt, Speed);
		if (bMoving) P.Act = Speed > 3.f ? EHuntAct::Run : EHuntAct::Walk;
		else
		{
			FaceDragon();
			// In the last struggle the lag braces round him (SYS_Hunters §7.2).
			const bool bSecure = GetStage() == EHuntStage::Secure && bDragon && FVector::Dist(P.PosM, DragonM) < 25.0;
			P.Act = bSecure ? EHuntAct::Brace : EHuntAct::Roused;
		}
		// Re-arming at the rack: one throw-net from its stock (6 a day).
		if (P.Duty == EHuntDuty::Rearm && !bMoving && P.ThrowNets == 0 && DistT < 3.0)
			for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
				if (ADragonNetRack* Rack = Cast<ADragonNetRack>(S.Get()))
					if (Rack->GetCamp() == P.Camp && FVector::Dist2D(Rack->GetDef().PosM, P.PosM) < Rack->GetDef().RadiusM + 3.f && Rack->Take())
					{
						P.ThrowNets = 1;
						P.Act = EHuntAct::Stoop;
						break;
					}
		break;
	}
	}
}

// --- walking -------------------------------------------------------------------------------------

bool UDragonHuntSubsystem::WalkToward(FHuntPerson& P, const FVector& TargetM, float Dt, float Speed)
{
	FHuntPersonRt& T = Rt[(int32)(&P - People.GetData())];
	const FVector To(TargetM.X - P.PosM.X, TargetM.Y - P.PosM.Y, 0.0);
	const double Dl = To.Size2D();
	if (Dl < 1.0) return false;                   // there
	T.WantYaw = FMath::Atan2(To.Y, To.X);
	const FVector Dir = Steer(P, To);
	if (Dir.IsNearlyZero())
	{
		// The ground ahead is a drop, a wall or deep water every way that helps: he stops at the lip.
		T.StuckT += Dt;
		return false;
	}
	T.StuckT = 0.f;
	const double Forest = Terrain.ForestAt(P.PosM.X, P.PosM.Y);
	const double Step = FMath::Min(Dl, (double)Speed * (1.0 - 0.4 * Forest) * Dt);
	P.PosM += Dir * Step;
	P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
	P.VelM = Dir * (Step / FMath::Max(1e-3f, Dt));
	T.WantYaw = FMath::Atan2(Dir.Y, Dir.X);
	P.bMoving = true;
	return true;
}

bool UDragonHuntSubsystem::WalkPath(FHuntPerson& P, float Dt, float Speed, float NearM)
{
	FHuntPersonRt& T = Rt[(int32)(&P - People.GetData())];
	if (P.Path.Num() == 0) return true;
	const FVector Target = P.Path[0];
	const double Dl = FVector::Dist2D(P.PosM, Target);
	const float Near = P.Path.Num() == 1 ? FMath::Max(0.3f, NearM) : 1.2f;
	if (Dl < Near)
	{
		P.Path.RemoveAt(0);
		return P.Path.Num() == 0;
	}
	if (!WalkToward(P, Target, Dt, Speed))
	{
		// Blocked for 3 s: give up on this waypoint and go for the next (or stop here).
		if (T.StuckT > 3.f) { T.StuckT = 0.f; P.Path.RemoveAt(0); }
		return P.Path.Num() == 0;
	}
	return false;
}

FVector UDragonHuntSubsystem::Steer(const FHuntPerson& P, const FVector& Want) const
{
	// Want is the offset to where he is going (m): its direction is the goal, and its end tells which
	// structure footprint holds the goal (walking into the lean-to to his bed is allowed).
	const FVector W(Want.X, Want.Y, 0.0);
	const double Len = W.Size();
	if (Len < 1e-3) return FVector::ZeroVector;
	const FVector Dir = W / Len;
	const FVector GoalM = P.PosM + W;
	const bool bWade = P.Mind.St == EHuntState::Duty && HuntMove_IsCaptivityDuty(P.Duty);   // the haulers ford with the cart
	const double H0 = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
	const double Depth0 = bWade ? 0.0 : Terrain.DepthAt(P.PosM.X, P.PosM.Y);
	const int32 Self = (int32)(&P - People.GetData());
	const bool bInDanger = HuntMove_InCartDanger(Structures, P.PosM, nullptr);

	auto Allowed = [&](const FVector& D) -> bool
	{
		const FVector P1 = P.PosM + D * 1.0;
		const double H1 = Terrain.HeightAt(P1.X, P1.Y);
		if (FMath::Abs(H1 - H0) > HuntMove_MaxRise) return false;                       // a scramble
		const FVector P2 = P.PosM + D * HuntS::LedgeLookM;
		const double H2 = Terrain.HeightAt(P2.X, P2.Y);
		if (H2 < H0 - HuntS::MaxDropM || H2 > H0 + HuntS::MaxDropM) return false;        // a ledge or a wall (web)
		if (!bWade)
		{
			const FVector Pw = P.PosM + D * 1.5;
			const double Dw = Terrain.DepthAt(Pw.X, Pw.Y);
			if (Dw > HuntS::MaxWadeM && Dw >= Depth0) return false;                      // never into deep water
		}
		for (const TWeakObjectPtr<ADragonHuntStructure>& SW : Structures)
		{
			const ADragonHuntStructure* S = SW.Get();
			if (!S) continue;
			const FVector C = S->GetKind() == EHuntStructureKind::CageCart ? S->GetActorLocation() / DragonUnits::M : S->GetDef().PosM;
			const double Foot = S->GetDef().RadiusM + 0.6;
			const double D1 = FVector::Dist2D(P1, C);
			if (D1 < Foot && D1 < FVector::Dist2D(P.PosM, C) && FVector::Dist2D(GoalM, C) > Foot + 0.9) return false;   // into a footprint
		}
		if (!bInDanger && HuntMove_InCartDanger(Structures, P1, nullptr)) return false;  // S3
		return true;
	};
	auto Crowd = [&](const FVector& D) -> int32
	{
		const FVector P1 = P.PosM + D * 1.0;
		int32 N = 0;
		for (int32 k = 0; k < People.Num(); ++k)
		{
			if (k == Self) continue;
			const FHuntPerson& O = People[k];
			if (O.bInside || FMath::Abs(O.PosM.X - P1.X) > HuntMove_SeparationM || FMath::Abs(O.PosM.Y - P1.Y) > HuntMove_SeparationM) continue;
			if (FVector::Dist2D(O.PosM, P1) < HuntMove_SeparationM) ++N;
		}
		return N;
	};

	// The straight way first: in an open camp it is nearly always free.
	if (Allowed(Dir) && Crowd(Dir) == 0) return Dir;
	static const double Angles[] = { 0.0, 0.785, -0.785, 1.571, -1.571, 2.356, -2.356 };
	double Best = -1e9;
	FVector BestDir = FVector::ZeroVector;
	for (const double A : Angles)
	{
		const FVector D = HuntMove_Rotate2D(Dir, A);
		if (!Allowed(D)) continue;
		const double Score = FMath::Cos(A) - 0.6 * Crowd(D);
		if (Score > Best) { Best = Score; BestDir = D; }
	}
	return BestDir;
}

void UDragonHuntSubsystem::RouteTo(int32 Person, const FVector& ToM, int32 ToSpot)
{
	FHuntPerson& P = People[Person];
	P.Path.Reset();
	const int32 C = P.Camp;
	// Close by, or no graph: straight there.
	if (!Links.IsValidIndex(C) || !Def.Camps.IsValidIndex(C) || FVector::Dist2D(P.PosM, ToM) < 10.0) { P.Path.Add(ToM); return; }
	const TArray<FHuntSpot>& Spots = Def.Camps[C].Spots;
	const int32 From = NearestSpot(C, P.PosM);
	const int32 Goal = (Links[C].IsValidIndex(ToSpot) && Links[C][ToSpot].Num() > 0) ? ToSpot : NearestSpot(C, ToM);
	if (From == INDEX_NONE || Goal == INDEX_NONE || From == Goal) { P.Path.Add(ToM); return; }

	// BFS over <= 40 spots; inline arrays, so a re-plan allocates nothing.
	const int32 N = Spots.Num();
	TArray<int32, TInlineAllocator<64>> Prev, Queue;
	Prev.Init(INDEX_NONE, N);
	Queue.Reserve(N);
	Queue.Add(From);
	Prev[From] = From;
	for (int32 q = 0; q < Queue.Num() && Prev[Goal] == INDEX_NONE; ++q)
		for (const int32 Nb : Links[C][Queue[q]])
			if (Prev[Nb] == INDEX_NONE) { Prev[Nb] = Queue[q]; Queue.Add(Nb); }
	if (Prev[Goal] == INDEX_NONE) { P.Path.Add(ToM); return; }

	TArray<int32, TInlineAllocator<64>> Chain;
	for (int32 s = Goal; s != From; s = Prev[s]) Chain.Add(s);
	Chain.Add(From);
	for (int32 k = Chain.Num() - 1; k >= 0; --k)
	{
		const int32 s = Chain[k];
		if (s == Goal && Goal == ToSpot) break;                      // the target itself is added last
		const FVector SpotM = Spots[s].PosM;
		// Skip the start spot when it is underfoot or behind him (he cuts the corner to the next).
		if (s == From && k > 0)
		{
			const FVector NextM = Spots[Chain[k - 1]].PosM;
			if (FVector::Dist2D(P.PosM, SpotM) < 4.0 || FVector::DotProduct((SpotM - P.PosM).GetSafeNormal2D(), (NextM - P.PosM).GetSafeNormal2D()) < 0.0) continue;
		}
		P.Path.Add(SpotM);
	}
	P.Path.Add(ToM);
}

int32 UDragonHuntSubsystem::NearestSpot(int32 Camp, const FVector& PosM) const
{
	if (!Def.Camps.IsValidIndex(Camp) || !Links.IsValidIndex(Camp)) return INDEX_NONE;
	const TArray<FHuntSpot>& Spots = Def.Camps[Camp].Spots;
	int32 Best = INDEX_NONE;
	double BestD = 1e18;
	for (int32 s = 0; s < Spots.Num(); ++s)
	{
		if (!Links[Camp].IsValidIndex(s) || Links[Camp][s].Num() == 0) continue;   // unlinked spots are not on the paths
		const double D = FVector::DistSquared2D(Spots[s].PosM, PosM);
		if (D < BestD) { BestD = D; Best = s; }
	}
	return Best;
}

void UDragonHuntSubsystem::ReleaseSpot(FHuntPerson& P)
{
	const int32 Idx = (int32)(&P - People.GetData());
	if (P.SpotTaken != INDEX_NONE && Def.Camps.IsValidIndex(P.Camp) && Def.Camps[P.Camp].Spots.IsValidIndex(P.SpotTaken))
	{
		FHuntSpot& S = Def.Camps[P.Camp].Spots[P.SpotTaken];
		if (S.Taken == Idx) S.Taken = INDEX_NONE;
	}
	P.SpotTaken = INDEX_NONE;
}

// --- knock-back (S2) -----------------------------------------------------------------------------

void UDragonHuntSubsystem::GatherShoveObstacles(std::vector<DragonCore::Hunt::Safety::Obstacle>& Out) const
{
	// Every structure's footprint where it stands now (the cart moves on its road); hot when burning.
	// A brazier is hot lit or not: the same spark that knocks a man down beside it lights it (Blast
	// dispatches to the structures after the people).
	Out.clear();
	for (const TWeakObjectPtr<ADragonHuntStructure>& W : Structures)
	{
		const ADragonHuntStructure* S = W.Get();
		if (!S) continue;
		HuntS::Obstacle O;
		const FVector At = S->GetActorLocation() / DragonUnits::M;
		O.X = At.X;
		O.Y = At.Y;
		O.RadiusM = S->GetDef().RadiusM;
		O.bHot = S->IsBurning() || S->IsA<ADragonBrazier>();
		Out.push_back(O);
	}
	// And every fire on the ground: the campfires, and a tipped brazier's spilled coals.
	if (const UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this))
		L->ForEachLight([&Out](int32, const FDragonGameLight& G)
		{
			if (!G.bLit || (G.Kind != EDragonLightKind::Campfire && G.Kind != EDragonLightKind::Brazier)) return;
			HuntS::Obstacle O;
			O.X = G.PosM.X;
			O.Y = G.PosM.Y;
			O.RadiusM = G.Kind == EDragonLightKind::Campfire ? 1.0 : 0.6;
			O.bHot = true;
			Out.push_back(O);
		});
}

bool UDragonHuntSubsystem::PlanShove(int32 Person, const FVector& FromM, float ShoveM, bool bLying, FHuntShovePlan& Out) const
{
	if (!People.IsValidIndex(Person)) return false;
	const FHuntPerson& P = People[Person];
	const FVector Away = (P.PosM - FromM).GetSafeNormal2D();
	Out.WantYaw = Away.IsNearlyZero() ? P.YawRad + PI : FMath::Atan2(Away.Y, Away.X);
	// From where he would be standing now (a shove mid-slide starts from the slide's point).
	Out.Start = DragonCore::Vec3(P.PosM.X, P.PosM.Y, Terrain.HeightAt(P.PosM.X, P.PosM.Y));
	static std::vector<HuntS::Obstacle> Obstacles;   // game thread only; keeps its capacity
	GatherShoveObstacles(Obstacles);
	HuntS::ShoveRules Rules;
	Rules.Obstacles = &Obstacles;
	Rules.bLying = bLying;
	Out.Res = HuntS::SafeKnockback(Terrain, Terrain, Out.Start, Out.WantYaw, FMath::Max(0.f, ShoveM), Rules);
	Out.bSafe = Out.Res.DistM <= 0.0 || HuntS::IsSafeShove(Terrain, Terrain, Out.Start, Out.Res.End, Rules);
	return Out.Res.bCanLie;
}

void UDragonHuntSubsystem::CommitShove(int32 Person, const FHuntShovePlan& Plan)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	const HuntS::ShoveResult& Res = Plan.Res;
	P.KnockedYawRad = (float)(Res.DistM > 0.0 ? Res.YawRad : Plan.WantYaw);
	if (Res.DistM <= 0.0) return;   // no safe way back: he goes down where he stands
	if (!Plan.bSafe)
	{
		SafetyFailed(TEXT("S2 shove"), FString::Printf(TEXT("%s %s -> (%.1f, %.1f, %.1f) %.1f m: not a safe line"), *P.Id.ToString(),
			*DragonBridge::ToFVector(Plan.Start).ToString(), Res.End.X, Res.End.Y, Res.End.Z, Res.DistM));
		return;
	}
	ReleaseSpot(P);
	T.NumSteps = 0;
	P.Path.Reset();
	T.ShoveFrom = DragonBridge::ToFVector(Plan.Start);
	T.ShoveTo = DragonBridge::ToFVector(Res.End);
	T.ShoveT = 0.f;
}

void UDragonHuntSubsystem::ApplyShove(int32 Person, const FVector& FromM, float ShoveM)
{
	// A standing shove (a stagger): never into a footprint or a fire, may wade.
	FHuntShovePlan Plan;
	PlanShove(Person, FromM, ShoveM, false, Plan);
	CommitShove(Person, Plan);
}
