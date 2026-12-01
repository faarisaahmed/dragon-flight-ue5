#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUITune.h"

void FHudBands::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned TopH(TEXT("Hud.BandTopH"), 200.f);
	static FDragonTuned TopA(TEXT("Hud.BandTopA"), 0.62f);
	static FDragonTuned TopExp(TEXT("Hud.BandTopExp"), 1.2f);
	static FDragonTuned BotH(TEXT("Hud.BandBotH"), 200.f);
	static FDragonTuned BotA(TEXT("Hud.BandBotA"), 0.36f);

	// The bands exist so the type reads over a bright sky or sea (SYS_UI §1.2 rule 3: no texture
	// behind HUD text). The top one reaches 240 px with a gentler (1-t)^1.5 falloff so it still darkens
	// the objective block at y 112-195 (at 130 px / squared it gave the objective nothing over cloud:
	// round 1, item 2). They fade with the type they sit under, so a calm screen with nothing on it is
	// not darkened at its edges. Round 2 (item 4): 200 px at 0.62 with a (1-t)^1.2 falloff, denser
	// near the edge, where the clock, compass and region sit on their 1 px outlines.
	const float TopPresence = FMath::Max(FMath::Max(Ctx.Alpha(EHudElement::Compass), Ctx.Alpha(EHudElement::Region)),
		FMath::Max(Ctx.Alpha(EHudElement::Clock), Ctx.Alpha(EHudElement::Objective)));
	const float BotPresence = FMath::Max(FMath::Max(Ctx.Alpha(EHudElement::Instruments), Ctx.Alpha(EHudElement::Condition)),
		Ctx.F().Subtitles.Lines.Num() > 0 ? Ctx.Alpha(EHudElement::Subtitles) : 0.f);

	if (TopPresence > 0.003f) P.Band(0.f, TopH.Get(), TopA.Get() * TopPresence, true, TopExp.Get());
	if (BotPresence > 0.003f) P.Band(P.H(), BotH.Get(), BotA.Get() * BotPresence, false);
}
