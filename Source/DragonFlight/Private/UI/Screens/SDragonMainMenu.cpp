#include "UI/Screens/SDragonMainMenu.h"
#include "UI/Screens/SDragonTitleScreen.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/SDragonMenuItem.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"

// Stage B: the wordmark in the corner, the list down the left over a scrim, the flyover clear on
// the right. Left alone for 90 s the menu bows out and only the flyover plays (attract mode).

namespace
{
	// The items' TEXT sits on the 96 px gutter with the wordmark (SDragonMenuItem's label is 30 px in;
	// its focus diamond hangs in the margin): round 1, item 6.
	constexpr float ItemsX = 66.f;
	constexpr float ItemsY = 380.f;
	constexpr double AttractAfterS = 90.0;
	constexpr float ScrimFrac = 0.46f;

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }
}

void SDragonMainMenu::Construct(const FArguments& InArgs)
{
	Attract.Value = 1.f;
	LastInputAt = DragonUINow();
	const FVector2D WordmarkAt = SDragonWordmark::MenuBlockTopLeft();

	SetScreenContent(
		SNew(SBorder)
		.BorderImage(FDragonUIStyle::None())
		.Padding(0.f)
		.ColorAndOpacity(this, &SDragonMainMenu::GetMenuTint)
		[
			SNew(SOverlay)
			+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(FMargin(WordmarkAt.X, WordmarkAt.Y, 0.f, 0.f))
			[
				SAssignNew(Wordmark, SDragonWordmark)
				.bLeft(true)
				.Scale(SDragonWordmark::MenuScale)
				.RenderTransformPivot(FVector2D::ZeroVector)
				.RenderTransform(this, &SDragonMainMenu::GetWordmarkTransform)
			]
			+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(FMargin(ItemsX, ItemsY, 0.f, 0.f))
			[
				SNew(SBox).MinDesiredWidth(560.f)
				[
					SAssignNew(List, SVerticalBox)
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
#if !UE_BUILD_SHIPPING
				.LeftNote(FDragonUIData::BuildLabel())   // a tester's note; never in a shipping build (round 1, item 13)
#endif
				.OnAction_Lambda([this](EDragonAction Action)
				{
					if (Action == EDragonAction::MenuAccept) ActivateFocused();
					else if (Action == EDragonAction::MenuBack && !HandleBack())
					{
						if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
					}
				})
			]
		]);
	Rebuild();
}

void SDragonMainMenu::Rebuild()
{
	const bool bSaves = FDragonUIData::HasAnySave();
	const int32 Saga = FDragonUIData::MostRecentSaga();
	Latest = bSaves ? FDragonUIData::SagaSummary(Saga) : FUiSagaSummary();
	bool bChapters = false;
	if (bSaves)
	{
		TArray<FUiChapterCard> Cards;
		FDragonUIData::ChapterCards(Saga, Cards);
		for (const FUiChapterCard& C : Cards) bChapters |= C.State != EUiChapterState::Locked;
	}

	// Rebuilding destroys the focused item; only do it when the set of items really changed
	// (a deleted last save, a first chapter reached), so focus survives a trip into Load and back.
	// Continue's meta lines read Latest live (attributes), so "saved 2 h ago" ageing is no change;
	// Load and Chapters ask for the most recent saga when clicked, like Continue, so a kept item
	// never opens a saga whose slots were deleted since it was built.
	const FString Want = FString::Printf(TEXT("%d%d"), bSaves ? 1 : 0, bChapters ? 1 : 0);
	if (Want == Signature && Items.Num() > 0) return;
	Signature = Want;

	List->ClearChildren();
	Items.Reset();
	TWeakPtr<SDragonMainMenu> Weak = SharedThis(this);
	auto Add = [this](const FText& Label, TFunction<void()> Do, const TAttribute<FText>& Meta1 = TAttribute<FText>(), const TAttribute<FText>& Meta2 = TAttribute<FText>())
	{
		TSharedPtr<SDragonMenuItem> Item;
		List->AddSlot().AutoHeight()
		[
			SAssignNew(Item, SDragonMenuItem)
			.Text(Label)
			.Meta1(Meta1)
			.Meta2(Meta2)
			.OnClicked_Lambda([Do]() { Do(); })
		];
		Items.Add(Item);
	};

	if (bSaves)
	{
		const TAttribute<FText> Where = TAttribute<FText>::CreateSPLambda(this, [this]()
		{
			return Latest.Place.IsEmpty() ? Latest.ChapterLine : FText::Format(Str(TEXT("ui.fe.meta.chapter_place")), Latest.ChapterLine, Latest.Place);
		});
		const TAttribute<FText> Meta = TAttribute<FText>::CreateSPLambda(this, [this]() { return Latest.Meta; });
		Add(Str(TEXT("ui.fe.continue")), [Weak]()
		{
			if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
			{
				if (UDragonUISubsystem* UI = Self->GetUI()) FDragonUIFlow::Continue(*UI, 0);
			}
		}, Where, Meta);
	}
	Add(Str(TEXT("ui.fe.new_saga")), [Weak]()
	{
		if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
		{
			FDragonScreenArgs A;
			A.bFromFrontEnd = true;
			if (UDragonUISubsystem* UI = Self->GetUI()) UI->Push(EDragonScreen::NewSaga, A);
		}
	});
	if (bSaves)
	{
		Add(Str(TEXT("ui.fe.load")), [Weak]()
		{
			if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
			{
				FDragonScreenArgs A;
				A.bFromFrontEnd = true;
				A.Saga = FDragonUIData::MostRecentSaga();   // at the click: a delete in Load may have changed it
				A.SlotsMode = EDragonSlotsMode::Load;
				if (UDragonUISubsystem* UI = Self->GetUI()) UI->Push(EDragonScreen::Slots, A);
			}
		});
	}
	if (bChapters)
	{
		Add(Str(TEXT("ui.fe.chapters")), [Weak]()
		{
			if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
			{
				FDragonScreenArgs A;
				A.bFromFrontEnd = true;
				A.Saga = FDragonUIData::MostRecentSaga();   // at the click: a delete in Load may have changed it
				if (UDragonUISubsystem* UI = Self->GetUI()) UI->Push(EDragonScreen::Chapters, A);
			}
		});
	}
	Add(Str(TEXT("ui.fe.open_skies")), [Weak]()
	{
		if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
		{
			if (UDragonUISubsystem* UI = Self->GetUI()) FDragonUIFlow::OpenSkies(*UI);
		}
	}, Str(TEXT("ui.fe.open_skies.meta")));
	Add(Str(TEXT("ui.fe.settings")), [Weak]()
	{
		if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
		{
			FDragonScreenArgs A;
			A.bFromFrontEnd = true;
			if (UDragonUISubsystem* UI = Self->GetUI()) UI->Push(EDragonScreen::Settings, A);
		}
	});
	Add(Str(TEXT("ui.fe.credits")), [Weak]()
	{
		if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin())
		{
			FDragonScreenArgs A;
			A.bFromFrontEnd = true;
			if (UDragonUISubsystem* UI = Self->GetUI()) UI->Push(EDragonScreen::Credits, A);
		}
	});
	Add(Str(TEXT("ui.fe.quit")), [Weak]()
	{
		if (TSharedPtr<SDragonMainMenu> Self = Weak.Pin()) Self->AskQuit();
	});

	for (int32 i = 0; i < Items.Num(); ++i) Items[i]->PlayEnter(i);
}

void SDragonMainMenu::AskQuit()
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI) return;
	FDragonModalSpec M;
	M.Id = TEXT("quit_desktop");
	M.Title = Str(TEXT("ui.fe.quit.title"));
	M.Body = Str(TEXT("ui.fe.quit.body"));
	FDragonModalOption Stay;
	Stay.Label = Str(TEXT("ui.fe.quit.stay"));
	Stay.bDefault = true;
	FDragonModalOption Quit;
	Quit.Label = Str(TEXT("ui.fe.quit.confirm"));
	M.Options = { Stay, Quit };
	TWeakObjectPtr<UDragonUISubsystem> WeakUI = UI;
	M.OnChoice = [WeakUI](int32 Choice, bool)
	{
		if (Choice == 1 && WeakUI.IsValid()) FDragonUIFlow::QuitToDesktop(*WeakUI.Get());
	};
	UI->ShowModal(M);
}

void SDragonMainMenu::ActivateFocused()
{
	for (const TSharedPtr<SDragonMenuItem>& Item : Items)
	{
		if (Item.IsValid() && DragonWidgets::HasUserFocus(*Item))
		{
			Item->Activate();
			return;
		}
	}
	if (Items.Num() > 0 && Items[0].IsValid()) Items[0]->Activate();
}

TSharedPtr<SWidget> SDragonMainMenu::GetInitialFocus() const
{
	// Continue when there is a journey to continue, else New Saga: the list's first item either way.
	if (Items.Num() > 0 && Items[0].IsValid()) return Items[0];
	return ConstCastSharedRef<SDragonMainMenu>(SharedThis(this));
}

bool SDragonMainMenu::HandleBack()
{
	// Back from the menu is the title's stage A, never out of the game.
	if (IsAttracting())
	{
		NoteInput();
		return true;
	}
	DragonWidgets::Sound(EUiSfx::Back);
	if (UDragonUISubsystem* UI = GetUI()) UI->Replace(EDragonScreen::Title);
	return true;
}

void SDragonMainMenu::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (bFirst) SlideStart = DragonUINow();
	NoteInput();
}

void SDragonMainMenu::OnUncovered()
{
	SDragonScreen::OnUncovered();
	// A save may have been deleted, or a first chapter reached, while Load or Chapters was up.
	Rebuild();
	NoteInput();
}

void SDragonMainMenu::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	FDragonActionBarItem Select;
	Select.Action = (uint8)EDragonAction::MenuAccept;
	Select.Label = Str(TEXT("ui.fe.bar.select"));
	Out.Add(Select);
	FDragonActionBarItem Back;
	Back.Action = (uint8)EDragonAction::MenuBack;
	Back.Label = Str(TEXT("ui.fe.bar.back"));
	Out.Add(Back);
}

void SDragonMainMenu::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	for (const TSharedPtr<SDragonMenuItem>& Item : Items)
	{
		if (Item.IsValid()) Out.Add(Item.ToSharedRef());
	}
}

void SDragonMainMenu::NoteInput()
{
	LastInputAt = DragonUINow();
}

void SDragonMainMenu::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const double Now = DragonUINow();

	// A moving mouse is input too (keys and buttons arrive through the preview handlers).
	if (FSlateApplication::IsInitialized())
	{
		const FVector2D Cursor = FSlateApplication::Get().GetCursorPos();
		if (FVector2D::Distance(Cursor, LastCursor) > 4.0) NoteInput();
		LastCursor = Cursor;
	}

	// Shot mode never idles out: the gallery photographs the menu, not the empty flyover.
	const UDragonUISubsystem* UI = GetUI();
	const bool bShot = UI && UI->IsShotMode();
	bAttractTarget = bShot || bExiting || Now - LastInputAt < AttractAfterS;
	const float Was = Attract.Value;
	Attract.Tick(InDeltaTime, bAttractTarget ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::Screen), 0.9f);
	if (Was >= 0.999f && Attract.Value < 0.999f) UE_LOG(LogDragon, Log, TEXT("[UI] main menu: attract mode"));
}

FReply SDragonMainMenu::OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	const bool bWaking = IsAttracting();
	NoteInput();
	// The key that wakes the menu only wakes it; it must not also choose whatever was focused.
	return bWaking ? FReply::Handled() : FReply::Unhandled();
}

FReply SDragonMainMenu::OnPreviewMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	const bool bWaking = IsAttracting();
	NoteInput();
	return bWaking ? FReply::Handled() : FReply::Unhandled();
}

TOptional<FSlateRenderTransform> SDragonMainMenu::GetWordmarkTransform() const
{
	if (SlideStart < 0.0 || !Wordmark.IsValid() || FDragonUIStyle::IsReducedMotion()) return TOptional<FSlateRenderTransform>();
	const float U = DragonEase::Out((float)(DragonUINow() - SlideStart) / FDragonUIStyle::Motion(EDragonMotion::Screen));
	if (U >= 1.f) return TOptional<FSlateRenderTransform>();
	const FGeometry& SG = GetTickSpaceGeometry();
	const FGeometry& WG = Wordmark->GetTickSpaceGeometry();
	if (WG.GetLocalSize().IsNearlyZero() || SG.GetLocalSize().IsNearlyZero()) return TOptional<FSlateRenderTransform>();

	// Enters from where the title's wordmark stood, at the title's size, while the title's own
	// copy travels the same path out (SDragonTitleScreen::GetWordmarkTransform).
	const FVector2D WPos = SG.AbsoluteToLocal(WG.GetAbsolutePosition());
	const FVector2D From = SDragonWordmark::TitleBlockTopLeft(FVector2D(SG.GetLocalSize()));
	const float Sc = FMath::Lerp(1.f / SDragonWordmark::MenuScale, 1.f, U);
	const FVector2D Want = FMath::Lerp(From, WPos, (double)U);
	return FSlateRenderTransform(FScale2f(Sc), FVector2f(Want - WPos));
}

int32 SDragonMainMenu::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	P.PushAlpha(Attract.Value);
	// The left 46 % darkens toward the edge for the list; the flyover stays clear on the right.
	P.RectH(0.f, 0.f, W * ScrimFrac, H, FDragonUIStyle::Color(EDragonColor::Night, 0.78f), FDragonUIStyle::Color(EDragonColor::Night, 0.f));
	// A low band seats the action bar.
	P.RectV(0.f, H - 150.f, W, 150.f, FDragonUIStyle::Color(EDragonColor::Night, 0.f), FDragonUIStyle::Color(EDragonColor::Night, 0.45f));
	P.PopAlpha();
	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
