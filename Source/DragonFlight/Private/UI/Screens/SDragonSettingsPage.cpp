#include "UI/Screens/SDragonSettingsPage.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonKeyBindRow.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonScrollBox.h"
#include "UI/Widgets/SDragonSettingRow.h"
#include "UI/Widgets/SDragonText.h"
#include "Framework/Application/SlateApplication.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Input/Reply.h"
#include "Rendering/SlateRenderTransform.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SWidgetSwitcher.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SNullWidget.h"
#include "Widgets/SOverlay.h"

// The Settings page (SYS_UI §4.2; IMPL_M1C §6): categories on the left, a Hall panel of 52 px rows on
// the right, the focused row's description rising at the bottom of the pane. Pad-first: Up/Down
// walks the list, Right/Accept goes into the rows, Back comes out again (then closes), Z/C (LT/RT)
// switch category from anywhere (the device tab inside Controls), Y (F) resets the focused row and,
// held 0.8 s, the whole category. The row builders live in DragonSettingsRows.cpp.

namespace
{
	constexpr float CategoryW = 300.f;
	constexpr float CategoryRowH = 52.f;    // EDragonSpace::RowH
	constexpr float LabelInset = 28.f;      // labels start here in every row of the pane
	constexpr float HoldSeconds = 0.8f;     // SYS_UI §11.1 hold-to-confirm
	constexpr float HoldQuietS = 0.15f;     // a tap never flashes the hold bar
	constexpr float SlidePx = 12.f;         // SYS_UI §1.5 Panel

	const TCHAR* const CategoryIds[] = { TEXT("gameplay"), TEXT("hud"), TEXT("display"), TEXT("audio"), TEXT("controls"), TEXT("access"), TEXT("data") };
	static_assert(UE_ARRAY_COUNT(CategoryIds) == (int32)EDragonSettingsCategory::Count, "one id per settings category");

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	void FocusUser(const TSharedPtr<SWidget>& Widget)
	{
		if (!Widget.IsValid() || !FSlateApplication::IsInitialized()) return;
		FSlateApplication::Get().SetUserFocus(FSlateApplication::Get().GetUserIndexForKeyboard(), Widget, EFocusCause::SetDirectly);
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
	 * One category in the left list (H3). The active category carries a Bronze bar and a warm band;
	 * the focused one adds the Ember diamond (the single accent). Keyboard and pad focus open the
	 * category at once; the pointer only highlights (hover = focus) and opens it on a click, so
	 * sweeping the mouse across the list toward the rows never flips categories under it.
	 */
	class SDragonSettingsCategoryItem : public SLeafWidget
	{
	public:
		DECLARE_DELEGATE_RetVal(TSharedPtr<SWidget>, FGetWidget);

		SLATE_BEGIN_ARGS(SDragonSettingsCategoryItem) {}
			SLATE_ARGUMENT(FText, Text)
			SLATE_ATTRIBUTE(bool, IsActive)
			SLATE_EVENT(FSimpleDelegate, OnSelect)
			SLATE_EVENT(FSimpleDelegate, OnEnter)
			SLATE_EVENT(FGetWidget, OnRight)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Text = InArgs._Text;
			IsActive = InArgs._IsActive;
			OnSelect = InArgs._OnSelect;
			OnEnter = InArgs._OnEnter;
			OnRight = InArgs._OnRight;
			FocusT.Snap(0.f);
			ActiveT.Snap(IsActive.Get(false) ? 1.f : 0.f);
			bWasActive = IsActive.Get(false);
		}

		virtual FVector2D ComputeDesiredSize(float) const override
		{
			const FVector2D T = DragonWidgets::Measure(Text.ToString(), EDragonType::H3);
			return FVector2D(LabelInset + T.X + 16.f, FMath::Max(CategoryRowH, (float)T.Y + 20.f));
		}

		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
		{
			SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
			const bool bActive = IsActive.Get(false);
			if (bActive != bWasActive)
			{
				bWasActive = bActive;
				if (bActive) ActiveT.Play(FDragonUIStyle::Motion(EDragonMotion::Small), false);
				else ActiveT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
				DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Small));
			}
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float W = P.W(), H = P.H();
			const float F = FocusT.Value();
			const float A = ActiveT.Value();
			const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);

			if (A > 0.f)
			{
				// The chosen category: a warm band fading right and a bronze inlay bar (structure, not focus).
				P.RectH(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Bronze, 0.10f * A), FDragonUIStyle::Color(EDragonColor::Bronze, 0.f));
				P.Rect(0.f, 10.f, 2.f, H - 20.f, FDragonUIStyle::WithAlpha(Bronze, A));
			}
			if (F > 0.f) P.Diamond(14.f, H * 0.5f, 4.5f, FDragonUIStyle::Color(EDragonColor::Ember, F), true);
			// Hairline between items, inset like the rows on the right.
			P.Line(LabelInset, H - 0.5f, W - 8.f, H - 0.5f, FDragonUIStyle::Color(EDragonColor::Hairline, 0.5f));

			const FString L = Text.ToString();
			const FVector2D LS = P.Measure(L, EDragonType::H3);
			const FLinearColor C = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Mist), FDragonUIStyle::Color(EDragonColor::Frost), FMath::Max(F, A));
			// The label leans 4 px into the light when focused (a nudge, not a slide).
			const float Nudge = FDragonUIStyle::IsReducedMotion() ? 0.f : 4.f * F;
			P.Txt(L, LabelInset + Nudge, (H - (float)LS.Y) * 0.5f, EDragonType::H3, C, 0.f, EDragonTextFx::None);
			return P.EndLayer();
		}

		virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override
		{
			FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
			DragonWidgets::FocusSound(InFocusEvent);
			if (InFocusEvent.GetCause() != EFocusCause::Mouse) OnSelect.ExecuteIfBound();
			return FReply::Handled();
		}

		virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
		}

		virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
			DragonWidgets::HoverFocus(SharedThis(this));
		}

		virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			if (!IsActive.Get(false)) DragonWidgets::Sound(EUiSfx::Tab);
			OnSelect.ExecuteIfBound();
			return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
		}

		virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
			if (!InKeyEvent.IsRepeat())
			{
				DragonWidgets::Sound(EUiSfx::Accept);
				OnSelect.ExecuteIfBound();
				OnEnter.ExecuteIfBound();
			}
			return FReply::Handled();
		}

		virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override
		{
			// Right goes into the rows (their first visible control), not to whatever happens to be nearest.
			if (InNavigationEvent.GetNavigationType() == EUINavigation::Right && OnRight.IsBound())
			{
				OnSelect.ExecuteIfBound();
				if (const TSharedPtr<SWidget> To = OnRight.Execute()) return FNavigationReply::Explicit(To);
			}
			return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
		}

	private:
		FText Text;
		TAttribute<bool> IsActive;
		FSimpleDelegate OnSelect, OnEnter;
		FGetWidget OnRight;
		FDragonTween FocusT;
		FDragonTween ActiveT;
		bool bWasActive = false;
	};

	/** The hold progress in the description area: what is about to reset, and an Ember line filling toward it. */
	class SDragonSettingsHoldBar : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonSettingsHoldBar) {}
			SLATE_ATTRIBUTE(float, Hold01)
			SLATE_ATTRIBUTE(FText, Label)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Hold01 = InArgs._Hold01;
			Label = InArgs._Label;
		}

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(200.0, 36.0); }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float T = FMath::Clamp(Hold01.Get(0.f), 0.f, 1.f);
			const float W = FMath::Min(P.W(), 520.f);
			const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
			P.Txt(Label.Get().ToString(), 0.f, 0.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::None);
			P.Rect(0.f, 28.f, W, 1.f, FDragonUIStyle::Color(EDragonColor::Hairline));
			P.Rect(0.f, 27.5f, W * T, 2.f, Ember);
			P.Diamond(W * T, 28.5f, 3.5f, Ember, true);
			return P.EndLayer();
		}

	private:
		TAttribute<float> Hold01;
		TAttribute<FText> Label;
	};
}

// ------------------------------------------------------------------------------------------------
// Construction
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::Construct(const FArguments& InArgs)
{
	bStandalone = InArgs._bStandalone;
	SwapT.Snap(1.f);

	SAssignNew(Rebind, SDragonRebindPanel);
	// The table's results and its rows' descriptions show in this page's description line.
	Rebind->OnDescribe = [this](const FText& Text) { SetDescription(Text); };
	SAssignNew(Brightness, SDragonBrightness)
		.OnDone_Lambda([this]() { CloseBrightness(true); });

	SAssignNew(CategoryList, SVerticalBox);
	for (int32 i = 0; i < (int32)EDragonSettingsCategory::Count; ++i)
	{
		const EDragonSettingsCategory Cat = (EDragonSettingsCategory)i;
		TSharedRef<SDragonSettingsCategoryItem> Item = SNew(SDragonSettingsCategoryItem)
			.Text(CategoryName(Cat))
			.IsActive_Lambda([this, Cat]() { return Category == Cat && !bBrightnessOpen; })
			.OnSelect_Lambda([this, Cat]() { ShowCategory(Cat, false); })
			.OnEnter_Lambda([this]() { FocusRows(); })
			.OnRight_Lambda([this]() { return FirstRowControl(); });
		CategoryItems.Add(Item);
		CategoryList->AddSlot()
		.AutoHeight()
		[
			Item
		];
	}

	ChildSlot
	[
		SNew(SHorizontalBox)
		// --- the categories ------------------------------------------------------------------------
		+ SHorizontalBox::Slot()
		.AutoWidth()
		[
			// A floor, not a fixed width: at 150 % text the longest category name still fits.
			SNew(SBox)
			.MinDesiredWidth(CategoryW)
			.MaxDesiredWidth(CategoryW * 1.4f)
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot()
				.AutoHeight()
				.Padding(0.f, 6.f, 28.f, 0.f)
				[
					CategoryList.ToSharedRef()
				]
				+ SVerticalBox::Slot()
				.FillHeight(1.f)
				[
					SNullWidget::NullWidget
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.Padding(LabelInset, 0.f, 36.f, 10.f)
				[
					SNew(SDragonText)
					.Text(Str(TEXT("ui.set.saved_note")))
					.Type(EDragonType::Small)
					.Color(EDragonColor::Faint)
					.AutoWrap(true)
				]
			]
		]
		// --- the pane --------------------------------------------------------------------------------
		+ SHorizontalBox::Slot()
		.FillWidth(1.f)
		[
			SNew(SDragonPanel)
			.Title_Lambda([this]() { return bBrightnessOpen ? Str(TEXT("ui.set.bright.title")) : CategoryName(Category); })
			.Padding(FMargin(28.f, 26.f, 32.f, 22.f))
			[
				SNew(SOverlay)
				+ SOverlay::Slot()
				[
					SAssignNew(Switcher, SWidgetSwitcher)
					.WidgetIndex(0)
					+ SWidgetSwitcher::Slot()
					[
						SNew(SVerticalBox)
						+ SVerticalBox::Slot()
						.FillHeight(1.f)
						[
							SAssignNew(RowsHost, SBox)
							[
								SAssignNew(RowsBox, SDragonScrollBox)
								.bGlassFades(false)
								.SnapRowH(FDragonUIStyle::Space(EDragonSpace::RowH))
								.bReserveBarGutter(true)
							]
						]
						// The description: what the focused row does, rising in as focus moves.
						+ SVerticalBox::Slot()
						.AutoHeight()
						.Padding(0.f, 12.f, 0.f, 0.f)
						[
							SNew(SVerticalBox)
							+ SVerticalBox::Slot()
							.AutoHeight()
							[
								SNew(SBox)
								.HeightOverride(1.f)
								[
									SNew(SImage)
									.Image(FDragonUIStyle::White())
									.ColorAndOpacity(FDragonUIStyle::Color(EDragonColor::Hairline))
								]
							]
							+ SVerticalBox::Slot()
							.AutoHeight()
							.Padding(LabelInset, 14.f, 24.f, 0.f)
							[
								SNew(SBox)
								.MinDesiredHeight(48.f)
								[
									SNew(SOverlay)
									+ SOverlay::Slot()
									[
										SAssignNew(DescText, SDragonText)
										.Type(EDragonType::Small)
										.Color(EDragonColor::Faint)
										.AutoWrap(true)
										.bRich(true)
										.Visibility_Lambda([this]() { return HoldStart >= 0.0 && DragonUINow() - HoldStart > HoldQuietS ? EVisibility::Hidden : EVisibility::HitTestInvisible; })
									]
									+ SOverlay::Slot()
									[
										SNew(SDragonSettingsHoldBar)
										.Label_Lambda([this]() { return HoldLabel; })
										.Hold01_Lambda([this]() { return HoldStart < 0.0 ? 0.f : (float)((DragonUINow() - HoldStart - HoldQuietS) / (HoldSeconds - HoldQuietS)); })
										.Visibility_Lambda([this]() { return HoldStart >= 0.0 && DragonUINow() - HoldStart > HoldQuietS ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
									]
								]
							]
						]
					]
					+ SWidgetSwitcher::Slot()
					[
						Brightness.ToSharedRef()
					]
				]
				// The rebinding capture sits over the whole pane, wherever the table is scrolled.
				+ SOverlay::Slot()
				[
					Rebind->CaptureOverlay.IsValid() ? Rebind->CaptureOverlay.ToSharedRef() : SNullWidget::NullWidget
				]
			]
		]
	];

	ControlsDevice = DragonWidgets::GlyphDevice();
	Rebind->SetDevice(ControlsDevice);
	BuildCategory(Category);
	bBuilt = true;
	SetDescription(CategoryDescription(Category));
}

FText SDragonSettingsPage::CategoryName(EDragonSettingsCategory Cat)
{
	const int32 i = FMath::Clamp((int32)Cat, 0, (int32)EDragonSettingsCategory::Count - 1);
	return FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.set.cat.%s"), CategoryIds[i])));
}

FText SDragonSettingsPage::CategoryDescription(EDragonSettingsCategory Cat)
{
	const int32 i = FMath::Clamp((int32)Cat, 0, (int32)EDragonSettingsCategory::Count - 1);
	return FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.set.cat.%s.desc"), CategoryIds[i])));
}

// ------------------------------------------------------------------------------------------------
// Categories
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildCategory(EDragonSettingsCategory Cat)
{
	if (!RowsBox.IsValid()) return;
	RowsBox->ClearChildren();
	Rows.Reset();
	RowChanged.Reset();
	RowVisible.Reset();
	EnterIndex = 0;
	SectionHead.Reset();
	bSectionHasRows = true;

	switch (Cat)
	{
	case EDragonSettingsCategory::Gameplay: BuildGameplay(); break;
	case EDragonSettingsCategory::Hud: BuildHud(); break;
	case EDragonSettingsCategory::Display: BuildDisplay(); break;
	case EDragonSettingsCategory::Audio: BuildAudio(); break;
	case EDragonSettingsCategory::Controls: BuildControls(); break;
	case EDragonSettingsCategory::Accessibility: BuildAccess(); break;
	case EDragonSettingsCategory::Data: BuildData(); break;
	default: break;
	}
	AddResetCategoryButton();
	RowsBox->ScrollToStart();
}

void SDragonSettingsPage::ShowCategory(EDragonSettingsCategory Cat, bool bFocusRows)
{
	if (Cat >= EDragonSettingsCategory::Count || IsCapturing()) return;
	if (bBrightnessOpen) CloseBrightness(false);

	const bool bListHadFocus = CategoryList.IsValid() && CategoryList->HasFocusedDescendants();
	if (Cat != Category || !bBuilt)
	{
		SwapDir = (int32)Cat >= (int32)Category ? 1 : -1;
		Category = Cat;
		BuildCategory(Cat);
		bBuilt = true;
		// The rows already rise in their stagger; the pane adds the Panel crossfade + 12 px slide.
		SwapT.Snap(0.f);
		SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
		UE_LOG(LogDragon, Log, TEXT("[UI] settings: %s"), CategoryIds[(int32)Cat]);
	}

	bWantRowsFocus = bFocusRows;
	if (bFocusRows)
	{
		FocusRows();
	}
	else
	{
		// Z/C on the list moves the list's focus along; an item that already has it (its own focus
		// event got us here) is left alone rather than re-focused from inside that event.
		if (bListHadFocus && CategoryItems.IsValidIndex((int32)Cat) && !DragonWidgets::HasUserFocus(*CategoryItems[(int32)Cat])) FocusUser(CategoryItems[(int32)Cat]);
		SetDescription(CategoryDescription(Cat));
	}
}

void SDragonSettingsPage::OnShown(FName Page)
{
	bWantReference = false;
	if (Page.IsNone())
	{
		if (!bBuilt) ShowCategory(Category, false);
		return;
	}
	const FString P = Page.ToString();
	if (P.Equals(TEXT("controls"), ESearchCase::IgnoreCase))
	{
		// F1 (ControlsRef): the Controls category, focus on the generated reference.
		ShowCategory(EDragonSettingsCategory::Controls, false);
		bWantReference = true;
		return;
	}
	if (P.Equals(TEXT("brightness"), ESearchCase::IgnoreCase))
	{
		ShowCategory(EDragonSettingsCategory::Display, false);
		OpenBrightness();
		return;
	}
	if (P.Equals(TEXT("rebind"), ESearchCase::IgnoreCase))
	{
		// The gallery's capture overlay (ui_rebind) and the nav test: a capture on the first rebindable cell.
		ShowCategory(EDragonSettingsCategory::Controls, true);
		if (Rebind.IsValid() && Rebind->BindRows.Num() > 0 && Rebind->BindRows[0].IsValid())
			Rebind->StartCapture(Rebind->BindRows[0]->GetAction(), EDragonBindSlot::Kbm0);
		return;
	}
	for (int32 i = 0; i < (int32)EDragonSettingsCategory::Count; ++i)
	{
		if (P.Equals(CategoryIds[i], ESearchCase::IgnoreCase) || (i == (int32)EDragonSettingsCategory::Accessibility && P.Equals(TEXT("accessibility"), ESearchCase::IgnoreCase)))
		{
			ShowCategory((EDragonSettingsCategory)i, false);
			return;
		}
	}
	UE_LOG(LogDragon, Warning, TEXT("[UI] settings: unknown sub-page '%s'"), *P);
}

void SDragonSettingsPage::OnHidden()
{
	// Leaving the tab ends anything half done: a capture, a hold, the calibration.
	if (IsCapturing()) FDragonActions::Get().CancelCapture();
	HoldStart = -1.0;
	bHoldDown = false;
	if (bBrightnessOpen) CloseBrightness(false);
	bWantReference = false;
}

TSharedPtr<SWidget> SDragonSettingsPage::GetInitialFocus() const
{
	if (bBrightnessOpen && Brightness.IsValid()) return Brightness->GetInitialFocus();
	if (bWantReference && Rebind.IsValid() && Rebind->Reference.IsValid()) return Rebind->Reference;
	// Already somewhere in the page: stay there. Engine settings (quality, full screen) re-apply the
	// input mode, which re-focuses the screen's focus target; that must not throw the player back
	// to the category list from the row they just changed.
	if (FSlateApplication::IsInitialized() && HasFocusedDescendants())
	{
		FSlateApplication& App = FSlateApplication::Get();
		if (TSharedPtr<SWidget> Current = App.GetUserFocusedWidget(App.GetUserIndexForKeyboard())) return Current;
	}
	if (bWantRowsFocus)
		if (TSharedPtr<SWidget> First = FirstRowControl()) return First;
	return CategoryItems.IsValidIndex((int32)Category) ? CategoryItems[(int32)Category] : nullptr;
}

TSharedPtr<SWidget> SDragonSettingsPage::FirstRowControl() const
{
	for (int32 i = 0; i < Rows.Num(); ++i)
	{
		if (!Rows[i].IsValid()) continue;
		// The attribute, not the widget: a row hidden by the device tab this very frame must be skipped.
		if (RowVisible.IsValidIndex(i) && RowVisible[i].IsSet() && !RowVisible[i].Get().IsVisible()) continue;
		const TSharedPtr<SWidget> Control = Rows[i]->GetControl();
		if (Control.IsValid() && Control->SupportsKeyboardFocus()) return Control;
	}
	if (Category == EDragonSettingsCategory::Controls && Rebind.IsValid()) return Rebind->GetInitialFocus();
	return nullptr;
}

void SDragonSettingsPage::FocusCategoryList()
{
	bWantRowsFocus = false;
	bWantReference = false;
	if (CategoryItems.IsValidIndex((int32)Category)) FocusUser(CategoryItems[(int32)Category]);
	SetDescription(CategoryDescription(Category));
}

void SDragonSettingsPage::FocusRows()
{
	if (const TSharedPtr<SWidget> First = FirstRowControl()) FocusUser(First);
}

bool SDragonSettingsPage::IsFocusInRows() const
{
	return RowsHost.IsValid() && RowsHost->HasFocusedDescendants();
}

bool SDragonSettingsPage::IsFocusInRebind() const
{
	return Category == EDragonSettingsCategory::Controls && Rebind.IsValid() && Rebind->HasFocusedDescendants();
}

bool SDragonSettingsPage::IsCapturing() const
{
	return Rebind.IsValid() && Rebind->IsCapturing();
}

void SDragonSettingsPage::SetControlsDevice(EUiInputDevice InDevice)
{
	ControlsDevice = InDevice;
	if (Rebind.IsValid()) Rebind->SetDevice(InDevice);
	// The rows of the other device just collapsed; focus must never sit on a hidden one.
	if (IsFocusInRows() && !IsFocusInRebind()) FocusRows();
}

void SDragonSettingsPage::SetDescription(const FText& Text)
{
	if (!DescText.IsValid() || Text.IdenticalTo(Description) || Text.EqualTo(Description)) return;
	Description = Text;
	DescriptionAt = DragonUINow();
	DescText->SetText(Text);
	DescText->Replay(0.f);
}

void SDragonSettingsPage::OnRowFocused(TWeakPtr<SDragonSettingRow> Row)
{
	bWantReference = false;
	if (const TSharedPtr<SDragonSettingRow> Pinned = Row.Pin()) SetDescription(Pinned->GetDescription());
}

// ------------------------------------------------------------------------------------------------
// Brightness sub-page
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::OpenBrightness()
{
	if (!Switcher.IsValid() || !Brightness.IsValid()) return;
	bBrightnessOpen = true;
	Switcher->SetActiveWidgetIndex(1);
	SwapDir = 1;
	SwapT.Snap(0.f);
	SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	FocusUser(Brightness->GetInitialFocus());
	UE_LOG(LogDragon, Log, TEXT("[UI] settings: brightness"));
}

void SDragonSettingsPage::CloseBrightness(bool bRestoreFocus)
{
	if (!bBrightnessOpen) return;
	bBrightnessOpen = false;
	if (Switcher.IsValid()) Switcher->SetActiveWidgetIndex(0);
	SwapDir = -1;
	SwapT.Snap(0.f);
	SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	if (bRestoreFocus)
	{
		const TSharedPtr<SWidget> Back = BrightnessButton.Pin();
		FocusUser(Back.IsValid() ? Back : FirstRowControl());
	}
}

// ------------------------------------------------------------------------------------------------
// Actions, Back, the hold
// ------------------------------------------------------------------------------------------------

bool SDragonSettingsPage::HandleBack()
{
	if (IsCapturing()) return true;   // Esc is the capture's (the preprocessor cancels it)
	if (bBrightnessOpen)
	{
		CloseBrightness(true);
		return true;
	}
	if (IsFocusInRows())
	{
		// Pad-first two panes: Back steps out of the rows to the list, and only then closes.
		FocusCategoryList();
		return true;
	}
	return false;
}

bool SDragonSettingsPage::HandleMenuAction(EDragonAction Action)
{
	if (IsCapturing()) return true;
	if (bBrightnessOpen) return false;

	switch (Action)
	{
	case EDragonAction::MenuSubPrev:
	case EDragonAction::MenuSubNext:
	{
		const int32 Dir = Action == EDragonAction::MenuSubNext ? 1 : -1;
		if (Category == EDragonSettingsCategory::Controls && IsFocusInRows())
		{
			// Inside Controls, the sub-tab keys flip the device tab (Keyboard & mouse / Gamepad).
			SetControlsDevice(ControlsDevice == EUiInputDevice::Gamepad ? EUiInputDevice::KeyboardMouse : EUiInputDevice::Gamepad);
			DragonWidgets::Sound(EUiSfx::Tab);
			return true;
		}
		const int32 N = (int32)EDragonSettingsCategory::Count;
		const EDragonSettingsCategory Next = (EDragonSettingsCategory)(((int32)Category + Dir + N) % N);
		DragonWidgets::Sound(EUiSfx::Tab);
		ShowCategory(Next, IsFocusInRows());
		return true;
	}
	case EDragonAction::MenuTertiary:
	{
		if (bHoldDown)
		{
			// A key: the tap resets the focused row now (only if it changed: no Deny at the start
			// of a hold); keeping it down resets the whole category at 0.8 s (Tick).
			for (int32 i = 0; i < Rows.Num(); ++i)
			{
				if (!Rows[i].IsValid() || !Rows[i]->HasFocusedDescendants()) continue;
				if (RowChanged.IsValidIndex(i) && RowChanged[i].IsSet() && RowChanged[i].Get()) Rows[i]->TryReset();
				break;
			}
			return true;
		}
		// The action bar clicked (no key down): the pointer cannot "hold" a bar item, so ask.
		AskResetCategory();
		return true;
	}
	default:
		return false;
	}
}

FReply SDragonSettingsPage::OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	// Watch MenuTertiary go down without taking it: the row or key cell under focus still gets its
	// tap; the page only starts the clock for the hold.
	if (!InKeyEvent.IsRepeat() && !IsCapturing() && !bBrightnessOpen && FDragonActions::Get().Matches(InKeyEvent.GetKey(), EDragonAction::MenuTertiary))
	{
		StartHold(InKeyEvent.GetKey());
	}
	return FReply::Unhandled();
}

FReply SDragonSettingsPage::OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (bHoldDown && InKeyEvent.GetKey() == HoldKey)
	{
		bHoldDown = false;
		HoldStart = -1.0;
	}
	return FReply::Unhandled();
}

void SDragonSettingsPage::StartHold(const FKey& Key)
{
	HoldKey = Key;
	HoldStart = DragonUINow();
	bHoldDown = true;
	bHoldOnBindings = IsFocusInRebind();
	if (bHoldOnBindings)
	{
		HoldLabel = Str(TEXT("ui.set.hold.bindings"));
	}
	else
	{
		FFormatNamedArguments A;
		A.Add(TEXT("category"), CategoryName(Category));
		HoldLabel = FDragonStrings::Format(TEXT("ui.set.hold.category"), A);
	}
	DragonWidgets::Animate(*this, HoldSeconds + 0.1f);
}

void SDragonSettingsPage::FinishHold()
{
	HoldStart = -1.0;
	if (bHoldOnBindings)
	{
		if (Rebind.IsValid()) Rebind->ResetAll();
	}
	else
	{
		ResetCategory(Category);
	}
}

void SDragonSettingsPage::AskResetCategory()
{
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr);
	if (!UI) return;
	const bool bBindings = IsFocusInRebind();
	FFormatNamedArguments A;
	A.Add(TEXT("category"), CategoryName(Category));

	FDragonModalSpec Spec;
	Spec.Id = FName(TEXT("settings_reset"));
	Spec.Title = bBindings ? Str(TEXT("ui.set.rebind.reset_all")) : FDragonStrings::Format(TEXT("ui.set.modal.reset.title"), A);
	Spec.Body = bBindings ? Str(TEXT("ui.set.rebind.reset_all.desc")) : FDragonStrings::Format(TEXT("ui.set.modal.reset.body"), A);
	FDragonModalOption Reset;
	Reset.Label = Str(TEXT("ui.set.modal.reset.ok"));
	Reset.bHoldToConfirm = true;
	FDragonModalOption Cancel;
	Cancel.Label = Str(TEXT("ui.set.modal.cancel"));
	Cancel.bDefault = true;
	Spec.Options = { Reset, Cancel };

	// The modal takes focus; whatever had it gets it back afterwards (Tick, once the modal is gone).
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication& App = FSlateApplication::Get();
		PendingFocus = App.GetUserFocusedWidget(App.GetUserIndexForKeyboard());
	}
	const TWeakPtr<SDragonSettingsPage> Weak = StaticCastSharedRef<SDragonSettingsPage>(AsShared());
	const EDragonSettingsCategory Cat = Category;
	Spec.OnChoice = [Weak, Cat, bBindings](int32 Choice, bool)
	{
		const TSharedPtr<SDragonSettingsPage> Page = Weak.Pin();
		if (!Page.IsValid() || Choice != 0) return;
		if (bBindings)
		{
			if (Page->Rebind.IsValid()) Page->Rebind->ResetAll();
		}
		else
		{
			Page->ResetCategory(Cat);
		}
	};
	UI->ShowModal(Spec);
}

void SDragonSettingsPage::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	if (IsCapturing())
	{
		// Esc cancels a keyboard capture; a pad capture takes any button (B included), so its bar
		// only says it is listening (the overlay names Esc and the 5 s ring).
		const bool bPadCapture = Rebind->CaptureSlot == EDragonBindSlot::Pad0 || Rebind->CaptureSlot == EDragonBindSlot::Pad1;
		FDragonActionBarItem Item = BarItem(EDragonAction::MenuBack, Str(bPadCapture ? TEXT("ui.set.bar.listening") : TEXT("ui.set.bar.cancel")));
		Item.bEnabled = !bPadCapture;
		Out.Add(Item);
		return;
	}
	if (bBrightnessOpen)
	{
		Out.Add(BarItem(EDragonAction::MenuAccept, Str(TEXT("ui.hub.select"))));
		Out.Add(BarItem(EDragonAction::MenuBack, Str(TEXT("ui.hub.back"))));
		return;
	}
	const bool bRows = IsFocusInRows();
	const bool bBindings = IsFocusInRebind();
	if (!bRows) Out.Add(BarItem(EDragonAction::MenuAccept, Str(TEXT("ui.set.bar.open"))));
	else if (bBindings)
	{
		Out.Add(BarItem(EDragonAction::MenuAccept, Str(TEXT("ui.set.bar.change"))));
		Out.Add(BarItem(EDragonAction::MenuSecondary, Str(TEXT("ui.set.bar.clear"))));
	}
	// Two glyphs, one label: "[Z] [C] Category".
	Out.Add(BarItem(EDragonAction::MenuSubPrev, FText::GetEmpty()));
	Out.Add(BarItem(EDragonAction::MenuSubNext, Str(Category == EDragonSettingsCategory::Controls && bRows ? TEXT("ui.set.bar.device") : TEXT("ui.set.bar.category"))));
	Out.Add(BarItem(EDragonAction::MenuTertiary, Str(bBindings ? TEXT("ui.set.bar.reset_bindings") : TEXT("ui.set.bar.reset_category")), true));
	if (bRows) Out.Add(BarItem(EDragonAction::MenuBack, Str(TEXT("ui.set.bar.categories"))));
}

void SDragonSettingsPage::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	for (const TSharedPtr<SWidget>& Item : CategoryItems)
	{
		if (Item.IsValid()) Out.Add(Item.ToSharedRef());
	}
	// The rows as one target (the host outlives a category change; its rows are rebuilt each time):
	// reaching any row from the categories is what matters, and a navigation test counts a target as
	// reached when anything inside it has focus.
	if (RowsHost.IsValid()) Out.AddUnique(RowsHost.ToSharedRef());
	else if (const TSharedPtr<SWidget> First = FirstRowControl()) Out.AddUnique(First.ToSharedRef());
	if (Category == EDragonSettingsCategory::Controls && Rebind.IsValid()) Rebind->GetNavTargets(Out);
}

// ------------------------------------------------------------------------------------------------
// Tick: the category swap, the hold, focus put back after a modal
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);

	// Crossfade + 12 px slide in the direction of travel, on the pane's content only (the panel
	// frame and its title stay put, the way a page turns inside a book).
	if (Switcher.IsValid())
	{
		if (SwapT.IsRunning())
		{
			const float T = SwapT.Value();
			const float Slide = FDragonUIStyle::IsReducedMotion() ? 0.f : (1.f - T) * SlidePx * SwapDir;
			Switcher->SetRenderOpacity(T);
			Switcher->SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2f(Slide, 0.f))));
		}
		else if (Switcher->GetRenderOpacity() < 1.f || Switcher->GetRenderTransform().IsSet())
		{
			Switcher->SetRenderOpacity(1.f);
			Switcher->SetRenderTransform(TOptional<FSlateRenderTransform>());
		}
	}

	if (HoldStart >= 0.0)
	{
		// Focus left the page (a click elsewhere, a modal) or a capture began: the hold is off.
		if (!HasFocusedDescendants() || IsCapturing())
		{
			HoldStart = -1.0;
			bHoldDown = false;
		}
		else if (DragonUINow() - HoldStart >= HoldSeconds)
		{
			FinishHold();
		}
	}

	bFocusInRows = IsFocusInRows();
	// F1's landing spot is a one-off: once the reference has had focus, the page's usual rules apply.
	if (bWantReference && Rebind.IsValid() && Rebind->Reference.IsValid() && DragonWidgets::HasUserFocus(*Rebind->Reference)) bWantReference = false;

	if (PendingFocus.IsValid())
	{
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr);
		if (!UI || !UI->IsModalOpen())
		{
			FocusUser(PendingFocus.Pin());
			PendingFocus.Reset();
		}
	}
}
