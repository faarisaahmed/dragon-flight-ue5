#pragma once

#include "CoreMinimal.h"
#include "UI/Hud/DragonHudModules.h"
#include "UI/DragonUIMinimapTypes.h"

class UWorld;

/**
 * Fills the view (game thread; cheap: the atlas brushes are long-lived, Gather copies <= 64 marks).
 * Keeps no state but RangeM, which it eases in place (InOut).
 */
DRAGONFLIGHT_API void BuildMinimapView(UWorld* World, bool bSettingOn, float RealDt, FUiMinimapView& InOut);

/**
 * Top right: the 200 px heading-up disc (FDragonChartPainter::PaintDisc) with a Night ring, cut
 * from the active chart style (charcoal before chart_inked). The clock and weather move under it
 * (integrator edit U4 in HudClock.cpp: ClockY += MinimapH when Frame.Minimap.bOn). Presence: the
 * Compass element's rule (it is navigation); hidden in cinema and captive states.
 * Tune.json keys: Minimap.Size (200), Minimap.Right (64), Minimap.Top (44), Minimap.Ring (3).
 */
class FHudMinimap final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Minimap"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FString Letters[4];                 // N E S W (hud.csv dir.n...)
	FString ObjectiveDistStr;
	int32 LastObjectiveDist = -1;
	float ShownAlpha = 0.f;
};
