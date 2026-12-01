#include "UI/Widgets/SDragonGlyph.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Framework/Text/ITextDecorator.h"
#include "Framework/Text/SlateWidgetRun.h"
#include "Framework/Text/TextDecorators.h"
#include "Rendering/SlateRenderer.h"
#include "Widgets/Text/SRichTextBlock.h"

namespace
{
	constexpr float HoldPad = 5.f;      // the hold ring sits outside the glyph
	constexpr float ArrowW = 9.f;       // each ◄ ► of the Alternate modifier
	constexpr float DoubleGap = 3.f;
}

void SDragonGlyph::Construct(const FArguments& InArgs)
{
	bUseAction = InArgs._bUseAction;
	Action = InArgs._Action;
	Key = InArgs._Key;
	Px = FMath::Max(13.f, InArgs._Px);
	Modifier = InArgs._Modifier;
	Hold01 = InArgs._Hold01;
	Tint = InArgs._Tint;
	bForceDevice = InArgs._bForceDevice;
	Device = InArgs._Device;
}

FKey SDragonGlyph::ResolveKey() const
{
	if (!bUseAction) return Key;
	// Resolved every time it is asked: a device switch or a rebind shows on the next frame.
	return FDragonActions::Get().PrimaryKey(Action, bForceDevice ? Device : DragonWidgets::GlyphDevice());
}

FVector2D SDragonGlyph::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	FVector2D S = FDragonPainter::GlyphSize(ResolveKey(), Px);
	switch (Modifier)
	{
	case EModifier::Hold:
		S.X += HoldPad * 2.f;
		S.Y += HoldPad * 2.f;
		break;
	case EModifier::Double:
		S.X += DoubleGap + DragonWidgets::Measure(DragonWidgets::Str(TEXT("ui.w.double")).ToString(), EDragonType::Micro).X;
		break;
	case EModifier::Alternate:
		S.X += ArrowW * 2.f;
		break;
	default:
		break;
	}
	return S;
}

int32 SDragonGlyph::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const FLinearColor C = Tint.IsSet() ? Tint.Get() : FDragonUIStyle::Color(EDragonColor::Frost);
	const FKey K = ResolveKey();
	const FVector2D GS = FDragonPainter::GlyphSize(K, Px);
	float X = 0.f;
	if (Modifier == EModifier::Hold) X = HoldPad;
	if (Modifier == EModifier::Alternate) X = ArrowW;
	const float Y = (P.H() - Px) * 0.5f;
	P.GlyphKey(K, X, Y, Px, C);

	switch (Modifier)
	{
	case EModifier::Hold:
		P.HoldMark(X, Y, (float)GS.X, (float)GS.Y, C, Hold01.Get(-1.f));
		break;
	case EModifier::Double:
	{
		// "×2" as a subscript at the glyph's foot.
		const FString Two = DragonWidgets::Str(TEXT("ui.w.double")).ToString();
		const FVector2D TS = P.Measure(Two, EDragonType::Micro);
		P.Txt(Two, X + (float)GS.X + DoubleGap, Y + Px - (float)TS.Y * 0.85f, EDragonType::Micro, C, 0.f, EDragonTextFx::None);
		break;
	}
	case EModifier::Alternate:
	{
		// ◄ ►: alternate (mash left/right) shown as two small chevrons hugging the glyph.
		const float CY = Y + Px * 0.5f;
		const FVector2D L[3] = { FVector2D(1.0, CY), FVector2D(ArrowW - 2.0, CY - 4.0), FVector2D(ArrowW - 2.0, CY + 4.0) };
		const float RX = X + (float)GS.X;
		const FVector2D R[3] = { FVector2D(RX + ArrowW - 1.0, CY), FVector2D(RX + 2.0, CY - 4.0), FVector2D(RX + 2.0, CY + 4.0) };
		P.Tris(MakeArrayView(L, 3), C);
		P.Tris(MakeArrayView(R, 3), C);
		break;
	}
	default:
		break;
	}
	return P.EndLayer();
}

// --- inline glyphs in rich text -------------------------------------------------------------------

namespace
{
	FSlateWidgetRun::FWidgetRunInfo MakeGlyphRun(const FTextRunInfo& RunInfo, const ISlateStyle* Style)
	{
		EDragonAction Action = EDragonAction::Count;
		bool bHasAction = false;
		if (const FString* A = RunInfo.MetaData.Find(TEXT("action"))) bHasAction = FDragonActions::IdToEnum(FName(**A), Action);
		FKey Key;
		if (const FString* K = RunInfo.MetaData.Find(TEXT("key"))) Key = FKey(FName(**K));
		if (!bHasAction && !Key.IsValid())
		{
			// A typo in a string table: show the empty cap (visible, not a crash) and say which run.
			const FString* A = RunInfo.MetaData.Find(TEXT("action"));
			UE_LOG(LogDragon, Warning, TEXT("[UI] glyph markup: unknown action '%s'"), A ? **A : TEXT("(none)"));
		}
		float Px = 22.f;
		if (const FString* S = RunInfo.MetaData.Find(TEXT("px"))) Px = FMath::Clamp(FCString::Atof(**S), 13.f, 64.f);
		SDragonGlyph::EModifier Mod = SDragonGlyph::EModifier::None;
		auto Flag = [&RunInfo](const TCHAR* Name) { const FString* V = RunInfo.MetaData.Find(Name); return V && (*V == TEXT("1") || V->Equals(TEXT("true"), ESearchCase::IgnoreCase)); };
		if (Flag(TEXT("hold"))) Mod = SDragonGlyph::EModifier::Hold;
		else if (Flag(TEXT("double"))) Mod = SDragonGlyph::EModifier::Double;
		else if (Flag(TEXT("alt"))) Mod = SDragonGlyph::EModifier::Alternate;

		TSharedRef<SDragonGlyph> Glyph = SNew(SDragonGlyph)
			.bUseAction(bHasAction)
			.Action(Action)
			.Key(Key)
			.Px(Px)
			.Modifier(Mod);

		// Sit on the text's baseline as UMG's rich-text decorators do (the body font's descender).
		int16 Baseline = 0;
		if (FSlateApplication::IsInitialized())
		{
			const TSharedRef<FSlateFontMeasure> Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
			Baseline = Measure->GetBaseline(FDragonUIStyle::Font(EDragonType::Body));
		}
		return FSlateWidgetRun::FWidgetRunInfo(Glyph, Baseline);
	}
}

TSharedRef<ITextDecorator> FDragonGlyphDecorator::Make()
{
	return SRichTextBlock::WidgetDecorator(TEXT("input"), FWidgetDecorator::FCreateWidget::CreateStatic(&MakeGlyphRun));
}

FString FDragonGlyphDecorator::MarkupActions(const FString& Plain)
{
	// "[Land]" -> <input action="Land"/>; "[Land:hold]" adds the ring. Brackets around anything that
	// is not an action id stay as written (a literal "[1/3]" must survive).
	FString Out;
	Out.Reserve(Plain.Len() + 32);
	int32 i = 0;
	while (i < Plain.Len())
	{
		if (Plain[i] == TEXT('['))
		{
			const int32 Close = Plain.Find(TEXT("]"), ESearchCase::CaseSensitive, ESearchDir::FromStart, i + 1);
			if (Close > i + 1)
			{
				FString Token = Plain.Mid(i + 1, Close - i - 1);
				FString Mod;
				int32 Colon = INDEX_NONE;
				if (Token.FindChar(TEXT(':'), Colon))
				{
					Mod = Token.Mid(Colon + 1).ToLower();
					Token.LeftInline(Colon);
				}
				EDragonAction Action;
				if (!Token.IsEmpty() && !Token.Contains(TEXT(" ")) && FDragonActions::IdToEnum(FName(*Token), Action))
				{
					Out += FString::Printf(TEXT("<input action=\"%s\""), *FDragonActions::EnumToId(Action).ToString());
					if (Mod == TEXT("hold")) Out += TEXT(" hold=\"1\"");
					else if (Mod == TEXT("double")) Out += TEXT(" double=\"1\"");
					else if (Mod == TEXT("alt")) Out += TEXT(" alt=\"1\"");
					Out += TEXT("/>");
					i = Close + 1;
					continue;
				}
			}
		}
		Out.AppendChar(Plain[i]);
		++i;
	}
	return Out;
}
