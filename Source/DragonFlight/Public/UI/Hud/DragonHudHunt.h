#pragma once

#include "CoreMinimal.h"
#include "UI/Hud/DragonHudModules.h"
#include "UI/DragonUIHuntTypes.h"
#include "UI/DragonUIMotion.h"

class UWorld;
class APlayerController;
class FDragonPainter;
struct FUiHudFrame;
struct FUiConditionView;

/**
 * The hunt HUD (ROADMAP M2; SYS_UI §6; IMPL_M2 §6). Five new modules in the M1C module system
 * (DragonHudModules.h): each reads only FHudCtx (the frame's FUiHuntView), keeps its own animation state,
 * paints with FDragonPainter in local units, one .cpp each under Private/UI/Hud/. Layout numbers are
 * Tune.json keys (defaults in code via FDragonUITune::F) under "Hunt.*". Strings: Content/UI/Strings/UI/hunt.csv.
 *
 * Order in SDragonHudLayer (integrator edit U3), bottom to top:
 *   Bands, HuntMarks, Markers, Reticle, ThreatRing, Stamina, Compass, Region, Clock, Objective, Instruments,
 *   Condition, BindCords, Exposure, Toasts, Banners, Struggle, Prompts, Subtitles, Letterbox, SaveKnot, Notice.
 *
 * Presence: the Machine's Hunted/Bound/NearPeople contexts (integrator edit U4 feeds bHunted, bBound,
 * bNearPeople from FUiHuntView). HUD mode Off keeps Prompts, Subtitles, Struggle and ThreatRing (SYS_UI
 * §5.2: "in M2 the struggle and threat ring"). Captive (FUiHuntView::bCaptive) draws only Prompts,
 * Subtitles, Struggle, HuntMarks (the guard's), Exposure and the captive objective line (in Struggle).
 * Colour-blind modes: every state has its own shape (marks), the incoming chevron has its own glyph.
 */

/** SYS_UI §6.1: the almond eyes over people within 480 m (<= 24). Hunt.MarkMinPx 18, Hunt.MarkMaxPx 28, Hunt.MarkLift 0.6 m. */
class FHudHuntMarks final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("HuntMarks"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;

private:
	TMap<uint32, double> AlertSince;        // pop-in 1.25 -> 1 over 0.18 s
	TMap<uint32, float> Shown;              // fade in/out per mark
};

/**
 * SYS_UI §6.2 + §6.3: the invisible ring at 0.22 H; arcs for off-screen/behind hunters with awareness
 * >= 0.3 (8 + 22 deg x aware, merge within 12 deg, <= 8); chevrons for nets with TTI <= 2.5 s, each with a
 * closing ring 48 -> 12 px and a flash under 0.4 s; on-screen nets get a Madder hairline 0.4 s ahead.
 * Hunt.RingR 0.22, Hunt.ArcThick 4, Hunt.ChevronPx 18, Hunt.TtiRingMax 48, Hunt.TtiRingMin 12.
 */
class FHudThreatRing final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("ThreatRing"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FDragonFade Shown;
	TMap<uint32, double> FirstSeen;
};

/**
 * SYS_UI §6.4: the 30 px exposure eye to the right of the spark pips (closed / lidded / open / rays) and
 * the flame tick when he stands in a light's radius. Shown only when FUiHuntView::bShowExposure.
 * Hunt.ExposureX (from the instruments' right), Hunt.ExposurePx 30.
 */
class FHudExposure final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Exposure"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FDragonFade Shown;
	float Smoothed = 0.f;
};

/**
 * SYS_Hunters §11 "Bind meter" part two: the little dragon silhouette (top view, 96 px) left of the
 * condition cluster with a glyph at each attach point (a net square on a wing, the body net over the
 * back, the hobble at the wing roots, the hood on the head), each glyph's fill draining with integrity
 * and a bite arc while bitten. (The ten crossed cords themselves are FHudCondition's, fed Bind01.)
 * Hunt.CordsX 1580, Hunt.CordsY 1000, Hunt.CordsPx 96.
 */
class FHudBindCords final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("BindCords"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FDragonFade Shown;
	TMap<int32, float> GlyphFade;
};

/**
 * SYS_UI §6.6 struggle widget:
 *   Snared       the 120 px rope ring at 0.62 H with 3 knots; the ring drains with the snare; the chip
 *                [A] ◄ ► [D] with the expected side glowing Ember; each crossing unties a knot (3 fibres over
 *                200 ms, rope-creak click)
 *   Pinned       the 200 px ring with the tightening Madder bind arc; up to 3 chips (Thrash ◄►, Spark down to
 *                burn [LMB], Bite [R]); the rest of the HUD at 0.4 alpha (the layer applies it while Pinned)
 *   LastStruggle the 200 px ring with the chant's beat as a pulsing knot; 3 heave marks; "HEAVE" on the beat
 *   Rock         (captivity) the same ring for the cart's rock, plus the captive objective line above it
 * Hold-assist mode shows "Hold" chips. Hunt.SnareRingPx 120, Hunt.PinRingPx 200, Hunt.StruggleY 0.62.
 */
class FHudStruggle final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Struggle"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;

private:
	FDragonFade Shown;
	FUiStruggleView::EMode LastMode = FUiStruggleView::EMode::None;
	int32 LastKnotsLeft = 3;
	double KnotUntiedAt = -1.0;             // the 200 ms fibre burst
	TArray<FString> ChipStr;
};

/**
 * Fills FUiHuntView (and the hunt half of FUiConditionView: Vigour01 = 1 - Weariness / 100, Bind01,
 * Strain band -> injury glyphs: band 1 Bruised, band 2+ TornMembrane) from the game. Called by
 * FDragonHudModelBuilder::Build (integrator edit U2) after BuildCondition, so it overrides the M1C
 * health mirror. Projection through FDragonHudModelBuilder::ProjectM; marks occluded by the person's own
 * LOS flag (no extra traces). The first-ever incoming net sets bFirstIncoming once per saga
 * (FDragonUISettings tutorial flag "hunt_first_net").
 */
struct DRAGONFLIGHT_API FDragonHudHuntModel
{
	static void Build(UWorld* World, APlayerController* PC, const FVector2D& ViewSize, double RealTime, float RealDt, FUiHuntView& Out, FUiConditionView& InOutCondition);
};

/**
 * -UiFake hunt scenes (integrator edit U5 adds EUiFakeScene::Near, Hunted, Snared, Pinned, Captive and calls
 * Fill from FDragonUIFake::FillHud): deterministic marks, arcs, chevrons, glyphs and struggle states for the
 * ui_hud_{near,hunted,snared,pinned,captive} gallery shots, from the scene's frozen time.
 */
struct DRAGONFLIGHT_API FDragonUIFakeHunt
{
	/** Scene name as in -UiFake=<scene> ("near", "hunted", "snared", "pinned", "captive"); false = not a hunt scene. */
	static bool Fill(const FString& SceneName, double Time, FUiHudFrame& Frame);
};
