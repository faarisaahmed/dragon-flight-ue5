#include "DragonHuntSfx.h"
#include "DragonFlight.h"
#include "DragonSfx.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"

// The hunt's sounds (ROADMAP M2; SYS_Hunters §9.4), synthesised the way DragonSfx.cpp makes every
// one-shot: 48 kHz mono PCM, a few variants rendered once on first use, played through
// DragonSfx::PlayPcm (a fresh procedural wave per voice). Nothing here is a recording, so nothing
// needs licensing, and every sound is ORIGINAL: a cow-horn lur, cloth and rope, a frame drum.
//
// Tone (STORY_BIBLE §2): nothing here sounds like harm. A man knocked flat is a soft thump on turf,
// never a crack; the dragon's huff is a seal's chesty exhale, never a shriek.

namespace
{
	constexpr int32 RATE = 48000;
	constexpr float TwoPi = 2.f * PI;

	struct FRng
	{
		uint32 S;
		explicit FRng(uint32 Seed) : S(Seed * 2654435761u + 1u) {}
		float U() { S = S * 1664525u + 1013904223u; return ((S >> 8) & 0xFFFF) / 65535.f; }   // 0..1
		float N() { return U() * 2.f - 1.f; }                                                  // -1..1
	};

	/** One-pole low-pass coefficient for a cutoff in Hz (as DragonSfx.cpp). */
	float LpK(float Hz) { return 1.f - FMath::Exp(-2.f * PI * FMath::Max(Hz, 1.f) / RATE); }

	void Normalise(TArray<float>& X, float Peak)
	{
		float M = 1e-6f;
		for (float V : X) M = FMath::Max(M, FMath::Abs(V));
		const float G = Peak / M;
		for (float& V : X) V *= G;
	}

	TArray<int16> ToPCM(const TArray<float>& X)
	{
		TArray<int16> Out; Out.SetNumUninitialized(X.Num());
		// soft clip so the loudest moments saturate like a real recording, not a digital edge
		for (int32 i = 0; i < X.Num(); ++i) Out[i] = (int16)(FMath::Clamp(FMath::Tanh(X[i] * 1.2f) / FMath::Tanh(1.2f), -1.f, 1.f) * 30000.f);
		return Out;
	}

	/** Fades the last Seconds to zero so no voice ever clicks off. */
	void FadeTail(TArray<float>& X, float Seconds)
	{
		const int32 N = X.Num();
		const int32 F0 = FMath::Max(0, N - (int32)(Seconds * RATE));
		for (int32 i = F0; i < N; ++i) X[i] *= (float)(N - i) / FMath::Max(1, N - F0);
	}

	/**
	 * RBJ biquad. The one-pole filters DragonSfx uses can't make a formant: a horn's colour IS its
	 * resonances (the bell and the player's mouth), so the hunt needs real band-passes.
	 */
	struct FBiquad
	{
		float B0 = 1.f, B1 = 0.f, B2 = 0.f, A1 = 0.f, A2 = 0.f;
		float X1 = 0.f, X2 = 0.f, Y1 = 0.f, Y2 = 0.f;

		/** Band-pass with 0 dB peak at Hz. */
		void BandPass(float Hz, float Q)
		{
			const float W = TwoPi * FMath::Clamp(Hz, 10.f, RATE * 0.45f) / RATE;
			const float Alpha = FMath::Sin(W) / (2.f * FMath::Max(Q, 0.1f));
			const float A0 = 1.f + Alpha;
			B0 = Alpha / A0; B1 = 0.f; B2 = -Alpha / A0;
			A1 = -2.f * FMath::Cos(W) / A0; A2 = (1.f - Alpha) / A0;
		}
		float Run(float X)
		{
			const float Y = B0 * X + B1 * X1 + B2 * X2 - A1 * Y1 - A2 * Y2;
			X2 = X1; X1 = X; Y2 = Y1; Y1 = Y;
			return Y;
		}
	};

	/** PolyBLEP: takes the alias off the sawtooth's jump, so the lur's buzz stays round, not fizzy. */
	float PolyBlep(float T, float Dt)
	{
		if (T < Dt) { T /= Dt; return T + T - T * T - 1.f; }
		if (T > 1.f - Dt) { T = (T - 1.f) / Dt; return T * T + T + T + 1.f; }
		return 0.f;
	}

	/**
	 * A little open-air space: three feedback combs and an all-pass, short enough to read as a
	 * moor and a treeline answering, not a hall. Rendering happens once, so the delay lines are
	 * plain arrays allocated here.
	 */
	void AddSpace(TArray<float>& X, float Wet, uint32 Seed)
	{
		FRng R(Seed);
		const int32 D[3] = { (int32)(RATE * (0.037f + 0.004f * R.U())), (int32)(RATE * (0.053f + 0.004f * R.U())), (int32)(RATE * (0.071f + 0.005f * R.U())) };
		const float G[3] = { 0.62f, 0.58f, 0.55f };
		TArray<float> Line[3];
		int32 Pos[3] = { 0, 0, 0 };
		for (int32 k = 0; k < 3; ++k) Line[k].SetNumZeroed(D[k]);
		const int32 Ad = (int32)(RATE * 0.011f);
		TArray<float> ALine; ALine.SetNumZeroed(Ad);
		int32 APos = 0;
		float Damp[3] = { 0.f, 0.f, 0.f };
		const float KDamp = LpK(3200.f);
		for (int32 i = 0; i < X.Num(); ++i)
		{
			float S = 0.f;
			for (int32 k = 0; k < 3; ++k)
			{
				const float Y = Line[k][Pos[k]];
				// air and grass take the top off each reflection
				Damp[k] += (Y - Damp[k]) * KDamp;
				Line[k][Pos[k]] = X[i] + Damp[k] * G[k];
				Pos[k] = (Pos[k] + 1) % D[k];
				S += Y;
			}
			S *= 0.33f;
			const float Ay = ALine[APos];
			const float Ain = S + Ay * 0.5f;
			ALine[APos] = Ain;
			APos = (APos + 1) % Ad;
			X[i] += (Ay - Ain * 0.5f) * Wet;
		}
	}

	// ---- Horn --------------------------------------------------------------------------------
	// A cow-horn lur blown across a moor: a lip-buzz (a band-limited sawtooth, 150-190 Hz) that
	// starts a little flat and settles onto the note, coloured by two formants (500 Hz, 1,100 Hz),
	// with a breathy rush at each note's attack and a thread of breath under the tone. The pattern
	// is the call (SYS_Hunters §3.7): readable at a distance because the RHYTHM carries, not the pitch.
	struct FHornNote { float Start, Dur, F0, F1; };

	int32 HornNotes(EHornCall Call, float F, FHornNote Out[4])
	{
		switch (Call)
		{
		case EHornCall::Sighted:  Out[0] = { 0.00f, 2.40f, F, F }; return 1;                                   // one long
		case EHornCall::Converge: Out[0] = { 0.00f, 0.45f, F, F }; Out[1] = { 0.65f, 0.45f, F, F }; return 2;  // two short
		case EHornCall::Down:
			Out[0] = { 0.00f, 0.38f, F, F }; Out[1] = { 0.55f, 0.38f, F, F }; Out[2] = { 1.10f, 0.38f, F, F };   // three short
			return 3;
		case EHornCall::Away:
			Out[0] = { 0.00f, 1.00f, F, F }; Out[1] = { 1.20f, 0.35f, F, F }; Out[2] = { 1.75f, 0.80f, F, F };   // long-short-long
			return 3;
		case EHornCall::Rise:     Out[0] = { 0.00f, 2.10f, 150.f, 190.f }; return 1;                         // a rising glide
		default:                  Out[0] = { 0.00f, 1.00f, F, F }; return 1;
		}
	}

	TArray<int16> MakeHorn(EHornCall Call, uint32 Seed)
	{
		FRng R(Seed);
		const float F = 158.f + 24.f * R.U();     // each horn its own note inside 150-190 Hz
		FHornNote Notes[4];
		const int32 NumNotes = HornNotes(Call, F, Notes);
		const float End = Notes[NumNotes - 1].Start + Notes[NumNotes - 1].Dur;
		const float Len = End + 1.1f;             // the moor's answer after the last note
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);

		FBiquad F1, F2, Br;
		F1.BandPass(500.f, 3.5f);
		F2.BandPass(1100.f, 5.f);
		Br.BandPass(1150.f, 1.4f);
		float Ph = 0.f, Body = 0.f, Body2 = 0.f, Drift = 0.f, Out = 0.f, Dc = 0.f;
		const float KBody = LpK(700.f), KOut = LpK(3800.f), KDc = LpK(25.f);
		const float VibHz = 4.6f + 0.8f * R.U();
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			// which note, and where in it
			float Gate = 0.f, Freq = F, Since = 99.f;
			for (int32 k = 0; k < NumNotes; ++k)
			{
				const FHornNote& Nt = Notes[k];
				const float u = t - Nt.Start;
				if (u < -0.001f || u > Nt.Dur + 0.15f) continue;
				// 60 ms swell in, 140 ms fall away (a breath running out, not a gate)
				const float A = FMath::Clamp(u / 0.06f, 0.f, 1.f);
				const float Rl = u > Nt.Dur ? FMath::Clamp(1.f - (u - Nt.Dur) / 0.15f, 0.f, 1.f) : 1.f;
				const float G = A * A * (3.f - 2.f * A) * Rl * Rl;
				if (G > Gate)
				{
					Gate = G;
					Since = u;
					const float P = FMath::Clamp(u / FMath::Max(Nt.Dur, 0.01f), 0.f, 1.f);
					Freq = FMath::Lerp(Nt.F0, Nt.F1, P * P * (3.f - 2.f * P));
				}
			}
			// the lip finds the note: 6 % flat at the attack, settled in 80 ms; a slow player's vibrato later
			const float Scoop = 1.f - 0.06f * FMath::Exp(-Since / 0.03f);
			const float Vib = 1.f + 0.006f * FMath::Sin(TwoPi * VibHz * t) * FMath::SmoothStep(0.25f, 0.6f, Since);
			Drift += (R.N() * 0.002f - Drift) * 0.0005f;
			const float Fq = Freq * Scoop * Vib * (1.f + Drift);
			const float Dt = Fq / RATE;
			Ph += Dt; if (Ph >= 1.f) Ph -= 1.f;
			const float Saw = (2.f * Ph - 1.f - PolyBlep(Ph, Dt)) * Gate;
			// the formants carry the colour; a low-passed share of the buzz gives the horn its body
			Body += (Saw - Body) * KBody; Body2 += (Body - Body2) * KBody;
			const float Tone = F1.Run(Saw) * 2.2f + F2.Run(Saw) * 1.3f + Body2 * 0.55f;
			// breath: a rush at each attack, then a thread under the tone
			const float BreathAmt = Gate > 0.f ? (0.08f + 0.55f * FMath::Exp(-Since / 0.045f)) * FMath::Max(Gate, 0.35f) : 0.f;
			const float Breath = Br.Run(R.N()) * BreathAmt * 2.f;
			// overblown a little when loud: brass-like brightening
			const float S = FMath::Tanh((Tone + Breath) * 1.1f);
			Out += (S - Out) * KOut;
			// DC blocker: a gated buzz through the saturator leans to one side
			Dc += (Out - Dc) * KDc;
			X[i] = Out - Dc;
		}
		AddSpace(X, 0.28f, Seed + 7);
		FadeTail(X, 0.25f);
		Normalise(X, 0.92f);
		return ToPCM(X);
	}

	// ---- Net whirr: the fleyg-net swung round the head in the 0.8 s wind-up (the TELL) --------------
	TArray<int16> MakeWhirr(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.9f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad Bp;
		float Lp = 0.f;
		const float Ph0 = R.U() * 0.2f;
		const float FlutHz = 16.f + 3.f * R.U();
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			// 1.25 Hz: the net's swing passes the ear once per turn, swelling as it comes round
			const float Swing = 0.5f - 0.5f * FMath::Cos(TwoPi * (1.25f * t + Ph0));
			// the band rises as the net comes toward you (a Doppler you hear as "whoom")
			if ((i & 31) == 0) Bp.BandPass(420.f + 900.f * Swing, 1.3f);
			const float W = R.N();
			Lp += (W - Lp) * LpK(2600.f);
			// rope and mesh fluttering in the air: an 18 Hz roughness
			const float Flut = 0.7f + 0.3f * FMath::Sin(TwoPi * FlutHz * t);
			const float Env = FMath::Clamp(t / 0.12f, 0.f, 1.f) * (t > Len - 0.12f ? (Len - t) / 0.12f : 1.f);
			X[i] = Bp.Run(Lp) * (0.25f + 0.95f * Swing) * Flut * Env * 3.f;
		}
		Normalise(X, 0.85f);
		return ToPCM(X);
	}

	// ---- Net whoosh: release, a short low whoosh ------------------------------------------------
	TArray<int16> MakeWhoosh(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.42f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		float L1 = 0.f, L2 = 0.f, H = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			const float Cut = FMath::Lerp(1800.f, 280.f, FMath::Min(1.f, t / 0.3f));
			H += (W - H) * LpK(120.f);
			L1 += ((W - H) - L1) * LpK(Cut); L2 += (L1 - L2) * LpK(Cut * 1.2f);
			const float Env = FMath::Clamp(t / 0.025f, 0.f, 1.f) * FMath::Exp(-FMath::Max(0.f, t - 0.04f) * 9.f);
			X[i] = L2 * Env * 6.f;
		}
		FadeTail(X, 0.05f);
		Normalise(X, 0.8f);
		return ToPCM(X);
	}

	// ---- Net snap: the bloom, a cloth-snap crack (STORY_BIBLE §6.4) -----------------------------
	TArray<int16> MakeSnap(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.32f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		float H = 0.f, Lp = 0.f;
		FBiquad Ring;
		Ring.BandPass(190.f + 40.f * R.U(), 6.f);
		const float Second = 0.022f + 0.01f * R.U();    // the mesh's far edge snapping taut a beat later
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			H += (W - H) * LpK(1500.f);
			const float Hp = W - H;
			// the crack: broadband, 2-3 ms, then a second smaller one
			float Crack = Hp * FMath::Exp(-t / 0.0025f) * 1.6f;
			if (t >= Second) Crack += Hp * FMath::Exp(-(t - Second) / 0.003f) * 0.9f;
			// the cloth "fwap": a body of low-mid noise
			Lp += (W - Lp) * LpK(1800.f);
			const float Flap = Lp * FMath::Exp(-t / 0.02f) * FMath::Clamp(t / 0.001f, 0.f, 1.f) * 2.f;
			// the rope ringing for a moment
			const float Rg = Ring.Run(Crack) * 3.f * FMath::Exp(-t / 0.06f);
			X[i] = Crack + Flap + Rg;
		}
		FadeTail(X, 0.06f);
		Normalise(X, 0.95f);
		return ToPCM(X);
	}

	// ---- Net thump: a net striking him: a heavy damp slap with rope creak -------------------------
	TArray<int16> MakeThump(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.7f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		float L1 = 0.f, L2 = 0.f, PulseT = 0.f;
		double Ph = 0.0;
		FBiquad Creak1, Creak2;
		Creak1.BandPass(780.f + 120.f * R.U(), 7.f);
		Creak2.BandPass(1650.f + 200.f * R.U(), 8.f);
		float CreakRate = 70.f + 30.f * R.U();
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			// the slap: wet tarred cord on hide, low and damp
			Ph += (70.f + 50.f * FMath::Exp(-t * 30.f)) / RATE;
			const float Body = FMath::Sin(TwoPi * Ph) * FMath::Exp(-t * 14.f) * FMath::Clamp(t / 0.003f, 0.f, 1.f);
			L1 += (W - L1) * LpK(900.f); L2 += (L1 - L2) * LpK(700.f);
			const float Slap = L2 * 9.f * FMath::Exp(-t * 22.f);
			// rope creak: stick-slip pulses into two wooden resonances, after the hit
			float Cr = 0.f;
			if (t > 0.07f && t < 0.6f)
			{
				CreakRate += R.N() * 0.6f;
				CreakRate = FMath::Clamp(CreakRate, 50.f, 120.f);
				PulseT += CreakRate / RATE;
				float Pulse = 0.f;
				if (PulseT >= 1.f) { PulseT -= 1.f; Pulse = 0.6f + 0.4f * R.U(); }
				const float Ce = FMath::Sin(PI * FMath::Clamp((t - 0.07f) / 0.53f, 0.f, 1.f));
				Cr = (Creak1.Run(Pulse) * 1.2f + Creak2.Run(Pulse) * 0.6f) * Ce * 0.9f * 30.f;   // make-up gain (see MakeCreak)
			}
			X[i] = Body * 1.1f + Slap + Cr;
		}
		FadeTail(X, 0.06f);
		Normalise(X, 0.9f);
		return ToPCM(X);
	}

	// ---- Net cast: the throw-net's wind-up (its tell, playtest round 1: it had none) -------------
	// A weighted net gathered and shaken out over the arm: a rough mesh rustle that swells as the
	// arm swings back, and the sinker stones knocking together (dry clacks, 1.8-3.2 kHz, in two
	// clusters as the bundle is hefted). ~1 s, so it reads from behind him before the cast.
	TArray<int16> MakeCast(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 1.05f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad Mesh, Clack1, Clack2;
		Mesh.BandPass(900.f + 200.f * R.U(), 0.9f);
		Clack1.BandPass(1900.f + 300.f * R.U(), 14.f);
		Clack2.BandPass(3000.f + 300.f * R.U(), 16.f);
		// the clacks: two hefts of the bundle, each a little rattle of 3-5 stones
		float ClackAt[10];
		int32 NumClacks = 0;
		for (int32 h = 0; h < 2; ++h)
		{
			const float T0 = h == 0 ? 0.08f + 0.05f * R.U() : 0.55f + 0.08f * R.U();
			const int32 K = 3 + (int32)(R.U() * 2.99f);
			for (int32 k = 0; k < K && NumClacks < 10; ++k) ClackAt[NumClacks++] = T0 + 0.025f * k + 0.018f * R.U();
		}
		float Lp = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			// the shake: rough (a 23 Hz roughness of cord on cord), swelling with the backswing
			Lp += (W - Lp) * LpK(3000.f);
			const float Swell = FMath::SmoothStep(0.f, 0.35f, t) * (0.55f + 0.45f * FMath::Sin(PI * FMath::Clamp((t - 0.2f) / 0.8f, 0.f, 1.f)));
			const float Rough = 0.6f + 0.4f * FMath::Abs(FMath::Sin(TwoPi * 23.f * t));
			const float Fade = t > Len - 0.1f ? (Len - t) / 0.1f : 1.f;
			float S = Mesh.Run(Lp) * Swell * Rough * Fade * 2.2f;
			// the sinkers
			float Imp = 0.f;
			for (int32 k = 0; k < NumClacks; ++k)
			{
				const float Dt = t - ClackAt[k];
				if (Dt >= 0.f && Dt < 0.004f) Imp += W * (1.f - Dt / 0.004f);
			}
			S += (Clack1.Run(Imp) * 9.f + Clack2.Run(Imp) * 6.f);
			X[i] = S;
		}
		FadeTail(X, 0.05f);
		Normalise(X, 0.8f);
		return ToPCM(X);
	}

	// ---- Grunt: the caster's effort on the throw (a voiced "hnh", never a cry) -------------------
	TArray<int16> MakeGrunt(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.38f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad F1, F2, Nasal;
		F1.BandPass(420.f + 60.f * R.U(), 4.f);
		F2.BandPass(1150.f + 150.f * R.U(), 5.f);
		Nasal.BandPass(250.f, 3.f);
		const float F0 = 105.f + 25.f * R.U();
		double Ph = 0.0;
		float Out = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			// pitch: a push up then a fall (effort), with a little jitter
			const float F = F0 * (1.f + 0.18f * FMath::Exp(-t * 14.f) - 0.12f * FMath::Clamp(t / Len, 0.f, 1.f)) * (1.f + 0.01f * R.N());
			const float Dt = F / RATE;
			Ph += Dt;
			if (Ph >= 1.0) Ph -= 1.0;
			const float Saw = (float)(2.0 * Ph - 1.0) - PolyBlep((float)Ph, Dt);
			const float Breath = R.N() * 0.25f;
			const float Env = FMath::Clamp(t / 0.03f, 0.f, 1.f) * FMath::Exp(-FMath::Max(0.f, t - 0.08f) * 7.f);
			const float V = (Saw + Breath) * Env;
			const float S = F1.Run(V) * 1.4f + F2.Run(V) * 0.7f + Nasal.Run(V) * 0.9f;
			Out += (S - Out) * LpK(2600.f);
			X[i] = Out;
		}
		FadeTail(X, 0.05f);
		Normalise(X, 0.7f);
		return ToPCM(X);
	}

	// ---- Groan: a winded man on his back (the knock-down's beats), a low "mmh" falling away ------
	TArray<int16> MakeGroan(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.95f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad F1, F2, Nasal;
		F1.BandPass(360.f + 50.f * R.U(), 3.5f);
		F2.BandPass(950.f + 120.f * R.U(), 4.f);
		Nasal.BandPass(230.f, 2.5f);
		const float F0 = 92.f + 18.f * R.U();
		double Ph = 0.0;
		float Out = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			// a slow rise and a long fall: effort, then letting it go
			const float F = F0 * (1.f + 0.10f * FMath::Sin(FMath::Min(t / Len, 1.f) * UE_PI) - 0.15f * (t / Len)) * (1.f + 0.012f * R.N());
			const float Dt = F / RATE;
			Ph += Dt;
			if (Ph >= 1.0) Ph -= 1.0;
			const float Saw = (float)(2.0 * Ph - 1.0) - PolyBlep((float)Ph, Dt);
			const float Breath = R.N() * (0.2f + 0.35f * (t / Len));
			const float Env = FMath::Clamp(t / 0.12f, 0.f, 1.f) * FMath::Clamp((Len - t) / 0.45f, 0.f, 1.f);
			const float V = (Saw * 0.8f + Breath) * Env;
			const float S = F1.Run(V) * 1.2f + F2.Run(V) * 0.45f + Nasal.Run(V) * 1.1f;
			Out += (S - Out) * LpK(1800.f);
			X[i] = Out;
		}
		FadeTail(X, 0.1f);
		Normalise(X, 0.55f);
		return ToPCM(X);
	}

	// ---- Haul drum: the chant's beat (a frame drum), accent on the heaves -----------------------
	TArray<int16> MakeDrum(uint32 Seed, bool bAccent)
	{
		FRng R(Seed);
		const float Len = 0.75f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		double Ph = 0.0, Ph2 = 0.0;
		FBiquad Skin;
		Skin.BandPass(1150.f + 150.f * R.U(), 1.8f);
		float Lp = 0.f;
		const float Top = bAccent ? 104.f : 116.f, Rest = bAccent ? 74.f : 84.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			// the membrane: a pitch that drops as the skin relaxes after the strike
			Ph += FMath::Lerp(Rest, Top, FMath::Exp(-t * 28.f)) / RATE;
			Ph2 += FMath::Lerp(Rest, Top, FMath::Exp(-t * 28.f)) * 1.59f / RATE;    // the first overtone of a drumhead
			const float Mem = (FMath::Sin(TwoPi * Ph) + 0.25f * FMath::Sin(TwoPi * Ph2) * FMath::Exp(-t * 9.f)) * FMath::Exp(-t * (bAccent ? 5.2f : 6.5f)) * FMath::Clamp(t / 0.002f, 0.f, 1.f);
			// the hand on the skin
			const float Slap = Skin.Run(W) * FMath::Exp(-t / (bAccent ? 0.022f : 0.014f)) * (bAccent ? 2.2f : 1.4f);
			// a little room boom
			Lp += (Mem - Lp) * LpK(160.f);
			X[i] = Mem * 1.1f + Slap + Lp * 0.6f;
		}
		FadeTail(X, 0.08f);
		Normalise(X, bAccent ? 0.95f : 0.75f);
		return ToPCM(X);
	}

	// ---- Knockdown: a body on turf, a soft thump (never a crack) --------------------------------
	TArray<int16> MakeKnock(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.6f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		double Ph = 0.0;
		float L1 = 0.f, L2 = 0.f, RusH = 0.f, Out = 0.f;
		const float KOut = LpK(1500.f);    // nothing bright: no crack, ever
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			Ph += (48.f + 30.f * FMath::Exp(-t * 20.f)) / RATE;
			const float Body = FMath::Sin(TwoPi * Ph) * FMath::Exp(-t * 11.f) * FMath::Clamp(t / 0.008f, 0.f, 1.f);
			L1 += (W - L1) * LpK(260.f); L2 += (L1 - L2) * LpK(200.f);
			const float Turf = L2 * 8.f * FMath::Exp(-t * 12.f) * FMath::Clamp(t / 0.006f, 0.f, 1.f);
			// hide and wadmal settling, a rustle after
			RusH += (W - RusH) * LpK(500.f);
			const float Rus = (W - RusH) * 0.25f * FMath::SmoothStep(0.03f, 0.08f, t) * FMath::Exp(-FMath::Max(0.f, t - 0.08f) * 7.f);
			const float S = Body * 1.2f + Turf + Rus;
			Out += (S - Out) * KOut;
			X[i] = Out;
		}
		FadeTail(X, 0.06f);
		Normalise(X, 0.8f);
		return ToPCM(X);
	}

	// ---- Huff: his seal-like chest huff (C32: no shriek) ------------------------------------------
	TArray<int16> MakeHuff(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 1.0f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad Chest, Throat;
		Chest.BandPass(300.f + 30.f * R.U(), 3.f);
		Throat.BandPass(620.f + 60.f * R.U(), 2.2f);
		double Ph = 0.0;
		float Out = 0.f;
		const float KOut = LpK(1200.f);
		const float T2 = 0.32f + 0.05f * R.U();     // the seal's second, smaller push of air
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			const float E1 = FMath::Clamp(t / 0.03f, 0.f, 1.f) * FMath::Exp(-t * 6.f);
			const float E2 = t > T2 ? FMath::Clamp((t - T2) / 0.03f, 0.f, 1.f) * FMath::Exp(-(t - T2) * 8.f) * 0.55f : 0.f;
			const float Env = E1 + E2;
			// a low rumble in the chest under the breath, rough like a big animal's
			Ph += (95.f + 25.f * Env) / RATE;
			const float Rough = 0.65f + 0.35f * FMath::Abs(R.N());
			const float Rumble = FMath::Sin(TwoPi * Ph) * Rough * Env * 0.3f;
			const float Air = (Chest.Run(W) * 4.5f + Throat.Run(W) * 1.6f) * Env;
			const float S = Air + Rumble;
			Out += (S - Out) * KOut;
			X[i] = Out;
		}
		FadeTail(X, 0.1f);
		Normalise(X, 0.9f);
		return ToPCM(X);
	}

	// ---- Tail sweep: a heavy swish through grass -------------------------------------------------
	TArray<int16> MakeSweep(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 0.75f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad Bp;
		float Lp = 0.f, GrassH = 0.f, Gate = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			const float P = FMath::Clamp(t / 0.55f, 0.f, 1.f);
			// the tail coming round: the band sweeps up past the ear and back down
			if ((i & 31) == 0) Bp.BandPass(380.f + 1100.f * FMath::Sin(PI * P) + 150.f * P, 1.1f);
			Lp += (W - Lp) * LpK(3000.f);
			const float Env = FMath::Sin(PI * FMath::Clamp(t / 0.6f, 0.f, 1.f));
			const float Swish = Bp.Run(Lp) * Env * Env * 3.2f;
			// grass and heather ripped through: a crackly rustle in random grains
			GrassH += (W - GrassH) * LpK(1800.f);
			if (R.U() < 0.004f) Gate = 0.5f + 0.5f * R.U();
			Gate *= 0.996f;
			const float Grass = (W - GrassH) * Gate * Env * 0.7f;
			X[i] = Swish + Grass;
		}
		FadeTail(X, 0.06f);
		Normalise(X, 0.85f);
		return ToPCM(X);
	}

	// ---- Cart creak: wood and iron straining as the cage rocks ------------------------------------
	TArray<int16> MakeCreak(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 1.25f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		FBiquad W1, W2, W3;
		W1.BandPass(430.f + 60.f * R.U(), 9.f);
		W2.BandPass(1080.f + 120.f * R.U(), 10.f);
		W3.BandPass(2250.f + 200.f * R.U(), 12.f);
		float PulseT = 0.f, Rate = 45.f + 20.f * R.U();
		const float Swell = 0.35f + 0.2f * R.U();
		// iron bands: a few inharmonic partials struck once when the frame shifts
		const float ClankT = 0.25f + 0.5f * R.U();
		const float Part[3] = { 610.f + 40.f * R.U(), 1460.f + 90.f * R.U(), 2390.f + 120.f * R.U() };
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			// stick-slip: the pulse rate wanders up as the joint loads, then lets go
			const float Load = FMath::Sin(PI * FMath::Clamp(t / (Len - 0.15f), 0.f, 1.f));
			Rate = FMath::Clamp(Rate + R.N() * 1.2f + (Load - 0.5f) * 0.05f, 35.f, 140.f);
			PulseT += Rate / RATE;
			float Pulse = 0.f;
			if (PulseT >= 1.f) { PulseT -= 1.f; Pulse = (0.5f + 0.5f * R.U()) * Load; }
			// (0 dB-peak band-passes at Q 9-12 pass a sparse pulse train at ~1/40: made up here)
			const float Wood = (W1.Run(Pulse) * 2.f + W2.Run(Pulse) * 1.3f + W3.Run(Pulse) * 0.5f) * 40.f;
			float Iron = 0.f;
			if (t >= ClankT)
			{
				const float u = t - ClankT;
				for (int32 k = 0; k < 3; ++k) Iron += FMath::Sin(TwoPi * Part[k] * u) * FMath::Exp(-u * (5.f + 3.f * k)) / (1.f + k);
				Iron *= 0.3f * FMath::Clamp(u / 0.002f, 0.f, 1.f);
			}
			X[i] = Wood * (Swell + Load) + Iron;
		}
		FadeTail(X, 0.1f);
		Normalise(X, 0.85f);
		return ToPCM(X);
	}

	// ---- Bars: the guard banging the cage bars (night route) -------------------------------------
	TArray<int16> MakeBars(uint32 Seed)
	{
		FRng R(Seed);
		const float Len = 1.5f;
		const int32 N = (int32)(Len * RATE);
		TArray<float> X; X.SetNumZeroed(N);
		const float Hit[3] = { 0.f, 0.36f + 0.04f * R.U(), 0.74f + 0.05f * R.U() };
		const float Part[4] = { 380.f + 30.f * R.U(), 1020.f + 60.f * R.U(), 1870.f + 90.f * R.U(), 2950.f + 120.f * R.U() };
		FBiquad Knock;
		Knock.BandPass(700.f + 80.f * R.U(), 2.5f);
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			float S = 0.f;
			for (int32 h = 0; h < 3; ++h)
			{
				const float u = t - Hit[h];
				if (u < 0.f) continue;
				const float Amp = h == 2 ? 1.f : 0.8f;
				// the oak: a dull knock
				S += W * FMath::Exp(-u / 0.008f) * 1.2f * Amp;
				// the iron band ringing on
				float Ring = 0.f;
				for (int32 k = 0; k < 4; ++k) Ring += FMath::Sin(TwoPi * Part[k] * u + k) * FMath::Exp(-u * (4.f + 2.5f * k)) / (1.f + 0.6f * k);
				S += Ring * 0.45f * Amp * FMath::Clamp(u / 0.001f, 0.f, 1.f);
			}
			X[i] = Knock.Run(S) * 1.5f + S * 0.4f;
		}
		FadeTail(X, 0.15f);
		Normalise(X, 0.9f);
		return ToPCM(X);
	}

	constexpr int32 NumCalls = (int32)EHornCall::Count;

	/** Which sound a set holds (the bank renders by kind; Make is the only switch on it). */
	enum class ESet : uint8 { Whirr, Whoosh, Snap, Thump, Drum, DrumAccent, Knock, Huff, Sweep, Creak, Bars, Cast, Grunt, Horn0, Groan = Horn0 + NumCalls, Count };   // (Groan after the horns: their seeds stay)

	TArray<int16> Make(ESet Set, uint32 Index)
	{
		const uint32 Seed = 201 + 10 * (uint32)Set + Index;
		switch (Set)
		{
		case ESet::Whirr:      return MakeWhirr(Seed);
		case ESet::Whoosh:     return MakeWhoosh(Seed);
		case ESet::Snap:       return MakeSnap(Seed);
		case ESet::Thump:      return MakeThump(Seed);
		case ESet::Drum:       return MakeDrum(Seed, false);
		case ESet::DrumAccent: return MakeDrum(Seed, true);
		case ESet::Knock:      return MakeKnock(Seed);
		case ESet::Huff:       return MakeHuff(Seed);
		case ESet::Sweep:      return MakeSweep(Seed);
		case ESet::Creak:      return MakeCreak(Seed);
		case ESet::Bars:       return MakeBars(Seed);
		case ESet::Cast:       return MakeCast(Seed);
		case ESet::Grunt:      return MakeGrunt(Seed);
		case ESet::Groan:      return MakeGroan(Seed);
		default:               return MakeHorn((EHornCall)((int32)Set - (int32)ESet::Horn0), Seed);
		}
	}

	/**
	 * The bank (~60 s of audio, ~5.5 MB when full). Rendering all of it at once costs a quarter of a
	 * second: a hitch on the first horn of the game. So each set GROWS by one variant per play until it
	 * has its 3 (horns 2): the first net costs one ~2 ms render, the first horn one ~15 ms render,
	 * and the variety arrives over the next few plays. Game thread only, like the rest of DragonSfx.
	 */
	struct FHuntBank
	{
		TArray<TArray<int16>> Sets[(int32)ESet::Count];
		uint32 Pick = 1;
	};
	FHuntBank& Bank() { static FHuntBank B; return B; }

	/** The variant to play now (rendering one more first while the set is still growing). */
	const TArray<int16>& Variant(ESet Set)
	{
		FHuntBank& B = Bank();
		TArray<TArray<int16>>& V = B.Sets[(int32)Set];
		const int32 Want = ((int32)Set >= (int32)ESet::Horn0 && Set != ESet::Groan) ? 2 : 3;
		if (V.Num() < Want)
		{
			const double T0 = FPlatformTime::Seconds();
			V.Add(Make(Set, (uint32)V.Num()));
			UE_LOG(LogDragon, Verbose, TEXT("[Hunt] sfx set %d variant %d rendered in %.1f ms"), (int32)Set, V.Num() - 1, (FPlatformTime::Seconds() - T0) * 1000.0);
			return V.Last();
		}
		return V[(B.Pick++) % V.Num()];
	}

	/**
	 * The voice budget (SYS_Hunters §9.4: max 12 hunt voices). DragonSfx::PlayPcm hands back no
	 * component, so a voice can't be cut once started; instead each started voice is booked until its
	 * PCM has played out, and a new one is refused while 12 are booked. The exception is a sound right
	 * at the listener (or 2D, the chant): missing a net that hits HIM is worse than a 13th voice, so those
	 * may borrow up to 2 extra. Far sounds are what gets dropped, which is what the ear drops anyway.
	 */
	struct FVoices
	{
		static constexpr int32 Max = 12;
		static constexpr int32 Borrow = 2;
		TWeakObjectPtr<UWorld> World;
		double End[Max + Borrow];
		int32 Num = 0;
	};
	FVoices& Voices() { static FVoices V; return V; }

	bool ListenerCm(UWorld* W, FVector& Out)
	{
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return false;
		Out = PC->PlayerCameraManager->GetCameraLocation();
		return true;
	}

	/** Books a voice of Seconds; false when the budget is spent (the caller drops the sound). */
	bool BookVoice(UWorld* W, float Seconds, bool bClose)
	{
		FVoices& V = Voices();
		if (V.World.Get() != W) { V.World = W; V.Num = 0; }
		const double Now = W->GetAudioTimeSeconds();
		for (int32 i = V.Num - 1; i >= 0; --i)
			if (V.End[i] <= Now) V.End[i] = V.End[--V.Num];
		const int32 Cap = bClose ? FVoices::Max + FVoices::Borrow : FVoices::Max;
		if (V.Num >= Cap) return false;
		V.End[V.Num++] = Now + Seconds;
		return true;
	}

	bool IsClose(UWorld* W, const FVector& AtCm)
	{
		FVector L;
		return ListenerCm(W, L) && FVector::DistSquared(L, AtCm) < FMath::Square(30.f * DragonUnits::M);
	}

	float PitchJitter(float Spread)
	{
		FHuntBank& B = Bank();
		++B.Pick;
		return 1.f + Spread * (((B.Pick * 7) % 11) / 5.f - 1.f);
	}

	void Play(const UObject* Ctx, ESet Set, const FVector& AtCm, float Volume, float PitchSpread, bool bFar)
	{
		UWorld* W = Ctx ? Ctx->GetWorld() : nullptr;
		if (!W) return;
		const float Pitch = PitchJitter(PitchSpread);
		// Book first: a refused voice must not cost a render either.
		const bool bClose = IsClose(W, AtCm);
		const TArray<TArray<int16>>& Have = Bank().Sets[(int32)Set];
		const float Guess = Have.Num() ? (float)Have[0].Num() / RATE / Pitch : 3.5f;
		if (!BookVoice(W, Guess, bClose)) return;
		DragonSfx::PlayPcm(Ctx, Variant(Set), AtCm, Volume, Pitch, bFar);
	}

	void Play2D(const UObject* Ctx, ESet Set, float Volume, float PitchSpread)
	{
		UWorld* W = Ctx ? Ctx->GetWorld() : nullptr;
		if (!W) return;
		const float Pitch = PitchJitter(PitchSpread);
		const TArray<TArray<int16>>& Have = Bank().Sets[(int32)Set];
		const float Guess = Have.Num() ? (float)Have[0].Num() / RATE / Pitch : 1.f;
		if (!BookVoice(W, Guess, true)) return;
		DragonSfx::PlayPcm2D(Ctx, Variant(Set), Volume, Pitch);
	}
}

float DragonHuntSfx::HornSeconds(EHornCall Call)
{
	// How long the horn-man holds the HornBlow pose (the pattern, not its echo).
	switch (Call)
	{
	case EHornCall::Sighted:  return 2.5f;
	case EHornCall::Converge: return 1.2f;
	case EHornCall::Down:     return 1.6f;
	case EHornCall::Away:     return 2.6f;
	case EHornCall::Rise:     return 2.2f;
	default:                  return 1.5f;
	}
}

void DragonHuntSfx::Horn(const UObject* Ctx, const FVector& AtCm, EHornCall Call)
{
	const int32 c = FMath::Clamp((int32)Call, 0, NumCalls - 1);
	// Far attenuation: a horn is meant to be heard across the island (1.5 km by the rules).
	Play(Ctx, (ESet)((int32)ESet::Horn0 + c), AtCm, 1.f, 0.015f, true);
}

void DragonHuntSfx::NetWhirr(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Whirr, AtCm, 0.6f, 0.04f, false); }
void DragonHuntSfx::NetCast(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Cast, AtCm, 0.7f, 0.05f, false); }
void DragonHuntSfx::Grunt(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Grunt, AtCm, 0.55f, 0.08f, false); }
void DragonHuntSfx::NetWhoosh(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Whoosh, AtCm, 0.65f, 0.05f, false); }
void DragonHuntSfx::NetSnap(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Snap, AtCm, 0.85f, 0.05f, false); }
void DragonHuntSfx::NetThump(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Thump, AtCm, 0.95f, 0.04f, false); }
void DragonHuntSfx::Knockdown(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Knock, AtCm, 0.6f, 0.06f, false); }
void DragonHuntSfx::Groan(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Groan, AtCm, 0.45f, 0.08f, false); }
void DragonHuntSfx::Huff(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Huff, AtCm, 0.95f, 0.03f, false); }
void DragonHuntSfx::TailSweep(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Sweep, AtCm, 0.75f, 0.05f, false); }
void DragonHuntSfx::Bars(const UObject* Ctx, const FVector& AtCm) { Play(Ctx, ESet::Bars, AtCm, 0.9f, 0.03f, false); }

void DragonHuntSfx::HaulDrum(const UObject* Ctx, bool bAccent)
{
	// 2D: the chant is in his head as much as in the air (captivity, the last struggle).
	Play2D(Ctx, bAccent ? ESet::DrumAccent : ESet::Drum, bAccent ? 0.8f : 0.55f, 0.015f);
}

void DragonHuntSfx::CartCreak(const UObject* Ctx, const FVector& AtCm, float Strength)
{
	if (Strength < 0.05f) return;
	UWorld* W = Ctx ? Ctx->GetWorld() : nullptr;
	if (!W) return;
	// Harder throws strain the frame lower and louder.
	const float S = FMath::Min(FMath::Clamp(Strength, 0.f, 1.2f), 1.f);
	const float Pitch = 1.12f - 0.22f * S;
	const TArray<TArray<int16>>& Have = Bank().Sets[(int32)ESet::Creak];
	const float Guess = Have.Num() ? (float)Have[0].Num() / RATE / Pitch : 1.3f;
	if (!BookVoice(W, Guess, IsClose(W, AtCm))) return;
	DragonSfx::PlayPcm(Ctx, Variant(ESet::Creak), AtCm, 0.35f + 0.6f * S, Pitch, false);
}
