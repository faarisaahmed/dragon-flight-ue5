#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

class SDragonMenuItem;
class SDragonText;
class SDragonRule;

/**
 * Taken (SYS_UI §6.7, ROADMAP C10/C13), the M1C stub: the card and its entrance, no captivity yet.
 *
 *   rope vignette (RopeEdge.png) closes from 0 to an 18 % inset over 1.2 s, the world
 *   desaturating under it (an overlay tint in M1C: the post-process belongs to M2), then Night;
 *
 *                              TAKEN                    (Banner 54, Frost)
 *                       ══════════◆══════════
 *        "Rope and iron, and a slot of sky above."      (Prose italic: ui.taken.line)
 *
 *                ◆ BREAK FREE           (continue into the captivity escape)
 *                  RETURN TO LAST REST  (hold 0.6 s; Gentle difficulty only, C13)
 *
 *                  Times taken this saga: 2             (Small, Faint)
 *
 * M1C behaviour: Break Free pops to flight (M2 wires it to the escape); Return to last rest loads
 * the newest rest (else auto) slot through FDragonUIFlow::LoadSlot, shown only on Gentle. Opened by
 * DF.UiTaken (non-Shipping) and the ui_taken shot. Pauses.
 */
class DRAGONFLIGHT_API SDragonTakenCard : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonTakenCard) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Taken; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Sky; }
	/** (Round 1, item 18) The last frame blurs behind the night, so the world is felt, not seen. */
	virtual bool WantsBlur() const override { return true; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override { return true; }   // there is no backing out of capture
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual bool IsAnimating() const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	/** Seconds after activation when the card starts to appear (after the rope close and the fade to Night). */
	float CardStartS() const;
	/** 0..1 presence of the card (time-based, so it needs no tick). */
	float CardAlpha() const;
	void FindRestSlot();

	TSharedPtr<SDragonMenuItem> BreakFree;
	TSharedPtr<SDragonMenuItem> ReturnToRest;
	TSharedPtr<SWidget> ReturnHold;   // the hold-to-confirm wrapper round ReturnToRest (nav target)
	FDragonTween CloseT;     // the rope vignette and the desaturation
	FDragonTween CardT;      // the card after the fade to Night
	FString RestSlot;        // newest rest slot, else newest auto; empty = nothing to return to
	int32 TimesTaken = 0;
	FText CountLine;         // "Times taken this saga: 2" (empty when 0)
	TSharedPtr<SDragonRule> CardRule;
	TArray<TSharedPtr<SDragonText>> RiseTexts;   // replayed to rise in as the card appears
};
