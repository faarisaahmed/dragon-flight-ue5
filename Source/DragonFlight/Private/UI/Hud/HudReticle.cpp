#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

void FHudReticle::Tick(const FHudCtx& Ctx)
{
	const FUiFlightView& Fl = Ctx.F().Flight;
	if (Fl.bValid && Fl.Shots <= 0 && LastShots > 0) SpentFlashAt = Ctx.Now;
	LastShots = Fl.bValid ? Fl.Shots : 6;

	// The Reticle setting: Always / Dot keep a quiet mark at the centre when not aiming (never in a
	// cutscene, with the HUD hidden or in the Off mode).
	const FDragonUISettings* S = Ctx.Settings;
	const bool bIdleWanted = S && S->Reticle != EDragonReticle::AimOnly && S->bShowHud && S->HudMode != EDragonHudMode::Off
		&& Fl.bValid && !Fl.bAiming && !Ctx.F().Cinema.bScene;
	Idle.Tick(Ctx.Dt, bIdleWanted ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.3f);
}

void FHudReticle::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned RingR(TEXT("Reticle.R"), 18.f);
	static FDragonTuned TickR(TEXT("Reticle.TickR"), 26.f);

	const FUiFlightView& Fl = Ctx.F().Flight;
	const float AimA = Ctx.Alpha(EHudElement::Reticle);
	const bool bDotOnly = Ctx.Settings && Ctx.Settings->Reticle == EDragonReticle::Dot;
	const float RingA = FMath::Max(AimA, bDotOnly ? 0.f : Idle.Value * 0.5f);
	const float DotA = FMath::Max(AimA, Idle.Value * 0.8f);
	if (DotA <= 0.003f || !Fl.bValid) return;

	// Aim is along the camera: the screen centre, not the safe box's.
	const float CX = (float)Ctx.Size.X * 0.5f, CY = (float)Ctx.Size.Y * 0.5f;
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Flash = SpentFlashAt >= 0.0 ? FMath::Clamp(1.f - (float)((Ctx.Now - SpentFlashAt) / 0.2), 0.f, 1.f) : 0.f;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor RingC = FMath::Lerp(Frost, FDragonUIStyle::Color(EDragonColor::Madder), Flash);
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow);

	if (RingA > 0.003f)
	{
		// Today's ring of four arcs, settling from 1.04x as it appears (the scale ceiling of §1.5).
		const float R = RingR.Get() * (bReduced ? 1.f : FMath::Lerp(1.04f, 1.f, AimA));
		for (int32 q = 0; q < 4; ++q)
		{
			const float A0 = q * UE_HALF_PI + 0.35f, A1 = (q + 1) * UE_HALF_PI - 0.35f;
			P.Arc(CX, CY, R, A0, A1, FDragonUIStyle::WithAlpha(Shadow, RingA), 3.5f, 8);
			P.Arc(CX, CY, R, A0, A1, FDragonUIStyle::WithAlpha(RingC, RingA), 1.5f, 8);
		}
	}
	P.Rect(CX - 2.5f, CY - 2.5f, 5.f, 5.f, FDragonUIStyle::WithAlpha(Shadow, DotA));
	P.Rect(CX - 1.5f, CY - 1.5f, 3.f, 3.f, FDragonUIStyle::WithAlpha(Frost, DotA));

	// Aiming: the six charges as ticks outside the ring, from the top, clockwise; the next one fills
	// along its length as it recharges.
	if (AimA > 0.003f)
	{
		P.PushAlpha(AimA);
		const float R0 = TickR.Get(), Len = 6.f;
		const FLinearColor Plasma = FDragonUIStyle::Color(EDragonColor::Plasma);
		const int32 MaxShots = FMath::Clamp(Fl.MaxShots, 1, 12);
		for (int32 i = 0; i < MaxShots; ++i)
		{
			const float Ang = -UE_HALF_PI + i * (2.f * UE_PI / MaxShots);
			const FVector2D D(FMath::Cos(Ang), FMath::Sin(Ang));
			const FVector2D P0 = FVector2D(CX, CY) + D * R0;
			if (i < Fl.Shots)
			{
				const FVector2D P1 = P0 + D * Len;
				P.Line(P0.X, P0.Y, P1.X, P1.Y, Plasma, 2.f);
			}
			else
			{
				const FVector2D P1 = P0 + D * Len;
				P.Line(P0.X, P0.Y, P1.X, P1.Y, FMath::Lerp(FLinearColor(1.f, 1.f, 1.f, 0.2f), FDragonUIStyle::Color(EDragonColor::Madder), Flash), 1.f);
				if (i == Fl.Shots && Fl.ShotRecharge01 > 0.f)
				{
					const FVector2D PF = P0 + D * (Len * Fl.ShotRecharge01);
					P.Line(P0.X, P0.Y, PF.X, PF.Y, FDragonUIStyle::Color(EDragonColor::Plasma, 0.6f), 2.f);
				}
			}
		}
		P.PopAlpha();
	}
}
