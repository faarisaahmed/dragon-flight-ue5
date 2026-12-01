#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

void FHudSaveKnot::Tick(const FHudCtx& Ctx)
{
	static FDragonTuned MinShowS(TEXT("Save.MinShowS"), 1.2f);
	// Autosave is never a toast (SYS_UI §5.10): a turning knot, shown at least 1.2 s so a quick
	// write is still seen.
	const bool bSaving = Ctx.F().bSaving;
	if (bSaving && ShownSince < 0.0) ShownSince = Ctx.Now;
	const bool bShow = ShownSince >= 0.0 && (bSaving || Ctx.Now - ShownSince < MinShowS.Get());
	if (!bShow && !bSaving) ShownSince = -1.0;
	const float Fade = FDragonUIStyle::Motion(EDragonMotion::Small);
	Shown.Tick(Ctx.Dt, bShow ? 1.f : 0.f, Fade, Fade * 2.f);
	if (SavingStr.IsEmpty())
	{
		static const FName Key(TEXT("ui.save.saving"));
		SavingStr = FDragonStrings::Get(Key).ToString();
	}
}

void FHudSaveKnot::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned SavePx(TEXT("Save.Px"), 24.f);
	static FDragonTuned SaveY(TEXT("Save.Y"), 880.f);
	static FDragonTuned CondX(TEXT("Cond.X"), 1856.f);

	if (Shown.Value <= 0.003f) return;
	P.PushAlpha(Shown.Value);
	const float Px = SavePx.Get();
	const float CX = Ctx.FromRight(CondX.Get()) - Px * 0.5f;
	const float CY = Ctx.FromBottom(SaveY.Get()) + Px * 0.5f;
	// One turn per 6 s (the motion ceiling); still under Reduce Motion, where the word says it.
	const float Deg = FDragonUIStyle::IsReducedMotion() ? 0.f : (float)FMath::Fmod(Ctx.Now * 60.0, 360.0);
	P.Knot(CX, CY, Px, FDragonUIStyle::Color(EDragonColor::Bronze), Deg);
	P.Txt(SavingStr, CX - Px * 0.5f - 10.f, CY - 8.f, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Mist), 1.f);
	P.PopAlpha();
}
