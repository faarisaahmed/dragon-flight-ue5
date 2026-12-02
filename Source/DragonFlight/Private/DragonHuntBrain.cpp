#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFlightModel.h"
#include "DragonHuntEncounter.h"
#include "DragonCaptivity.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonLightSubsystem.h"
#include "DragonPawn.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonPerception.h"

// The people's minds (IMPL_M2 §5.1-5.3): perception at the tier's rate with the LOS cached, the web
// game's state machine (DragonCore::Hunt::Brain::Step), shouts and wakes, morale, the duties the
// encounter hands out, and the routine (web hunters.js plan(): meals, night, owls, the watch).

namespace
{
	namespace HuntP = DragonCore::Hunt::Perception;
	namespace HuntB = DragonCore::Hunt::Brain;

	// web hunters.js: isNight / isMeal / dayPart.
	bool HuntBrain_IsNight(float H) { return H >= 22.f || H < 5.5f; }
	bool HuntBrain_IsMeal(float H) { return (H >= 6.f && H < 7.2f) || (H >= 10.75f && H < 12.f) || (H >= 18.5f && H < 22.f); }   // as LiveRoutine
	bool HuntBrain_IsLate(float H) { return H >= 22.f || H < 1.f; }
	/** 0 work, 1 meal, 2 night, 3 late (the owls' hours): a change rings the bell (the routine re-plans). */
	uint8 HuntBrain_DayPart(float H)
	{
		if (HuntBrain_IsNight(H)) return HuntBrain_IsLate(H) ? 3 : 2;
		return HuntBrain_IsMeal(H) ? 1 : 0;
	}

	/** SYS_Hunters §3.2: horn-men listen more than they look (x0.9); everyone else is the web table. */
	double HuntBrain_RoleAttention(EHuntRole R) { return R == EHuntRole::HornMan ? 0.9 : 1.0; }

	/** Perception interval by tier (§5.1): A 10 Hz, B 4 Hz, C and D 1 Hz. */
	float HuntBrain_PerceiveS(uint8 Tier) { return Tier == 0 ? 0.1f : Tier == 1 ? 0.25f : 1.f; }
	/** LOS re-cast by tier: A 0.25 s, B 0.5 s, C 1 s (heightfield only, no background). */
	float HuntBrain_LosS(uint8 Tier) { return Tier == 0 ? 0.25f : Tier == 1 ? 0.5f : 1.f; }

	double HuntBrain_Yaw(const FVector& From, const FVector& To) { return FMath::Atan2(To.Y - From.Y, To.X - From.X); }
}

void UDragonHuntSubsystem::TickMinds(float Dt)
{
	const ADragonPawn* Pawn = PawnRef.Get();
	const float H = HoursNow();
	// Which way he faces (UE yaw, rad): for the "dragon within 10 m and facing" morale loss.
	double DragonYaw = 0.0;
	if (Pawn)
	{
		const float Hd = Pawn->IsGrounded() ? Pawn->GetWalkYaw() : Pawn->GetFlight().Heading;
		DragonYaw = FMath::DegreesToRadians(FDragonFlightModel::HeadingToYaw(Hd));
	}

	for (int32 i = 0; i < People.Num(); ++i)
	{
		FHuntPerson& P = People[i];
		FHuntPersonRt& T = Rt[i];
		// The horn's length is counted here (SoundHorn sets it); the pose holds while it lasts.
		if (P.HornT > 0.f) P.HornT = FMath::Max(0.f, P.HornT - Dt);
		if (T.Script != EHuntScript::None) continue;   // people_* shots: no thinking (IMPL_People2 §8.1)

		if (P.bInside)
		{
			// Asleep: woken by a shout or a horn (1.5-6 s later), or up at half five (web live()).
			if (T.WakeIn >= 0.f) { T.WakeIn -= Dt; if (T.WakeIn <= 0.f) Wake(i); }
			else if (!HuntBrain_IsNight(H)) Wake(i);
			if (P.bInside) continue;
		}

		const EHuntState St = P.Mind.St;
		if (St == EHuntState::Knocked || St == EHuntState::Sprawled || St == EHuntState::GettingUp || St == EHuntState::Staggered)
		{
			// Down or reeling: the timers only (45-75 s flat, the 2.2 s get-up, then a Search).
			HuntB::StepTimers(P.Mind, Dt);
			P.Breath += Dt;
			P.Vis = 0.f;
			P.Duty = EHuntDuty::None;
			continue;
		}
		if (St == EHuntState::Duty) continue;   // captivity duties: the captivity owns his eyes (the guard's sight)

		// Morale (SYS_Hunters §5.1): the dragon looming within 10 m and facing him costs 0.25/s;
		// out of contact for 3 s it recovers 0.08/s up to the base. Below 0 he runs. While his camp's
		// encounter runs, the encounter keeps the lag's morale (it ran here AS WELL, so a man in front of
		// his face lost 0.5/s and ran mid-capture: playtest round 1).
		const bool bEncounterHeart = Encounter && Encounter->IsActive() && Encounter->GetCamp() == P.Camp;
		if (Pawn && St != EHuntState::Fleeing && !bEncounterHeart)
		{
			const double D = FVector::Dist(P.PosM, Pawn->GetPosM());
			const double ToHim = HuntBrain_Yaw(Pawn->GetPosM(), P.PosM);
			const bool bLoom = D < 10.0 && FMath::Abs(DragonCore::Hunt::WrapAngle(ToHim - DragonYaw)) < 1.0;
			if (bLoom) { P.Mind.Morale += DragonCore::Hunt::Morale::LoomPerS * Dt; T.QuietT = 0.f; }
			else if (D > 25.0 || !T.bSees) T.QuietT += Dt;
			else T.QuietT = 0.f;
			if (T.QuietT > 3.f && P.Mind.Morale < DragonCore::Hunt::Morale::Base)
				P.Mind.Morale = FMath::Min<double>(DragonCore::Hunt::Morale::Base, P.Mind.Morale + DragonCore::Hunt::Morale::RecoverPerS * Dt);
			if (P.Mind.Morale < 0.0 && St != EHuntState::Regroup)
			{
				// Away from him, 40-80 m, then back to the lag (Regroup). His mates lose heart a little.
				const FVector Away = (P.PosM - Pawn->GetPosM()).GetSafeNormal2D();
				T.FleeTo = P.PosM + (Away.IsNearlyZero() ? FVector(1, 0, 0) : Away) * R.Range(40.0, 80.0);
				P.Mind.St = EHuntState::Fleeing;
				P.Mind.StateT = 0.0;
				P.Duty = EHuntDuty::None;
				ReleaseSpot(P);
				T.NumSteps = 0;
				P.Path.Reset();
				for (int32 k = 0; k < People.Num(); ++k)
					if (k != i && People[k].Camp == P.Camp && People[k].IsStanding() && FVector::Dist(People[k].PosM, P.PosM) < 40.0)
						People[k].Mind.Morale += DragonCore::Hunt::Morale::MateFled;
				continue;
			}
		}
		if (P.Mind.St == EHuntState::Fleeing) continue;

		// Perception at the tier's rate, staggered by seed (A 10 Hz, B 4 Hz, C 1 Hz).
		T.PerceiveAcc += Dt;
		P.PerceiveT -= Dt;
		if (P.PerceiveT <= 0.f)
		{
			P.PerceiveT += HuntBrain_PerceiveS(P.Tier);
			if (P.PerceiveT <= 0.f) P.PerceiveT = HuntBrain_PerceiveS(P.Tier);
			Perceive(P, T.PerceiveAcc);
			T.PerceiveAcc = 0.f;
		}
		ApplyDuty(P, Dt);
	}
}

void UDragonHuntSubsystem::Perceive(FHuntPerson& P, float Dt)
{
	const int32 Idx = (int32)(&P - People.GetData());
	FHuntPersonRt& T = Rt[Idx];
	const UDragonLightSubsystem* L = UDragonLightSubsystem::Get(this);
	const FHuntEnvironment Env = L ? L->GetEnvironment() : FHuntEnvironment();
	const ADragonPawn* Pawn = PawnRef.Get();
	// Nobody perceives him while he is taken (the night guard's sight is the captivity's own), nor
	// when there is no dragon at all.
	const bool bDragon = Pawn && !(Captivity && Captivity->IsCaptive()) && !Pawn->IsCaptive();

	// The observer (web update(): eye height, facing, attention by act x role, keen once not calm).
	HuntP::Observer O;
	O.EyeM = DragonBridge::ToVec3(P.EyeM());
	O.FacingYaw = P.HeadYawRad;
	const bool bKeen = P.Mind.St != EHuntState::Calm;
	const double Att = DragonCore::Hunt::AttentionFor(P.Act) * HuntBrain_RoleAttention(P.Role);
	O.Attention = bKeen ? FMath::Max(Att, 1.0) : Att;
	O.bKeen = bKeen;
	// A watch on a raised post sees 20 % further (M2's posts are on the ground: 1.0).
	O.RoleSight = (P.Role == EHuntRole::Watch && P.PosM.Z - Terrain.HeightAt(P.PosM.X, P.PosM.Y) > 2.2) ? 1.2 : 1.0;
	// His own light changes slowly (he walks): re-read about once a second, only in the dark (web).
	if (HuntP::IsDark(Env))
	{
		P.OwnLightT -= Dt;
		if (P.OwnLightT <= 0.f)
		{
			P.OwnLight = L ? L->AmbientAt(P.EyeM()) : (float)HuntP::Daylight(Env);
			P.OwnLightT = (float)R.Range(0.8, 1.2);
		}
	}
	else P.OwnLight = 1.f;
	O.OwnLight = P.OwnLight;

	P.Vis = 0.f;
	// For the "suspicious" telemetry line (playtest round 2: nothing below Alert was logged, so a camp
	// blind to an approach could not say whether its eyes, its facing or the forest hid him).
	double TelD = 0.0, TelFov = 0.0;
	const double AwareBefore = P.Mind.Aware;
	if (bDragon)
	{
		const HuntP::StealthSample& S = Sample;
		const double D = DragonCore::Dist(S.PosM, O.EyeM);
		const double Reach = (S.bAir ? HuntP::SightAir : HuntP::SightGround) * O.RoleSight * Tune.ReachMul;
		const bool bHearable = S.NoiseR > 0.0 && D < S.NoiseR;
		// Off the edge of his eye and nothing to hear: the look is zero whatever the line says, so the
		// march is skipped (most of the lag, most of the time).
		const double Off = FMath::Abs(DragonCore::Hunt::WrapAngle(FMath::Atan2(S.PosM.Y - O.EyeM.Y, S.PosM.X - O.EyeM.X) - O.FacingYaw));
		const double Edge = HuntP::FovEdge + (bKeen ? HuntP::KeenEdgeAdd : 0.0);
		const bool bCanSee = D < Reach && O.Attention > 0.0 && (Off < Edge || D < 5.0);
		if (bCanSee || bHearable)
		{
			// The line of sight is re-cast at the tier's rate (§5.1); the dragon moves a few metres
			// between casts, which nobody can see. Tier C marches the heightfield only.
			P.LosT -= Dt;
			if (P.LosT <= 0.f)
			{
				const bool bBg = P.Tier <= 1;
				const HuntP::LosResult Fresh = HuntP::MarchLos(Terrain, Env, O.EyeM, S.PosM, bBg);
				P.Trans = (float)Fresh.Trans;
				if (bBg && Fresh.Trans > 0.0) { P.bBgSky = Fresh.bBgSky; P.BgLum = (float)Fresh.BgLum; }
				P.LosT = HuntBrain_LosS(P.Tier) * (float)R.Range(0.9, 1.1);
			}
			HuntP::LosResult Los;
			Los.Trans = P.Trans;
			Los.bBgSky = P.bBgSky;
			Los.BgLum = P.BgLum;
			const HuntP::SightTerms Terms = HuntP::Sight(O, S, Los, Env, Tune);
			P.Vis = (float)Terms.Vis;
			TelD = D;
			TelFov = Terms.Fov;
			// Heard, not seen: he knows roughly where (the POI within +-15 % of the distance) (web).
			if (Terms.Heard > 0.0 && Terms.Seen < 0.05 && P.Mind.Aware < HuntP::Notice)
			{
				const double J = 0.15 * D;
				const DragonCore::Vec3 Poi(S.PosM.X + R.Range(-J, J), S.PosM.Y + R.Range(-J, J), S.PosM.Z);
				HuntB::Notice(P.Mind, Poi, P.Mind.Aware);
			}
		}
		else P.LosT = 0.f;   // out of reach: cast again as soon as he is in it
	}

	const bool bSees = HuntP::StepAwareness(P.Mind.Aware, P.Vis, Dt, P.Mind.St == EHuntState::Alert, Tune);
	if (bDragon && AwareBefore < HuntP::Notice && P.Mind.Aware >= HuntP::Notice)
		UE_LOG(LogDragon, Log, TEXT("[Hunt] suspicious %s d=%.0f vis=%.2f trans=%.2f fov=%.2f att=%.2f tier=%d act=%s"), *P.Id.ToString(), TelD, P.Vis, P.Trans, TelFov,
			O.Attention, (int32)P.Tier, ANSI_TO_TCHAR(DragonCore::Hunt::ActName(P.Act)));
	T.bSees = bSees && bDragon;
	// A man on a tower deck or a roof stays put (web mobileNow); M2's lag is all on the ground.
	T.bMobile = FMath::Abs(Terrain.HeightAt(P.PosM.X, P.PosM.Y) - P.PosM.Z) < 2.2;

	HuntB::Event E = HuntB::Event::None;
	const DragonCore::Vec3 DragonPos = bDragon ? Sample.PosM : P.Mind.Poi;
	if (P.Mind.St == EHuntState::Regroup)
	{
		// Walking back to the lag: only a clear sight of him turns him round.
		if (P.Mind.Aware >= 1.0 && T.bSees)
		{
			P.Mind.St = EHuntState::Alert;
			P.Mind.StateT = 0.0;
			P.Mind.Poi = DragonPos;
			P.Mind.bHasPoi = true;
			E = HuntB::Event::BecameAlert;
		}
	}
	else E = HuntB::Step(P.Mind, T.bSees, Dt, T.bMobile, DragonBridge::ToVec3(P.PosM), DragonPos, R);

	if (P.Mind.St == EHuntState::Alert) AlarmLeft = 14.f;   // web ALARM_TIME
	if (E == HuntB::Event::BecameAlert && bDragon)
	{
		// He shouts; the men in earshot come to look at where he says it is (web). The first alert
		// starts the encounter (the horn-man's "Sighted" is the encounter's).
		Shout(Idx);
		if (Encounter && !Encounter->IsActive() && Def.Camps.IsValidIndex(P.Camp) && !(Captivity && Captivity->IsCaptive()))
		{
			Encounter->Begin(this, P.Camp, DragonBridge::ToFVector(Sample.PosM));
			UE_LOG(LogDragon, Log, TEXT("[Hunt] encounter begin camp=%s seen by %s d=%.0f vis=%.2f"), *Def.Camps[P.Camp].Id.ToString(), *P.Id.ToString(),
				FVector::Dist(P.PosM, DragonBridge::ToFVector(Sample.PosM)), P.Vis);
		}
	}
	else if (E == HuntB::Event::GaveUp)
	{
		// Must have been the wind. Back to it (web: steps cleared, re-planned).
		T.NumSteps = 0;
		P.Path.Reset();
		ReleaseSpot(P);
	}
}

void UDragonHuntSubsystem::Shout(int32 From)
{
	if (!People.IsValidIndex(From)) return;
	const FHuntPerson& F = People[From];
	const DragonCore::Vec3 Where = Sample.PosM;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		if (i == From) continue;
		FHuntPerson& O = People[i];
		if (O.IsDown() || O.Mind.St == EHuntState::Alert || O.Mind.St == EHuntState::Duty || O.Mind.St == EHuntState::Fleeing) continue;
		if (O.bInside)
		{
			// An alarm this close to his door gets a sleeper up (web WAKE_RANGE 170 m), 1.5-6 s later.
			if (FVector::Dist(O.PosM, F.PosM) < HuntB::WakeM && Rt[i].WakeIn < 0.f) Rt[i].WakeIn = (float)R.Range(1.5, 6.0);
			continue;
		}
		if (FVector::Dist(O.PosM, F.PosM) >= HuntB::ShoutM) continue;
		HuntB::Notice(O.Mind, Where, HuntB::ShoutAware);
		O.Mind.St = EHuntState::Suspicious;
		O.Mind.StateT = 0.0;
	}
}

void UDragonHuntSubsystem::Wake(int32 Person)
{
	FHuntPerson& P = People[Person];
	FHuntPersonRt& T = Rt[Person];
	P.bInside = false;
	T.WakeIn = -1.f;
	T.NumSteps = 0;
	P.Path.Reset();
	P.Act = EHuntAct::Walk;
	// Out of the lean-to at his bed spot (web: man.home.door).
	if (Def.Camps.IsValidIndex(P.Camp) && Def.Camps[P.Camp].People.IsValidIndex(P.DefIndex))
		if (const FHuntSpot* Bed = Def.Camps[P.Camp].FindSpot(Def.Camps[P.Camp].People[P.DefIndex].Bed))
		{
			P.PosM = Bed->PosM;
			P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
		}
	// Woken by the alarm: he comes out looking toward where the shout said.
	if (AlarmLeft > 0.f && PawnRef.IsValid())
	{
		HuntB::Notice(P.Mind, Sample.PosM, HuntB::ShoutAware);
		P.Mind.St = EHuntState::Suspicious;
		P.Mind.StateT = 0.0;
	}
}

void UDragonHuntSubsystem::ApplyDuty(FHuntPerson& P, float Dt)
{
	const int32 Idx = (int32)(&P - People.GetData());
	// Captivity duties (Haul, Escort, Guard) are written by the captivity with State Duty: not ours.
	if (P.Mind.St == EHuntState::Duty) return;
	const bool bEngaged = Encounter && Encounter->IsActive() && !P.IsDown() && !P.bInside &&
		P.Mind.St != EHuntState::Calm && P.Mind.St != EHuntState::Fleeing && P.Mind.St != EHuntState::Regroup;
	if (!bEngaged)
	{
		if (P.Duty != EHuntDuty::Haul && P.Duty != EHuntDuty::Escort && P.Duty != EHuntDuty::Guard) P.Duty = EHuntDuty::None;
		return;
	}
	if (const FHuntDutyAssign* A = Encounter->FindDuty(Idx))
	{
		P.Duty = A->Duty;
		P.DutyTargetM = A->TargetM;
	}
	else P.Duty = EHuntDuty::None;
	(void)Dt;
}

void UDragonHuntSubsystem::PlanRoutine(FHuntPerson& P)
{
	const int32 Idx = (int32)(&P - People.GetData());
	FHuntPersonRt& T = Rt[Idx];
	ReleaseSpot(P);
	T.NumSteps = 0;
	const float H = HoursNow();
	T.PlanPart = HuntBrain_DayPart(H);
	if (!Def.Camps.IsValidIndex(P.Camp)) return;
	FHuntCampDef& C = Def.Camps[P.Camp];
	if (!C.People.IsValidIndex(P.DefIndex)) return;   // a bench-crowd record: no bed, no routine
	const FHuntPersonDef& D = C.People[P.DefIndex];
	const FHuntSpot* Bed = C.FindSpot(D.Bed);
	const FHuntSpot* Post = C.FindSpot(D.Post);
	const bool bNight = HuntBrain_IsNight(H);
	const bool bLate = HuntBrain_IsLate(H);

	auto Add = [&T](const FVector& ToM, int32 Spot, EHuntAct Act, float DurS) -> FHuntStep&
	{
		FHuntStep& S = T.Steps[FMath::Min(T.NumSteps, (int32)UE_ARRAY_COUNT(T.Steps) - 1)];
		S = FHuntStep();
		S.ToM = ToM;
		S.Spot = Spot;
		S.Act = Act;
		S.DurS = DurS;
		T.NumSteps = FMath::Min(T.NumSteps + 1, (int32)UE_ARRAY_COUNT(T.Steps));
		return S;
	};
	auto SpotIndex = [&C](const FHuntSpot* S) { return S ? (int32)(S - C.Spots.GetData()) : (int32)INDEX_NONE; };
	auto Take = [&C, &P, Idx](int32 s) { if (C.Spots.IsValidIndex(s)) { C.Spots[s].Taken = Idx; P.SpotTaken = s; } };
	/** A free seat by a fire (web freeSeat), nearest NearM if given, else any. */
	auto FreeSeat = [&C, this](const FVector* NearM, float WithinM) -> int32
	{
		int32 Pick = INDEX_NONE, N = 0;
		for (int32 s = 0; s < C.Spots.Num(); ++s)
		{
			const FHuntSpot& S = C.Spots[s];
			if (S.Kind != EHuntSpotKind::Seat || S.Taken != INDEX_NONE) continue;
			if (NearM && FVector::Dist2D(S.PosM, *NearM) > WithinM) continue;
			// Reservoir pick: uniform among the free ones without a scratch list.
			if (R.U() * (++N) < 1.0) Pick = s;
		}
		return Pick;
	};

	if (P.Role == EHuntRole::Watch)
	{
		// The watch stands his post day and night; with a seat near it he sits 55 % of the night (web).
		const FVector PostM = Post ? Post->PosM : (Bed ? Bed->PosM : C.CentreM);
		const int32 Seat = FreeSeat(&PostM, 20.f);
		if (Seat != INDEX_NONE && bNight && R.U() < 0.55)
		{
			FHuntStep& S = Add(C.Spots[Seat].PosM, Seat, EHuntAct::Sit, (float)R.Range(40.0, 90.0));
			S.bYaw = true; S.YawRad = C.Spots[Seat].YawRad; S.bGroundSeat = false;
			Take(Seat);
		}
		else
		{
			FHuntStep& S = Add(PostM, SpotIndex(Post), EHuntAct::Guard, (float)R.Range(40.0, 80.0));
			S.bYaw = true; S.YawRad = Post ? Post->YawRad : P.YawRad;
		}
		return;
	}
	if (bNight && !(D.bOwl && bLate))
	{
		// Bed (the lean-to): asleep, not drawn, sees nothing.
		Add(Bed ? Bed->PosM : C.CentreM, SpotIndex(Bed), EHuntAct::Sleep, 1e9f);
		return;
	}
	if (P.Role == EHuntRole::HornMan && Post)
	{
		// The horn-man keeps by his post through the day: watching, or seeing to the horn.
		if (R.U() < 0.65)
		{
			FHuntStep& S = Add(Post->PosM, SpotIndex(Post), EHuntAct::Guard, (float)R.Range(40.0, 80.0));
			S.bYaw = true; S.YawRad = Post->YawRad;
		}
		else
		{
			FHuntStep& S = Add(Post->PosM + FVector(FMath::Cos(Post->YawRad + PI), FMath::Sin(Post->YawRad + PI), 0.0) * 1.2, SpotIndex(Post), EHuntAct::Tend, (float)R.Range(30.0, 60.0));
			S.bLook = true; S.LookM = Post->PosM;
		}
		return;
	}

	// Find the camp's fire (the first Fire spot) for the evening's chat circle.
	const FHuntSpot* Fire = nullptr;
	for (const FHuntSpot& S : C.Spots) if (S.Kind == EHuntSpotKind::Fire) { Fire = &S; break; }

	if (HuntBrain_IsMeal(H) || bNight)
	{
		// Meals at the fire; the owls only ever sit up by a fire (web).
		const int32 Seat = (R.U() < 0.75 || bNight) ? FreeSeat(nullptr, 0.f) : INDEX_NONE;
		if (Seat != INDEX_NONE)
		{
			FHuntStep& S = Add(C.Spots[Seat].PosM, Seat, bNight ? EHuntAct::Sit : EHuntAct::Eat, (float)R.Range(40.0, 110.0));
			S.bYaw = true; S.YawRad = C.Spots[Seat].YawRad; S.bGroundSeat = true;
			Take(Seat);
			return;
		}
		if (bNight)
		{
			const FVector FireM = Fire ? Fire->PosM : C.CentreM;
			const double A = R.Range(0.0, 2.0 * PI);
			FHuntStep& S = Add(FireM + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * 3.6, INDEX_NONE, EHuntAct::Chat, (float)R.Range(30.0, 60.0));
			S.bLook = true; S.LookM = FireM;
			return;
		}
	}

	// Work, haul, tend, or stand about talking (web plan()).
	const double Roll = R.U();
	int32 Other = INDEX_NONE, NumOthers = 0;
	for (int32 k = 0; k < People.Num(); ++k)
	{
		const FHuntPerson& O = People[k];
		if (k == Idx || O.Camp != P.Camp || O.bInside || O.Mind.St != EHuntState::Calm || !O.IsStanding()) continue;
		if (O.Act == EHuntAct::Walk || O.Act == EHuntAct::Sleep || O.Role == EHuntRole::Watch || O.Role == EHuntRole::HornMan) continue;
		if (R.U() * (++NumOthers) < 1.0) Other = k;
	}
	int32 Pile = INDEX_NONE, Work = INDEX_NONE, NumPiles = 0, NumWorks = 0;
	for (int32 s = 0; s < C.Spots.Num(); ++s)
	{
		const FHuntSpot& S = C.Spots[s];
		if (S.Kind == EHuntSpotKind::Pile && R.U() * (++NumPiles) < 1.0) Pile = s;
		if (S.Kind == EHuntSpotKind::Work && S.Taken == INDEX_NONE && R.U() * (++NumWorks) < 1.0) Work = s;
	}
	const ADragonBrazier* Brazier = nullptr;
	{
		int32 NumBr = 0;
		for (const TWeakObjectPtr<ADragonHuntStructure>& S : Structures)
			if (const ADragonBrazier* B = Cast<ADragonBrazier>(S.Get()))
				if (B->GetCamp() == P.Camp && R.U() * (++NumBr) < 1.0) Brazier = B;
	}

	if (Roll < 0.18 && Other != INDEX_NONE)
	{
		const double A = R.Range(0.0, 2.0 * PI);
		FHuntStep& S = Add(People[Other].PosM + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * 1.7, INDEX_NONE, EHuntAct::Chat, (float)R.Range(15.0, 40.0));
		S.Face = Other;
	}
	else if (Roll < 0.45 && Pile != INDEX_NONE && Work != INDEX_NONE)
	{
		// Fetch and carry: pile -> work, twice, stooping at each end.
		for (int32 k = 0; k < 2; ++k)
		{
			FHuntStep& A = Add(C.Spots[Pile].PosM, Pile, EHuntAct::Stoop, 2.5f);
			A.NearM = 1.6f;
			FHuntStep& B = Add(C.Spots[Work].PosM, Work, EHuntAct::Stoop, 2.f);
			B.NearM = 1.2f;
			B.bCarry = true;
		}
	}
	else if (Roll < 0.55 && Brazier)
	{
		// See to a brazier: stand by it, a little toward the camp, poking at it.
		const FVector BM = Brazier->GetDef().PosM;
		const FVector In = (C.CentreM - BM).GetSafeNormal2D();
		FHuntStep& S = Add(BM + (In.IsNearlyZero() ? FVector(1, 0, 0) : In) * (Brazier->GetDef().RadiusM + 0.9), INDEX_NONE, EHuntAct::Tend, (float)R.Range(20.0, 40.0));
		S.bLook = true; S.LookM = BM;
	}
	else if (Work != INDEX_NONE)
	{
		FHuntStep& S = Add(C.Spots[Work].PosM, Work, C.Spots[Work].Act, (float)R.Range(35.0, 90.0));
		S.bYaw = true; S.YawRad = C.Spots[Work].YawRad;
		Take(Work);
	}
	else
	{
		Add(Bed ? Bed->PosM : C.CentreM, SpotIndex(Bed), EHuntAct::Chat, (float)R.Range(10.0, 20.0));
	}
}
