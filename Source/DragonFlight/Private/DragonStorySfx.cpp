#include "DragonStorySfx.h"
#include "DragonFlight.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSfx.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/World.h"

namespace
{
	constexpr int32 Rate = 48000;
	constexpr double TwoPi = 6.283185307179586;

	/** A small deterministic noise source (the renders are the same every run). */
	struct FNoise
	{
		uint32 S = 0x2545F491u;
		float Next() { S ^= S << 13; S ^= S >> 17; S ^= S << 5; return (float)(S & 0xFFFF) / 32768.f - 1.f; }
	};

	/** One-pole band-pass-ish resonator (two biquads would be nicer; this is a horn, not a choir). */
	struct FReso
	{
		double A1 = 0, A2 = 0, B0 = 0, Y1 = 0, Y2 = 0;
		FReso(double Hz, double Q)
		{
			const double W = TwoPi * Hz / Rate, R = FMath::Exp(-W / (2.0 * Q));
			A1 = 2.0 * R * FMath::Cos(W);
			A2 = -R * R;
			B0 = 1.0 - R;
		}
		double Run(double X) { const double Y = B0 * X + A1 * Y1 + A2 * Y2; Y2 = Y1; Y1 = Y; return Y; }
	};

	TArray<int16> ToPcm(const TArray<float>& F)
	{
		float Peak = 1e-6f;
		for (float V : F) Peak = FMath::Max(Peak, FMath::Abs(V));
		const float G = 0.85f / Peak;
		TArray<int16> Out;
		Out.SetNumUninitialized(F.Num());
		for (int32 i = 0; i < F.Num(); ++i) Out[i] = (int16)FMath::Clamp(FMath::RoundToInt(F[i] * G * 32767.f), -32767, 32767);
		return Out;
	}

	/** The herd-horn: a buzzing cow-horn on F0 rising to F1, with a breathy attack and a long fall. */
	TArray<int16> RenderHorn(double F0, double F1)
	{
		const double Dur = 3.4;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FReso Form1(520.0, 4.0), Form2(1150.0, 6.0);
		FNoise Noise;
		double Ph = 0.0;
		for (int32 i = 0; i < N; ++i)
		{
			const double T = (double)i / Rate;
			// hold the first note 1.1 s, glide up a fifth over 0.35 s, hold, then let go
			const double G = FMath::Clamp((T - 1.1) / 0.35, 0.0, 1.0);
			const double F = FMath::Lerp(F0, F1, G * G * (3.0 - 2.0 * G)) * (1.0 + 0.004 * FMath::Sin(TwoPi * 5.2 * T));
			Ph += F / Rate;
			Ph -= FMath::FloorToDouble(Ph);
			const double Saw = 2.0 * Ph - 1.0;
			const double Env = FMath::Clamp(T / 0.12, 0.0, 1.0) * FMath::Clamp((Dur - T) / 0.9, 0.0, 1.0);
			const double Breath = Noise.Next() * 0.25 * FMath::Exp(-T * 4.0);
			const double X = (Saw + Breath) * Env;
			Out[i] = (float)(Form1.Run(X) * 1.0 + Form2.Run(X) * 0.6 + X * 0.08);
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderBell()
	{
		const double Dur = 6.5;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		const double F = 620.0;
		const double Partials[4][3] = { { 1.0, 1.0, 1.6 }, { 2.0, 0.5, 2.6 }, { 2.76, 0.35, 3.4 }, { 5.4, 0.2, 5.0 } };
		for (int32 Strike = 0; Strike < 6; ++Strike)
		{
			const int32 S0 = (int32)((0.15 + Strike * 0.95) * Rate);
			for (int32 i = S0; i < N; ++i)
			{
				const double T = (double)(i - S0) / Rate;
				double V = 0.0;
				for (const auto& P : Partials) V += P[1] * FMath::Sin(TwoPi * F * P[0] * T) * FMath::Exp(-T * P[2]);
				Out[i] += (float)(V * (Strike % 2 ? 0.85 : 1.0));
			}
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderBark()
	{
		const double Dur = 1.5;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FNoise Noise;
		const double Starts[3] = { 0.0, 0.32, 0.86 };
		for (double S : Starts)
		{
			FReso Form(700.0, 3.0), Form2(1600.0, 5.0);
			const int32 S0 = (int32)(S * Rate), Len = (int32)(0.17 * Rate);
			double Ph = 0.0;
			for (int32 i = 0; i < Len && S0 + i < N; ++i)
			{
				const double T = (double)i / Rate;
				const double F = 340.0 - 120.0 * T / 0.17;
				Ph += F / Rate;
				Ph -= FMath::FloorToDouble(Ph);
				const double Env = FMath::Clamp(T / 0.01, 0.0, 1.0) * FMath::Exp(-T * 14.0);
				const double X = ((Ph < 0.35 ? 1.0 : -0.5) + 0.6 * Noise.Next()) * Env;
				Out[S0 + i] += (float)(Form.Run(X) + 0.5 * Form2.Run(X));
			}
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderSlump()
	{
		// ice falling into the sea after the crack: a long low noise swell with a hiss of spray
		const double Dur = 5.0;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FNoise Noise;
		FReso Low(90.0, 0.9), Mid(400.0, 1.2);
		for (int32 i = 0; i < N; ++i)
		{
			const double T = (double)i / Rate;
			const double Env = FMath::Clamp((T - 0.3) / 0.6, 0.0, 1.0) * FMath::Exp(-FMath::Max(0.0, T - 1.0) * 0.9);
			const double X = Noise.Next() * Env;
			Out[i] = (float)(Low.Run(X) * 3.0 + Mid.Run(X) * 0.6 * FMath::Exp(-T * 0.6));
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderRush()
	{
		const double Dur = 2.6;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FNoise Noise;
		double Lp = 0.0;
		for (int32 i = 0; i < N; ++i)
		{
			const double T = (double)i / Rate;
			const double K = 0.02 + 0.25 * FMath::Clamp(T / Dur, 0.0, 1.0);   // the roar opens up as he falls
			Lp += K * (Noise.Next() - Lp);
			Out[i] = (float)(Lp * FMath::Clamp(T / 0.5, 0.0, 1.0) * FMath::Clamp((Dur - T) / 0.2, 0.0, 1.0));
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderHawkBells()
	{
		// two small bells, struck a few ms apart, bright inharmonic partials (3.9 and 4.6 kHz bells), short ring
		const double Dur = 0.45;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		const double Fs[2] = { 3900.0, 4630.0 };
		const double Ps[3][2] = { { 1.0, 1.0 }, { 1.52, 0.45 }, { 2.31, 0.25 } };
		FNoise Noise;
		for (int32 b = 0; b < 2; ++b)
			for (int32 Strike = 0; Strike < 3; ++Strike)
			{
				const int32 S0 = (int32)((0.012 * b + 0.06 * Strike + 0.01 * Noise.Next()) * Rate);
				for (int32 i = FMath::Max(0, S0); i < N; ++i)
				{
					const double T = (double)(i - S0) / Rate;
					double V = 0.0;
					for (const auto& P : Ps) V += P[1] * FMath::Sin(TwoPi * Fs[b] * P[0] * T) * FMath::Exp(-T * (22.0 + 9.0 * P[0]));
					Out[i] += (float)(V * (Strike == 0 ? 0.6 : 0.35));
				}
			}
		return ToPcm(Out);
	}

	TArray<int16> RenderSealCry()
	{
		// a pup's cry: a nasal voiced call that rises and wavers then falls (F0 ~ 420 -> 560 -> 380 Hz) through two formants
		const double Dur = 0.95;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FReso F1(800.0, 4.0), F2(1900.0, 6.0);
		FNoise Noise;
		double Ph = 0.0;
		for (int32 i = 0; i < N; ++i)
		{
			const double T = (double)i / Rate;
			const double U = T / Dur;
			const double F0 = 420.0 + 160.0 * FMath::Sin(UE_DOUBLE_PI * FMath::Min(1.0, U * 1.4)) - 60.0 * U + 12.0 * FMath::Sin(TwoPi * 7.0 * T);
			Ph += F0 / Rate;
			Ph -= FMath::FloorToDouble(Ph);
			const double Env = FMath::Clamp(T / 0.06, 0.0, 1.0) * FMath::Clamp((Dur - T) / 0.25, 0.0, 1.0);
			const double X = ((Ph < 0.3 ? 1.0 : -0.43) + 0.15 * Noise.Next()) * Env;
			Out[i] = (float)(F1.Run(X) * 0.8 + F2.Run(X) * 0.45);
		}
		return ToPcm(Out);
	}

	TArray<int16> RenderCrank()
	{
		// a wooden ratchet: clacks quickening from 4 to 9 a second over 3 s, each a short knock through a 1.2 kHz body
		const double Dur = 3.2;
		const int32 N = (int32)(Dur * Rate);
		TArray<float> Out;
		Out.SetNumZeroed(N);
		FNoise Noise;
		double T = 0.05;
		while (T < Dur - 0.05)
		{
			FReso Body(1150.0 + 200.0 * Noise.Next(), 9.0);
			const int32 S0 = (int32)(T * Rate);
			for (int32 i = 0; i < (int32)(0.04 * Rate) && S0 + i < N; ++i)
			{
				const double Tt = (double)i / Rate;
				Out[S0 + i] += (float)(Body.Run(Noise.Next() * FMath::Exp(-Tt * 160.0)) * 1.4);
			}
			T += 1.0 / (4.0 + 5.0 * T / Dur);
		}
		return ToPcm(Out);
	}

	/** The renders, made once on first use (game thread). */
	struct FBank
	{
		TArray<int16> HornD, HornA, Bell, Bark, Slump, Rush, HawkBells, SealCry, Crank;
		bool bMade = false;
		void Make()
		{
			if (bMade) return;
			bMade = true;
			HornD = RenderHorn(293.66, 440.0);    // D4 rising to A4: the call
			HornA = RenderHorn(440.0, 293.66);    // A4 falling to D4: the answer
			Bell = RenderBell();
			Bark = RenderBark();
			Slump = RenderSlump();
			Rush = RenderRush();
			HawkBells = RenderHawkBells();
			SealCry = RenderSealCry();
			Crank = RenderCrank();
		}
	};
	FBank& Bank() { static FBank B; B.Make(); return B; }

	FVector PlaceCm(const UObject* Ctx, const TCHAR* PlaceId, const FVector& Fallback)
	{
		const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(Ctx);
		const DragonCore::Places::Place* P = PS ? PS->FindPlace(FName(PlaceId)) : nullptr;
		return P ? UDragonPlacesSubsystem::ToCm(P->PosM) + FVector(0.0, 0.0, 800.0) : Fallback;
	}
}

void DragonStorySfx::HerdHorn(const UObject* Ctx, const FVector& AtCm, bool bAnswer)
{
	DragonSfx::PlayPcm(Ctx, bAnswer ? Bank().HornA : Bank().HornD, AtCm, 1.f, 1.f, true);
	UE_LOG(LogDragon, Display, TEXT("[StorySfx] herd-horn (%s) at (%.0f, %.0f) m"), bAnswer ? TEXT("the answer, A4 to D4") : TEXT("D4 to A4"), AtCm.X / 100.0, AtCm.Y / 100.0);
}

void DragonStorySfx::Bell(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::PlayPcm(Ctx, Bank().Bell, AtCm, 0.9f, 1.f, true);
}

void DragonStorySfx::Bark(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::PlayPcm(Ctx, Bank().Bark, AtCm, 0.8f, 0.95f + 0.1f * FMath::FRand(), false);
}

void DragonStorySfx::Calving(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::Thunder(Ctx, AtCm, 20000.f);
	DragonSfx::PlayPcm(Ctx, Bank().Slump, AtCm, 1.f, 1.f, true);
	UE_LOG(LogDragon, Display, TEXT("[StorySfx] the ice front calves at (%.0f, %.0f) m"), AtCm.X / 100.0, AtCm.Y / 100.0);
}

void DragonStorySfx::WindRush(const UObject* Ctx)
{
	DragonSfx::PlayPcm2D(Ctx, Bank().Rush, 0.7f, 1.f);
}

void DragonStorySfx::WingsOpen(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::Wingbeat(Ctx, AtCm, 1.f, 0.45f);
}

void DragonStorySfx::FalconBells(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::PlayPcm(Ctx, Bank().HawkBells, AtCm, 0.55f, 0.93f + 0.14f * FMath::FRand(), false);
}

void DragonStorySfx::SealCry(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::PlayPcm(Ctx, Bank().SealCry, AtCm, 0.7f, 0.95f + 0.1f * FMath::FRand(), false);
}

void DragonStorySfx::FrameCrank(const UObject* Ctx, const FVector& AtCm)
{
	DragonSfx::PlayPcm(Ctx, Bank().Crank, AtCm, 0.85f, 1.f, false);
}

bool DragonStorySfx::PlayNamed(const UObject* Ctx, const FString& Name, const FVector& NearCm)
{
	if (Name == TEXT("horn_lyngey")) { HerdHorn(Ctx, PlaceCm(Ctx, TEXT("cairn_lyngey"), NearCm), false); return true; }
	if (Name == TEXT("horn_saetrey")) { HerdHorn(Ctx, PlaceCm(Ctx, TEXT("cairn_saetrey"), NearCm), true); return true; }
	if (Name == TEXT("horn_vardvik")) { HerdHorn(Ctx, PlaceCm(Ctx, TEXT("place_austrvarda"), NearCm), false); return true; }
	// Hvítserkr's east fjord: the front at (-16384, 2583) m (World.json glacierFronts).
	if (Name == TEXT("calving")) { Calving(Ctx, FVector(-1638400.0, 258300.0, 3000.0)); return true; }
	if (Name == TEXT("bell")) { Bell(Ctx, NearCm); return true; }
	if (Name == TEXT("bark")) { Bark(Ctx, NearCm); return true; }
	if (Name == TEXT("wind_rush")) { WindRush(Ctx); return true; }
	if (Name == TEXT("wings_open")) { WingsOpen(Ctx, NearCm); return true; }
	if (Name == TEXT("falcon_bells")) { FalconBells(Ctx, NearCm); return true; }
	if (Name == TEXT("seal_cry")) { SealCry(Ctx, NearCm); return true; }
	if (Name == TEXT("crank")) { FrameCrank(Ctx, NearCm); return true; }
	return false;
}
