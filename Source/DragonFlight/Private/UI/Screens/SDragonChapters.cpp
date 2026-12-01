#include "UI/Screens/SDragonChapters.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonText.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Framework/Application/SlateApplication.h"
#include "Misc/Paths.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Layout/SBox.h"

// Chapter select as a row of picture stones. Each card is one painted leaf: the keyhole silhouette
// (Keyhole.png, a mask) drawn twice gives the stone and its bronze edge, so the card's shape needs
// no material; the art, when a chapter has rendered art, sits inside the stone's body.

namespace
{
	constexpr float CardW = 300.f;
	constexpr float CardH = 420.f;
	constexpr float CardGap = 48.f;
	constexpr float LiftPx = 8.f;
	constexpr float CardTop = 14.f;              // room for the lift
	constexpr float CardBottom = 34.f;           // room for the ember diamond
	// The stones' tops on the shared content line (Space.ContentTop 232, round 2 item 13): the strip
	// starts CardTop (the lift room) above it.
	float StripY() { return FDragonUIStyle::Space(EDragonSpace::ContentTop) - 14.f; }
	// The stone's face, top down (round 2, item 8): the knotted rule, the title, the blurb, the status.
	constexpr float RuleY = 222.f;
	constexpr float TitleY = 246.f;
	constexpr float StatusY = 368.f;
	constexpr float StemW = 223.f;               // Keyhole.png's stem at the blurb's rows (x 38-261 of 300)

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	/** Content/UI/Chapters art for a card, if it was rendered (later milestone); nullptr otherwise. */
	const FSlateBrush* CardArt(const FUiChapterCard& Card)
	{
		if (Card.ArtPath.IsEmpty()) return nullptr;
		UDragonUIAssets* Assets = UDragonUIAssets::Get();
		if (!Assets) return nullptr;
		// The data layer may give the path from the project or from Content/UI/Chapters: try both.
		const FSlateBrush* B = Assets->LooseBrush(Card.ArtPath);
		if (!B || !B->GetResourceObject()) B = Assets->LooseBrush(FPaths::GetCleanFilename(Card.ArtPath));
		return (B && B->GetResourceObject()) ? B : nullptr;
	}

	class SDragonChapterCard : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonChapterCard) {}
			SLATE_ARGUMENT(FUiChapterCard, Card)
			SLATE_EVENT(FSimpleDelegate, OnFocused)
			SLATE_EVENT(FSimpleDelegate, OnClicked)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Card = InArgs._Card;
			OnFocused = InArgs._OnFocused;
			OnClicked = InArgs._OnClicked;
			FocusT.Snap(0.f);
			ForceVolatile(true);
			// The focused stone stands at full size; the others sit back at 0.94 (round 1, item 11).
			SetRenderTransformPivot(FVector2D(0.5, 0.5));
			SetRenderTransform(TAttribute<TOptional<FSlateRenderTransform>>::CreateSP(this, &SDragonChapterCard::GetScale));
		}

		TOptional<FSlateRenderTransform> GetScale() const
		{
			if (FDragonUIStyle::IsReducedMotion()) return TOptional<FSlateRenderTransform>();
			return FSlateRenderTransform(FMath::Lerp(0.94f, 1.f, FocusT.Value()));
		}

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(CardW, CardTop + CardH + CardBottom); }
		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override
		{
			FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Small));
			DragonWidgets::Sound(EUiSfx::Focus);
			OnFocused.ExecuteIfBound();
			return FReply::Handled();
		}
		virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Small));
		}
		virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
			DragonWidgets::HoverFocus(SharedThis(this));
		}
		virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			OnClicked.ExecuteIfBound();
			return FReply::Handled();
		}
		virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (DragonWidgets::IsAccept(InKeyEvent))
			{
				OnClicked.ExecuteIfBound();
				return FReply::Handled();
			}
			return FReply::Unhandled();
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float F = FocusT.Value();
			const bool bLocked = Card.State == EUiChapterState::Locked;
			const float Lift = FDragonUIStyle::IsReducedMotion() ? 0.f : LiftPx * F;
			const float X0 = 0.f, Y0 = CardTop - Lift;
			const float CX = CardW * 0.5f;

			// Stones near the screen edges fade out over ~160 px instead of being cut mid-word (round 1,
			// item 11). The strip's clip is the culling rect. Slate has no group opacity, so the stone
			// is built to fade without its layers showing through each other: the silhouette that makes
			// the rim fades much faster than the body over it.
			const float S = FMath::Max((float)AllottedGeometry.Scale, 0.01f);
			const float AbsCX = (float)AllottedGeometry.LocalToAbsolute(FVector2D(CX, 0.0)).X;
			const float D = FMath::Min(AbsCX - MyCullingRect.Left, MyCullingRect.Right - AbsCX) / S;
			const float Edge01 = FMath::Clamp((D - CardW * 0.5f + 80.f) / 240.f, 0.f, 1.f);
			P.PushAlpha(Edge01);

			// The stone: its silhouette as the rim (BronzeDim, Ember 1.5 px when focused), the body
			// inside it a soft gradient from Woad toward Glass until the chapter art exists (a flat slab
			// read as a blank tombstone). The gradient is the Keyhole mask drawn in horizontal bands.
			const FLinearColor EdgeC = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.8f), FDragonUIStyle::Color(EDragonColor::Ember), F);
			P.PushAlpha(Edge01 * Edge01);
			P.Img(EDragonTex::Keyhole, X0, Y0, CardW, CardH, EdgeC);
			P.PopAlpha();
			P.NextLayer();
			// The body: Glass @ 0.94 deepening to Night at the top of the dome. The Woad-tinted body of
			// round 1 read as off-palette navy, and translucent enough that the flyover's dragon smeared
			// through it (round 2, item 8). It holds its opacity until the stone is half faded out.
			const FLinearColor Glass = FDragonUIStyle::Token(TEXT("0A0E13"));
			const FLinearColor Top = FMath::Lerp(FDragonUIStyle::Token(TEXT("05080C")), Glass, 0.25f * F);
			P.PopAlpha();
			P.PushAlpha(FMath::Clamp(Edge01 * 2.f, 0.f, 1.f) * 0.94f);
			const float In = FMath::Lerp(1.f, 1.5f, F);
			constexpr int32 Bands = 24;
			const float IW = CardW - 2.f * In, IH = CardH - 2.f * In;
			for (int32 b = 0; b < Bands; ++b)
			{
				const float V0 = b / (float)Bands, V1 = (b + 1) / (float)Bands;
				const float T = FMath::Clamp((V0 + V1) * 0.5f / 0.45f, 0.f, 1.f);   // Night only under the arch; Glass from the stem down
				FLinearColor C = FMath::Lerp(Top, Glass, T);
				C.A = 1.f;
				// Bands share exact edges (no overlap: under the card's 0.55 alpha an overlap doubled into
				// visible lines).
				P.Img(EDragonTex::Keyhole, X0 + In, Y0 + In + IH * V0, IW, IH * (V1 - V0), C, FVector2D(0.0, V0), FVector2D(1.0, V1));
			}
			P.PopAlpha();
			P.PushAlpha(Edge01);
			P.NextLayer();
			P.PushAlpha(FMath::Lerp(0.55f, 1.f, F));   // the face (numeral, rule, words) of an unfocused stone

			if (const FSlateBrush* Art = bLocked ? nullptr : CardArt(Card))
			{
				// The art sits in the stone's body, below the arch (Slate has no texture mask here).
				P.PushClip(FSlateRect(X0 + 14.f, Y0 + 70.f, X0 + CardW - 14.f, Y0 + CardH - 14.f));
				P.ImgBrush(Art, X0 + 14.f, Y0 + 70.f, CardW - 28.f, CardH - 84.f, FLinearColor(1.f, 1.f, 1.f, 0.85f));
				P.PopClip();
				P.Rect(X0 + 14.f, Y0 + 250.f, CardW - 28.f, CardH - 264.f, FDragonUIStyle::Color(EDragonColor::Night, 0.55f));
				P.NextLayer();
			}

			// The procedural face: the numeral large, a short knotted hairline, the title and blurb.
			// (No ribbon beast per stone: seven of them in a row read as a frieze.)
			const FLinearColor Ink = bLocked ? FDragonUIStyle::Color(EDragonColor::Mist, 0.6f) : FDragonUIStyle::Color(EDragonColor::Frost);
			const bool bPrologue = Card.Number == 0;
			P.Txt(Card.Numeral.ToString(), CX, Y0 + (bPrologue ? 132.f : 108.f), bPrologue ? EDragonType::H2 : EDragonType::Banner, Ink, 0.5f, EDragonTextFx::None);
			{
				const FLinearColor RuleC = FDragonUIStyle::Color(EDragonColor::Bronze, bLocked ? 0.3f : 0.55f + 0.3f * F);
				P.Line(CX - 56.f, Y0 + RuleY, CX - 6.f, Y0 + RuleY, RuleC);
				P.Line(CX + 6.f, Y0 + RuleY, CX + 56.f, Y0 + RuleY, RuleC);
				P.Diamond(CX, Y0 + RuleY, 3.f, RuleC, true);
			}
			P.PushClip(FSlateRect(X0 + 18.f, Y0 + TitleY - 6.f, X0 + CardW - 18.f, Y0 + StatusY - 4.f));
			// Locked: Mist @ 0.55 as seen (the face's own 0.55 for an unfocused stone is divided out),
			// so IV and V read as names still to come, not as 1.3:1 smudges (round 2, item 8).
			const float FaceA = FMath::Lerp(0.55f, 1.f, F);
			const FLinearColor TitleC = bLocked ? FDragonUIStyle::Color(EDragonColor::Mist, FMath::Min(0.55f / FaceA, 1.f)) : FDragonUIStyle::Color(F > 0.5f ? EDragonColor::Frost : EDragonColor::Mist);
			P.Txt(Card.Title.ToString(), CX, Y0 + TitleY, EDragonType::H3, TitleC, 0.5f, EDragonTextFx::None);
			if (!bLocked && !Card.Blurb.IsEmpty())
			{
				// Up to three centred lines of Small, broken at words, inside the stem with 28 px either
				// side (the blurb touched the ember rim at 240 px: round 2, item 8); a blurb that needs
				// more ends in an ellipsis. As many lines as clear the status word (text scale grows them).
				const float MaxW = StemW - 2.f * 28.f;
				const float LineH = (float)P.Measure(TEXT("Ag"), EDragonType::Small).Y;
				const float BlurbY = Y0 + TitleY + 30.f;
				const int32 BlurbLines = FMath::Clamp(FMath::FloorToInt((Y0 + StatusY - 6.f - BlurbY) / FMath::Max(LineH, 1.f)), 1, 3);
				TArray<FString> Words;
				Card.Blurb.ToString().ParseIntoArrayWS(Words);
				FString Lines[3];
				int32 L = 0;
				for (int32 w = 0; w < Words.Num(); ++w)
				{
					const FString Try = Lines[L].IsEmpty() ? Words[w] : Lines[L] + TEXT(" ") + Words[w];
					if (Lines[L].IsEmpty() || P.Measure(Try, EDragonType::Small).X <= MaxW) { Lines[L] = Try; continue; }
					if (L == BlurbLines - 1) { Lines[L] += TEXT("\u2026"); break; }
					++L;
					Lines[L] = Words[w];
				}
				for (int32 i = 0; i <= L; ++i)
					P.Txt(Lines[i], CX, BlurbY + LineH * i, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.5f, EDragonTextFx::None);
			}
			P.PopClip();

			// Status: a glyph and a word, never colour alone (the counts are in the caption below).
			const float SY = Y0 + StatusY;
			switch (Card.State)
			{
			case EUiChapterState::Locked:
				// The chain alone, 18 px: the micro "LOCKED" beside it was a third grey word on the stone.
				P.Icon(TEXT("lock.chain"), CX, SY + 8.f, 18.f, FDragonUIStyle::Color(EDragonColor::Mist, FMath::Min(0.6f / FaceA, 1.f)));
				break;
			case EUiChapterState::Done:
				P.Knot(CX - 30.f, SY + 7.f, 16.f, FDragonUIStyle::Color(EDragonColor::Moss));
				P.Txt(Str(TEXT("ui.chapters.state.done")).ToString(), CX - 18.f, SY, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Moss), 0.f, EDragonTextFx::None);
				break;
			case EUiChapterState::Played:
				P.Txt(Str(TEXT("ui.chapters.state.played")).ToString(), CX, SY, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Mist), 0.5f, EDragonTextFx::None);
				break;
			default:
				P.Txt(Str(TEXT("ui.chapters.state.reached")).ToString(), CX, SY, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::None);
				break;
			}

			// Focus: the ember diamond under the stone (one ember on the screen).
			if (F > 0.01f)
			{
				P.NextLayer();
				P.Diamond(CX, CardTop + CardH + 16.f, 5.f, FDragonUIStyle::Color(EDragonColor::Ember, F), true);
			}
			P.PopAlpha();
			P.PopAlpha();
			return P.EndLayer();
		}

	private:
		FUiChapterCard Card;
		FSimpleDelegate OnFocused;
		FSimpleDelegate OnClicked;
		FDragonTween FocusT;
	};
}

void SDragonChapters::Construct(const FArguments& InArgs)
{
	SetScreenContent(
		SNew(SOverlay)
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(FMargin(96.f, 88.f, 0.f, 0.f))
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SDragonText).Text(Str(TEXT("ui.chapters.title"))).Type(EDragonType::H1).Color(EDragonColor::Frost).bRise(true)
			]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Left).Padding(FMargin(0.f, 10.f, 0.f, 0.f))
			[
				SNew(SDragonRule).Width(DragonWidgets::HeaderRuleWidth(Str(TEXT("ui.chapters.title")))).bHairline(true).bCentredKnot(false).Delay(0.12f)
			]
		]
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(FMargin(0.f, 108.f, 96.f, 0.f))
		[
			SNew(SDragonText)
			.Text_Lambda([this]()
			{
				FFormatNamedArguments A;
				A.Add(TEXT("saga"), FDragonUIFormat::Roman(FMath::Max(Saga, 1)));
				return FDragonStrings::Format(TEXT("ui.chapters.saga"), A);
			})
			.Type(EDragonType::Eyebrow)
			.Color(EDragonColor::Bronze)
		]
		// The strip: laid out at its natural width and slid under a clip so the focused stone is centred.
		+ SOverlay::Slot().HAlign(HAlign_Fill).VAlign(VAlign_Top).Padding(FMargin(0.f, StripY(), 0.f, 0.f))
		[
			SNew(SBox)
			.HeightOverride(CardTop + CardH + CardBottom)
			.Clipping(EWidgetClipping::ClipToBounds)
			[
				SNew(SBox)
				.HAlign(HAlign_Left)
				.RenderTransform(this, &SDragonChapters::GetStripTransform)
				[
					SAssignNew(Strip, SHorizontalBox)
				]
			]
		]
		// The focused stone's line, or why it is locked.
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(FMargin(0.f, StripY() + CardTop + CardH + CardBottom + 30.f, 0.f, 0.f))
		[
			// A fixed width: wrapped text in a centred slot would otherwise wrap to its own (narrow) guess.
			SNew(SBox).WidthOverride(980.f)
			[
				SNew(SDragonText)
				.Text_Lambda([this]()
				{
					// Status and counts, not the blurb again: the stone already carries it (round 1, item 11).
					if (!Cards.IsValidIndex(FocusedIndex)) return FText::GetEmpty();
					const FUiChapterCard& C = Cards[FocusedIndex];
					if (C.State == EUiChapterState::Locked) return Str(TEXT("ui.chapters.locked_reason"));
					if (C.Counts.IsEmpty()) return Str(TEXT("ui.chapters.replay_hint"));
					const TCHAR* StateKey = C.State == EUiChapterState::Done ? TEXT("ui.chapters.state.done")
						: C.State == EUiChapterState::Played ? TEXT("ui.chapters.state.played") : TEXT("ui.chapters.state.reached");
					return FText::FromString(Str(StateKey).ToString() + TEXT("  \u00B7  ") + C.Counts.ToString());
				})
				.Type(EDragonType::Body)
				.Color(EDragonColor::Mist)
				.Justify(ETextJustify::Center)
				.AutoWrap(true)
			]
		]
		+ SOverlay::Slot().HAlign(HAlign_Fill).VAlign(VAlign_Bottom).Padding(FMargin(96.f, 0.f, 96.f, 36.f))
		[
			SNew(SDragonActionBar)
			.bRule(false)   // over the live flyover: no hairline across the scene (round 1, item 13)
			.Items_Lambda([this]()
			{
				TArray<FDragonActionBarItem> Out;
				GetActionBar(Out);
				return Out;
			})
			.OnAction_Lambda([this](EDragonAction Action)
			{
				if (Action == EDragonAction::MenuBack)
				{
					if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
				}
				else
				{
					HandleMenuAction(Action);
				}
			})
		]);
}

void SDragonChapters::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (!bFirst) return;
	Saga = Args.Saga > 0 ? Args.Saga : FDragonUIData::MostRecentSaga();
	Rebuild();
}

void SDragonChapters::Rebuild()
{
	Cards.Reset();
	FDragonUIData::ChapterCards(FMath::Max(Saga, 1), Cards);
	Strip->ClearChildren();
	CardWidgets.Reset();
	TWeakPtr<SDragonChapters> Weak = SharedThis(this);
	// Open on the furthest stone reached: that is the chapter the player is in.
	FocusedIndex = 0;
	for (int32 i = 0; i < Cards.Num(); ++i)
	{
		if (Cards[i].State != EUiChapterState::Locked) FocusedIndex = i;
		TSharedPtr<SWidget> W;
		Strip->AddSlot().AutoWidth().Padding(FMargin(CardGap * 0.5f, 0.f))
		[
			SAssignNew(W, SDragonChapterCard)
			.Card(Cards[i])
			.OnFocused_Lambda([Weak, i]() { if (TSharedPtr<SDragonChapters> S = Weak.Pin()) S->OnCardFocused(i); })
			.OnClicked_Lambda([Weak, i]() { if (TSharedPtr<SDragonChapters> S = Weak.Pin()) S->Replay(i); })
		];
		CardWidgets.Add(W);
	}
	bScrollInit = false;
}

void SDragonChapters::OnCardFocused(int32 Index)
{
	FocusedIndex = Index;
}

void SDragonChapters::FocusCard(int32 Index)
{
	if (CardWidgets.Num() == 0) return;
	Index = FMath::Clamp(Index, 0, CardWidgets.Num() - 1);
	if (Index == FocusedIndex && DragonWidgets::HasUserFocus(*CardWidgets[Index])) return;
	FocusedIndex = Index;
	if (FSlateApplication::IsInitialized()) FSlateApplication::Get().SetUserFocus(0, CardWidgets[Index], EFocusCause::Navigation);
}

void SDragonChapters::Replay(int32 Index)
{
	if (!Cards.IsValidIndex(Index)) return;
	FocusCard(Index);
	const FUiChapterCard& C = Cards[Index];
	UDragonUISubsystem* UI = GetUI();
	if (!UI) return;
	if (C.State == EUiChapterState::Locked)
	{
		// The reason is already on screen under the strip; the refusal is heard.
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	FDragonModalSpec M;
	M.Id = TEXT("chapters_replay");
	FFormatNamedArguments A;
	A.Add(TEXT("numeral"), C.Numeral);
	A.Add(TEXT("title"), C.Title);
	M.Title = FDragonStrings::Format(TEXT("ui.chapters.replay.title"), A);
	M.Body = Str(TEXT("ui.chapters.replay.body"));
	FDragonModalOption Stay; Stay.Label = Str(TEXT("ui.chapters.replay.stay")); Stay.bDefault = true;
	FDragonModalOption Go; Go.Label = Str(TEXT("ui.chapters.replay.confirm"));
	M.Options = { Stay, Go };
	const FName Id = C.Id;
	TWeakObjectPtr<UDragonUISubsystem> WeakUI = UI;
	M.OnChoice = [WeakUI, Id](int32 Choice, bool)
	{
		if (Choice == 1 && WeakUI.IsValid()) FDragonUIFlow::ReplayChapter(*WeakUI.Get(), Id);
	};
	UI->ShowModal(M);
}

TSharedPtr<SWidget> SDragonChapters::GetInitialFocus() const
{
	if (CardWidgets.IsValidIndex(FocusedIndex) && CardWidgets[FocusedIndex].IsValid()) return CardWidgets[FocusedIndex];
	return ConstCastSharedRef<SDragonChapters>(SharedThis(this));
}

bool SDragonChapters::HandleMenuAction(EDragonAction Action)
{
	switch (Action)
	{
	case EDragonAction::MenuTabPrev: FocusCard(FocusedIndex - 1); return true;
	case EDragonAction::MenuTabNext: FocusCard(FocusedIndex + 1); return true;
	case EDragonAction::MenuAccept: Replay(FocusedIndex); return true;
	default: return false;
	}
}

void SDragonChapters::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	const bool bLocked = !Cards.IsValidIndex(FocusedIndex) || Cards[FocusedIndex].State == EUiChapterState::Locked;
	FDragonActionBarItem Go;
	Go.Action = (uint8)EDragonAction::MenuAccept;
	Go.Label = Str(TEXT("ui.chapters.bar.replay"));
	Go.bEnabled = !bLocked;
	Out.Add(Go);
	FDragonActionBarItem Move;
	Move.Action = (uint8)EDragonAction::MenuTabNext;
	Move.Label = Str(TEXT("ui.chapters.bar.move"));
	Out.Add(Move);
	FDragonActionBarItem Back;
	Back.Action = (uint8)EDragonAction::MenuBack;
	Back.Label = Str(TEXT("ui.fe.bar.back"));
	Out.Add(Back);
}

void SDragonChapters::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	for (const TSharedPtr<SWidget>& W : CardWidgets)
	{
		if (W.IsValid()) Out.Add(W.ToSharedRef());
	}
}

void SDragonChapters::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	// Centre the focused stone: its centre in strip space is a fixed sum of card widths.
	const float ViewW = (float)AllottedGeometry.GetLocalSize().X;
	const float CentreInStrip = FocusedIndex * (CardW + CardGap) + CardGap * 0.5f + CardW * 0.5f;
	const float StripW = Cards.Num() * (CardW + CardGap);
	// A short strip that fits is simply centred and never scrolls.
	ScrollTarget = StripW <= ViewW - 192.f ? -(ViewW - StripW) * 0.5f : CentreInStrip - ViewW * 0.5f;
	if (!bScrollInit || FDragonUIStyle::IsReducedMotion())
	{
		ScrollX = ScrollTarget;
		bScrollInit = ViewW > 0.f;
	}
	else
	{
		// An exponential approach settles in about the Panel time (280 ms) at any frame rate.
		ScrollX += (ScrollTarget - ScrollX) * (1.f - FMath::Exp(-InDeltaTime / 0.075f));
	}
}

TOptional<FSlateRenderTransform> SDragonChapters::GetStripTransform() const
{
	return FSlateRenderTransform(FVector2f(-ScrollX, 0.f));
}

int32 SDragonChapters::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const FLinearColor Clear = FDragonUIStyle::Color(EDragonColor::Night, 0.f);
	P.PushAlpha(1.f);   // presence comes from the base (render opacity on the whole screen)
	// The flyover dims (no blur on the front end) so the stones read.
	P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Night, 0.5f));
	P.RectV(0.f, H - 160.f, W, 160.f, Clear, FDragonUIStyle::Color(EDragonColor::Night, 0.35f));
	// (No beast frieze over the strip: the stones are the ornament here; round 1, item 11.)
	P.PopAlpha();
	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
