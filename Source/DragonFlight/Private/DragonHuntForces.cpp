// What the dragon does to people and things (ROADMAP C9, C32; SYS_Hunters §3.6, §3.7, §8; IMPL_M2 §5.5,
// §5.6, §7). These are UDragonHuntSubsystem members (declared in DragonHuntSubsystem.h) kept in their own
// file so the safety-critical paths (the mercy fuse, knock-downs, shoves) read in one place.
//
// NOBODY DIES: every effect on a person is a mind event (notice, stagger, knock) plus at most a safe shove
// (ApplyShove -> Safety::SafeKnockback, DragonHuntMove.cpp). There is no damage, no death state, no ragdoll.

#include "DragonHuntSubsystem.h"
#include "DragonFX.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSfx.h"
#include "DragonBlastReactor.h"
#include "DragonLightSubsystem.h"
#include "DragonHuntStructure.h"
#include "DragonDialogue.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonHuntSafety.h"
#include "Core/DragonPerception.h"
#include "Engine/World.h"
#include <vector>

namespace
{
	namespace DH = DragonCore::Hunt;
	constexpr double M = DragonUnits::M;

	/** Rain over half or a storm shortens a horn's reach (SYS_Hunters §3.7). */
	constexpr float HornRangeM = 1500.f;
	constexpr float HornRangeWetM = 800.f;
	constexpr float HornWakeM = 400.f;          // sleepers within this wake to a horn
	constexpr float SnuffNoticeM = 30.f;        // a light going out is noticed this close
	constexpr float TailArcM = 6.f;
	constexpr float TailArcCos = 0.26f;         // ~75 deg either side of straight behind him
	constexpr float HuffM = 60.f;
	constexpr float LowPassM = 18.f;
	constexpr float WashKnockM = 14.f;
	constexpr float WashStaggerM = 30.f;
	constexpr float WashKnockAfterS = 0.6f;      // ... a sprawl (4.7-7.7 s); playtest round 2: a plain landing knocked men 45-75 s
	constexpr float WashFlatM = 8.f;             // a real knock-down only from a held hover right over him:
	constexpr float WashFlatAfterS = 2.f;        //   >= 2 s within 8 m at strength >= 0.5 (C9 keeps the minute for the spark)
	constexpr float WashFlatStrength = 0.5f;
	constexpr float HornGapS = 0.4f;             // a horn-man's breath between two calls

	/**
	 * The downwash's "0.6 s of it" (IMPL_M2 §5.5). One dragon blows at a time, so one accumulator per
	 * subsystem is enough; it lives here rather than in the subsystem's header (which is package P3's).
	 * It resets when the wash stops for a moment or moves on, measured on the world's own clock.
	 */
	struct FWashAccum
	{
		TWeakObjectPtr<const UDragonHuntSubsystem> Owner;
		double LastT = -1.0;
		float Accum = 0.f;
		FVector CentreM = FVector::ZeroVector;
	};
	FWashAccum GWash;

	bool IsAsleep(const FHuntPerson& P) { return P.bInside || P.Act == EHuntAct::Sleep; }

	FString PersonName(const TArray<FHuntPerson>& People, int32 I)
	{
		return People.IsValidIndex(I) ? People[I].Id.ToString() : FString::Printf(TEXT("#%d"), I);
	}

	/** A point jittered horizontally within Frac * Dist of At (a noise or a horn is never a perfect fix). */
	FVector Jittered(const FVector& At, double Dist, double Frac, DH::Rng& R)
	{
		const double A = R.Range(0.0, 2.0 * DragonCore::Pi);
		const double Rr = Frac * Dist * FMath::Sqrt(R.U());
		return At + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr, 0.0);
	}
}

// ---------------------------------------------------------------------------------------------
// The spark
// ---------------------------------------------------------------------------------------------

bool UDragonHuntSubsystem::SparkStep(const FVector& ACm, const FVector& BCm, FVector& OutBurstCm, bool* bOutFizzle)
{
	if (bOutFizzle) *bOutFizzle = false;
	if (IsHuntDisabled()) return false;
	const FVector A = ACm / M, B = BCm / M;

	// A fleyg-net in the air along the bolt's path splits and burns; the bolt flies on (STORY_BIBLE §6.4).
	Projectiles.SparkSegment(A, B);

	if (People.Num() == 0) return false;
	// Only people near this sub-step matter; the box is the segment grown past the fuse radius plus the
	// step-back clearance, so nobody the fuse could care about is left out. Every record counts (S1:
	// knocked men and sleepers in a lean-to included), whatever his tier.
	static std::vector<DragonCore::Vec3> Pts;   // game thread only; keeps its capacity: no per-frame allocation
	Pts.clear();
	const FBox Box = FBox(A.ComponentMin(B), A.ComponentMax(B)).ExpandBy(
		DH::Safety::FuseRadiusM + DH::Safety::FuseShortM + DH::Safety::MinBurstClearM);
	for (const FHuntPerson& P : People)
	{
		const FVector C = P.ChestM();
		if (Box.IsInsideOrOn(C)) Pts.push_back(DragonBridge::ToVec3(C));
	}
	if (Pts.empty()) return false;

	const DH::Safety::FuseResult F = DH::Safety::MercyFuse(DragonBridge::ToVec3(A), DragonBridge::ToVec3(B), Pts);
	if (!F.bBurst) return false;
	OutBurstCm = DragonBridge::ToFVector(F.BurstAt) * M;
	if (F.bFizzle)
	{
		if (bOutFizzle) *bOutFizzle = true;
		UE_LOG(LogDragon, Log, TEXT("[Hunt] mercy fuse: a man within %.1f m of the bolt at %s: it gutters out"), DH::Safety::MinBurstClearM, *A.ToString());
		return true;
	}
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] mercy fuse: closest %.2f m, burst at %s"), F.ClosestM, *(OutBurstCm / M).ToString());
	return true;
}

void UDragonHuntSubsystem::Blast(const FVector& AtCm, float RadiusM, bool bAirBurst, bool bWater)
{
	if (IsHuntDisabled()) return;
	const FVector AtM = AtCm / M;
	NotifyBlastM6b(AtM, bAirBurst);   // M6b: falcons flushed, cold pyres lit, frames jammed, wet hides take it

	// Everyone for 2.5 km heard that (SYS_Hunters §3.6).
	Noise(AtM, (float)DH::Perception::NoiseSparkImpact, EHuntNoise::SparkImpact);

	// C9: within 10 m knocked flat (45-75 s), within 25 m staggered; shoves always away from the burst and
	// always through SafeKnockback (ApplyShove). The nearer he was, the further he is pushed.
	// Hunt.json "SparkKnockM" may narrow C9's 10 m for a playtest (5..10), never widen it.
	const float KnockR = FMath::Clamp(Def.Tune(FName(TEXT("SparkKnockM")), (float)DH::Safety::KnockRadiusM), 5.f, (float)DH::Safety::KnockRadiusM);
	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.bInside) continue;   // in the lean-to: he hears it (Noise above), nothing reaches him
		const float D = (float)FVector::Dist(P.ChestM(), AtM);
		if (D < KnockR)
			KnockDown(i, AtM, FMath::Lerp(4.f, 2.f, D / KnockR));
		else if (D < DH::Safety::StaggerRadiusM)
			StaggerPerson(i, AtM, FMath::Lerp(1.f, 0.5f, (D - KnockR) / ((float)DH::Safety::StaggerRadiusM - KnockR)));
	}

	// An air-burst shows where it went off: a white-gold flash at its height (playtest round 2: only the
	// ground's fire puddle showed, so a man lying 7 m away looked burnt, not blown over).
	if (bAirBurst) AirBurstFlash(this, AtCm);

	// Gear and structures: the rack burns, braziers light, the horn post scorches (reactors decide).
	FDragonForceEvent E;
	E.Kind = bAirBurst ? EDragonForce::AirBurst : EDragonForce::Spark;
	E.AtM = AtM;
	E.RadiusM = FMath::Max(RadiusM, 4.f);
	E.Strength = 1.f;
	DispatchForce(E);

	if (!bWater)
	{
		// Fire is his weapon and his betrayer: a burst by an unlit brazier lights it.
		if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this)) Lights->Ignite(AtM, 6.f);
		// A net heap on the ground within 4 m catches.
		Projectiles.BurnNear(AtM, 4.f);
	}
}

void UDragonHuntSubsystem::AirBurstFlash(const UObject* WorldContext, const FVector& AtCm)
{
	ADragonFX* FX = ADragonFX::Get(WorldContext);
	if (!FX) return;
	FDragonPuff F;
	F.Channel = 1;
	F.Kind = EDragonPuff::Glow;
	F.Pos = AtCm;
	F.Life = 0.15f;
	F.Size0 = 450.f;
	F.Size1 = 900.f;
	F.GrowPow = 0.4f;
	F.Colour0 = FLinearColor(1.f, 0.92f, 0.75f) * 12.f;
	F.Colour1 = FLinearColor(1.f, 0.6f, 0.25f) * 3.f;
	F.FadeIn = 0.02f;
	FX->Spawn(F);
}

float UDragonHuntSubsystem::NearestPersonM(const FVector& PosM) const
{
	double Best = 1e9;
	for (const FHuntPerson& P : People) Best = FMath::Min(Best, FVector::Dist(P.ChestM(), PosM));
	return (float)Best;
}

// ---------------------------------------------------------------------------------------------
// Noise and horns
// ---------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::Noise(const FVector& PosM, float RadiusM, EHuntNoise Kind, float Jitter)
{
	if (IsHuntDisabled() || bFrozen || People.Num() == 0) return;
	const UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	const float Scale = Lights ? (float)DH::Perception::NoiseScale(Lights->GetEnvironment()) : 1.f;
	const float Rad = RadiusM * Scale;
	if (Rad <= 0.f) return;

	int32 Heard = 0;
	for (FHuntPerson& P : People)
	{
		if (P.IsDown()) continue;
		// Sleepers react at half the radius (SYS_Hunters §3.6). The brain wakes a sleeper whose mind is no
		// longer calm (routine, DragonHuntBrain.cpp).
		const bool bAsleep = IsAsleep(P);
		const float Reach = bAsleep ? Rad * 0.5f : Rad;
		const double D = FVector::Dist(P.EyeM(), PosM);
		if (D > Reach) continue;
		// Suspicious, with a POI only roughly where it was (8 % of the distance by default): he goes to
		// look, he does not know.
		const FVector Poi = Jittered(PosM, D, Jitter, R);
		const double Level = (0.35 + 0.45 * (1.0 - D / Reach)) * (bAsleep ? 0.8 : 1.0);
		DH::Brain::Notice(P.Mind, DragonBridge::ToVec3(Poi), Level);
		++Heard;
	}
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] noise %d r=%.0f heard=%d"), (int32)Kind, Rad, Heard);
}

void UDragonHuntSubsystem::SoundHorn(int32 Person, EHornCall Call)
{
	if (IsHuntDisabled() || !People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	if (!P.IsStanding()) return;

	// One call at a time from one mouth: a call while he is still blowing (or catching his breath, 0.4 s)
	// waits its turn, once (the same call queued twice is one call).
	if (Rt.IsValidIndex(Person) && (P.HornT > 0.f || Clock < Rt[Person].HornFreeAt))
	{
		for (const FHornQueued& Q : HornQueue)
			if (Q.Call == Call) return;
		HornQueue.Add({ Person, Call });
		UE_LOG(LogDragon, Log, TEXT("[Hunt] horn %s queued (%s still blowing)"), *FString(ANSI_TO_TCHAR(DH::HornName(Call))).ToLower(), *P.Id.ToString());
		return;
	}

	// The horn-man blows; anyone else (the lag-leader when the horn-man is down) shouts the call, which
	// carries only as far as a shout.
	const bool bHorn = P.Role == EHuntRole::HornMan;
	const float Secs = DragonHuntSfx::HornSeconds(Call);
	P.HornT = bHorn ? Secs : 1.2f;
	if (Rt.IsValidIndex(Person)) Rt[Person].HornFreeAt = Clock + P.HornT + HornGapS;
	P.HornCallNow = Call;
	P.Act = bHorn ? EHuntAct::HornBlow : EHuntAct::Point;

	const UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this);
	const bool bWet = Lights && (Lights->GetEnvironment().Rain > 0.5 || Lights->GetEnvironment().bStorm);
	const float Range = bHorn ? (bWet ? HornRangeWetM : HornRangeM) : (float)DH::Brain::ShoutM;
	const FVector HeadM = P.PosM + FVector(0.0, 0.0, 1.7);

	const FString CallName = FString(ANSI_TO_TCHAR(DH::HornName(Call))).ToLower();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] horn %s by %s%s"), *CallName, *P.Id.ToString(), bHorn ? TEXT("") : TEXT(" (shout)"));

	ADragonPawn* Pawn = GetPawn();
	if (bHorn)
	{
		DragonHuntSfx::Horn(this, HeadM * M, Call);
		// The subtitle (SYS_UI §6; IMPL_M2 §3.4): "Horn, NW, close: SIGHTED", direction from him to the horn.
		if (Pawn)
		{
			const FVector DragonM = Pawn->GetPosM();
			const double D = FVector::Dist(DragonM, HeadM);
			if (D <= Range)
				if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this))
				{
					const char* Point = DragonCore::CompassPoint(DragonCore::BearingDegTo(DragonBridge::ToVec3(DragonM), DragonBridge::ToVec3(HeadM)));
					const TCHAR* Band = D < 400.0 ? TEXT("ui.hunt.band.close") : D < 1000.0 ? TEXT("ui.hunt.band.near") : TEXT("ui.hunt.band.far");
					FFormatNamedArguments Args;
					Args.Add(TEXT("dir"), FDragonStrings::Get(FName(*(FString(TEXT("dir.")) + ANSI_TO_TCHAR(Point)))));
					Args.Add(TEXT("band"), FDragonStrings::Get(FName(Band)));
					Args.Add(TEXT("call"), FDragonStrings::Get(FName(*(FString(TEXT("ui.hunt.horn.")) + CallName))));
					Dlg->SayText(FName(TEXT("hunt_horn")), FDragonStrings::Format(FName(TEXT("ui.hunt.horn.format")), Args), FMath::Max(2.5f, Secs));
				}
		}
	}

	// What the call means to the others (SYS_Hunters §3.7). M2 has one camp, so a call reaches only it.
	const FVector DragonM = Pawn ? Pawn->GetPosM() : HeadM;
	for (int32 j = 0; j < People.Num(); ++j)
	{
		if (j == Person) continue;
		FHuntPerson& Q = People[j];
		if (Q.IsDown()) continue;
		const double D = FVector::Dist(Q.PosM, P.PosM);
		const bool bAsleep = IsAsleep(Q);
		const bool bHears = bAsleep ? (bHorn && D <= HornWakeM) : D <= Range;
		if (!bHears) continue;
		// The caller's estimate of where he is: within 10 % of the listener's distance to him.
		const double DD = FVector::Dist(Q.PosM, DragonM);
		const DragonCore::Vec3 Est = DragonBridge::ToVec3(Jittered(DragonM, DD, 0.10, R));
		switch (Call)
		{
		case EHornCall::Sighted:
			DH::Brain::Notice(Q.Mind, Est, DH::Brain::ShoutAware);
			break;
		case EHornCall::Converge:
			// "To me": every member who hears it joins the encounter.
			if (!bAsleep) DH::Brain::Notice(Q.Mind, Est, 1.0);
			break;
		case EHornCall::Down:
			// He is grounded or bound: the netters come at once (duty Approach; the brain runs them).
			if (!bAsleep && (Q.Role == EHuntRole::ThrowNetter || Q.Role == EHuntRole::LagLeader)) DH::Brain::Notice(Q.Mind, Est, 1.0);
			break;
		case EHornCall::Away:
			// He got away: stand down to a long search (60 s), then the routine.
			if (!bAsleep && (Q.Mind.St == EHuntState::Alert || Q.Mind.St == EHuntState::Investigate || Q.Mind.St == EHuntState::Suspicious))
			{
				Q.Mind.St = EHuntState::Search;
				Q.Mind.StateT = 0.0;
				Q.Mind.SearchFor = 60.0;
				Q.Mind.Aware = FMath::Min(Q.Mind.Aware, 0.3);
			}
			break;
		default:
			break;   // Rise: the beacon relay is H2
		}
	}
}

void UDragonHuntSubsystem::TickHornQueue()
{
	if (HornQueue.Num() == 0) return;
	const FHornQueued Q = HornQueue[0];
	if (!People.IsValidIndex(Q.Person) || !People[Q.Person].IsStanding())
	{
		// The caller went down mid-queue: the call dies with his breath (the next stage's call will come).
		UE_LOG(LogDragon, Log, TEXT("[Hunt] horn %s dropped (caller down)"), *FString(ANSI_TO_TCHAR(DH::HornName(Q.Call))).ToLower());
		HornQueue.RemoveAt(0);
		return;
	}
	if (People[Q.Person].HornT > 0.f || (Rt.IsValidIndex(Q.Person) && Clock < Rt[Q.Person].HornFreeAt)) return;
	HornQueue.RemoveAt(0);
	SoundHorn(Q.Person, Q.Call);
}

float UDragonHuntSubsystem::GetHornBusyS() const
{
	double Busy = 0.0;
	for (int32 i = 0; i < People.Num() && i < Rt.Num(); ++i)
		if (People[i].HornT > 0.f) Busy = FMath::Max(Busy, (double)People[i].HornT);
	for (const FHornQueued& Q : HornQueue)
		Busy += HornGapS + (People.IsValidIndex(Q.Person) && People[Q.Person].Role == EHuntRole::HornMan ? DragonHuntSfx::HornSeconds(Q.Call) : 1.2f);
	return (float)Busy;
}

// ---------------------------------------------------------------------------------------------
// The dragon's verbs (C32)
// ---------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::DragonVerb(EHuntVerb Verb, const FVector& PosM, float YawRad)
{
	if (IsHuntDisabled()) return;
	const FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0);
	FDragonForceEvent E;
	E.Strength = 1.f;

	switch (Verb)
	{
	case EHuntVerb::TailSweep:
	{
		// A 6 m arc behind him: knocked flat, shoved 3 m out of the arc.
		const FVector Back = -Fwd;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.bInside) continue;
			FVector Rel = P.PosM - PosM;
			Rel.Z = 0.0;
			const double D = Rel.Size();
			if (D > TailArcM + 0.5) continue;
			if (D > 0.3 && FVector::DotProduct(Rel / D, Back) < TailArcCos) continue;
			KnockDown(i, PosM, 3.f);
		}
		E.Kind = EDragonForce::TailSweep;
		E.AtM = PosM + Back * (TailArcM * 0.55);   // the arc as a circle behind him: reactors are tested by distance
		E.RadiusM = TailArcM * 0.55f;
		E.DirM = Back;
		DispatchForce(E);
		Noise(PosM, (float)DH::Perception::NoiseTailSweep, EHuntNoise::TailSweep);
		break;
	}
	case EHuntVerb::Huff:
	{
		// Fear, not force: everyone within 60 m reels and loses heart (morale -0.6), nobody falls.
		for (int32 i = 0; i < People.Num(); ++i)
		{
			FHuntPerson& P = People[i];
			if (P.bInside || P.IsDown()) continue;
			if (FVector::Dist(P.PosM, PosM) > HuffM) continue;
			P.Mind.Morale += DH::Morale::Huff;
			StaggerPerson(i, PosM, 0.5f);
		}
		E.Kind = EDragonForce::Huff;
		E.AtM = PosM;
		E.RadiusM = HuffM;
		DispatchForce(E);
		Noise(PosM, (float)DH::Perception::NoiseHuff, EHuntNoise::Huff);
		break;
	}
	case EHuntVerb::LowPass:
	{
		// A burst low over them: the wake knocks down anyone within 18 m of his line (the last 30 m of it
		// and 10 m ahead), shoved away from the line.
		const FVector A = PosM - Fwd * 30.0, B = PosM + Fwd * 10.0;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.bInside) continue;
			const FVector C = FMath::ClosestPointOnSegment(P.ChestM(), A, B);
			if (FVector::Dist(C, P.ChestM()) < LowPassM) KnockDown(i, FVector(C.X, C.Y, P.PosM.Z), 2.5f);
		}
		E.Kind = EDragonForce::LowPass;
		E.AtM = PosM;
		E.RadiusM = LowPassM;
		E.DirM = Fwd;
		DispatchForce(E);
		Noise(PosM, (float)DH::Perception::NoiseBurst, EHuntNoise::Burst);
		break;
	}
	default:
		break;   // Downwash arrives continuously through Downwash()
	}
}

void UDragonHuntSubsystem::Downwash(const FVector& CentreM, float Strength01, float Dt, bool bWet)
{
	if (IsHuntDisabled() || bFrozen || Strength01 <= 0.f || Dt <= 0.f) return;
	const UWorld* World = GetWorld();
	const double Now = World ? World->GetTimeSeconds() : 0.0;

	// "0.6 s of it": the wash must keep blowing on roughly the same spot (a gap of a quarter second or a
	// move of 8 m starts it again). A weak wash counts for less.
	if (GWash.Owner.Get() != this || Now - GWash.LastT > 0.25 || FVector::Dist2D(GWash.CentreM, CentreM) > 8.0)
	{
		GWash.Owner = this;
		GWash.Accum = 0.f;
	}
	GWash.LastT = Now;
	GWash.CentreM = CentreM;
	GWash.Accum += Dt * FMath::Clamp(Strength01 * 2.f, 0.f, 1.f);

	for (int32 i = 0; i < People.Num(); ++i)
	{
		const FHuntPerson& P = People[i];
		if (P.bInside || P.IsDown()) continue;
		if (FMath::Abs(P.PosM.Z - CentreM.Z) > 20.0) continue;   // on a ledge far above or below the wash
		const double D = FVector::Dist2D(P.PosM, CentreM);
		// Graded (playtest round 2): a landing's wash throws a man off his feet for a few seconds; only a
		// dragon holding his hover right over a man flattens him for the minute (and the canon minute is the
		// spark's: C9). Beyond 14 m it only staggers.
		if (D < WashFlatM && GWash.Accum >= WashFlatAfterS && Strength01 >= WashFlatStrength)
			KnockDown(i, CentreM, 2.f);
		else if (D < WashKnockM && GWash.Accum >= WashKnockAfterS && Strength01 >= 0.2f)
			SprawlPerson(i, CentreM, 1.5f);
		else if (D < WashStaggerM && Strength01 >= 0.1f && P.Mind.St != EHuntState::Staggered)
			StaggerPerson(i, CentreM, 0.5f);
	}

	// Torches and lanterns out at once, braziers after 1.2 s of it (the light subsystem keeps that count).
	if (UDragonLightSubsystem* Lights = UDragonLightSubsystem::Get(this)) Lights->ApplyDownwash(CentreM, Strength01, Dt);

	FDragonForceEvent E;
	E.Kind = EDragonForce::Downwash;
	E.AtM = CentreM;
	E.RadiusM = WashKnockM;
	E.Strength = Strength01;
	E.Dt = Dt;
	E.bWet = bWet;
	DispatchForce(E);
}

// ---------------------------------------------------------------------------------------------
// People: knock-downs and staggers (S2, S4)
// ---------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::KnockDown(int32 Person, const FVector& FromM, float ShoveM)
{
	if (!People.IsValidIndex(Person)) return;
	{
		FHuntPerson& P = People[Person];
		if (P.bInside) return;
		// Already flat on his back: a second knock would stretch his time down past 75 s (S4). He stays
		// where he is and keeps breathing.
		if (P.Mind.St == EHuntState::Knocked) return;
	}
	// S2: he only goes down where he may lie (dry, clear of every fire and footprint). Standing in the
	// shallows or at the brazier with nowhere to be shoved, he reels instead.
	FHuntShovePlan Plan;
	if (!PlanShove(Person, FromM, ShoveM, true, Plan))
	{
		UE_LOG(LogDragon, Log, TEXT("[Hunt] %s staggers instead of falling: nowhere safe to lie"), *People[Person].Id.ToString());
		StaggerPerson(Person, FromM, FMath::Min(ShoveM, 1.f));
		return;
	}
	{
		FHuntPerson& P = People[Person];
		DH::Brain::Knock(P.Mind, R);
		// Hunt.json may narrow the window for a playtest, never widen it (IMPL_M2 §3.5).
		const double Lo = FMath::Clamp((double)Def.Tune(FName(TEXT("KnockMinS")), (float)DH::KnockMinS), DH::KnockMinS, DH::KnockMaxS);
		const double Hi = FMath::Clamp((double)Def.Tune(FName(TEXT("KnockMaxS")), (float)DH::KnockMaxS), Lo, DH::KnockMaxS);
		if (Lo > DH::KnockMinS + 1e-6 || Hi < DH::KnockMaxS - 1e-6)
		{
			P.Mind.KnockTotal = R.Range(Lo, Hi);
			P.Mind.KnockLeft = P.Mind.KnockTotal;
		}
		if (!DH::Safety::IsLegalKnock(P.Mind.KnockTotal))
			SafetyFailed(TEXT("S4 knock"), FString::Printf(TEXT("%s knocked for %.2f s"), *P.Id.ToString(), P.Mind.KnockTotal));

		P.Mind.Morale += DH::Morale::Knocked;
		// Whatever he was doing stops: no net leaves a falling man's hands, no horn call goes on.
		P.WindUp = 0.f;
		P.HornT = 0.f;
		P.Act = EHuntAct::Lying;
		P.bMoving = false;
		P.VelM = FVector::ZeroVector;
		P.Path.Reset();
		P.Breath = 0.f;
		FVector Away = P.PosM - FromM;
		Away.Z = 0.0;
		P.KnockedYawRad = Away.SizeSquared() > 1e-4 ? (float)FMath::Atan2(Away.Y, Away.X) : P.YawRad + PI;
	}

	const FVector Before = People[Person].PosM;
	CommitShove(Person, Plan);   // SafeKnockback + the IsSafeShove ensure (DragonHuntMove.cpp)
	const FHuntPerson& P = People[Person];
	const double Moved = FVector::Dist2D(Before, P.PosM);
	DragonHuntSfx::Knockdown(this, P.PosM * M);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] knock %s %.1fs shove=%.1fm"), *P.Id.ToString(), P.Mind.KnockTotal, Moved > 0.01 ? Moved : (double)ShoveM);
}

void UDragonHuntSubsystem::SprawlPerson(int32 Person, const FVector& FromM, float ShoveM)
{
	if (!People.IsValidIndex(Person)) return;
	{
		FHuntPerson& P = People[Person];
		if (P.bInside || P.Mind.St == EHuntState::Knocked) return;
	}
	FHuntShovePlan Plan;
	if (!PlanShove(Person, FromM, ShoveM, true, Plan))
	{
		StaggerPerson(Person, FromM, FMath::Min(ShoveM, 1.f));
		return;
	}
	{
		FHuntPerson& P = People[Person];
		DH::Brain::Sprawl(P.Mind, R);
		// Thrown on his back by a heave: no morale cost (he was on the rope, he expected a fight).
		P.WindUp = 0.f;
		P.HornT = 0.f;
		P.Act = EHuntAct::Lying;
		P.bMoving = false;
		P.VelM = FVector::ZeroVector;
		P.Path.Reset();
		P.Breath = 0.f;
		FVector Away = P.PosM - FromM;
		Away.Z = 0.0;
		P.KnockedYawRad = Away.SizeSquared() > 1e-4 ? (float)FMath::Atan2(Away.Y, Away.X) : P.YawRad + PI;
	}
	CommitShove(Person, Plan);
	DragonHuntSfx::Knockdown(this, People[Person].PosM * M);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] sprawl %s %.1fs"), *People[Person].Id.ToString(), People[Person].Mind.KnockTotal + DH::GetUpS);
}

void UDragonHuntSubsystem::StaggerPerson(int32 Person, const FVector& FromM, float ShoveM)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPerson& P = People[Person];
	if (P.bInside || P.IsDown()) return;
	DH::Brain::Stagger(P.Mind, R);
	// A reeling man drops his swing (the wind-up is the tell; it never completes from a stagger).
	P.WindUp = 0.f;
	P.Act = EHuntAct::Stagger;
	if (ShoveM > 0.f) ApplyShove(Person, FromM, ShoveM);
}

// ---------------------------------------------------------------------------------------------
// Structures and lights
// ---------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::DispatchForce(const FDragonForceEvent& E)
{
	bool bStale = false;
	// By index: a reactor reacting is never expected to register or unregister another, but a stale weak
	// pointer is skipped and swept afterwards rather than trusted.
	for (int32 i = 0; i < Reactors.Num(); ++i)
	{
		UObject* Obj = Reactors[i].Get();
		IDragonBlastReactor* Re = Obj ? Cast<IDragonBlastReactor>(Obj) : nullptr;
		if (!Re) { bStale = true; continue; }
		const double D = FVector::Dist(E.AtM, Re->GetReactorPosM());
		if (D < E.RadiusM + Re->GetReactorRadiusM()) Re->OnDragonForce(E);
	}
	if (bStale) Reactors.RemoveAllSwap([](const TWeakObjectPtr<UObject>& W) { return !W.IsValid(); });
}

void UDragonHuntSubsystem::OnLightChanged(int32 Id, const FDragonGameLight& L, EDragonLightChange Why)
{
	// A fire going out is a thing a man notices (SYS_Hunters §8.5: snuffing is his cover, but not unseen).
	if (Why != EDragonLightChange::Snuffed && Why != EDragonLightChange::Tipped) return;
	const DragonCore::Vec3 Poi = DragonBridge::ToVec3(L.PosM);
	int32 Noticed = 0;
	for (FHuntPerson& P : People)
	{
		if (IsAsleep(P) || P.IsDown()) continue;
		if (FVector::Dist(P.EyeM(), L.PosM) > SnuffNoticeM) continue;
		DH::Brain::Notice(P.Mind, Poi, 0.35);
		++Noticed;
	}
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] light %d (%s) %s: %d noticed"), Id, *L.Owner.ToString(),
		Why == EDragonLightChange::Snuffed ? TEXT("snuffed") : TEXT("tipped"), Noticed);
}

void UDragonHuntSubsystem::RegisterReactor(UObject* Reactor)
{
	if (!Reactor || !Reactor->GetClass()->ImplementsInterface(UDragonBlastReactor::StaticClass())) return;
	Reactors.AddUnique(Reactor);
	if (ADragonHuntStructure* S = Cast<ADragonHuntStructure>(Reactor)) Structures.AddUnique(S);
}

void UDragonHuntSubsystem::UnregisterReactor(UObject* Reactor)
{
	if (!Reactor) return;
	Reactors.Remove(Reactor);
	if (ADragonHuntStructure* S = Cast<ADragonHuntStructure>(Reactor)) Structures.Remove(S);
}

// ---------------------------------------------------------------------------------------------
// Safety
// ---------------------------------------------------------------------------------------------

void UDragonHuntSubsystem::SafetyFailed(const TCHAR* Rule, const FString& Detail)
{
	++EnsureCount;
	Telemetry.Ensures = EnsureCount;
	UE_LOG(LogDragon, Error, TEXT("[Hunt] SAFETY %s: %s"), Rule, *Detail);
#if !UE_BUILD_SHIPPING
	ensureMsgf(false, TEXT("[Hunt] SAFETY %s: %s"), Rule, *Detail);
#endif
}
