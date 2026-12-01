#pragma once

#include "CoreMinimal.h"
#include "HAL/PlatformTime.h"
#include "UI/DragonUIStyle.h"

/**
 * Motion helpers (SYS_UI §1.5). Header-only. UI time is REAL time (FPlatformTime::Seconds): menus
 * and the HUD animate while the game is paused.
 *
 * Rules: entries use EaseOut (cubic-bezier .2,.8,.2,1 approximated), exits EaseInQuad; no bounce,
 * no overshoot, scale never above 1.04, nothing spins faster than a turn per 6 s. Under Reduce
 * Motion, callers replace slides/scales/rises/draws with a 0.12 s crossfade: FDragonTween does this
 * itself when created with bMotion = true (it then only reports alpha).
 */
namespace DragonEase
{
	inline float Clamp01(float T) { return FMath::Clamp(T, 0.f, 1.f); }
	/** The house curve: fast start, long soft landing (close to cubic-bezier(.2,.8,.2,1)). */
	inline float Out(float T) { T = Clamp01(T); const float U = 1.f - T; return 1.f - U * U * U * U; }
	inline float OutCubic(float T) { T = Clamp01(T); const float U = 1.f - T; return 1.f - U * U * U; }
	inline float InQuad(float T) { T = Clamp01(T); return T * T; }
	inline float InOutSine(float T) { T = Clamp01(T); return 0.5f - 0.5f * FMath::Cos(T * PI); }
	/** 0..1..0 over Period seconds (the 2.4 s breathe). */
	inline float Breathe(double Now, float Period = 2.4f) { return 0.5f - 0.5f * FMath::Cos((float)FMath::Fmod(Now, (double)Period) / Period * 2.f * PI); }
}

/** UI clock. */
inline double DragonUINow() { return FPlatformTime::Seconds(); }

/**
 * A 0..1 animation in real time: Play() runs it forward (EaseOut), Reverse() back (EaseInQuad).
 * Value() is the eased progress; Alpha() is what a crossfade should use (equals Value(), and under
 * Reduce Motion runs in 0.12 s regardless of the duration asked for).
 */
struct FDragonTween
{
	double StartTime = -1.0;
	float Duration = 0.2f;
	float From = 0.f;
	float To = 0.f;
	bool bForward = true;
	bool bMotion = true;    // a slide/scale/draw (shortened and flattened under Reduce Motion)

	void Play(float Seconds, bool bIsMotion = true) { Start(Current(), 1.f, Seconds, bIsMotion, true); }
	void Reverse(float Seconds, bool bIsMotion = true) { Start(Current(), 0.f, Seconds, bIsMotion, false); }
	void Snap(float V) { From = To = V; StartTime = -1.0; }
	bool IsRunning() const { return StartTime >= 0.0 && DragonUINow() - StartTime < EffectiveDuration(); }
	float Raw() const
	{
		if (StartTime < 0.0) return To;
		const float D = EffectiveDuration();
		const float T = D <= 0.f ? 1.f : (float)((DragonUINow() - StartTime) / D);
		return FMath::Lerp(From, To, bForward ? DragonEase::Out(T) : DragonEase::InQuad(T));
	}
	float Value() const { return Raw(); }
	float Current() const { return Raw(); }

private:
	float EffectiveDuration() const { return (bMotion && FDragonUIStyle::IsReducedMotion()) ? 0.12f : Duration; }
	void Start(float InFrom, float InTo, float Seconds, bool bIsMotion, bool bFwd)
	{
		From = InFrom; To = InTo; Duration = Seconds; bMotion = bIsMotion; bForward = bFwd; StartTime = DragonUINow();
	}
};

/** A presence that eases toward a target at different speeds in and out (HUD fades: 180 ms in, 900 ms out). */
struct FDragonFade
{
	float Value = 0.f;
	void Tick(float Dt, float Target, float InSeconds, float OutSeconds)
	{
		const float Rate = Target > Value ? 1.f / FMath::Max(InSeconds, 1e-3f) : 1.f / FMath::Max(OutSeconds, 1e-3f);
		Value = Target > Value ? FMath::Min(Target, Value + Rate * Dt) : FMath::Max(Target, Value - Rate * Dt);
	}
};

/** List stagger: the delay of item Index (40 ms each, capped at 8 items: SYS_UI §1.5 "Rise"). */
inline float DragonStaggerDelay(int32 Index)
{
	return FMath::Min(Index, 8) * FDragonUIStyle::Motion(EDragonMotion::Stagger);
}

/** "Rise": text enters +6 px below and transparent, reaching 0 px and alpha 1 over Small (200 ms). Returns (offsetY, alpha). */
inline FVector2D DragonRise(double Now, double StartTime, float Delay = 0.f)
{
	const float D = FDragonUIStyle::Motion(EDragonMotion::Small);
	const float T = DragonEase::Out((float)((Now - StartTime - Delay) / FMath::Max(D, 1e-3f)));
	const float Off = FDragonUIStyle::IsReducedMotion() ? 0.f : 6.f * (1.f - T);
	return FVector2D(Off, T);
}
