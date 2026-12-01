#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Text/STextBlock.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"

/**
 * A text block in the house type (SYS_UI §1.4): a type style and a colour token instead of raw
 * fonts, the style's case rule, wrapping, and the "Rise" entrance (+6 px, alpha 0 -> rest over
 * 200 ms after RiseDelay; Reduce Motion: a fade). Rebuilds its font when the text scale changes
 * (FDragonUIStyle::GetSerial). Use it for every label in screens; the HUD paints text itself.
 *
 * Rich mode (bRich): an SRichTextBlock with FDragonGlyphDecorator, so "<input action=\"Land\"/>"
 * shows the current device's glyph inline and updates when the device changes.
 */
class DRAGONFLIGHT_API SDragonText : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonText)
		: _Type(EDragonType::Body)
		, _Color(EDragonColor::Frost)
		, _Justify(ETextJustify::Left)
		, _AutoWrap(false)
		, _WrapAt(0.f)
		, _bRise(false)
		, _RiseDelay(0.f)
		, _bRich(false)
		, _PxOverride(0.f)
	{}
		SLATE_ATTRIBUTE(FText, Text)
		SLATE_ARGUMENT(EDragonType, Type)
		SLATE_ATTRIBUTE(EDragonColor, Color)
		SLATE_ARGUMENT(ETextJustify::Type, Justify)
		SLATE_ARGUMENT(bool, AutoWrap)
		SLATE_ARGUMENT(float, WrapAt)
		/** Play the Rise entrance when constructed (and on Replay()). */
		SLATE_ARGUMENT(bool, bRise)
		SLATE_ARGUMENT(float, RiseDelay)
		SLATE_ARGUMENT(bool, bRich)
		SLATE_ARGUMENT(float, PxOverride)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void SetText(const TAttribute<FText>& InText);
	void SetColor(const TAttribute<EDragonColor>& InColor);
	/** Plays the Rise again (a list item re-entering). */
	void Replay(float Delay = 0.f);

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	void RebuildFont();
	TAttribute<FText> Text;
	TAttribute<EDragonColor> Color;
	EDragonType Type = EDragonType::Body;
	float PxOverride = 0.f;
	bool bRich = false;
	double RiseStart = -1.0;
	float RiseDelay = 0.f;
	uint32 StyleSerial = 0;
	TSharedPtr<SWidget> Inner;
	FTextBlockStyle LocalStyle;
	// (P3, private) rich mode: the colour baked into LocalStyle, and the glyph state the layout was built for.
	EDragonColor RichColor = EDragonColor::Count;
	uint32 GlyphState = 0;
	mutable FString CacheSrc;
	mutable FText CacheOut;
	FText CasedText() const;
};
