#include "DragonSparkSfx.h"
#include "DragonFlight.h"
#include "DragonSfx.h"

// The spark's voice (STORY_BIBLE §3.3, §13; IMPL_M3 §5.3): a flat, dry CLAP as the bolt leaves, never
// the fan dragon's shriek. Synthesised the way DragonSfx.cpp makes every one-shot (48 kHz mono PCM, a few
// variants rendered once, played through DragonSfx::PlayPcm), so there is no recording to license.
//
// A clap is broadband by nature, and that is the point: a shriek is a tone that sweeps. So nothing here
// has a pitch above the thump: no oscillator, no resonant filter (one-pole slopes only), no comb or
// reverb (a delay line on noise makes a comb's evenly spaced peaks, which the ear hears as a pitch), and
// the sub-slaps are spaced irregularly for the same reason. The 70-90 Hz thump is the one sinusoid; it
// is the chest's push, below anything the ear reads as a voice, and gone in a few cycles.
//
// Acceptance (IMPL_M3 §5.3): <= 0.35 s, peak -3 dBFS, and no FFT bin between 300 Hz and 6 kHz more than
// 12 dB above the frame's median for longer than 20 ms. Checked with a faithful Python twin (double precision) of
// MakeClap (1024-point Hann frames, 5 ms hop): the longest such run over the six variants is one hop.
// Keep the twin's arithmetic in step if this changes (the order of operations below is the twin's).

namespace
{
	constexpr int32 RATE = 48000;            // DragonSfx's rate (PlayPcm queues mono 16-bit at 48 kHz)
	constexpr int32 NumVariants = 6;
	constexpr float ClapSeconds = 0.32f;
	constexpr float FadeSeconds = 0.01f;
	constexpr float PeakGain = 0.7079f;      // -3 dBFS

	struct FClapRng
	{
		uint32 S;
		explicit FClapRng(uint32 Seed) : S(Seed * 2654435761u + 1u) {}
		float U() { S = S * 1664525u + 1013904223u; return ((S >> 8) & 0xFFFF) / 65535.f; }   // 0..1
		float N() { return U() * 2.f - 1.f; }                                                  // -1..1
	};

	/** One-pole low-pass coefficient for a cutoff in Hz (as DragonSfx.cpp). */
	float ClapLpK(float Hz) { return 1.f - FMath::Exp(-2.f * PI * FMath::Max(Hz, 1.f) / RATE); }

	/**
	 * One clap. Three or four sub-slaps 1.2-3.8 ms apart (palms never meet all at once), each a 1.1 ms
	 * decay of white noise, with a 10 ms body under them, through a 2nd-order high-pass at 1.2-1.45 kHz and
	 * a 2nd-order low-pass at 3.6-4.1 kHz (the 4 ms burst of the spec); the low "thup" of the air shoved
	 * out, 70-90 Hz, 16 ms decay; and the bolt's crackle in the air behind it: sparse clicks, each a few
	 * samples of noise through 1.5-7 kHz, thinning and fading over 0.3 s.
	 */
	TArray<int16> MakeClap(uint32 Seed)
	{
		FClapRng R(Seed * 7919u + 101u);
		const int32 N = (int32)(ClapSeconds * RATE);
		TArray<float> X;
		X.SetNumZeroed(N);

		const int32 NumSlaps = 3 + (R.U() < 0.5f ? 1 : 0);
		float SlapT[4] = { 0.f, 0.f, 0.f, 0.f };
		float SlapA[4] = { 1.f, 0.f, 0.f, 0.f };
		for (int32 k = 1; k < NumSlaps; ++k)
		{
			SlapT[k] = SlapT[k - 1] + 0.0012f + 0.0026f * R.U();
			SlapA[k] = 0.45f + 0.4f * R.U();
		}
		const float Lo = 1200.f + 250.f * R.U();
		const float Hi = 3600.f + 500.f * R.U();
		const float ThumpHz = 70.f + 20.f * R.U();
		R.U();                                       // (the twin draws a thump phase it does not use)
		const float KLo = ClapLpK(Lo), KHi = ClapLpK(Hi), KC1 = ClapLpK(1500.f), KC2 = ClapLpK(7000.f);

		float Hp1 = 0.f, Hp2 = 0.f, Lp1 = 0.f, Lp2 = 0.f, CHp = 0.f, CLp = 0.f, Spark = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			const float t = (float)i / RATE;
			const float W = R.N();
			float Env = 0.f;
			for (int32 k = 0; k < NumSlaps; ++k)
				if (t >= SlapT[k]) Env += SlapA[k] * FMath::Exp(-(t - SlapT[k]) / 0.0011f);
			Env += 0.10f * FMath::Exp(-t / 0.010f);   // the flat body of the clap, dry
			const float B = W * Env;
			// band: two one-pole high-passes, two one-pole low-passes (slopes, never a peak)
			Hp1 += (B - Hp1) * KLo; const float H1 = B - Hp1;
			Hp2 += (H1 - Hp2) * KLo; const float H2 = H1 - Hp2;
			Lp1 += (H2 - Lp1) * KHi; Lp2 += (Lp1 - Lp2) * KHi;
			const float Burst = Lp2 * 2.2f;
			const float Attack = FMath::Min(1.f, t / 0.001f);
			const float Thup = FMath::Sin(2.f * PI * ThumpHz * t) * FMath::Exp(-t / 0.016f) * Attack;
			// crackle: sparse clicks, thinning and fading
			if (t > 0.008f)
			{
				const float Fade = FMath::Max(0.f, 1.f - (t - 0.008f) / 0.29f);
				if (R.U() < 0.0035f * Fade) Spark = (0.4f + 0.6f * R.U()) * Fade * Fade * Fade;
			}
			Spark *= 0.72f;
			const float C = Spark * R.N();
			CHp += (C - CHp) * KC1; const float Ch = C - CHp;
			CLp += (Ch - CLp) * KC2;
			X[i] = Burst + 0.35f * Thup + 3.0f * CLp;
		}

		// fade the last 10 ms (no click at the end), then scale to -3 dBFS: linearly, because a soft clip
		// (DragonSfx's tanh) would put harmonics of the thump up where a tone would be heard
		const int32 NF = (int32)(FadeSeconds * RATE);
		for (int32 i = 0; i < NF; ++i) X[N - NF + i] *= 1.f - (float)i / (float)(NF - 1);
		float Peak = 1e-6f;
		for (float V : X) Peak = FMath::Max(Peak, FMath::Abs(V));
		const float G = PeakGain / Peak;
		TArray<int16> Out;
		Out.SetNumUninitialized(N);
		for (int32 i = 0; i < N; ++i) Out[i] = (int16)FMath::RoundToInt(FMath::Clamp(X[i] * G, -1.f, 1.f) * 32767.f);
		return Out;
	}

	int32 GClapPick = 0;
}

const TArray<TArray<int16>>& DragonSparkSfx::ClapBank()
{
	// Built once, on the game thread, on first use (about 0.1 s of synthesis for all six).
	static const TArray<TArray<int16>> Bank = []()
	{
		TArray<TArray<int16>> B;
		for (int32 v = 0; v < NumVariants; ++v) B.Add(MakeClap((uint32)v));
		UE_LOG(LogDragon, Log, TEXT("[Spark] clap bank: %d variants, %.2f s each"), B.Num(), ClapSeconds);
		return B;
	}();
	return Bank;
}

void DragonSparkSfx::Clap(const UObject* WorldContext, const FVector& AtCm)
{
	const TArray<TArray<int16>>& Bank = ClapBank();
	if (Bank.Num() == 0) return;
	const int32 Pick = GClapPick++;
	// round-robin through the variants; the pitch steps through nine values in +/-4 % so two shots in a
	// row never sound like one recording replayed
	const float Pitch = 1.f + 0.04f * (float)(((Pick * 7) % 9) - 4) / 4.f;
	DragonSfx::PlayPcm(WorldContext, Bank[Pick % Bank.Num()], AtCm, 0.9f, Pitch, false);
}
