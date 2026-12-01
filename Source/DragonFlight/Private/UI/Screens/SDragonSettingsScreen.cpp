#include "UI/Screens/SDragonSettingsPage.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonText.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SOverlay.h"

// Settings from the main menu (EDragonScreen::Settings): the same page as the hub's Settings tab, in
// a front-end frame (H1 and the knotted rule, the action bar along the bottom). It never pauses on
// its own (Inherit: over the title the flyover keeps flying) and asks for no blur, so it brings its
// own dark: a soft veil over the flyover, deeper at the top and the bottom where the type sits.

namespace
{
	void FocusUser(const TSharedPtr<SWidget>& Widget)
	{
		if (!Widget.IsValid() || !FSlateApplication::IsInitialized()) return;
		FSlateApplication::Get().SetUserFocus(FSlateApplication::Get().GetUserIndexForKeyboard(), Widget, EFocusCause::SetDirectly);
	}

	FDragonActionBarItem BarItem(EDragonAction Action, const FText& Label)
	{
		FDragonActionBarItem Item;
		Item.Action = (uint8)Action;
		Item.Label = Label;
		return Item;
	}

	/** The screen's own dark (no blur): lighter over the flyover, near-opaque over another screen. */
	class SDragonSettingsBackdrop : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonSettingsBackdrop) {}
			SLATE_ATTRIBUTE(bool, IsFrontEnd)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			IsFrontEnd = InArgs._IsFrontEnd;
			SetCanTick(false);
		}

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(8.0, 8.0); }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float W = P.W(), H = P.H();
			const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
			const FLinearColor Clear = FDragonPainter::WithA(Night, 0.f);
			// Over the live flyover the isles stay readable behind the glass; over anything else
			// (a hub left underneath) the page must not show through.
			P.Rect(0.f, 0.f, W, H, FDragonPainter::WithA(Night, IsFrontEnd.Get(true) ? 0.5f : 0.86f));
			P.RectV(0.f, 0.f, W, 260.f, FDragonPainter::WithA(Night, 0.4f), Clear);
			P.RectV(0.f, H - 180.f, W, 180.f, Clear, FDragonPainter::WithA(Night, 0.5f));
			return P.EndLayer();
		}

	private:
		TAttribute<bool> IsFrontEnd;
	};
}

void SDragonSettingsScreen::Construct(const FArguments& InArgs)
{
	SAssignNew(Page, SDragonSettingsPage).bStandalone(true);
	const float Gutter = FDragonUIStyle::Space(EDragonSpace::Gutter);

	SetScreenContent(
		SNew(SOverlay)
		+ SOverlay::Slot()
		[
			SNew(SDragonSettingsBackdrop)
			.IsFrontEnd_Lambda([this]() { return ScreenArgs.bFromFrontEnd; })
			.Visibility(EVisibility::HitTestInvisible)
		]
		+ SOverlay::Slot()
		.HAlign(HAlign_Center)
		[
			// The hub's content width, so the page sits exactly where it does in the hub.
			SNew(SBox)
			.WidthOverride(1920.f)   // content x 96-1824 like the hub and the other front-end screens
			.Padding(FMargin(Gutter, 88.f, Gutter, 34.f))   // the H1 on the same line as New Saga, Load and Chapters
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot()
				.AutoHeight()
				[
					SNew(SDragonText)
					.Text(FDragonStrings::Get(TEXT("ui.set.title")))
					.Type(EDragonType::H1)
					.Color(EDragonColor::Frost)
					.bRise(true)
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Left)
				.Padding(0.f, 10.f, 0.f, 0.f)
				[
					SNew(SDragonRule)
					.Width(DragonWidgets::HeaderRuleWidth(FDragonStrings::Get(TEXT("ui.set.title"))))
					.bHairline(true)
					.bCentredKnot(false)
					.Delay(0.12f)
				]
				+ SVerticalBox::Slot()
				.FillHeight(1.f)
				.Padding(0.f, FDragonUIStyle::Space(EDragonSpace::XL), 0.f, FDragonUIStyle::Space(EDragonSpace::M))
				[
					Page.ToSharedRef()
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				[
					SNew(SDragonActionBar)
					.Items_Lambda([this]()
					{
						TArray<FDragonActionBarItem> Items;
						GetActionBar(Items);
						return Items;
					})
					.OnAction_Lambda([this](EDragonAction Action)
					{
						// A click on "[B] Back" is pressing Back.
						if (Action == EDragonAction::MenuBack || Action == EDragonAction::Pause)
						{
							DragonWidgets::Sound(EUiSfx::Back);
							if (!HandleBack())
								if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
							return;
						}
						if (Action != EDragonAction::MenuAccept) HandleMenuAction(Action);
					})
				]
			]
		]);
}

void SDragonSettingsScreen::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (!Page.IsValid()) return;
	// The category first, then the sub-page ("controls", "brightness") on top of it.
	Page->ShowCategory(Args.Category, false);
	Page->OnShown(Args.Page);
	// The first activation is focused by the subsystem; a re-push with new args is ours to focus.
	if (!bFirst) FocusUser(GetInitialFocus());
}

TSharedPtr<SWidget> SDragonSettingsScreen::GetInitialFocus() const
{
	if (Page.IsValid())
		if (TSharedPtr<SWidget> Focus = Page->GetInitialFocus()) return Focus;
	return ConstCastSharedRef<SWidget>(AsShared());
}

bool SDragonSettingsScreen::HandleBack()
{
	return Page.IsValid() && Page->HandleBack();
}

bool SDragonSettingsScreen::HandleMenuAction(EDragonAction Action)
{
	return Page.IsValid() && Page->HandleMenuAction(Action);
}

void SDragonSettingsScreen::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	if (Page.IsValid()) Page->GetActionBar(Out);
	const bool bHasBack = Out.ContainsByPredicate([](const FDragonActionBarItem& I) { return I.Action == (uint8)EDragonAction::MenuBack; });
	if (!bHasBack) Out.Add(BarItem(EDragonAction::MenuBack, FDragonStrings::Get(TEXT("ui.hub.back"))));
}

void SDragonSettingsScreen::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (Page.IsValid()) Page->GetNavTargets(Out);
}
