#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

void FHudStamina::Tick(const FHudCtx& Ctx)
{
	const FUiFlightView& Fl = Ctx.F().Flight;
	const float S = Fl.bValid ? FMath::Clamp(Fl.Stamina01, 0.f, 1.f) : 1.f;
	// Refilled this frame: a short glint says "ready again" before the arc goes.
	if (S >= 0.999f && LastStamina01 < 0.999f) FullSince = Ctx.Now;
	// Spent latches until a quarter is back (SYS_UI §5.7): a roll costs more than what is left.
	if (S <= 0.02f) bSpent = true;
	else if (S >= 0.25f) bSpent = false;
	LastStamina01 = S;
}

void FHudStamina::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned StaminaY(TEXT("Stamina.Y"), 0.585f);
	static FDragonTuned StaminaW(TEXT("Stamina.W"), 160.f);
	static FDragonTuned ArcDeg(TEXT("Stamina.ArcDeg"), 140.f);
	static FDragonTuned Thick(TEXT("Stamina.Thick"), 3.f);

	const float A = Ctx.Alpha(EHudElement::Stamina);
	if (A <= 0.003f || !Ctx.F().Flight.bValid) return;
	P.PushAlpha(A);

	// A smile under the dragon: the lowest point of the arc at 0.585 H, the chord StaminaW wide.
	const float Half = FMath::DegreesToRadians(FMath::Clamp(ArcDeg.Get(), 20.f, 300.f) * 0.5f);
	const float R = StaminaW.Get() * 0.5f / FMath::Max(FMath::Sin(FMath::Min(Half, UE_HALF_PI)), 0.1f);
	const float CX = (float)Ctx.Size.X * 0.5f;
	const float CY = (float)Ctx.Size.Y * StaminaY.Get() - R;
	const float Down = UE_HALF_PI;     // screen angles: 0 right, +pi/2 down
	const float T = Thick.Get();
	const float S = LastStamina01;

	P.Arc(CX, CY, R, Down - Half, Down + Half, FDragonUIStyle::Color(EDragonColor::Shadow, 0.6f), T + 2.f);
	P.Arc(CX, CY, R, Down - Half, Down + Half, FLinearColor(1.f, 1.f, 1.f, 0.14f), T);

	// Arc length is the pool: it drains from both ends toward the centre, Frost -> Bronze, and
	// Madder once spent, blinking at 2 Hz (steady under Reduce Motion: the colour still says it).
	FLinearColor C = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Bronze), FDragonUIStyle::Color(EDragonColor::Frost), S);
	if (bSpent)
	{
		C = FDragonUIStyle::Color(EDragonColor::Madder);
		if (!FDragonUIStyle::IsReducedMotion()) C.A *= 0.55f + 0.45f * (0.5f + 0.5f * FMath::Cos((float)FMath::Fmod(Ctx.Now, 0.5) * 2.f * UE_PI / 0.5f));
	}
	const float Fill = Half * S;
	if (Fill > 0.005f)
	{
		P.Arc(CX, CY, R, Down - Fill, Down + Fill, C, T);
		for (const float Ang : { Down - Fill, Down + Fill })
			P.Diamond(CX + R * FMath::Cos(Ang), CY + R * FMath::Sin(Ang), 2.5f, C, true);
	}
	if (FullSince >= 0.0)
	{
		const float G = 1.f - FMath::Clamp((float)((Ctx.Now - FullSince) / 0.35), 0.f, 1.f);
		if (G > 0.f) P.Arc(CX, CY, R, Down - Half, Down + Half, FDragonUIStyle::Color(EDragonColor::Frost, 0.35f * G), T + 2.f);
	}
	P.PopAlpha();
}
