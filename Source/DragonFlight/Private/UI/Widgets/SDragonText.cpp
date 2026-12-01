#include "UI/Widgets/SDragonText.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonGlyph.h"
#include "Framework/Text/ITextDecorator.h"
#include "Rendering/SlateRenderTransform.h"
#include "Widgets/Text/SRichTextBlock.h"
#include "Widgets/Text/STextBlock.h"

namespace
{
	/** Device and bindings together: either one changes the width of inline glyphs. */
	uint32 CurrentGlyphState()
	{
		return HashCombine(GetTypeHash((uint8)DragonWidgets::GlyphDevice()), GetTypeHash(FDragonActions::Get().GetSerial()));
	}

	/** Slate's natural line is about 1.2 em for these faces; the type table gives absolute multiples. */
	float LinePercent(EDragonType Type)
	{
		return FMath::Clamp(FDragonUIStyle::TypeSpec(Type).LineHeight / 1.2f, 0.8f, 1.5f);
	}

	/** Upper-cases text but not rich markup (a "<input action=...>" tag must keep its spelling). */
	FString UpperOutsideTags(const FString& S)
	{
		FString R = S;
		bool bInTag = false;
		for (int32 i = 0; i < R.Len(); ++i)
		{
			const TCHAR C = R[i];
			if (C == TEXT('<')) bInTag = true;
			else if (C == TEXT('>')) bInTag = false;
			else if (!bInTag) R[i] = FChar::ToUpper(C);
		}
		return R;
	}
}

void SDragonText::Construct(const FArguments& InArgs)
{
	Text = InArgs._Text;
	Color = InArgs._Color;
	Type = InArgs._Type;
	PxOverride = InArgs._PxOverride;
	bRich = InArgs._bRich;
	RiseDelay = InArgs._RiseDelay;
	StyleSerial = FDragonUIStyle::GetSerial();

	LocalStyle = FDragonUIStyle::TextStyle(Type, bRich ? Color.Get() : EDragonColor::Frost);
	LocalStyle.SetFont(FDragonUIStyle::Font(Type, PxOverride));

	const bool bWrap = InArgs._AutoWrap || InArgs._WrapAt > 0.f;
	if (bRich)
	{
		RichColor = Color.Get();
		GlyphState = CurrentGlyphState();
		TArray<TSharedRef<ITextDecorator>> Decorators;
		Decorators.Add(FDragonGlyphDecorator::Make());
		TSharedRef<SRichTextBlock> Rich = SNew(SRichTextBlock)
			.Text_Lambda([this]() { return CasedText(); })
			.TextStyle(&LocalStyle)
			.Decorators(Decorators)
			.AutoWrapText(InArgs._AutoWrap)
			.WrapTextAt(InArgs._WrapAt)
			.Justification(InArgs._Justify);
		if (bWrap)
		{
			Rich->SetLineHeightPercentage(LinePercent(Type));
			Rich->SetApplyLineHeightToBottomLine(false);
		}
		Inner = Rich;
	}
	else
	{
		TSharedRef<STextBlock> Plain = SNew(STextBlock)
			.Text_Lambda([this]() { return CasedText(); })
			.TextStyle(&LocalStyle)
			.Font(LocalStyle.Font)
			.ColorAndOpacity_Lambda([this]() { return FSlateColor(FDragonUIStyle::Color(Color.Get())); })
			.AutoWrapText(InArgs._AutoWrap)
			.WrapTextAt(InArgs._WrapAt)
			.Justification(InArgs._Justify);
		if (bWrap)
		{
			// Only wrapped text uses the table's line height; a single line keeps its natural box.
			Plain->SetLineHeightPercentage(LinePercent(Type));
			Plain->SetApplyLineHeightToBottomLine(false);
		}
		Inner = Plain;
	}
	ChildSlot[Inner.ToSharedRef()];

	if (InArgs._bRise) Replay(RiseDelay);
}

FText SDragonText::CasedText() const
{
	// The same FText object comes back while the source is unchanged, so the text block's bound
	// attribute sees no change and never re-lays out for nothing.
	const FText Src = Text.Get();
	const FString& S = Src.ToString();
	if (S.Equals(CacheSrc, ESearchCase::CaseSensitive) && !CacheOut.IsEmpty()) return CacheOut;
	CacheSrc = S;
	if (!FDragonUIStyle::TypeSpec(Type).bUpper) CacheOut = Src;
	else CacheOut = bRich ? FText::FromString(UpperOutsideTags(S)) : FDragonUIStyle::Cased(Type, Src);
	return CacheOut;
}

void SDragonText::SetText(const TAttribute<FText>& InText)
{
	Text = InText;
	CacheSrc.Reset();
	CacheOut = FText::GetEmpty();
	if (Inner.IsValid()) Inner->Invalidate(EInvalidateWidgetReason::Layout);
}

void SDragonText::SetColor(const TAttribute<EDragonColor>& InColor)
{
	Color = InColor;
	// Rich text bakes the colour into its style; plain text reads the attribute every paint.
	if (bRich) RebuildFont();
	else if (Inner.IsValid()) Inner->Invalidate(EInvalidateWidgetReason::Paint);
}

void SDragonText::Replay(float Delay)
{
	RiseStart = DragonUINow();
	RiseDelay = Delay;
	SetRenderOpacity(0.f);
	DragonWidgets::Animate(*this, Delay + FDragonUIStyle::Motion(EDragonMotion::Small));
}

void SDragonText::RebuildFont()
{
	StyleSerial = FDragonUIStyle::GetSerial();
	LocalStyle = FDragonUIStyle::TextStyle(Type, bRich ? Color.Get() : EDragonColor::Frost);
	LocalStyle.SetFont(FDragonUIStyle::Font(Type, PxOverride));
	if (!Inner.IsValid()) return;
	if (bRich)
	{
		RichColor = Color.Get();
		StaticCastSharedPtr<SRichTextBlock>(Inner)->SetTextStyle(LocalStyle);
	}
	else
	{
		StaticCastSharedPtr<STextBlock>(Inner)->SetFont(LocalStyle.Font);
	}
}

void SDragonText::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);

	// Text scale, colour-blind or Tune.json changes rebuild the font (FDragonUIStyle::Invalidate).
	if (StyleSerial != FDragonUIStyle::GetSerial()) RebuildFont();
	if (bRich)
	{
		if (Color.Get() != RichColor) RebuildFont();
		const uint32 State = CurrentGlyphState();
		if (State != GlyphState)
		{
			// Inline glyphs changed width (pad <-> keyboard, a rebind): the cached layout must reflow.
			GlyphState = State;
			StaticCastSharedPtr<SRichTextBlock>(Inner)->Refresh();
		}
	}

	if (RiseStart >= 0.0)
	{
		const double Now = DragonUINow();
		const FVector2D R = DragonRise(Now, RiseStart, RiseDelay);
		SetRenderOpacity(FMath::Clamp((float)R.Y, 0.f, 1.f));
		SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2f(0.f, (float)R.X))));
		if (Now - RiseStart - RiseDelay >= FDragonUIStyle::Motion(EDragonMotion::Small))
		{
			RiseStart = -1.0;
			SetRenderOpacity(1.f);
			SetRenderTransform(TOptional<FSlateRenderTransform>());
		}
	}
}
