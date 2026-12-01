#include "UI/DragonUISound.h"
#include "DragonFlight.h"
#include "UI/DragonUISettings.h"
#include "Components/AudioComponent.h"
#include "Containers/Ticker.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundWaveProcedural.h"
#include "UObject/Package.h"
#include "UObject/StrongObjectPtr.h"

// The UI's own sounds (SYS_UI §1.6). Synthesised like DragonSfx, but kept apart from it: these must
// play while the game is paused (bIsUISound), be stopped by a real-time ticker (world timers stop
// with the pause) and never touch the flight audio. The DSP helpers are re-implemented here on
// purpose so this file can change without moving a sample of the existing sounds.

namespace
{
	constexpr int32 RATE = 48000;
	constexpr int32 VARIANTS = 2;
	constexpr double MIN_GAP_S = 0.040;     // the same preset at most once per 40 ms (a fast focus sweep)

	struct FRng
	{
		uint32 S;
		explicit FRng(uint32 Seed) : S(Seed * 2654435761u + 1u) {}
		float U() { S = S * 1664525u + 1013904223u; return ((S >> 8) & 0xFFFF) / 65535.f; }
		float N() { return U() * 2.f - 1.f; }
	};

	/** Chamberlin state-variable filter: one band-pass whose centre can sweep sample by sample. */
	struct FSvf
	{
		float Low = 0.f, Band = 0.f;
		float BandPass(float In, float Hz, float Q)
		{
			const float F = 2.f * FMath::Sin(PI * FMath::Clamp(Hz, 20.f, RATE / 7.f) / RATE);
			const float Damp = 1.f / FMath::Max(Q, 0.5f);
			const float High = In - Low - Damp * Band;
			Band += F * High;
			Low += F * Band;
			return Band;
		}
	};

	float Db(float Decibels) { return FMath::Pow(10.f, Decibels / 20.f); }

	void Normalise(TArray<float>& X, float Peak)
	{
		float M = 1e-6f;
		for (const float V : X) M = FMath::Max(M, FMath::Abs(V));
		const float G = Peak / M;
		for (float& V : X) V *= G;
	}

	/** A 2 ms fade at both ends: every recipe starts and stops on silence (no click at any volume). */
	void Edges(TArray<float>& X)
	{
		const int32 F = FMath::Min(X.Num() / 2, (int32)(0.002f * RATE));
		for (int32 i = 0; i < F; ++i)
		{
			const float G = (float)i / F;
			X[i] *= G;
			X[X.Num() - 1 - i] *= G;
		}
	}

	TArray<int16> ToPCM(const TArray<float>& X)
	{
		TArray<int16> Out;
		Out.SetNumUninitialized(X.Num());
		for (int32 i = 0; i < X.Num(); ++i) Out[i] = (int16)(FMath::Clamp(X[i], -1.f, 1.f) * 32000.f);
		return Out;
	}

	TArray<float> Buffer(float Seconds)
	{
		TArray<float> X;
		X.SetNumZeroed(FMath::Max(1, (int32)(Seconds * RATE)));
		return X;
	}

	// --- recipes (DragonUISound.h) ---------------------------------------------------------------

	TArray<float> MakeFocus(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.06f);
		float Ph = 0.f;
		const float Hz = 1200.f * Detune;
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			Ph += 2.f * PI * Hz / RATE;
			const float Knock = FMath::Sin(Ph) * FMath::Exp(-t / 0.025f * 4.f);
			const float Grain = t < 0.003f ? R.N() * (1.f - t / 0.003f) * 0.5f : 0.f;
			X[i] = Knock + Grain;
		}
		Normalise(X, Db(-24.f));
		return X;
	}

	TArray<float> MakeAccept(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.16f);
		float P1 = 0.f, P2 = 0.f;
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			P1 += 2.f * PI * 2400.f * Detune / RATE;
			P2 += 2.f * PI * 140.f * Detune / RATE;
			const float Click = FMath::Sin(P1) * FMath::Exp(-t / 0.015f * 4.f) + R.N() * 0.25f * FMath::Exp(-t / 0.002f);
			const float Thum = FMath::Sin(P2) * FMath::Exp(-t / 0.120f * 3.f) * FMath::Clamp(t / 0.004f, 0.f, 1.f);
			X[i] = Click * 0.8f + Thum;
		}
		Normalise(X, Db(-18.f));
		return X;
	}

	/** Accept reversed and pitched 0.85: the same material walking away. */
	TArray<float> MakeBack(FRng& R, float Detune)
	{
		const TArray<float> A = MakeAccept(R, Detune);
		const int32 N = (int32)(A.Num() / 0.85f);
		TArray<float> X;
		X.SetNumZeroed(N);
		for (int32 i = 0; i < N; ++i)
		{
			const float Src = (float)(A.Num() - 1) - i * 0.85f;
			const int32 I0 = FMath::Clamp((int32)Src, 0, A.Num() - 1);
			const int32 I1 = FMath::Clamp(I0 + 1, 0, A.Num() - 1);
			X[i] = FMath::Lerp(A[I0], A[I1], Src - (float)I0);
		}
		// the reversed tail ends on the click: let it close quickly instead of stopping dead
		const int32 F = (int32)(0.012f * RATE);
		for (int32 i = 0; i < F && i < N; ++i) X[N - 1 - i] *= (float)i / F;
		return X;
	}

	TArray<float> MakeTab(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.09f);
		FSvf F;
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float u = (float)i / X.Num();
			const float Hz = FMath::Lerp(2000.f, 5000.f, u) * Detune;
			const float Env = FMath::Sin(PI * FMath::Pow(u, 0.6f));
			X[i] = F.BandPass(R.N(), Hz, 2.2f) * Env;
		}
		Normalise(X, Db(-24.f));
		return X;
	}

	TArray<float> MakeMapOpen(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.42f);
		FSvf F;
		const float Ticks[3] = { 0.06f + 0.02f * R.U(), 0.17f + 0.03f * R.U(), 0.29f + 0.03f * R.U() };
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			const float u = FMath::Clamp(t / 0.38f, 0.f, 1.f);
			const float Hz = 600.f * FMath::Pow(5.f, u) * Detune;     // 600 Hz -> 3 kHz, even in pitch
			const float Env = FMath::Clamp(t / 0.03f, 0.f, 1.f) * (1.f - FMath::SmoothStep(0.30f, 0.42f, t));
			float S = F.BandPass(R.N(), Hz, 1.6f) * Env;
			for (const float T0 : Ticks)
			{
				// a crackle: a few milliseconds of bright noise, like stiff vellum giving at a fold
				if (t >= T0 && t < T0 + 0.004f) S += R.N() * 0.9f * (1.f - (t - T0) / 0.004f);
			}
			X[i] = S;
		}
		Normalise(X, Db(-20.f));
		return X;
	}

	TArray<float> MakeToast(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.34f);
		float P1 = 0.f, P2 = 0.f;
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			P1 += 2.f * PI * 880.f * Detune / RATE;
			P2 += 2.f * PI * 1320.f * Detune / RATE;
			const float Env = FMath::Exp(-t / 0.300f * 4.f) * FMath::Clamp(t / 0.003f, 0.f, 1.f);
			X[i] = (FMath::Sin(P1) + 0.55f * FMath::Sin(P2) * FMath::Exp(-t * 6.f)) * Env;
		}
		Normalise(X, Db(-22.f));
		return X;
	}

	TArray<float> MakeDiscovery(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(1.5f);
		float P1 = 0.f, P2 = 0.f;
		FSvf Air;
		for (int32 i = 0; i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			P1 += 2.f * PI * 110.f * Detune / RATE;
			P2 += 2.f * PI * 165.f * Detune / RATE;
			// a slow swell that peaks at 0.6 s and breathes out
			const float Env = FMath::SmoothStep(0.f, 0.6f, t) * (1.f - FMath::SmoothStep(0.7f, 1.45f, t));
			const float Tone = FMath::Sin(P1) + 0.7f * FMath::Sin(P2) + 0.15f * FMath::Sin(P1 * 3.f);
			const float Breath = Air.BandPass(R.N(), 2600.f, 0.9f) * 0.35f;
			X[i] = (Tone + Breath) * Env;
		}
		Normalise(X, Db(-18.f));
		return X;
	}

	/** A short wooden tick at Hz, written into X at T0. */
	void AddTick(TArray<float>& X, FRng& R, float T0, float Hz, float Len, float Gain)
	{
		float Ph = 0.f;
		const int32 S0 = (int32)(T0 * RATE), N = (int32)(Len * RATE);
		for (int32 i = 0; i < N && S0 + i < X.Num(); ++i)
		{
			const float t = (float)i / RATE;
			Ph += 2.f * PI * Hz / RATE;
			X[S0 + i] += (FMath::Sin(Ph) + R.N() * 0.3f * FMath::Exp(-t / 0.0015f)) * FMath::Exp(-t / Len * 5.f) * Gain;
		}
	}

	TArray<float> MakeSaved(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.16f);
		AddTick(X, R, 0.000f, 1800.f * Detune, 0.030f, 1.f);
		AddTick(X, R, 0.085f, 2200.f * Detune, 0.030f, 0.8f);
		Normalise(X, Db(-24.f));
		return X;
	}

	TArray<float> MakeDeny(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.22f);
		AddTick(X, R, 0.000f, 320.f * Detune, 0.060f, 1.f);
		AddTick(X, R, 0.110f, 260.f * Detune, 0.070f, 0.9f);
		Normalise(X, Db(-20.f));
		return X;
	}

	TArray<float> MakeStep(FRng& R, float Detune)
	{
		TArray<float> X = Buffer(0.012f);
		AddTick(X, R, 0.f, 3000.f * Detune, 0.006f, 1.f);
		Normalise(X, Db(-28.f));
		return X;
	}

	struct FBank
	{
		TArray<TArray<int16>> Pcm[(int32)EUiSfx::Count];
		double LastPlayed[(int32)EUiSfx::Count] = {};
		int32 Pick[(int32)EUiSfx::Count] = {};
		bool bWarm = false;
		float Volume = -1.f;    // < 0: not set yet; the settings are read instead
		/** Playing components, kept alive until the ticker stops them (they have no owning actor). */
		TArray<TStrongObjectPtr<UAudioComponent>> Live;
	};

	FBank& Bank()
	{
		// Never destroyed: strong object pointers must not be released during static teardown,
		// after the object system has gone.
		static FBank* B = new FBank();
		return *B;
	}

	void Render(FBank& B)
	{
		if (B.bWarm) return;
		B.bWarm = true;
		using FMaker = TArray<float> (*)(FRng&, float);
		const FMaker Makers[(int32)EUiSfx::Count] = { &MakeFocus, &MakeAccept, &MakeBack, &MakeTab, &MakeMapOpen, &MakeToast, &MakeDiscovery, &MakeSaved, &MakeDeny, &MakeStep };
		for (int32 S = 0; S < (int32)EUiSfx::Count; ++S)
		{
			for (int32 V = 0; V < VARIANTS; ++V)
			{
				// two takes a few cents apart, so a run of focus moves never machine-guns
				FRng R(0x5EED00u + S * 31u + V * 7u);
				TArray<float> X = Makers[S](R, V == 0 ? 1.f : 1.018f);
				Edges(X);
				B.Pcm[S].Add(ToPCM(X));
			}
		}
	}

	float CurrentVolume(const FBank& B)
	{
		if (B.Volume >= 0.f) return B.Volume;
		const FDragonUISettings& S = FDragonUISettings::Get();
		return FMath::Clamp(S.VolUI * S.VolMaster, 0.f, 1.f);
	}

	UWorld* FindWorld(const UObject* WorldContext)
	{
		UWorld* W = (GEngine && WorldContext) ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
		if (!W && GEngine && GEngine->GameViewport) W = GEngine->GameViewport->GetWorld();
		return W;
	}

	void Release(UAudioComponent* C)
	{
		FBank& B = Bank();
		B.Live.RemoveAll([C](const TStrongObjectPtr<UAudioComponent>& P) { return !P.IsValid() || P.Get() == C; });
	}
}

void DragonUISfx::SetVolume(float Volume)
{
	Bank().Volume = FMath::Clamp(Volume, 0.f, 1.f);
}

void DragonUISfx::Warm()
{
	const double T0 = FPlatformTime::Seconds();
	FBank& B = Bank();
	if (B.bWarm) return;
	Render(B);
	UE_LOG(LogDragon, Log, TEXT("[UI] sfx: %d presets rendered in %.1f ms"), (int32)EUiSfx::Count, (FPlatformTime::Seconds() - T0) * 1000.0);
}

void DragonUISfx::Play(const UObject* WorldContext, EUiSfx Sound)
{
	const int32 I = (int32)Sound;
	if (I < 0 || I >= (int32)EUiSfx::Count) return;
	FBank& B = Bank();
	const float Vol = CurrentVolume(B);
	if (Vol <= 0.001f) return;
	const double Now = FPlatformTime::Seconds();
	if (Now - B.LastPlayed[I] < MIN_GAP_S) return;
	UWorld* W = FindWorld(WorldContext);
	if (!W || !W->bAllowAudioPlayback || W->IsNetMode(NM_DedicatedServer)) return;
	Render(B);
	if (B.Pcm[I].Num() == 0) return;
	B.LastPlayed[I] = Now;
	const TArray<int16>& Pcm = B.Pcm[I][(B.Pick[I]++) % B.Pcm[I].Num()];

	USoundWaveProcedural* Wave = NewObject<USoundWaveProcedural>(GetTransientPackage());
	Wave->SetSampleRate(RATE);
	Wave->NumChannels = 1;
	Wave->Duration = (float)Pcm.Num() / RATE;
	Wave->bLooping = false;
	Wave->SoundGroup = SOUNDGROUP_Default;
	Wave->QueueAudio(reinterpret_cast<const uint8*>(Pcm.GetData()), Pcm.Num() * sizeof(int16));
	// Created, not spawned: bIsUISound must be set before Play so the sound runs under the pause.
	UAudioComponent* C = UGameplayStatics::CreateSound2D(W, Wave, Vol, 1.f, 0.f, nullptr, false, true);
	if (!C) return;     // -NoSound, or no audio device
	C->bIsUISound = true;
	C->Play();
	B.Live.Emplace(C);
	// A procedural wave never ends by itself (it plays silence once its queue is empty), so stop it
	// on real time; FTSTicker keeps ticking while the game is paused.
	TWeakObjectPtr<UAudioComponent> Weak(C);
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([Weak](float) -> bool
	{
		if (UAudioComponent* A = Weak.Get())
		{
			A->Stop();
			Release(A);
		}
		else
		{
			Release(nullptr);
		}
		return false;
	}), Wave->Duration + 0.15f);
}
