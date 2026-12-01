#include "DragonPersonAnim.h"
#include "Math/UnrealMathUtility.h"
#include "UObject/NameTypes.h"

// The silhouette people's poses (ROADMAP M2; DragonPersonAnim.h is the table). Everything here is a
// pure function of the smoothed state and the record's input, so a frozen AutoShot frame repeats and
// the M7 skeletal body can replace the pose without touching the hunt.
//
// Signs (the header's): every Pitch is "+ forward" (a hanging limb swings forward, the chest and the
// root lean forward), every ArmRoll is "+ outward" (the hand moves away from the body's midline),
// RootRoll / HeadRoll are "+ toward his right", yaws are UE yaw ("+ to his right"). The web table is in
// its own sign (rx negative = forward) and is converted with Pitch = -rx where it is copied.

namespace
{
	enum class EBodyMode : uint8 { Stand, Lying, GettingUp, Stagger };

	/** Which timer owns the body this frame: the knock-down beats any act, then the get-up, then a stagger. */
	EBodyMode ModeOf(const FPersonAnimInput& In)
	{
		if (In.KnockLeft > 0.f || In.Act == EHuntAct::Lying) return EBodyMode::Lying;
		if (In.GetUpLeft > 0.f) return EBodyMode::GettingUp;
		if (In.StaggerLeft > 0.f) return EBodyMode::Stagger;
		return EBodyMode::Stand;
	}

	float Smooth01(float X)
	{
		const float T = FMath::Clamp(X, 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}

	/** sin of the hunt clock in double, so a long session does not quantise the slow rhythms. */
	float SinD(double X) { return (float)FMath::Sin(X); }

	// The knock-down's beats (playtest round 2: a still body with a stiff arm up read as a corpse): from 4 s
	// down, every 4-8 s (his own rhythm) a hand to the head, a knee drawn up or a roll onto an elbow, each
	// ~2.4 s, with a groan (ADragonPerson plays it on the beat's start).
	constexpr float LieFirstBeatS = 4.f;
	constexpr float LieBeatS = 2.4f;

	/** The beat that holds at KnockT (its index, kind 0 hand / 1 knee / 2 elbow, 0..1 envelope), or -1. */
	int32 LieBeatAt(const FPersonAnimInput& In, int32& OutKind, float& OutEnv)
	{
		OutKind = 0;
		OutEnv = 0.f;
		if (In.bSprawl || In.KnockLeft <= 1.4f) return -1;   // flat for the get-up
		float T0 = LieFirstBeatS;
		for (int32 k = 0; k < 24; ++k)
		{
			if (In.KnockT < T0) return -1;
			if (In.KnockT < T0 + LieBeatS)
			{
				const float U = In.KnockT - T0;
				OutKind = (k + (int32)(FMath::Frac(In.Phase * 0.37f) * 3.f)) % 3;
				OutEnv = Smooth01(U / 0.5f) * (1.f - Smooth01((U - (LieBeatS - 0.7f)) / 0.7f));
				return k;
			}
			T0 += 4.f + 4.f * FMath::Frac(In.Phase * 0.618f + k * 0.41f);
		}
		return -1;
	}

	float LeanTarget(const FPersonAnimInput& In, EBodyMode Mode)
	{
		if (Mode == EBodyMode::Lying || Mode == EBodyMode::GettingUp) return 0.f;   // the knock and the get-up pose the whole body
		if (Mode == EBodyMode::Stagger) return -0.3f;                                // reeling back from the blast
		switch (In.Act)
		{
		case EHuntAct::Stoop: return In.bMoving ? 0.f : 0.55f;                       // web: stoop 0.55 standing only
		case EHuntAct::Work: return 0.12f;
		case EHuntAct::Brace:
		case EHuntAct::CartHaul: return -0.3f;                                       // leaning back on the rope
		case EHuntAct::Cower: return 0.4f;
		default: return 0.f;
		}
	}

	bool SitsNow(const FPersonAnimInput& In, EBodyMode Mode)
	{
		return In.bSitting && !In.bMoving && Mode == EBodyMode::Stand;
	}

	/** One get-up key (2.2 s: sit up, roll to a knee, stand). Values are the pose fields they name. */
	struct FGetUpKey
	{
		float T;
		float OffX, OffZ;     // RootOffsetM
		float Pitch;          // RootPitch (+ forward)
		float LegL, LegR;     // LegPitch, relative to the root
		float KneeR;
		float ArmL, ArmLRoll, ArmR;
		float Head;           // HeadPitch (+ down: a groggy man looks at the ground)
	};

	// Lying: hips at (-0.92, 0, 0.13) in the feet frame (on his back, feet at the record's PosM).
	// Sitting up keeps the hips there (key 1 is solved for it: Off = Hips - 0.92 (sin p, 0, cos p) and
	// legs = pi/2 + p so the legs stay flat on the ground), then he gathers his feet under him and comes
	// into a crouch (key 2: hips at 0.72 m, both feet just on the ground ahead; at 0.55 m the rigid legs
	// lay so flat in the grass that he read as sunk to the waist; KneeR 1.5 is the kneel for a skeletal
	// body: a rigid leg swung back would pass through the ground) and stands.
	constexpr float HipH = 0.92f;
	const FGetUpKey GetUpKeys[] =
	{
		//  T     OffX     OffZ    Pitch       LegL                 LegR                 KneeR  ArmL  Roll   ArmR  Head
		{ 0.0f,  0.00f,   0.13f,  -UE_HALF_PI, 0.f,                 0.f,                 0.f,   0.10f, 0.35f, 0.35f, -0.1f },
		{ 0.8f, -0.92f - HipH * 0.0998f, 0.13f - HipH * 0.995f, 0.1f, UE_HALF_PI + 0.1f, UE_HALF_PI + 0.1f, 0.f, 0.45f, 0.30f, 0.60f, 0.3f },
		{ 1.6f, -0.920f * (0.1987f + 0.6225f), 0.72f - HipH * 0.980f, 0.2f, 0.872f,     0.872f,              1.5f,  0.55f, 0.10f, 0.30f, 0.35f },
		{ 2.2f,  0.00f,   0.00f,   0.0f,       0.f,                 0.f,                 0.f,   2.50f, -0.45f, 0.0f, 0.2f },
	};

	FGetUpKey SampleGetUp(float U)
	{
		const int32 N = UE_ARRAY_COUNT(GetUpKeys);
		if (U <= GetUpKeys[0].T) return GetUpKeys[0];
		for (int32 i = 1; i < N; ++i)
		{
			const FGetUpKey& A = GetUpKeys[i - 1];
			const FGetUpKey& B = GetUpKeys[i];
			if (U > B.T) continue;
			const float W = Smooth01((U - A.T) / (B.T - A.T));
			FGetUpKey K;
			K.T = U;
			K.OffX = FMath::Lerp(A.OffX, B.OffX, W);
			K.OffZ = FMath::Lerp(A.OffZ, B.OffZ, W);
			K.Pitch = FMath::Lerp(A.Pitch, B.Pitch, W);
			K.LegL = FMath::Lerp(A.LegL, B.LegL, W);
			K.LegR = FMath::Lerp(A.LegR, B.LegR, W);
			K.KneeR = FMath::Lerp(A.KneeR, B.KneeR, W);
			K.ArmL = FMath::Lerp(A.ArmL, B.ArmL, W);
			K.ArmLRoll = FMath::Lerp(A.ArmLRoll, B.ArmLRoll, W);
			K.ArmR = FMath::Lerp(A.ArmR, B.ArmR, W);
			K.Head = FMath::Lerp(A.Head, B.Head, W);
			if (i == 1)
			{
				// Sitting up: solve the root offset and the legs from the pitch so the hips stay put on the
				// ground instead of sliding (a plain lerp of offset and pitch swings them 0.27 m mid-way).
				K.OffX = -0.92f - HipH * FMath::Sin(K.Pitch);
				K.OffZ = 0.13f - HipH * FMath::Cos(K.Pitch);
				K.LegL = K.LegR = UE_HALF_PI + K.Pitch;
			}
			else if (i == N - 1)
			{
				// Standing up: the legs reach from the rising hips down to the ground and the body moves over
				// the planted feet (lerped angles would sink the feet ~8 cm and slide them). Key 2 is this
				// solve at 0.72 m (leg acos(0.72 / 0.92) = 0.672 rad, + pitch 0.2), so the two phases meet.
				const float HipZ = K.OffZ + HipH * FMath::Cos(K.Pitch);
				const float Leg = FMath::Acos(FMath::Clamp(HipZ / HipH, 0.f, 1.f));   // from straight down, forward
				K.LegL = K.LegR = Leg + K.Pitch;
				K.OffX = -HipH * (FMath::Sin(K.Pitch) + FMath::Sin(Leg));
			}
			return K;
		}
		return GetUpKeys[N - 1];
	}
}

namespace DragonPersonAnim
{
	void Step(FDragonPersonAnimState& S, const FPersonAnimInput& In, float Dt)
	{
		const EBodyMode Mode = ModeOf(In);
		const float Lean = LeanTarget(In, Mode);
		const float Sit = SitsNow(In, Mode) ? 1.f : 0.f;

		// Dt <= 0 settles the smoothed values onto their targets without moving any clock: a frozen
		// AutoShot frame or a man bound to an actor mid-knock shows the staged pose, not the first frame
		// of a fall (the actor calls this once on bind and whenever the hunt is frozen).
		if (Dt <= 0.f)
		{
			S.Sit = Sit;
			S.Lean = Lean;
			S.Ko = Mode == EBodyMode::Lying ? 1.f : 0.f;
			if (!In.bMoving) S.Walk = FMath::RoundToFloat(S.Walk / UE_PI) * UE_PI;
			if (Mode == EBodyMode::Lying || Mode == EBodyMode::GettingUp) S.Grog = 1.f;
			return;
		}

		// Stride (web: walk += dt * speed * 3.2; standing, it settles to the nearest foot-down phase).
		const bool bStride = In.bMoving && (Mode == EBodyMode::Stand || Mode == EBodyMode::Stagger);
		if (bStride) S.Walk += Dt * FMath::Max(In.Speed, 0.6f) * 3.2f;
		else S.Walk += (FMath::RoundToFloat(S.Walk / UE_PI) * UE_PI - S.Walk) * FMath::Min(1.f, Dt * 6.f);
		// Keep the float small; a whole number of turns changes neither sin nor the settle point.
		if (S.Walk > 128.f * UE_TWO_PI) S.Walk -= 128.f * UE_TWO_PI;

		S.Sit += (Sit - S.Sit) * FMath::Min(1.f, Dt * 3.f);
		S.Lean += (Lean - S.Lean) * FMath::Min(1.f, Dt * 4.f);

		// Knock (web koT): down at 3/s, up at 2/s. The get-up is scripted from flat, so it owns the body.
		if (Mode == EBodyMode::Lying) S.Ko = FMath::Min(1.f, S.Ko + Dt * 3.f);
		else if (Mode == EBodyMode::GettingUp) S.Ko = 0.f;
		else S.Ko = FMath::Max(0.f, S.Ko - Dt * 2.f);

		// Grog: full while down, then fades over 4 s on his feet (the sway after the get-up).
		if (Mode == EBodyMode::Lying || Mode == EBodyMode::GettingUp) S.Grog = 1.f;
		else S.Grog = FMath::Max(0.f, S.Grog - Dt / 4.f);

		// 0.28 Hz: 17 breaths a minute, the visible breathing of STORY_BIBLE §2.1.
		S.BreathPhase = FMath::Fmod(S.BreathPhase + UE_TWO_PI * 0.28f * Dt, UE_TWO_PI);
	}

	void Evaluate(const FDragonPersonAnimState& S, const FPersonAnimInput& In, FDragonPersonPose& Out)
	{
		Out = FDragonPersonPose();
		const EBodyMode Mode = ModeOf(In);
		const double Tt = In.Time + In.Phase;   // web tt: his own clock (hammering, chatting)
		const EHuntAct Act = In.Act;

		FVector Look = In.LookDirLocal;
		if (!Look.Normalize()) Look = FVector::ForwardVector;
		const float LookYaw = (float)FMath::Atan2(Look.Y, Look.X);
		const float LookPitch = (float)FMath::Atan2(Look.Z, FMath::Sqrt(Look.X * Look.X + Look.Y * Look.Y));   // + up

		// --- the web table (hunters.js draw()) ------------------------------------------------------
		const float Swing = FMath::Sin(S.Walk) * (1.f - S.Sit);
		const bool bRun = Act == EHuntAct::Run;
		const float LegAmp = bRun ? 0.8f : 0.55f;
		const float ArmAmp = bRun ? 0.6f : 0.35f;
		const float SitLeg = (In.bGroundSeat ? 1.45f : 1.1f) * S.Sit;   // web -1.45 / -1.1 (rx)
		Out.RootOffsetM.Z = -S.Sit * (In.bGroundSeat ? 0.78f : 0.42f);
		Out.LegPitch[0] = -Swing * LegAmp + SitLeg;                      // web leg_l rx = swing 0.55 + sitLeg
		Out.LegPitch[1] = Swing * LegAmp + SitLeg;
		if (!In.bGroundSeat)
		{
			// On a bench the shins hang (a skeletal body bends the knee; the rigid legs are one piece).
			Out.KneeBend[0] = Out.KneeBend[1] = 1.1f * S.Sit;
		}
		Out.ArmPitch[0] = Swing * ArmAmp;                                // web arm_l rx = -swing 0.35
		Out.ArmPitch[1] = -Swing * ArmAmp;
		// The forearm swings a little more than the upper arm (a relaxed arm, not a post).
		Out.ElbowBend[0] = 0.18f + 0.22f * FMath::Max(0.f, Swing) * ArmAmp / 0.35f + (bRun ? 0.9f : 0.f);
		Out.ElbowBend[1] = 0.18f + 0.22f * FMath::Max(0.f, -Swing) * ArmAmp / 0.35f + (bRun ? 0.9f : 0.f);
		Out.ChestPitch = S.Lean + (bRun ? 0.15f : 0.f);

		// Left arm (web order: torch, alert, haul/stoop, eat, work).
		if (In.bTorch) { Out.ArmPitch[0] = 0.6f; Out.ArmRoll[0] = 0.1f; Out.ElbowBend[0] = 0.9f; }
		else if (In.State == EHuntState::Alert) { Out.ArmPitch[0] = 0.6f; Out.ElbowBend[0] = 0.7f; }
		else if (Act == EHuntAct::Haul || Act == EHuntAct::Stoop) { Out.ArmPitch[0] = 0.8f; Out.ElbowBend[0] = 0.5f; }
		else if (Act == EHuntAct::Eat) { Out.ArmPitch[0] = 0.35f; Out.ElbowBend[0] = 1.2f; }
		else if (Act == EHuntAct::Work) { Out.ArmPitch[0] = 0.35f; Out.ElbowBend[0] = 0.9f; }

		// Right arm (web: the alert thrower's arm up, hammering, tending, eating, talking, hauling).
		const bool bThrower = In.Role == EHuntRole::NetThrower || In.Role == EHuntRole::ThrowNetter;
		if (In.State == EHuntState::Alert && bThrower) { Out.ArmPitch[1] = 1.5f; Out.ElbowBend[1] = 0.5f; }
		else if (Act == EHuntAct::Work) { Out.ArmPitch[1] = 0.9f - 0.45f * SinD(Tt * 7.5); Out.ElbowBend[1] = 1.0f + 0.4f * SinD(Tt * 7.5); }
		else if (Act == EHuntAct::Tend) { Out.ArmPitch[1] = 0.6f - 0.25f * SinD(Tt * 1.6); Out.ElbowBend[1] = 0.6f; }
		else if (Act == EHuntAct::Eat) { const float B = FMath::Max(0.f, SinD(Tt * 1.1)); Out.ArmPitch[1] = 0.45f + 0.25f * B; Out.ElbowBend[1] = 1.2f + 0.9f * B; }   // the hand to the mouth
		else if (Act == EHuntAct::Chat) { Out.ArmPitch[1] = 0.3f - 0.3f * SinD(Tt * 2.3) * FMath::Max(0.f, SinD(Tt * 0.4)); Out.ElbowBend[1] = 0.8f; }
		else if (Act == EHuntAct::Haul || Act == EHuntAct::Stoop) { Out.ArmPitch[1] = 0.8f; Out.ElbowBend[1] = 0.5f; }
		// The fleyg pole carried slanted over the right shoulder (the 200 m identifier): the hand at the
		// shoulder, the pole leaning back. Alert, it comes forward and up, ready to swing.
		if (In.Role == EHuntRole::NetThrower && !In.bTorch && Act != EHuntAct::Work && Act != EHuntAct::Eat && Act != EHuntAct::Tend)
		{
			const bool bReady = In.State == EHuntState::Alert;
			Out.ArmPitch[1] = bReady ? 1.1f : 0.25f - 0.15f * Swing * ArmAmp;
			Out.ArmRoll[1] = 0.12f;
			Out.ElbowBend[1] = bReady ? 0.9f : 1.75f;
			Out.PropLean = bReady ? 0.25f : 0.62f;
		}

		// The head follows what he is looking at (the dragon, the POI, or perception's facing).
		Out.HeadYaw = FMath::Clamp(LookYaw, -1.2f, 1.2f);
		Out.HeadPitch = FMath::Clamp(-LookPitch, -0.6f, 0.5f);
		if (In.State == EHuntState::Calm && (Act == EHuntAct::Work || Act == EHuntAct::Stoop || Act == EHuntAct::Tend))
			Out.HeadPitch = FMath::Max(Out.HeadPitch, 0.3f);   // eyes on his hands

		// --- the M2 acts ----------------------------------------------------------------------------
		bool bHandBusy = false;   // the act owns the left hand (no hand-to-the-head while groggy)
		switch (Act)
		{
		case EHuntAct::WindUp:
		{
			// The fleyg-net whirls at 1.25 Hz overhead: the arm's roll and a quarter-phase pitch make the
			// circle, the pole spins with it. The body opens away from the target, the left arm points the fork.
			const float W = UE_TWO_PI * 1.25f * In.WindUp;
			Out.ArmPitch[1] = 2.4f + 0.3f * FMath::Cos(W);
			Out.ArmRoll[1] = 0.9f * FMath::Sin(W);
			Out.ArmPitch[0] = 0.6f;
			Out.ArmRoll[0] = 0.f;
			Out.ElbowBend[0] = 0.3f;
			Out.ElbowBend[1] = 0.25f;
			Out.PropLean = 0.f;
			Out.PropSpin = W;
			Out.ChestYaw = 0.5f * FMath::Clamp(LookYaw, -0.6f, 0.6f) - 0.3f;
			if (!In.bMoving) { Out.LegPitch[0] = 0.25f; Out.LegPitch[1] = -0.15f; }   // left foot forward
			bHandBusy = true;
			break;
		}
		case EHuntAct::Throw:
		{
			// The release: right arm from overhead to past the hip in 0.25 s, chest forward 0.3 and a step
			// in. The net has left the hand (the projectile starts at HandR on the act's first frame).
			const float T = FMath::Max(In.ThrowT, 0.f);
			const float E = Smooth01(T / 0.25f);
			Out.ArmPitch[1] = FMath::Lerp(2.4f, -0.4f, E);
			Out.ArmRoll[1] = 0.1f;
			Out.ElbowBend[1] = 0.1f;
			Out.PropLean = 0.f;
			Out.ArmPitch[0] = FMath::Lerp(0.6f, -0.2f, E);
			Out.ChestPitch += 0.3f * E * (1.f - Smooth01((T - 0.35f) / 0.6f));
			Out.ChestYaw = FMath::Lerp(-0.3f, 0.15f, E);
			Out.LegPitch[0] = 0.45f * E;
			Out.LegPitch[1] = -0.3f * E;
			Out.RootOffsetM.X = 0.15f * E;
			Out.bPropOut = false;
			bHandBusy = true;
			break;
		}
		case EHuntAct::Cast:
		{
			// Throw-net: both arms spread wide (0-0.25 s), then forward and down (0.25-0.5 s); the bundle
			// leaves the hands at the turn.
			const float T = FMath::Max(In.ThrowT, 0.f);
			const float A = Smooth01(T / 0.25f);
			const float B = Smooth01((T - 0.25f) / 0.25f);
			for (int32 i = 0; i < 2; ++i)
			{
				Out.ArmPitch[i] = FMath::Lerp(FMath::Lerp(0.3f, 1.0f, A), 0.6f, B);
				Out.ArmRoll[i] = FMath::Lerp(1.3f * A, 0.15f, B);
				Out.ElbowBend[i] = FMath::Lerp(FMath::Lerp(0.9f, 0.3f, A), 0.15f, B);   // the bundle gathered, then flung
			}
			Out.ChestPitch += 0.3f * B;
			Out.LegPitch[0] = 0.3f * B;
			Out.bPropOut = T < 0.25f;
			bHandBusy = true;
			break;
		}
		case EHuntAct::HornBlow:
		{
			// Horn to the mouth, head back, chest full. The table's "roll 0.5" brings the hand IN to the
			// mouth; with ArmRoll "+ outward" that is -0.5 here.
			Out.ArmPitch[0] = 1.25f;
			Out.ArmRoll[0] = -0.55f;
			Out.ElbowBend[0] = 1.65f;     // the horn's mouthpiece at his lips, the bell up and out
			Out.HeadPitch = -0.25f;
			Out.HeadYaw *= 0.3f;
			Out.ChestScale = 1.05f + 0.01f * SinD(Tt * UE_TWO_PI * 1.5);
			bHandBusy = true;
			break;
		}
		case EHuntAct::Point:
		{
			// Left arm straight at the dragon: part of the turn in the chest, the rest in the arm.
			// Arm direction for (pitch p, roll r) is (cos r sin p, -/+ sin r, -cos r cos p), so the roll
			// takes the sideways part and the pitch the forward/up part, continuous over the whole sky.
			Out.ChestYaw = 0.35f * FMath::Clamp(LookYaw, -1.f, 1.f);
			const float Y2 = LookYaw - Out.ChestYaw;
			const float Cp = FMath::Cos(LookPitch);
			const FVector D(Cp * FMath::Cos(Y2), Cp * FMath::Sin(Y2), FMath::Sin(LookPitch));
			Out.ArmPitch[0] = FMath::Clamp((float)FMath::Atan2(D.X, -D.Z), 0.3f, 3.0f);
			Out.ArmRoll[0] = FMath::Clamp(-(float)FMath::Asin(FMath::Clamp(D.Y, -1.0, 1.0)), -0.5f, 1.4f);   // left: outward is -Y
			Out.HeadYaw = FMath::Clamp(Y2, -1.0f, 1.0f);
			Out.HeadPitch += 0.06f * SinD(Tt * UE_TWO_PI * 2.0);   // shouting: the mouth-open bob at 2 Hz
			Out.ElbowBend[0] = 0.05f;                              // straight at him
			bHandBusy = true;
			break;
		}
		case EHuntAct::Brace:
		case EHuntAct::CartHaul:
		{
			// On the rope: arms forward, leaning back (the lean is smoothed in Step), short steps or a heave
			// on the 0.9 s chant beat. The beat is the shared hunt clock (no personal phase) so a hauling
			// crew pulls together.
			// Elbows bent, both hands on the rope at the chest (playtest round 2: the straight arms out in
			// front read as zombies); the heave pulls the hands in.
			const float Beat = SinD(In.Time * UE_PI / 0.9);
			// (The body leans back 0.3, which already swings a hanging arm forward: the shoulder stays low.)
			Out.ArmPitch[0] = Out.ArmPitch[1] = 0.2f + 0.05f * Beat;
			Out.ArmRoll[0] = Out.ArmRoll[1] = 0.14f;
			Out.ElbowBend[0] = Out.ElbowBend[1] = 0.65f + 0.2f * FMath::Max(0.f, Beat);   // hands at the belt, on the rope
			Out.PropLean = 0.f;
			if (In.bMoving)
			{
				Out.LegPitch[0] = -0.3f * Beat;
				Out.LegPitch[1] = 0.3f * Beat;
			}
			else
			{
				Out.ChestPitch -= 0.08f * FMath::Max(0.f, Beat);
				Out.LegPitch[0] = 0.35f;     // braced: front foot planted
				Out.LegPitch[1] = -0.2f;
			}
			Out.HeadPitch = 0.1f;
			bHandBusy = true;
			break;
		}
		case EHuntAct::Cower:
		{
			// Crouched, arms over the head (the lean 0.4 comes from Step).
			Out.RootOffsetM.Z = FMath::Min(Out.RootOffsetM.Z, -0.18);
			Out.LegPitch[0] = Out.LegPitch[1] = 0.55f;
			Out.KneeBend[0] = Out.KneeBend[1] = 1.2f;
			Out.ArmPitch[0] = Out.ArmPitch[1] = 1.7f;
			Out.ArmRoll[0] = Out.ArmRoll[1] = -0.2f;
			Out.ElbowBend[0] = Out.ElbowBend[1] = 1.9f;      // forearms over the head
			Out.HeadPitch = 0.45f;
			Out.HeadYaw = 0.f;
			bHandBusy = true;
			break;
		}
		default:
			break;
		}

		// --- the body modes (timers beat acts) ------------------------------------------------------
		if (Mode == EBodyMode::Lying)
		{
			// The knock-down (playtest round 2): on his back, breathing hard; sprawled for the first 3 s, then
			// every 4-8 s a BEAT (a hand to the head, a knee drawn up, a roll onto the left elbow), each with a
			// groan; flat again for the last 1.4 s (the get-up starts from flat). LIMITS, so it never reads as
			// a corpse: the spine twists <= 25 deg, a shoulder raises <= 100 deg, the head lolls <= 20 deg.
			constexpr float MaxTwist = 0.436f;     // 25 deg
			constexpr float MaxShoulder = 1.745f;  // 100 deg
			const float W = S.Ko;
			const float Breath = FMath::Sin(S.BreathPhase + In.Phase);
			auto Mix = [W](float& V, float Target) { V += (Target - V) * W; };
			const float Kt = In.KnockT;
			int32 Kind = 0;
			float Env = 0.f;
			LieBeatAt(In, Kind, Env);
			const float Hand = Kind == 0 ? Env : 0.f;
			const float Knee = Kind == 1 ? Env : 0.f;
			const float Elbow = Kind == 2 ? Env : 0.f;
			// Root: flat on his back (-pi/2), propped up 0.42 rad on the elbow beat; the hips stay down.
			const float P = -UE_HALF_PI + 0.42f * Elbow;
			const float Hip = 0.92f;
			Out.RootOffsetM.X = FMath::Lerp(Out.RootOffsetM.X * (1.f - W), -0.92f - Hip * FMath::Sin(P), FMath::Min(1.f, Elbow * 4.f) * W);
			Out.RootOffsetM.Z = FMath::Lerp(Out.RootOffsetM.Z, (double)(0.13f - Hip * FMath::Cos(P)), (double)W);   // the back on the ground, not in it
			Out.RootPitch = FMath::Lerp(0.f, P, W);
			Out.RootRoll = FMath::Clamp(0.25f * Elbow + 0.06f * Knee, -MaxTwist, MaxTwist) * W;   // a little onto the left side, onto the elbow
			// The shoulders lift with each breath (a man winded, heaving), and the chest swells.
			Mix(Out.ChestPitch, 0.07f * Breath - 0.05f);
			Mix(Out.ChestYaw, FMath::Clamp(-0.12f * Knee, -MaxTwist, MaxTwist));
			Mix(Out.HeadYaw, 0.18f * SinD(Tt * UE_TWO_PI * 0.05));
			Mix(Out.HeadPitch, FMath::Lerp(-0.1f, 0.3f, FMath::Max(Elbow, 0.6f * Hand)));   // he lifts his head to the beat
			Mix(Out.HeadRoll, FMath::Clamp(0.18f + 0.1f * SinD(Tt * UE_TWO_PI * 0.13), -0.35f, 0.35f));
			const float Sprawl = 1.f - Smooth01((Kt - 3.f) / 1.5f);                // arms out, the first seconds
			// Left arm: out at his side, then down and back as the elbow he props on.
			Mix(Out.ArmPitch[0], FMath::Lerp(0.2f + 0.05f * SinD(Tt * UE_TWO_PI * 0.07), -0.45f, Elbow));
			Mix(Out.ArmRoll[0], FMath::Lerp(FMath::Lerp(0.3f, 0.85f, Sprawl), 0.3f, Elbow));
			Mix(Out.ElbowBend[0], FMath::Lerp(0.35f, 1.5f, Elbow));
			// Right arm: out, riding the breath; on the hand beat it comes up, elbow bent, to his brow.
			Mix(Out.ArmPitch[1], FMath::Min(MaxShoulder, FMath::Lerp(0.3f + 0.04f * Breath, 1.55f, Hand)));
			Mix(Out.ArmRoll[1], FMath::Lerp(FMath::Lerp(0.3f, 0.8f, Sprawl), -0.3f, Hand));
			Mix(Out.ElbowBend[1], FMath::Lerp(0.4f, 2.25f, Hand));
			// The knee drawn up (the rigid leg lifts from the hip; M7's skeleton bends the knee).
			const float LegFlat = (UE_HALF_PI + P) * W;   // legs flat on the ground as the body comes up
			Mix(Out.LegPitch[0], LegFlat + 0.1f * Sprawl);
			Mix(Out.LegPitch[1], LegFlat + 0.55f * Knee);
			Mix(Out.KneeBend[0], 0.f);
			Mix(Out.KneeBend[1], 1.2f * Knee);
			Out.ChestScale = 1.f + 0.08f * Breath;   // full breathing whatever the blend: he is breathing from the first frame down
			Out.bPropOut = false;                     // nothing in his hands on the ground
			Out.PropLean = 0.f;
		}
		else if (Mode == EBodyMode::GettingUp)
		{
			const float U = FMath::Clamp((float)DragonCore::Hunt::GetUpS - In.GetUpLeft, 0.f, (float)DragonCore::Hunt::GetUpS);
			const FGetUpKey K = SampleGetUp(U);
			Out.RootOffsetM = FVector(K.OffX, 0.f, K.OffZ);
			Out.RootPitch = K.Pitch;
			Out.RootRoll = 0.f;
			Out.ChestPitch = 0.f;
			Out.ChestYaw = 0.f;
			Out.LegPitch[0] = K.LegL;
			Out.LegPitch[1] = K.LegR;
			Out.KneeBend[0] = 0.f;
			Out.KneeBend[1] = K.KneeR;
			Out.ArmPitch[0] = K.ArmL;
			Out.ArmRoll[0] = K.ArmLRoll;
			Out.ArmPitch[1] = FMath::Min(K.ArmR, 1.75f);
			Out.ArmRoll[1] = FMath::Lerp(-0.95f, 0.f, Smooth01(U / 0.8f));
			Out.ElbowBend[0] = 0.4f;
			Out.ElbowBend[1] = K.ArmR > 1.75f ? 1.9f : 0.4f;   // a hand to his head with the elbow, not a straight arm
			Out.PropLean = 0.f;
			Out.HeadPitch = K.Head;
			Out.HeadYaw = 0.f;
			Out.HeadRoll = FMath::Lerp(0.25f, 0.f, Smooth01(U / 1.6f));
			Out.ChestScale = 1.f + 0.03f * FMath::Sin(S.BreathPhase * 1.6f + In.Phase);   // still breathing hard
			// The last 0.6 s he is on his feet and the groggy sway starts.
			const float Up = Smooth01((U - 1.6f) / 0.6f);
			Out.RootRoll += 0.3f * 0.7f * Up * SinD(Tt * UE_TWO_PI * 0.42);
			Out.bPropOut = false;
		}
		else
		{
			if (Mode == EBodyMode::Stagger)
			{
				// Reeling 1.5-3 s: arms out, two stumbling steps, the head shaken; all of it fades out in the
				// last 0.6 s. StaggerLeft counts down, so it is the clock (no start time needed).
				const float T = In.StaggerLeft;
				const float F = Smooth01(T / 0.6f);
				for (int32 i = 0; i < 2; ++i)
				{
					Out.ArmRoll[i] = FMath::Lerp(Out.ArmRoll[i], 0.9f, F);
					Out.ArmPitch[i] = FMath::Lerp(Out.ArmPitch[i], 0.3f, F);
					Out.ElbowBend[i] = FMath::Lerp(Out.ElbowBend[i], 0.5f, F);
				}
				const float Steps = FMath::Sin(UE_TWO_PI * 0.9f * T);
				Out.LegPitch[0] = FMath::Lerp(Out.LegPitch[0], -0.45f * Steps, F);
				Out.LegPitch[1] = FMath::Lerp(Out.LegPitch[1], 0.45f * Steps, F);
				Out.RootRoll += 0.08f * F * Steps;
				Out.HeadYaw = FMath::Lerp(Out.HeadYaw, 0.35f * FMath::Sin(UE_TWO_PI * 2.2f * T), F);
				Out.HeadPitch = FMath::Lerp(Out.HeadPitch, 0.15f, F);
				bHandBusy = true;
			}
			// After a get-up, a 0.3 rad sway that fades over 4 s, a hand to the head for the first half.
			if (S.Grog > 0.f)
			{
				const float G = S.Grog;
				Out.RootRoll += 0.3f * 0.7f * G * SinD(Tt * UE_TWO_PI * 0.42);
				Out.ChestPitch += 0.3f * 0.5f * G * (float)FMath::Cos(Tt * UE_TWO_PI * 0.42);
				if (!bHandBusy && !In.bTorch)
				{
					const float H = Smooth01((G - 0.45f) / 0.55f);
					Out.ArmPitch[0] = FMath::Lerp(Out.ArmPitch[0], 1.45f, H);
					Out.ArmRoll[0] = FMath::Lerp(Out.ArmRoll[0], -0.35f, H);
					Out.ElbowBend[0] = FMath::Lerp(Out.ElbowBend[0], 2.2f, H);   // the hand to his head
				}
			}
			// A man coming back up from a knock that ended without a get-up (staged): the web's koT recovery.
			if (S.Ko > 0.f)
			{
				Out.RootPitch = -UE_HALF_PI * S.Ko;
				Out.RootOffsetM.Z += 0.13f * S.Ko;
			}
		}
	}

	int32 LyingBeat(const FPersonAnimInput& In)
	{
		if (ModeOf(In) != EBodyMode::Lying) return -1;
		int32 Kind;
		float Env;
		return LieBeatAt(In, Kind, Env);
	}

	FName ClipFor(const FPersonAnimInput& In)
	{
		// SYS_Hunters §9.3 clip names; statics so this is a table lookup, not an FName hash per call.
		static const FName Idle(TEXT("idle")), Walk(TEXT("walk")), Run(TEXT("run")), Scan(TEXT("look_scan")),
			Sit(TEXT("sit")), Eat(TEXT("eat")), Sleep(TEXT("sleep")), Chat(TEXT("chat")), Work(TEXT("work")),
			Tend(TEXT("tend")), Stoop(TEXT("stoop")), Carry(TEXT("carry")), Guard(TEXT("guard")),
			WindUp(TEXT("net_windup")), Throw(TEXT("net_throw")), Cast(TEXT("net_cast")), Horn(TEXT("horn_blow")),
			Point(TEXT("point_shout")), Brace(TEXT("brace")), Haul(TEXT("rope_haul")), Lie(TEXT("lie_breathe")),
			GetUp(TEXT("get_up")), Stagger(TEXT("stagger")), Cower(TEXT("cower"));

		switch (ModeOf(In))
		{
		case EBodyMode::Lying: return Lie;
		case EBodyMode::GettingUp: return GetUp;
		case EBodyMode::Stagger: return Stagger;
		default: break;
		}
		switch (In.Act)
		{
		case EHuntAct::Sleep: return Sleep;
		case EHuntAct::Eat: return In.bMoving ? Walk : Eat;
		case EHuntAct::Sit: return In.bMoving ? Walk : Sit;
		case EHuntAct::Chat: return In.bMoving ? Walk : Chat;
		case EHuntAct::Work: return Work;
		case EHuntAct::Tend: return Tend;
		case EHuntAct::Stoop: return In.bMoving ? Carry : Stoop;
		case EHuntAct::Haul: return Carry;
		case EHuntAct::Run: return Run;
		case EHuntAct::WindUp: return WindUp;
		case EHuntAct::Throw: return Throw;
		case EHuntAct::Cast: return Cast;
		case EHuntAct::HornBlow: return Horn;
		case EHuntAct::Point: return Point;
		case EHuntAct::Brace: return Brace;
		case EHuntAct::CartHaul: return Haul;
		case EHuntAct::Lying: return Lie;
		case EHuntAct::GetUp: return GetUp;
		case EHuntAct::Stagger: return Stagger;
		case EHuntAct::Cower: return Cower;
		case EHuntAct::Guard: return In.bMoving ? Walk : Guard;
		default: break;   // Walk, Patrol, Roused
		}
		if (In.bMoving) return Walk;
		return (In.State == EHuntState::Suspicious || In.State == EHuntState::Search) ? Scan : Idle;
	}
}
