#include "UI/Screens/SDragonTakenCard.h"
#include "UI/Widgets/SDragonMenuItem.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonInput.h"
#include "DragonGameInstance.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonSaveGame.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonCaptivity.h"
#include "Widgets/SOverlay.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Rendering/SlateRenderTransform.h"
#include "Rendering/DrawElements.h"
#include "Input/Events.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	// The capture sequence (SYS_UI §6.7): the rope closes over 1.2 s, the world fades to Night over
	// 0.8 s, then the card rises in.
	constexpr float GCloseS = 1.2f;
	constexpr float GNightS = 0.8f;
	constexpr float GCardInS = 0.6f;
	constexpr float GRopeInset = 0.18f;
	constexpr float GReturnHoldS = 0.6f;

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	UWorld* TakenWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	FDragonActionBarItem BarItem(EDragonAction Action, const FText& Label, bool bHold = false)
	{
		FDragonActionBarItem Item;
		Item.Action = (uint8)Action;
		Item.Label = Label;
		Item.bHold = bHold;
		return Item;
	}

	/**
	 * Hold-to-confirm for a menu item (SYS_UI §6.7 "Return to last rest: hold 0.6 s"). It sits round
	 * the SDragonMenuItem and catches Accept in the tunnelling (preview) phase, before the item would
	 * fire on a tap: the action runs only once the key, button or click has been held for HoldSeconds.
	 * Letting go early cancels with nothing done. The fill is an Ember hairline drawing under the item.
	 */
	class SDragonHoldItem : public SCompoundWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonHoldItem) : _HoldSeconds(0.6f) {}
			SLATE_DEFAULT_SLOT(FArguments, Content)
			SLATE_ARGUMENT(float, HoldSeconds)
			SLATE_ATTRIBUTE(bool, CanHold)
			SLATE_EVENT(FSimpleDelegate, OnHeld)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			HoldSeconds = FMath::Max(InArgs._HoldSeconds, 0.05f);
			CanHold = InArgs._CanHold;
			OnHeld = InArgs._OnHeld;
			ChildSlot
			[
				InArgs._Content.Widget
			];
		}

		virtual FReply OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
			if (!InKeyEvent.IsRepeat()) Begin();
			return FReply::Handled();
		}

		virtual FReply OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
			Cancel();
			return FReply::Handled();
		}

		virtual FReply OnPreviewMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			Begin();
			return FReply::Handled().CaptureMouse(SharedThis(this));
		}

		virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			Cancel();
			return HasMouseCapture() ? FReply::Handled().ReleaseMouseCapture() : FReply::Handled();
		}

		virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
		{
			SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
			if (!bHolding) return;
			// Focus moving away mid-hold (a stick nudge) cancels: the hold belongs to this item.
			if (!HasMouseCapture() && !HasAnyUserFocusOrFocusedDescendants())
			{
				Cancel();
				return;
			}
			if (DragonUINow() - HoldStart >= HoldSeconds)
			{
				bHolding = false;
				DragonWidgets::Sound(EUiSfx::Accept);
				OnHeld.ExecuteIfBound();
			}
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			const int32 Top = SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
			if (!bHolding) return Top;
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, Top + 1, InWidgetStyle);
			const float T = FMath::Clamp((float)((DragonUINow() - HoldStart) / HoldSeconds), 0.f, 1.f);
			const float X = 18.f, Y = P.H() - 4.f, W = P.W() - X;
			P.Line(X, Y, X + W, Y, FDragonUIStyle::Color(EDragonColor::BronzeDim));
			P.Line(X, Y, X + W * T, Y, FDragonUIStyle::Color(EDragonColor::Ember), 2.f);
			return P.EndLayer();
		}

	private:
		void Begin()
		{
			if (!CanHold.Get(true))
			{
				DragonWidgets::Sound(EUiSfx::Deny);
				return;
			}
			bHolding = true;
			HoldStart = DragonUINow();
			DragonWidgets::Animate(*this, HoldSeconds + 0.1f);
		}

		void Cancel()
		{
			bHolding = false;
		}

		float HoldSeconds = 0.6f;
		TAttribute<bool> CanHold;
		FSimpleDelegate OnHeld;
		bool bHolding = false;
		double HoldStart = 0.0;
	};
}

void SDragonTakenCard::Construct(const FArguments& InArgs)
{
	// Return to last rest only on Gentle (ROADMAP C13): elsewhere capture is a chapter to play out.
	const bool bGentle = FDragonUISettings::Get().Difficulty == EDragonDifficulty::Gentle;
	const float M = FDragonUIStyle::Space(EDragonSpace::M);
	TSharedPtr<SDragonText> Title, Line, Count;

	TSharedRef<SVerticalBox> Choices = SNew(SVerticalBox)
		+ SVerticalBox::Slot()
		.AutoHeight()
		[
			SAssignNew(BreakFree, SDragonMenuItem)
			.Text(Str(TEXT("ui.taken.break_free")))
			.Meta1(Str(TEXT("ui.taken.break_free.meta")))
			.OnClicked(FSimpleDelegate::CreateSPLambda(this, [this]()
			{
				// Keys pressed while the rope is still closing must not skip the moment.
				if (CardAlpha() < 0.6f) return;
				UE_LOG(LogDragon, Log, TEXT("[UI] taken: break free"));
				// M2: the night's escape begins (the captivity goes on to the cart, the ford, the slip-out).
				if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(TakenWorld()))
					if (UDragonCaptivity* C = Hunt->GetCaptivity()) C->ChooseBreakFree();
				if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
			}))
		];

	if (bGentle)
	{
		Choices->AddSlot()
		.AutoHeight()
		[
			SAssignNew(ReturnHold, SDragonHoldItem)
			.HoldSeconds(GReturnHoldS)
			.CanHold_Lambda([this]() { return !RestSlot.IsEmpty() && CardAlpha() >= 0.6f; })
			.OnHeld(FSimpleDelegate::CreateSPLambda(this, [this]()
			{
				UDragonUISubsystem* UI = GetUI();
				if (!UI || RestSlot.IsEmpty()) return;
				UE_LOG(LogDragon, Log, TEXT("[UI] taken: return to last rest (%s)"), *RestSlot);
				// M2: the captivity lets him go before the rest's save puts him back where he slept.
				if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(TakenWorld()))
					if (UDragonCaptivity* C = Hunt->GetCaptivity()) C->Cancel();
				FDragonUIFlow::LoadSlot(*UI, RestSlot);
			}))
			[
				SAssignNew(ReturnToRest, SDragonMenuItem)
				.Text(Str(TEXT("ui.taken.return_rest")))
				.Meta1(Str(TEXT("ui.taken.return_rest.meta")))
				.DisabledReason_Lambda([this]() { return RestSlot.IsEmpty() ? Str(TEXT("ui.taken.no_rest")) : FText::GetEmpty(); })
			]
		];
	}

	TSharedRef<SWidget> Card = SNew(SVerticalBox)
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		[
			SAssignNew(Title, SDragonText)
			.Text(Str(TEXT("ui.taken.title")))
			.Type(EDragonType::Banner)
			.Color(EDragonColor::Frost)
			.Justify(ETextJustify::Center)
			.bRise(true)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, M, 0.f, 0.f)
		[
			// The rope, as a 420 px rule under the title: the one ornament (a giant rope frame round the
			// whole card and a knot rule under the title made two; round 1, item 18).
			SAssignNew(CardRule, SDragonRule)
			.Width(420.f)
			.Color(EDragonColor::Rope)
			.bRope(true)
			.bDrawOnConstruct(false)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, M * 1.5f, 0.f, 0.f)
		[
			SNew(SBox)
			.MaxDesiredWidth(760.f)
			[
				SAssignNew(Line, SDragonText)
				.Text(Str(TEXT("ui.taken.line")))
				.Type(EDragonType::ProseItalic)
				.Color(EDragonColor::Mist)
				.Justify(ETextJustify::Center)
				.AutoWrap(true)
				.bRise(true)
			]
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, M * 3.f, 0.f, 0.f)
		[
			// Centred as a block under the centred title (the label's diamond gutter balanced on the right).
			SNew(SBox)
			.Padding(FMargin(0.f, 0.f, 30.f, 0.f))
			[
				Choices
			]
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, M * 2.f, 0.f, 0.f)
		[
			SAssignNew(Count, SDragonText)
			.Text_Lambda([this]() { return CountLine; })
			.Type(EDragonType::Small)
			.Color(EDragonColor::Faint)
			.Justify(ETextJustify::Center)
			.bRise(true)
		];

	TSharedRef<SOverlay> Content = SNew(SOverlay)
		+ SOverlay::Slot()
		.HAlign(HAlign_Center)
		.VAlign(VAlign_Center)
		[
			SNew(SBorder)
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity_Lambda([this]() { return FLinearColor(1.f, 1.f, 1.f, CardAlpha()); })
			.Visibility_Lambda([this]() { return CardAlpha() > 0.5f ? EVisibility::SelfHitTestInvisible : EVisibility::HitTestInvisible; })
			.RenderTransform_Lambda([this]() -> TOptional<FSlateRenderTransform>
			{
				if (FDragonUIStyle::IsReducedMotion()) return TOptional<FSlateRenderTransform>();
				return FSlateRenderTransform(FVector2D(0.0, 10.0 * (1.0 - CardAlpha())));
			})
			[
				Card
			]
		]
		+ SOverlay::Slot()
		.VAlign(VAlign_Bottom)
		.Padding(FMargin(FDragonUIStyle::Space(EDragonSpace::Gutter), 0.f, FDragonUIStyle::Space(EDragonSpace::Gutter), 34.f))
		[
			SNew(SBorder)
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity_Lambda([this]() { return FLinearColor(1.f, 1.f, 1.f, CardAlpha()); })
			[
				SNew(SDragonActionBar)
				.bRule(false)   // a card, not a Hall screen: no closing hairline (round 1, item 13)
				.Items_Lambda([this]()
				{
					TArray<FDragonActionBarItem> Items;
					GetActionBar(Items);
					return Items;
				})
			]
		];

	RiseTexts = { Title, Line, Count };
	SetScreenContent(Content);
}

float SDragonTakenCard::CardStartS() const
{
	return FDragonUIStyle::IsReducedMotion() ? 0.24f : GCloseS + GNightS;
}

float SDragonTakenCard::CardAlpha() const
{
	const float In = FDragonUIStyle::IsReducedMotion() ? 0.12f : GCardInS;
	return DragonEase::Out((float)((DragonUINow() - ActivatedAt - CardStartS()) / In));
}

void SDragonTakenCard::FindRestSlot()
{
	RestSlot.Reset();
	int32 Saga = 0;
	if (const UWorld* World = TakenWorld())
		if (const UDragonGameInstance* GI = Cast<UDragonGameInstance>(World->GetGameInstance())) Saga = GI->GetActiveSaga();
	if (Saga <= 0) Saga = FDragonUIData::MostRecentSaga();
	if (Saga <= 0) return;

	// Newest rest first (the lair he last slept at), else the newest checkpoint: never a manual save,
	// which the player chose for their own reasons.
	TArray<FUiSaveRow> Rows;
	FDragonUIData::ListSlots(Saga, EDragonSlotsMode::Load, Rows);
	FString Auto;
	for (const FUiSaveRow& Row : Rows)
	{
		if (Row.bEmpty || Row.Slot.IsEmpty()) continue;
		if (Row.Header.Kind == EDragonSaveKind::Rest) { RestSlot = Row.Slot; return; }
		if (Auto.IsEmpty() && Row.Header.Kind == EDragonSaveKind::Auto) Auto = Row.Slot;
	}
	RestSlot = Auto;
}

void SDragonTakenCard::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	CloseT.Snap(0.f);
	CloseT.Play(bReduced ? 0.12f : GCloseS);
	CardT.Snap(0.f);

	FindRestSlot();
	TimesTaken = 0;
	if (FDragonUIFake::IsOn())
	{
		TimesTaken = 2;   // the gallery card shows the line (the real count arrives with captivity, M2)
	}
	else if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(TakenWorld()); Hunt && Hunt->GetCaptivity())
	{
		TimesTaken = Hunt->GetCaptivity()->GetTimesTaken();   // M2: the hunt_taken flag
	}
	else if (const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(TakenWorld()))
	{
		TimesTaken = WS->GetFlag(TEXT("times_taken"));
	}
	CountLine = FText::GetEmpty();
	if (TimesTaken > 0)
	{
		FFormatNamedArguments CountArgs;
		CountArgs.Add(TEXT("n"), FText::AsNumber(TimesTaken));
		CountLine = FDragonStrings::Format(TEXT("ui.taken.count"), CountArgs);
	}

	// The card's pieces rise in only once the fade to Night has finished, staggered like a list.
	const float Start = CardStartS();
	const float Stagger = FDragonUIStyle::Motion(EDragonMotion::Stagger);
	for (int32 i = 0; i < RiseTexts.Num(); ++i)
		if (RiseTexts[i].IsValid()) RiseTexts[i]->Replay(Start + (i == 0 ? 0.f : 0.1f + i * Stagger));
	if (CardRule.IsValid()) CardRule->Play(Start + 0.06f);
	// The rope, the fade and the card are painted from the clock: keep repainting until they rest.
	DragonWidgets::Animate(*this, Start + (bReduced ? 0.12f : GCardInS) + 0.1f);

	UE_LOG(LogDragon, Log, TEXT("[UI] taken: card (rest slot '%s', taken %d)"), *RestSlot, TimesTaken);
}

TSharedPtr<SWidget> SDragonTakenCard::GetInitialFocus() const
{
	return BreakFree;
}

void SDragonTakenCard::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	Out.Add(BarItem(EDragonAction::MenuAccept, Str(TEXT("ui.hub.select"))));
}

void SDragonTakenCard::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (BreakFree.IsValid()) Out.Add(BreakFree.ToSharedRef());
	if (ReturnToRest.IsValid()) Out.Add(ReturnToRest.ToSharedRef());
}

bool SDragonTakenCard::IsAnimating() const
{
	const float In = FDragonUIStyle::IsReducedMotion() ? 0.12f : GCardInS;
	return SDragonScreen::IsAnimating() || DragonUINow() - ActivatedAt < CardStartS() + In;
}

int32 SDragonTakenCard::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	// The whole capture fades with the screen's presence (the base sets it as our render opacity, which
	// the painter carries), so Break Free lifts it back off the world.
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);

	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float T = (float)(DragonUINow() - ActivatedAt);
	const float Close = CloseT.Value();
	const float Night = bReduced
		? DragonEase::Clamp01((T - 0.12f) / 0.12f)
		: DragonEase::InOutSine((T - GCloseS) / GNightS);
	const float W = P.W(), H = P.H();
	const FLinearColor NightC = FDragonUIStyle::Color(EDragonColor::Night);

	// The world drains: a cool grey wash stands in for the desaturation post-process (M2 owns that).
	P.Rect(0.f, 0.f, W, H, FLinearColor(0.16f, 0.17f, 0.18f, 0.5f * Close));
	P.NextLayer();

	// The rope closes in from the edges to an 18 % inset; beyond it the world is gone.
	const float IX = W * GRopeInset * Close, IY = H * GRopeInset * Close;
	const FLinearColor Beyond = FDragonPainter::WithA(NightC, 0.94f * Close);
	P.Rect(0.f, 0.f, W, IY, Beyond);
	P.Rect(0.f, H - IY, W, IY, Beyond);
	P.Rect(0.f, IY, IX, H - 2.f * IY, Beyond);
	P.Rect(W - IX, IY, IX, H - 2.f * IY, Beyond);
	// A soft shadow inside the rope, so it presses on the picture rather than sitting on it.
	const float Soft = 90.f;
	const FLinearColor Shade = FDragonPainter::WithA(NightC, 0.7f * Close), Clear = FDragonPainter::WithA(NightC, 0.f);
	P.RectV(IX, IY, W - 2.f * IX, Soft, Shade, Clear);
	P.RectV(IX, H - IY - Soft, W - 2.f * IX, Soft, Clear, Shade);
	P.RectH(IX, IY, Soft, H - 2.f * IY, Shade, Clear);
	P.RectH(W - IX - Soft, IY, Soft, H - 2.f * IY, Clear, Shade);
	P.NextLayer();
	const float RopePad = 26.f;   // RopeEdge.png's rope sits a little inside its own edge
	// The closing rope is the capture's moment, not the card's frame: it goes as night falls.
	P.Img(EDragonTex::RopeEdge, IX - RopePad, IY - RopePad, W - 2.f * IX + 2.f * RopePad, H - 2.f * IY + 2.f * RopePad,
		FDragonUIStyle::Color(EDragonColor::Rope, Close * (1.f - Night)));
	P.NextLayer();

	// Then Night at 0.85 over the blurred last frame (the world is still faintly there), and a
	// vignette that closes the edges (round 1, item 18: flat slate behind a rope frame read as clip art).
	P.Rect(0.f, 0.f, W, H, FDragonPainter::WithA(NightC, 0.85f * Night));
	if (Night > 0.f)
	{
		const FLinearColor V = FLinearColor(0.f, 0.f, 0.f, 0.55f * Night), V0(0.f, 0.f, 0.f, 0.f);
		P.RectV(0.f, 0.f, W, H * 0.3f, V, V0);
		P.RectV(0.f, H * 0.7f, W, H * 0.3f, V0, V);
		P.RectH(0.f, 0.f, W * 0.25f, H, V, V0);
		P.RectH(W * 0.75f, 0.f, W * 0.25f, H, V0, V);
	}
	P.NextLayer();

	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
