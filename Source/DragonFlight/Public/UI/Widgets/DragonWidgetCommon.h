#pragma once

#include "CoreMinimal.h"
#include "Widgets/SWidget.h"
#include "Input/Events.h"
#include "UI/DragonUITypes.h"
#include "UI/DragonUIStyle.h"

/**
 * Shared behaviour of the widget kit (Private/UI/Widgets/DragonWidgetCommon.cpp). Every focusable
 * kit widget follows the same four rules, so mouse, keyboard and pad always agree:
 *
 *  1. Hover = focus: OnMouseEnter calls HoverFocus(this), which sets user focus while the device is
 *     keyboard+mouse (a pad user's focus never jumps because the pointer happens to rest on a row).
 *  2. Focus is shown by ONE ember accent (SYS_UI §1.2): the focused element gets the Ember diamond
 *     or the Ember underline, never both, and the knot turns 60° over 280 ms where a knot exists.
 *  3. Focus plays EUiSfx::Focus (rate-limited), activation EUiSfx::Accept, a refusal EUiSfx::Deny.
 *  4. Disabled widgets stay focusable (so a pad user can read why) but draw Faint and refuse with
 *     Deny; their DisabledReason shows in the description area.
 */
namespace DragonWidgets
{
	/** Rule 1. Safe to call from OnMouseEnter of any widget. */
	DRAGONFLIGHT_API void HoverFocus(const TSharedRef<SWidget>& Widget);
	/** Rule 3. */
	DRAGONFLIGHT_API void Sound(EUiSfx Sfx);
	/** Is this a confirm (MenuAccept) key event, honouring the Circle-confirm setting? */
	DRAGONFLIGHT_API bool IsAccept(const FKeyEvent& Event);
	DRAGONFLIGHT_API bool IsBack(const FKeyEvent& Event);
	/** Is the slow modifier held (MenuSecondary: X / pad X), for 1 % slider steps? */
	DRAGONFLIGHT_API bool IsFineModifierDown();
	/** The glyph device now (FDragonInputPreprocessor), KeyboardMouse when none is registered. */
	DRAGONFLIGHT_API EUiInputDevice GlyphDevice();
	/** Does the user's keyboard focus sit on Widget (user 0)? */
	DRAGONFLIGHT_API bool HasUserFocus(const SWidget& Widget);
	/**
	 * A drag that ends without its button-up (focus moved away, the view reset) must hand the
	 * mouse back too: Slate keeps a widget's capture through focus changes, and the captor would
	 * take every later click on the screen. No-op unless Widget holds the capture.
	 */
	DRAGONFLIGHT_API void DropMouseCapture(const SWidget& Widget);

	// --- kit helpers (P3 additions; additive, nothing above changed) ------------------------------
	/** Rule 3 for focus: Focus sounds only when the user moved it (navigation, pointer), never when a screen sets it on open. */
	DRAGONFLIGHT_API void FocusSound(const FFocusEvent& Event);
	/**
	 * Keeps Widget repainting for Seconds (an active timer that invalidates Paint each frame), so
	 * painted tweens stay smooth even under global invalidation; it stops by itself.
	 */
	DRAGONFLIGHT_API void Animate(SWidget& Widget, float Seconds);
	/** Text size in local (1080-reference) units for a type style, case rule applied; no painter needed (ComputeDesiredSize). */
	DRAGONFLIGHT_API FVector2D Measure(const FString& S, EDragonType Type, float PxOverride = 0.f);
	DRAGONFLIGHT_API FVector2D MeasureFont(const FString& S, const FSlateFontInfo& Font);
	/** The font FDragonPainter uses for a style: numerals ignore the text scale (they are instruments, IMPL_M1C §4.2). */
	DRAGONFLIGHT_API FSlateFontInfo PainterFont(EDragonType Type, float PxOverride = 0.f);
	/** A kit string (Content/UI/Strings/UI/widgets.csv, ui.w.*). */
	DRAGONFLIGHT_API FText Str(const TCHAR* Key);
	/** (Round 1) The width of a screen header's left-knot hairline: the H1's width + 48 (min 160). */
	DRAGONFLIGHT_API float HeaderRuleWidth(const FText& Heading);
}
