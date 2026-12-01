#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"

void FHudNotice::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	// DragonReport::Notice ("Report sent"), centred at 0.1 H in Bronze, as the canvas drew it.
	const FString& Notice = Ctx.F().Notice.ToString();
	if (Notice.IsEmpty()) return;
	P.Txt(Notice, Ctx.CentreX(), (float)Ctx.Size.Y * 0.1f, EDragonType::BodyStrong, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f);
}
