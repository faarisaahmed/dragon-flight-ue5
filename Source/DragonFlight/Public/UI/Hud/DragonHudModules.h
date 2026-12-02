#pragma once

#include "CoreMinimal.h"
#include "Layout/SlateRect.h"
#include "Core/DragonHudCore.h"
#include "UI/DragonUITypes.h"
#include "UI/DragonUIMotion.h"

class FDragonPainter;
struct FDragonUISettings;

/**
 * The flight HUD's modules (SYS_UI §5; IMPL_M1C §7). SDragonHudLayer owns one of each, ticks them
 * (real time) and paints them in the order listed here, bottom to top. Each module:
 *  - reads only FHudCtx (the frame snapshot, presence alphas, settings, safe box);
 *  - keeps its own animation state (banners, toasts sliding, pill fade) in Tick;
 *  - paints with FDragonPainter in LOCAL units (1080 on the short side): Paint is const.
 * One .cpp per module (Private/UI/Hud/Hud<Name>.cpp), so a blind compile error stays local.
 *
 * PARITY with ADragonHUD (nothing visible is lost; IMPL_M1C §7.3 maps every canvas element to its
 * module): top/bottom gradient bands, island name + rule + diamond + "Overhead"/distance line,
 * arrival banner, compass (rule, ticks, N in Bronze, heading), clock + weather, the instruments
 * block (stem, knot, 6 diamonds, mode, MPH 64 px, ALT/GROUND), health line < 99.5, aim ring,
 * prompt pill with diamond caps, objective (eyebrow, line, sub/directions + km), letterbox,
 * subtitles with speaker colours and the speaker card, skip ring, saving knot, scene fade, the
 * report notice, and the first-flights controls hint (now a Tutorial prompt). The "Esc Menu / Tab
 * Chart" text under the clock becomes that same tutorial prompt (SYS_UI §5.6).
 */

/** What every module gets each frame. */
struct DRAGONFLIGHT_API FHudCtx
{
	const FUiHudFrame* Frame = nullptr;
	const DragonCore::Hud::Machine* Presence = nullptr;
	const FDragonUISettings* Settings = nullptr;
	FVector2D Size = FVector2D(1920.0, 1080.0);
	/** The safe area: 64/44 px insets at 100 %; a smaller safe-area setting (85-99 %) pulls the box in toward the centre; on ultrawide with "16:9" clamp, centred 16:9. */
	FSlateRect Safe;
	double Now = 0.0;
	float Dt = 0.f;
	/** Presence alpha of an element (1 when the HUD mode is Full; Prompts/Subtitles ignore Off). */
	float Alpha(EHudElement E) const;
	const FUiHudFrame& F() const { return *Frame; }

	/** (Round 1) 0-1: how much the arrival banner is showing; the region block fades out under it. */
	float ArrivalCover = 0.f;

	/** For UI sounds (DragonUISfx::Play) from module ticks; the owning UI subsystem. May be null. */
	const UObject* WorldContext = nullptr;

	// Layout in IMPL_M1C §7.2 is written for 1920x1080 with the 64/44 safe insets; these map a
	// reference coordinate to the live safe box, so every element keeps its distance from the edge
	// it hangs from (at 16:10, ultrawide 16:9 clamp, or a smaller safe area).
	float FromLeft(float RefX) const { return (float)Safe.Left + (RefX - 64.f); }
	float FromRight(float RefX) const { return (float)Safe.Right + (RefX - 1856.f); }
	float FromTop(float RefY) const { return (float)Safe.Top + (RefY - 44.f); }
	float FromBottom(float RefY) const { return (float)Safe.Bottom + (RefY - 1036.f); }
	float CentreX() const { return (float)(Safe.Left + Safe.Right) * 0.5f; }
};

class DRAGONFLIGHT_API FDragonHudModule
{
public:
	virtual ~FDragonHudModule() = default;
	virtual const TCHAR* GetName() const = 0;
	virtual void Tick(const FHudCtx& Ctx) {}
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const = 0;
	/** Still animating something a shot should wait for (a banner mid-hold is fine; a slide is not). */
	virtual bool IsAnimating() const { return false; }
};

/** The soft dark top (130 px, 0.30) and bottom (200 px, 0.27) bands, always under the type. Off with the HUD. */
class FHudBands final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Bands"); }
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
};

/** Top left: island name (Marcellus 26), hairline + diamond, "Overhead" / "Varðey · 2.4 km"; the tell line in Saga mode. */
class FHudRegion final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Region"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;

private:
	FName ShownId;
	bool bShownOver = false;
	bool bHaveShown = false;
	double ChangedAt = -1.0;
	int32 LastDistance = -1;            // 0.1 km steps: the sub line is re-formatted only when it changes
	FString TitleStr, SubStr, TellStr, TellRaw;
};

/** Top centre: SYS_UI §5.3 ribbon (640 px / 110°, quadratic edge fade, ticks every 15°, NE 17 px CondBold, N E S W 27 px Marcellus with N Bronze), heading under it, marker icons above it (objective ring + distance pill + height caret, places, lairs), clamped carets at the ends (2 per side), the wind streamer above 6 m/s. */
class FHudCompass final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Compass"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FString Points[8];                  // N NE E SE S SW W NW (strings: hud.csv)
	FString HeadingStr;
	int32 LastHeading = -1;
	FString ObjectiveDistStr;
	int32 LastObjectiveDist = -1;
};

/** Top right: clock (CondBold 30, digits in fixed cells), weather (Marcellus 18, Bronze), "Day 6" in Saga mode. */
class FHudClock final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Clock"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FString ClockStr, WeatherStr, DayStr;
	int32 LastMinute = -1;
	bool bLastClock24 = true;
	int64 LastDay = -1;
};

/** SYS_UI §5.4: eyebrow with ink-drawn rules either side, H2 line, Prose italic sub + distance pill (or Told directions); collapses to the line; completion turns the line Ember, draws a ✓ knot, holds 1.4 s, slides into the next. */
class FHudObjective final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Objective"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;

private:
	uint32 LastSerial = 0;
	double ChangedAt = -1.0;
	double DoneAt = -1.0;
	FUiObjectiveView Outgoing;          // the previous objective sliding out
	bool bHasOutgoing = false;

	void TakeIncoming(const FUiObjectiveView& In, double Now);
	void PaintOne(FDragonPainter& P, const FHudCtx& Ctx, const FUiObjectiveView& V, float Expand01, float Alpha,
		float OffsetY, double Since, bool bLive) const;

	FUiObjectiveView Shown;             // what is on screen (a completed one holds while the next waits)
	bool bHasShown = false;
	bool bPending = false;              // a new objective waits for the completion hold
	double OutgoingAt = -1.0;
	double SubChangedAt = -1.0;
	FDragonFade Expand;                 // 1 = all three lines, 0 = the collapsed line
	FString DistanceStr;
	int32 LastDistance = -1;
	FString LastChapter;                // the chapter card (FHudBanners) hides the tracker while it plays
	double ChapterAt = -1.0;
};

/** SYS_UI §5.5: projected markers: objective ring (24 px, breathing, Ember; distance under it; pinned to the safe box with a chevron when off-screen), pins and places (14 px, within 1.5 km), occluded at 35 % without labels. */
class FHudMarkers final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Markers"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	// Distance labels by marker slot, re-formatted only when the shown value changes.
	TArray<FString> DistStr;
	TArray<int32> DistKey;
};

/** Bottom left (SYS_UI §5.6): bronze stem + knot, 6 spark diamonds (the next empty one fills bottom-up in Plasma @ 0.5 while recharging; all spent: one Madder flash), mode (Cond 14, Bronze), speed (NumeralXL 64, fixed cells; Ember when flat out), unit (Micro), ALT/GROUND (GROUND Amber under 20 m when not landing). Ground: the gait name only, no speed. */
class FHudInstruments final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Instruments"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	DragonCore::Hud::Readout Speed, Alt, Agl;
	double SpentFlashAt = -1.0;
	int32 LastShots = 6;

	FString SpeedStr, AltStr, AglStr, ModeStr, UnitStr;
	long long LastSpeed = -1, LastAlt = MIN_int64, LastAgl = MIN_int64;
	uint8 LastUnits = 255;
	FDragonFade FlatOut;                // the speed numerals' Ember tint eases in and out
};

/** SYS_UI §5.7: 160 px, 140° smile under the centre at 0.585 H; Frost -> Bronze -> Madder (blinks 2 Hz under 25 %); shows below 100 %, hides 1.2 s after refilling. */
class FHudStamina final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Stamina"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	double FullSince = -1.0;
	float LastStamina01 = 1.f;
	bool bSpent = false;                // hit empty: Madder until it is back above 25 %
};

/** SYS_UI §5.8: the 4-arc ring at 18 px + dot (today's), plus 6 charge ticks at 26 px when aiming; the Reticle setting (Aim only / Always / Dot). */
class FHudReticle final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Reticle"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	double SpentFlashAt = -1.0;
	int32 LastShots = 6;
	FDragonFade Idle;                   // the Always/Dot reticle when not aiming
};

/** Bottom right (SYS_UI §6.5): vigour bar 220x4 with the ghost, "SPENT" under 30 %, mending shimmer; bind cords (10 ╳, Rope -> Madder at 8+); injury glyphs with radial timers. Not drawn when nominal (today: the health line appears under 99.5). */
class FHudCondition final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Condition"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	FDragonFade Spent;                  // the label swap VIGOUR -> SPENT crossfades
	FDragonFade Tight;                  // bind 8+: the cords draw together
	FDragonFade FedShown;               // M4: the Fed glyph (hungry, or just ate)
	FDragonFade WetShown;               // M4: the Wet glyph (wet wings)
	/** M4: the needs row (Fed fish, Wet drop, each in a ring that fills with its level) above the Weariness bar. */
	void PaintNeeds(FDragonPainter& P, const FUiConditionView& C, float Right, float Y) const;
};

/** SYS_UI §5.9: the pill at 0.74 H (Body 19, glyph + verb, 18 px padding, black @ 0.32, bronze diamond caps), Ember hold hairline, blocked = Mist text + Madder left cap; the secondary at 70 % under it. 180 ms in, 300 ms out. */
class FHudPrompts final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Prompts"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	uint32 LastSerial = 0;
	FDragonFade Shown;
	FUiPromptView Last;                 // kept while fading out

	void PaintPill(FDragonPainter& P, const FHudCtx& Ctx, const FDragonPrompt& Pr, float CX, float Y, float Scale, bool bPrimary) const;
	double ChangedAt = -1.0;
	FDragonFade SecondaryShown;
	mutable float GlyphW[2] = { 0.f, 0.f };   // last painted glyph width (primary, secondary): centres the pill
};

/** SYS_UI §5.10: right column from x 1520 (relative to the right safe edge), y 230; up to 3, 336 px wide, slide in from +24 px (200 ms), fade out (400 ms), ×N counts, coloured left knot per kind. */
class FHudToasts final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Toasts"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;

private:
	TMap<uint32, double> BornAt;        // toast id -> real time first seen
	TMap<uint32, float> SlotY;          // toast id -> eased row offset (the column closes up smoothly)
	TMap<uint32, FString> CountStr;     // "×2"
	TMap<uint32, FString> Line2Src;     // (round 1) the second line as given, and as fitted to W-46 with an ellipsis
	TMap<uint32, FString> Line2Fit;
	TArray<uint32> Gone;                // scratch (no per-frame allocation once warm)
};

/** SYS_UI §5.11: region arrival (Banner 54 at 0.20 H, gloss in ProseItalic 22, rule ink-draw, "DISCOVERED" eyebrow on first visit; 600 in / 3.2 hold / 1200 out; repeat visit 40 px, 2.5 s) and the chapter card (letter-spacing collapsing 600 -> 240 over 1.6 s, title through a fake blur of 3 converging copies; 4.2 s). */
class FHudBanners final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Banners"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
	virtual bool IsAnimating() const override;
	/** (Round 1) The arrival banner's alpha at Now (0 when none): FHudCtx::ArrivalCover. */
	float ArrivalAlpha(double Now) const;

private:
	uint32 LastArrival = 0;
	double ArrivalAt = -1.0;
	bool bFirstVisit = false;
	FUiRegionView Arrival;
	FText LastChapter;
	double ChapterAt = -1.0;

	void PaintArrival(FDragonPainter& P, const FHudCtx& Ctx) const;
	void PaintChapter(FDragonPainter& P, const FHudCtx& Ctx) const;
	FString ChapterEyebrow, ChapterTitle;
	FString DiscoveredStr;
	float ArrivalTotalS = 5.f;
};

/** SYS_UI §5.12: centred block ≤ 1000 px, 2 lines max, Subtitle face at the setting's size, speaker name in its colour, background at the setting's opacity (12 px pad, 4 px radius), ‹ › off-screen chevrons, [distant] in Faint, speaker card above (420x72: sigil, H3 name, Small role). Inside the letterbox during scenes. */
class FHudSubtitles final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Subtitles"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	// The lines' rows (split at "\n") and speaker prefixes, rebuilt only when a new line arrives.
	static constexpr int32 MaxLines = 2;
	FName LineIds[MaxLines];
	FString Rows[MaxLines][2];
	int32 RowCount[MaxLines] = {};
	FString Who[MaxLines];
	FString TagStr[MaxLines];
	FString DistantStr;                 // "[distant]  "
};

/** SYS_UI §5.13: letterbox bars (11 % H each, from the scene director's 0..1), the hold-to-skip ring bottom right ("Hold to skip" + 24-segment ring filling Ember), the scene fade. Drawn even with the HUD off (accessibility). */
class FHudLetterbox final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Letterbox"); }
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
};

/** SYS_UI §5.10: the autosave knot (24 px, a turn per 6 s, "SAVING" Micro) bottom right above the condition cluster; shown at least 1.2 s. */
class FHudSaveKnot final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("SaveKnot"); }
	virtual void Tick(const FHudCtx& Ctx) override;
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;

private:
	double ShownSince = -1.0;
	FDragonFade Shown;
	FString SavingStr;
};

/** DragonReport::Notice() at 0.1 H (BodyStrong 18, Bronze), as today. */
class FHudNotice final : public FDragonHudModule
{
public:
	virtual const TCHAR* GetName() const override { return TEXT("Notice"); }
	virtual void Paint(FDragonPainter& P, const FHudCtx& Ctx) const override;
};
