#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Framework/Text/ITextDecorator.h"
#include "InputCoreTypes.h"
#include "UI/DragonUITypes.h"

enum class EDragonAction : uint8;

/**
 * An input glyph (SYS_UI §12.3): the binding of an action on the current glyph device, or a given
 * key. Keyboard keys are a blank keycap from Glyphs.png (1u/1.5u/2u/space by label width) with the
 * key's label drawn live in Barlow Cond SemiBold; mouse and pad buttons are atlas cells (generic
 * shapes, no platform logos). Modifiers: Hold (a ring, filled by Hold01 when >= 0), Double ("×2"),
 * Alternate ("◄►"). Re-resolves when the device or bindings change. Missing atlas: a hairline box
 * with the label (never empty).
 */
class DRAGONFLIGHT_API SDragonGlyph : public SLeafWidget
{
public:
	enum class EModifier : uint8 { None, Hold, Double, Alternate };

	SLATE_BEGIN_ARGS(SDragonGlyph)
		: _bUseAction(true), _Px(26.f), _Modifier(EModifier::None), _Hold01(-1.f), _bForceDevice(false), _Device(EUiInputDevice::KeyboardMouse)
	{}
		SLATE_ARGUMENT(bool, bUseAction)
		SLATE_ARGUMENT(EDragonAction, Action)
		SLATE_ARGUMENT(FKey, Key)
		SLATE_ARGUMENT(float, Px)
		SLATE_ARGUMENT(EModifier, Modifier)
		SLATE_ATTRIBUTE(float, Hold01)
		SLATE_ATTRIBUTE(FLinearColor, Tint)
		/** The Controls page shows KB and pad columns side by side whatever the device. */
		SLATE_ARGUMENT(bool, bForceDevice)
		SLATE_ARGUMENT(EUiInputDevice, Device)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	FKey ResolveKey() const;
	bool bUseAction = true;
	EDragonAction Action;
	FKey Key;
	float Px = 26.f;
	EModifier Modifier = EModifier::None;
	TAttribute<float> Hold01;
	TAttribute<FLinearColor> Tint;
	bool bForceDevice = false;
	EUiInputDevice Device = EUiInputDevice::KeyboardMouse;
};

/**
 * The rich-text decorator for inline glyphs: "<input action=\"Land\"/>" (optional attributes
 * hold="1", double="1", px="22") becomes an SDragonGlyph inline, baseline-aligned. Used by prompts
 * in menus, tutorials, the Controls reference and modal bodies. The HUD paints its prompt glyphs
 * with FDragonPainter::Glyph instead (same look).
 */
struct DRAGONFLIGHT_API FDragonGlyphDecorator
{
	/** SRichTextBlock::WidgetDecorator(TEXT("input"), ...) with our factory. */
	static TSharedRef<ITextDecorator> Make();
	/** Replaces "[Land]"-style action names in a plain string with the decorator markup. */
	static FString MarkupActions(const FString& Plain);
};
