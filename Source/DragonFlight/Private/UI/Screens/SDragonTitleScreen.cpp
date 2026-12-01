#include "UI/Screens/SDragonTitleScreen.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Framework/Application/SlateApplication.h"
#include "Fonts/FontMeasure.h"
#include "Rendering/SlateRenderer.h"
#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SSpacer.h"

// Stage A of the title: the wordmark over the live flyover and nothing else. The wordmark is one
// painted block (title, knotted rule, tag line, and on this screen the ribbon beast) so its entrance
// can be choreographed to the millisecond and the move into the main menu's corner is one transform.

namespace
{
	// 128 px with tracking 80: at Display's 72 the wordmark had a 45 px cap height, a third of the
	// presence a title over a live flyover needs (round 1, item 12).
	constexpr float TitlePx = 128.f;
	constexpr int32 TitleTracking = 80;
	constexpr float TagPx = 16.f;
	constexpr int32 TagTracking = 240;   // Eyebrow 16's own tracking; Bronze now carries it (round 2, item 18)
	// One ornament under the title: the knotted rule. The ribbon beast stacked under it as well
	// (round 1, item 12); it stays for the chapter cards.
	constexpr bool bBeastOnTitle = false;
	constexpr float RuleW = 520.f;
	constexpr float BeastAspect = 8.f;       // Beast.png is 2048 x 256
	constexpr float TitleRow = 0.36f;        // the block sits 36 % down the free height

	// The wordmark's entrance timeline (seconds from PlayEnter).
	constexpr float CopiesS = 0.95f;         // three copies converge into one
	constexpr float BeastAt = 0.55f;
	constexpr float RuleAt = 0.70f;
	constexpr float TagAt = 0.95f;
	constexpr float PromptAt = 1.6f;         // the prompt starts breathing

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	// The wordmark is artwork, not copy: it ignores the text-scale setting.
	FSlateFontInfo TitleFont(float S)
	{
		FSlateFontInfo F = FDragonUIStyle::Font(EDragonType::Display, TitlePx * S, true);
		F.LetterSpacing = TitleTracking;
		return F;
	}
	FSlateFontInfo TagFont(float S)
	{
		FSlateFontInfo F = FDragonUIStyle::Font(EDragonType::Eyebrow, FMath::Max(TagPx * S, 13.f), true);
		F.LetterSpacing = TagTracking;
		return F;
	}

	FVector2D MeasureText(const FString& Text, const FSlateFontInfo& Font)
	{
		if (Text.IsEmpty() || !FSlateApplication::IsInitialized()) return FVector2D::ZeroVector;
		return FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Text, Font);
	}

	FString TitleString() { return FDragonUIStyle::GameTitle().ToString(); }
	FString TagString() { return FDragonUIStyle::Cased(EDragonType::Eyebrow, FDragonUIStyle::TagLine().ToString()); }

	/** The optional supplied wordmark image (Content/UI/Wordmark.png); nullptr when absent or unloadable. */
	const FSlateBrush* WordmarkImage()
	{
		static int32 State = -1;   // -1 unknown, 0 absent, 1 present
		if (State < 0) State = IFileManager::Get().FileExists(*(FPaths::ProjectContentDir() / TEXT("UI/Wordmark.png"))) ? 1 : 0;
		if (State == 0) return nullptr;
		UDragonUIAssets* Assets = UDragonUIAssets::Get();
		const FSlateBrush* Brush = Assets ? Assets->LooseBrush(TEXT("Wordmark.png")) : nullptr;
		return (Brush && Brush->GetResourceObject()) ? Brush : nullptr;
	}

	struct FBlockLayout
	{
		float TextH = 0.f, RuleY = 0.f, RuleH = 0.f, TagY = 0.f, TagH = 0.f, BeastY = 0.f, BeastH = 0.f, BeastW = 0.f, W = 0.f, H = 0.f;
	};

	FBlockLayout Layout(bool bBeast, float S)
	{
		FBlockLayout L;
		const FVector2D Title = MeasureText(TitleString(), TitleFont(S));
		const FVector2D Tag = MeasureText(TagString(), TagFont(S));
		L.TextH = FMath::Max((float)Title.Y, TitlePx * S);
		if (WordmarkImage()) L.TextH *= 1.25f;
		// Marcellus' line box at 128 px carries a deep descender band: the rule sits up under the
		// letters instead of floating a line below them.
		L.RuleY = L.TextH * 0.84f;
		L.RuleH = RuleW * S / 16.f;
		L.TagY = L.RuleY + L.RuleH + 18.f * S;   // 18 px under the rule (round 2, item 18)
		L.TagH = (float)Tag.Y;
		L.W = FMath::Max3((float)Title.X, RuleW * S, (float)Tag.X);
		L.H = L.TagY + L.TagH;
		if (bBeast && bBeastOnTitle)
		{
			L.BeastW = 0.7f * RuleW * S;
			L.BeastH = L.BeastW / BeastAspect;
			L.BeastY = L.H + 22.f * S;
			L.H = L.BeastY + L.BeastH;
		}
		return L;
	}
}

// ------------------------------------------------------------------------------------------------
// SDragonWordmark
// ------------------------------------------------------------------------------------------------

void SDragonWordmark::Construct(const FArguments& InArgs)
{
	bLeft = InArgs._bLeft;
	Scale = InArgs._Scale;
	SetCanTick(false);
	// Painted motion (the entrance, the slide) with no attribute to invalidate on: repaint every frame.
	ForceVolatile(true);
}

void SDragonWordmark::PlayEnter()
{
	EnterAt = DragonUINow();
	EnterT.Play(TagAt + FDragonUIStyle::Motion(EDragonMotion::Small));
}

bool SDragonWordmark::IsEntering() const
{
	return EnterAt >= 0.0 && EnterT.IsRunning();
}

FVector2D SDragonWordmark::BlockSize(bool bWithBeast, float InScale)
{
	const FBlockLayout L = Layout(bWithBeast, InScale);
	return FVector2D(L.W, L.H);
}

FVector2D SDragonWordmark::TitleBlockTopLeft(const FVector2D& ScreenSize)
{
	const FVector2D B = BlockSize(true, 1.f);
	// Matches SDragonTitleScreen's vertical box: fill 0.36 above, 0.64 below.
	return FVector2D((ScreenSize.X - B.X) * 0.5, TitleRow * FMath::Max(0.0, ScreenSize.Y - B.Y));
}

FVector2D SDragonWordmark::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	return BlockSize(!bLeft, Scale);
}

int32 SDragonWordmark::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float S = Scale;
	const FBlockLayout L = Layout(!bLeft, S);
	// Centred on the title screen; flush left in the menu's corner, on the same edge as the list
	// (round 1, item 6: centred over the column it floated off the items' edge).
	const float CX = bLeft ? 0.f : P.W() * 0.5f;
	const float Al = bLeft ? 0.f : 0.5f;
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Age = EnterAt < 0.0 ? 1000.f : (float)(DragonUINow() - EnterAt);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FSlateFontInfo Font = TitleFont(S);
	const FString Title = TitleString();

	// --- the title: three converging copies resolve into one crisp line (no real blur) -------------
	const float E = bReduced ? DragonEase::Clamp01(Age / 0.12f) : DragonEase::Out(Age / CopiesS);
	const float Up = DragonEase::Out(Age / 0.45f);
	if (const FSlateBrush* Image = WordmarkImage())
	{
		const FVector2f Px = Image->ImageSize;
		const float H = L.TextH;
		const float W = Px.Y > 0.f ? H * Px.X / Px.Y : H * 4.f;
		P.PushAlpha(E);
		P.ImgBrush(Image, CX - W * Al, 0.f, W, H, Frost);
		P.PopAlpha();
	}
	else
	{
		const float Spread = bReduced ? 0.f : (1.f - E) * 26.f * S;
		const float CopyA = 0.42f * Up * (1.f - E * E);
		if (CopyA > 0.004f)
		{
			const FLinearColor C = FDragonUIStyle::WithAlpha(Frost, CopyA);
			P.TxtFont(Title, CX - Spread, 0.f, Font, C, Al, EDragonTextFx::None);
			P.TxtFont(Title, CX + Spread, 0.f, Font, C, Al, EDragonTextFx::None);
			P.TxtFont(Title, CX, Spread * 0.6f, Font, C, Al, EDragonTextFx::None);
		}
		P.NextLayer();
		P.TxtFont(Title, CX, 0.f, Font, FDragonUIStyle::WithAlpha(Frost, E * E), Al, EDragonTextFx::Shadow);
	}
	P.NextLayer();

	// --- the knotted rule, ink-drawn outward from its knot ----------------------------------------
	const float Ink = bReduced ? DragonEase::Clamp01((Age - RuleAt) / 0.12f) : DragonEase::Out((Age - RuleAt) / FDragonUIStyle::Motion(EDragonMotion::InkDraw));
	if (Age >= RuleAt - 0.06f)
	{
		// The knot leads the line by 60 ms: it is already there when the hairline starts.
		const float KnotA = DragonEase::Out((Age - (RuleAt - 0.06f)) / 0.2f);
		P.PushAlpha(KnotA);
		// Over the live flyover the Bronze hairline sank into forest and sea: lifted toward Frost.
		const FLinearColor RuleC = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Bronze), FDragonUIStyle::Color(EDragonColor::Frost), 0.35f);
		if (bLeft)
		{
			// In the menu's corner the block is flush left: a left-knot hairline under the title, the
			// header rule's language (a centred knot there read as an orphan).
			const float RW = FMath::Max((float)MeasureText(Title, Font).X, 160.f * S);
			const float RY = L.RuleY + L.RuleH * 0.5f;
			P.Diamond(3.f, RY, 3.f, RuleC, true);
			if (Ink > 0.f) P.Line(9.f, RY, 9.f + (RW - 9.f) * Ink, RY, FDragonUIStyle::WithAlpha(RuleC, 0.7f), 1.f);
		}
		else
		{
			P.RuleInk(CX, L.RuleY, RuleW * S, Ink, RuleC);
		}
		P.PopAlpha();
	}

	// --- the tag line rises --------------------------------------------------------------------
	{
		const FVector2D Rise = EnterAt < 0.0 ? FVector2D(0.0, 1.0) : DragonRise(DragonUINow(), EnterAt, TagAt);
		P.PushAlpha((float)Rise.Y);
		P.TxtFont(TagString(), CX, L.TagY + (float)Rise.X, TagFont(S), FDragonUIStyle::Color(EDragonColor::Bronze), Al, EDragonTextFx::Shadow);
		P.PopAlpha();
	}

	// --- the Urnes ribbon beast, faint, under the whole block (title screen only) ----------------
	if (!bLeft && L.BeastW > 0.f)
	{
		const float BeastA = 0.35f * DragonEase::Out((Age - BeastAt) / 0.8f);
		P.Img(EDragonTex::Beast, CX - L.BeastW * 0.5f, L.BeastY, L.BeastW, L.BeastH, FDragonUIStyle::Color(EDragonColor::Bronze, BeastA));
	}
	return P.EndLayer();
}

// ------------------------------------------------------------------------------------------------
// SDragonTitleScreen
// ------------------------------------------------------------------------------------------------

void SDragonTitleScreen::Construct(const FArguments& InArgs)
{
	ForceVolatile(true);   // the breathing prompt is painted
	SetScreenContent(
		SNew(SVerticalBox)
		+ SVerticalBox::Slot().FillHeight(TitleRow)[SNew(SSpacer)]
		+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
		[
			SAssignNew(Wordmark, SDragonWordmark)
			.bLeft(false)
			.Scale(1.f)
			.RenderTransformPivot(FVector2D::ZeroVector)
			.RenderTransform(this, &SDragonTitleScreen::GetWordmarkTransform)
		]
		+ SVerticalBox::Slot().FillHeight(1.f - TitleRow)[SNew(SSpacer)]);
}

TSharedPtr<SWidget> SDragonTitleScreen::GetInitialFocus() const
{
	// "Any key": the screen itself holds focus so every key, button and click reaches it.
	return ConstCastSharedRef<SDragonTitleScreen>(SharedThis(this));
}

void SDragonTitleScreen::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	bLeaving = false;
	// A veil (quit to title) opens this screen as its night starts to lift, so the entrance plays
	// as the flyover comes back into view.
	if (Wordmark.IsValid()) Wordmark->PlayEnter();
}

bool SDragonTitleScreen::HandleBack()
{
	// Back is a key like any other here, and there is nothing behind stage A to go back to.
	Proceed();
	return true;
}

void SDragonTitleScreen::Proceed()
{
	// A short grace period: the key that ended the boot (or a veil) must not skip the title.
	if (bLeaving || DragonUINow() - ActivatedAt < 0.4) return;
	bLeaving = true;
	LeaveAt = DragonUINow();
	DragonWidgets::Sound(EUiSfx::Accept);
	UE_LOG(LogDragon, Log, TEXT("[UI] title: on to the menu"));
	if (UDragonUISubsystem* UI = GetUI()) UI->Replace(EDragonScreen::MainMenu);
}

FReply SDragonTitleScreen::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	Proceed();
	return FReply::Handled();
}

FReply SDragonTitleScreen::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	Proceed();
	return FReply::Handled();
}

FReply SDragonTitleScreen::OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent)
{
	// A deliberate push of a stick counts; resting drift does not.
	if (FMath::Abs(InAnalogInputEvent.GetAnalogValue()) > 0.6f)
	{
		Proceed();
		return FReply::Handled();
	}
	return FReply::Unhandled();
}

TOptional<FSlateRenderTransform> SDragonTitleScreen::GetWordmarkTransform() const
{
	if (!bLeaving || !Wordmark.IsValid() || FDragonUIStyle::IsReducedMotion()) return TOptional<FSlateRenderTransform>();
	const FGeometry& SG = GetTickSpaceGeometry();
	const FGeometry& WG = Wordmark->GetTickSpaceGeometry();
	if (WG.GetLocalSize().IsNearlyZero()) return TOptional<FSlateRenderTransform>();
	const float U = DragonEase::Out((float)(DragonUINow() - LeaveAt) / FDragonUIStyle::Motion(EDragonMotion::Screen));

	// The same path the menu's wordmark takes in (SDragonMainMenu::GetWordmarkTransform), so the
	// two crossfading copies travel together and read as one wordmark moving to the corner.
	const FVector2D WPos = SG.AbsoluteToLocal(WG.GetAbsolutePosition());
	const FVector2D Block = SDragonWordmark::BlockSize(true, 1.f);
	const FVector2D BlockPos = WPos + FVector2D((WG.GetLocalSize().X - Block.X) * 0.5, 0.0);
	const float Sc = FMath::Lerp(1.f, SDragonWordmark::MenuScale, U);
	const FVector2D Want = FMath::Lerp(BlockPos, SDragonWordmark::MenuBlockTopLeft(), (double)U);
	const FVector2D T = Want - WPos - (BlockPos - WPos) * Sc;
	return FSlateRenderTransform(FScale2f(Sc), FVector2f(T));
}

int32 SDragonTitleScreen::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	P.PushAlpha(1.f);   // presence comes from the base (render opacity on the whole screen)
	// No panels on the Sky register: soft bands and a vignette keep the type legible over any sky or
	// sea: a top band, a radial darkening behind the wordmark (1100x420, 0.35) and the lowest 35 %
	// deepening to 0.5 under the prompt (round 1, item 12).
	const FLinearColor Clear = FDragonUIStyle::Color(EDragonColor::Night, 0.f);
	P.RectV(0.f, 0.f, W, H * 0.30f, FDragonUIStyle::Color(EDragonColor::Night, 0.30f), Clear);
	P.RectV(0.f, H * 0.65f, W, H * 0.35f, Clear, FDragonUIStyle::Color(EDragonColor::Night, 0.5f));
	{
		const FVector2D B = SDragonWordmark::BlockSize(true, 1.f);
		const FVector2D TL = SDragonWordmark::TitleBlockTopLeft(FVector2D(W, H));
		P.SoftEllipse((float)(TL.X + B.X * 0.5), (float)(TL.Y + B.Y * 0.5), 550.f, 210.f, FLinearColor(0.f, 0.f, 0.f, 0.35f));
	}
	P.PopAlpha();
	const int32 After = SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);

	// "Press any key" — "Press any button" on a pad — breathing once the wordmark has formed.
	FDragonPainter Q(AllottedGeometry, MyCullingRect, OutDrawElements, After + 1, InWidgetStyle);
	const double Now = DragonUINow();
	const float Since = (float)(Now - ActivatedAt);
	float A = DragonEase::Out((Since - (PromptAt - 0.4f)) / 0.4f);
	// Breathing between 0.75 and 1.0: at 0.4 its low point was lost on the forest (round 2, item 18).
	if (Since >= PromptAt && !FDragonUIStyle::IsReducedMotion()) A *= 0.75f + 0.25f * (1.f - DragonEase::Breathe(Now - ActivatedAt - PromptAt));
	if (bLeaving) A *= 1.f - DragonEase::Out((float)(Now - LeaveAt) / 0.2f);
	const UDragonUISubsystem* UI = GetUI();
	const bool bPad = UI && UI->GetDevice() == EUiInputDevice::Gamepad;
	// An Eyebrow 16 tracked at 300 in Frost, on its own 600 x 80 radial scrim (Scrim @ 0.5) at 0.86 H:
	// set apart from the wordmark's block, the screen's one instruction (round 2, item 18).
	const FString Prompt = FDragonUIStyle::Cased(EDragonType::Eyebrow, Str(bPad ? TEXT("ui.title.press_pad") : TEXT("ui.title.press")).ToString());
	const FSlateFontInfo PromptFont = [&]() { FSlateFontInfo F = FDragonUIStyle::Font(EDragonType::Eyebrow, 16.f); F.LetterSpacing = 300; return F; }();
	const FVector2D PS = Q.Measure(Prompt, PromptFont);
	const float PY = H * 0.86f - (float)PS.Y * 0.5f;
	FLinearColor Sc = FDragonUIStyle::Color(EDragonColor::Scrim);
	Sc.A = 0.5f;
	Q.PushAlpha(FMath::Clamp(A / 0.75f, 0.f, 1.f));   // the scrim holds still while the words breathe
	Q.SoftEllipse(W * 0.5f, H * 0.86f, 300.f, 40.f, Sc);
	Q.PopAlpha();
	Q.PushAlpha(A);
	Q.TxtFont(Prompt, W * 0.5f, PY, PromptFont, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Shadow);
	// A small diamond each side of the prompt: the only furniture on the screen.
	const float Half = (float)PS.X * 0.5f;
	Q.Diamond(W * 0.5f - Half - 22.f, H * 0.86f, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze), true);
	Q.Diamond(W * 0.5f + Half + 22.f, H * 0.86f, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze), true);
	Q.PopAlpha();
	return FMath::Max(After, Q.EndLayer());
}
