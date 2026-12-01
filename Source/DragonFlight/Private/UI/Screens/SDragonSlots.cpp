#include "UI/Screens/SDragonSlots.h"
#include "UI/Screens/SDragonNewSaga.h"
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
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonTabBar.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonTextField.h"
#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "DragonIds.h"
#include "DragonSaveGame.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/SlateTypes.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Views/STableRow.h"
#include "Widgets/Views/STableViewBase.h"

// Load, Save and New Saga's overwrite pick share one screen: a saga's rows in a virtualised list on
// the right, the focused row's thumbnail and story on the left. Rows and the list are painted in
// the house style; the list itself is a plain SListView so long sagas stay cheap.

namespace
{
	using FRowPtr = TSharedPtr<FUiSaveRow>;

	constexpr float LeftX = 96.f;
	// The block starts at the shared content top under the H1 (Space.ContentTop, 232: round 2, item
	// 13). Round 1 dropped it toward the middle of the free band; every front-end page now starts
	// its content on one line instead, so moving between them the eye never re-finds the top.
	float ThumbY() { return FDragonUIStyle::Space(EDragonSpace::ContentTop); }
	constexpr float ThumbW = 560.f;
	constexpr float ThumbH = 315.f;
	constexpr float ListX = LeftX + ThumbW + 64.f;
	float ListY() { return ThumbY() + 64.f; }   // the list's header line sits level with the thumbnail's top
	constexpr float RowH = 52.f;              // EDragonSpace::RowH: a load list is read slowly

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	/** A row style with no brushes at all: the row paints itself. */
	const FTableRowStyle& BareRowStyle()
	{
		static FTableRowStyle Style;
		static bool bInit = false;
		if (!bInit)
		{
			bInit = true;
			const FSlateNoResource None;
			Style.SetSelectorFocusedBrush(None).SetActiveHoveredBrush(None).SetActiveBrush(None).SetInactiveHoveredBrush(None)
				.SetInactiveBrush(None).SetEvenRowBackgroundHoveredBrush(None).SetEvenRowBackgroundBrush(None)
				.SetOddRowBackgroundHoveredBrush(None).SetOddRowBackgroundBrush(None).SetActiveHighlightedBrush(None)
				.SetInactiveHighlightedBrush(None).SetDropIndicator_Above(None).SetDropIndicator_Onto(None).SetDropIndicator_Below(None)
				.SetParentRowBackgroundBrush(None).SetParentRowBackgroundHoveredBrush(None);
		}
		return Style;
	}

	/** The list with no background of its own (the engine's default is a flat grey slab): rows paint themselves. */
	const FTableViewStyle& BareListStyle()
	{
		static FTableViewStyle Style = FTableViewStyle().SetBackgroundBrush(FSlateNoResource());
		return Style;
	}

	/** The list: Accept on the focused list activates the selected row (Slate lists only select). */
	class SDragonSlotList : public SListView<FRowPtr>
	{
	public:
		TFunction<void()> OnAccept;

		virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (DragonWidgets::IsAccept(InKeyEvent) && OnAccept)
			{
				OnAccept();
				return FReply::Handled();
			}
			return SListView<FRowPtr>::OnKeyDown(MyGeometry, InKeyEvent);
		}
	};

	/** One painted row: kind (and label), place, when. Hover selects (keyboard+mouse), click activates. */
	class SDragonSlotRow : public STableRow<FRowPtr>
	{
	public:
		SLATE_BEGIN_ARGS(SDragonSlotRow) {}
			SLATE_ARGUMENT(FRowPtr, Item)
			SLATE_EVENT(FSimpleDelegate, OnHovered)
			SLATE_EVENT(FSimpleDelegate, OnClicked)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs, const TSharedRef<STableViewBase>& Owner)
		{
			RowData = InArgs._Item;
			ForceVolatile(true);
			OnHovered = InArgs._OnHovered;
			OnClicked = InArgs._OnClicked;
			STableRow<FRowPtr>::Construct(
				STableRow<FRowPtr>::FArguments()
				.Style(&BareRowStyle())
				.ShowSelection(false)
				.Padding(FMargin(0.f))
				.Content()[SNew(SBox).HeightOverride(RowH)],
				Owner);
		}

		virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			STableRow<FRowPtr>::OnMouseEnter(MyGeometry, MouseEvent);
			if (DragonWidgets::GlyphDevice() == EUiInputDevice::KeyboardMouse) OnHovered.ExecuteIfBound();
		}

		virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			OnHovered.ExecuteIfBound();
			OnClicked.ExecuteIfBound();
			return FReply::Handled();
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			if (!RowData.IsValid()) return LayerId;
			const float W = P.W(), H = P.H();
			const bool bSel = IsSelected();
			const bool bEmpty = RowData->bEmpty;
			if (bSel)
			{
				// The focused row: a faint lift, the ember diamond, a bronze hairline under the whole row
				// (it stopped mid-row before: round 1, item 20).
				P.RectH(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Hairline, 0.9f), FDragonUIStyle::Color(EDragonColor::Hairline, 0.f));
				P.Diamond(12.f, H * 0.5f, 4.f, FDragonUIStyle::Color(EDragonColor::Ember), true);
				P.RectH(28.f, H - 1.f, W - 28.f, 1.f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.6f), FDragonUIStyle::Color(EDragonColor::Bronze, 0.15f));
			}
			else
			{
				P.Line(28.f, H - 0.5f, W, H - 0.5f, FDragonUIStyle::Color(EDragonColor::Hairline));
			}
			P.NextLayer();
			const FLinearColor Main = FDragonUIStyle::Color(bEmpty ? EDragonColor::Faint : bSel ? EDragonColor::Frost : EDragonColor::Mist);
			const FLinearColor Sub = FDragonUIStyle::Color(bEmpty ? EDragonColor::Faint : EDragonColor::Mist);
			const float TY = (H - 22.f) * 0.5f;
			P.PushClip(FSlateRect(28.f, 0.f, W * 0.46f - 12.f, H));
			P.Txt(RowData->KindLine.ToString(), 28.f, TY, bEmpty ? EDragonType::ProseItalic : EDragonType::Body, Main, 0.f, EDragonTextFx::None, bEmpty ? 18.f : 0.f);
			P.PopClip();
			P.PushClip(FSlateRect(W * 0.46f, 0.f, W * 0.78f, H));
			P.Txt(RowData->Place.ToString(), W * 0.46f, TY + 2.f, EDragonType::Small, Sub, 0.f, EDragonTextFx::None);
			P.PopClip();
			P.Txt(RowData->When.ToString(), W - 12.f, TY + 2.f, EDragonType::Small, FDragonUIStyle::Color(bSel ? EDragonColor::Mist : EDragonColor::Faint), 1.f, EDragonTextFx::None);
			return FMath::Max(P.EndLayer(), STableRow<FRowPtr>::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled));
		}

	private:
		FRowPtr RowData;
		FSimpleDelegate OnHovered;
		FSimpleDelegate OnClicked;
	};

	const TCHAR* RomanSaga(int32 Saga) { return Saga == 2 ? TEXT("II") : Saga == 3 ? TEXT("III") : TEXT("I"); }
}

// ------------------------------------------------------------------------------------------------
// Construction
// ------------------------------------------------------------------------------------------------

void SDragonSlots::Construct(const FArguments& InArgs)
{
	ThumbT.Snap(1.f);
	RenameT.Snap(0.f);
	TArray<FText> SagaNames;
	for (int32 i = 1; i <= 3; ++i)
	{
		FFormatNamedArguments A;
		A.Add(TEXT("n"), FText::FromString(RomanSaga(i)));
		SagaNames.Add(FDragonStrings::Format(TEXT("ui.slots.saga"), A));
	}
	TArray<FText> Presets;
	for (int32 i = 1; i <= 8; ++i) Presets.Add(Str(*FString::Printf(TEXT("ui.slots.preset.%d"), i)));

	TSharedPtr<SDragonSlotList> ListView;
	SetScreenContent(
		SNew(SOverlay)
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(FMargin(LeftX, 88.f, 0.f, 0.f))
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SDragonText).Text_Lambda([this]() { return HeaderTitle(); }).Type(EDragonType::H1).Color(EDragonColor::Frost).bRise(true)
			]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Left).Padding(FMargin(0.f, 10.f, 0.f, 0.f))
			[
				SAssignNew(HeaderRule, SDragonRule).Width(DragonWidgets::HeaderRuleWidth(HeaderTitle())).bHairline(true).bCentredKnot(false).Delay(0.12f)
			]
		]
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(FMargin(0.f, 104.f, 96.f, 0.f))
		[
			SAssignNew(SagaTabs, SDragonTabBar)
			.Tabs(SagaNames)
			.Active_Lambda([this]() { return Saga - 1; })
			.bSmall(true)
			.Visibility_Lambda([this]() { return Mode == EDragonSlotsMode::Load ? EVisibility::Visible : EVisibility::Collapsed; })
			.OnTabClicked_Lambda([this](int32 Index) { SetSaga(Index + 1); })
		]
		+ SOverlay::Slot().HAlign(HAlign_Fill).VAlign(VAlign_Fill).Padding(FMargin(ListX, ListY(), 96.f, 170.f))
		[
			SNew(SOverlay)
			+ SOverlay::Slot()
			[
				SAssignNew(ListView, SDragonSlotList)
				.ListViewStyle(&BareListStyle())
				.ListItemsSource(&Rows)
				.SelectionMode(ESelectionMode::Single)
				.ScrollbarVisibility(EVisibility::Collapsed)
				.OnGenerateRow(this, &SDragonSlots::MakeRow)
				.OnSelectionChanged_Lambda([this](FRowPtr Row, ESelectInfo::Type Info)
				{
					if (Row.IsValid()) SelectRow(Row, Info != ESelectInfo::Direct);
				})
			]
			+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Center)
			[
				SNew(SDragonText)
				.Text(Str(TEXT("ui.slots.empty_saga")))
				.Type(EDragonType::ProseItalic)
				.Color(EDragonColor::Mist)
				.Visibility_Lambda([this]() { return Rows.Num() == 0 ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
			]
		]
		// The rename panel, over a dim, centred.
		+ SOverlay::Slot()
		[
			SNew(SImage)
			.Image(FDragonUIStyle::White())
			.ColorAndOpacity_Lambda([this]() { return FSlateColor(FDragonUIStyle::Color(EDragonColor::Night, 0.55f * RenameT.Value())); })
			.Visibility_Lambda([this]() { return bRenaming ? EVisibility::Visible : EVisibility::Collapsed; })
		]
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Center)
		[
			SAssignNew(RenamePanel, SBox)
			.WidthOverride(640.f)
			.Visibility_Lambda([this]() { return bRenaming ? EVisibility::Visible : EVisibility::Collapsed; })
			.RenderTransform_Lambda([this]()
			{
				const float S = FDragonUIStyle::IsReducedMotion() ? 1.f : FMath::Lerp(0.98f, 1.f, RenameT.Value());
				return TOptional<FSlateRenderTransform>(FSlateRenderTransform(FScale2f(S)));
			})
			.RenderTransformPivot(FVector2D(0.5, 0.5))
			[
				SNew(SDragonPanel)
				.Title(Str(TEXT("ui.slots.rename.title")))
				.Alpha_Lambda([this]() { return RenameT.Value(); })
				[
					SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight().Padding(FMargin(0.f, 8.f, 0.f, 6.f))
					[
						SAssignNew(RenameField, SDragonTextField)
						.Hint(Str(TEXT("ui.slots.rename.hint")))
						.MaxLength(24)
						.Width(560.f)
						.Presets(Presets)
						// The field reports every change (a preset, a focus move): the name is only
						// kept by Enter (OnPreviewKeyDown) or the Keep button.
					]
					+ SVerticalBox::Slot().AutoHeight().Padding(FMargin(0.f, 6.f, 0.f, 18.f))
					[
						SNew(SDragonText).Text(Str(TEXT("ui.slots.rename.help"))).Type(EDragonType::Small).Color(EDragonColor::Faint).AutoWrap(true)
					]
					+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Right)
					[
						SNew(SHorizontalBox)
						+ SHorizontalBox::Slot().AutoWidth().Padding(FMargin(0.f, 0.f, 14.f, 0.f))
						[
							SNew(SDragonButton).Text(Str(TEXT("ui.slots.rename.cancel"))).Style(EDragonButtonStyle::Primary).MinWidth(160.f)
							.OnClicked_Lambda([this]() { CloseRename(); })
						]
						+ SHorizontalBox::Slot().AutoWidth()
						[
							SNew(SDragonButton).Text(Str(TEXT("ui.slots.rename.keep"))).Style(EDragonButtonStyle::Primary).MinWidth(200.f)
							.OnClicked_Lambda([this]() { if (RenameField.IsValid()) CommitRename(RenameField->GetText()); })
						]
					]
				]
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
					if (!HandleBack())
					{
						if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
					}
				}
				else
				{
					HandleMenuAction(Action);
				}
			})
		]);

	ListView->OnAccept = [this]() { Activate(Focused); };
	List = ListView;
}

TSharedRef<ITableRow> SDragonSlots::MakeRow(TSharedPtr<FUiSaveRow> Row, const TSharedRef<STableViewBase>& Owner)
{
	TWeakPtr<SDragonSlots> Weak = SharedThis(this);
	return SNew(SDragonSlotRow, Owner)
		.Item(Row)
		.OnHovered_Lambda([Weak, Row]()
		{
			TSharedPtr<SDragonSlots> Self = Weak.Pin();
			if (!Self.IsValid() || Self->bRenaming || !Self->List.IsValid()) return;
			if (Self->Focused != Row) Self->List->SetSelection(Row, ESelectInfo::OnMouseClick);
			// The list holds the keyboard focus, so pad and mouse keep agreeing on the row.
			if (FSlateApplication::IsInitialized() && !DragonWidgets::HasUserFocus(*Self->List)) FSlateApplication::Get().SetUserFocus(0, Self->List, EFocusCause::Mouse);
		})
		.OnClicked_Lambda([Weak, Row]()
		{
			if (TSharedPtr<SDragonSlots> Self = Weak.Pin())
			{
				if (!Self->bRenaming) Self->Activate(Row);
			}
		});
}

// ------------------------------------------------------------------------------------------------
// Data
// ------------------------------------------------------------------------------------------------

void SDragonSlots::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	Mode = Args.SlotsMode;
	if (HeaderRule.IsValid()) HeaderRule->SetWidth(DragonWidgets::HeaderRuleWidth(HeaderTitle()));
	int32 Want = Args.Saga;
	if (Mode == EDragonSlotsMode::Save)
	{
		// Saving always goes into the saga being played.
		if (const UDragonGameInstance* GI = UDragonGameInstance::Get(GetUI())) Want = GI->GetActiveSaga();
	}
	if (Want <= 0) Want = FDragonUIData::MostRecentSaga();
	Saga = FMath::Clamp(Want, 1, 3);
	Refresh();
}

void SDragonSlots::SetSaga(int32 InSaga)
{
	InSaga = ((InSaga - 1 + 3) % 3) + 1;
	if (InSaga == Saga) return;
	Saga = InSaga;
	DragonWidgets::Sound(EUiSfx::Tab);
	Focused.Reset();
	Refresh();
}

void SDragonSlots::Refresh()
{
	const FString Keep = Focused.IsValid() ? Focused->Slot : FString();
	const int32 KeepSaga = Focused.IsValid() ? Focused->Header.Saga : 0;
	Rows.Reset();
	if (Mode == EDragonSlotsMode::NewSaga)
	{
		// One row per saga: which journey would be given up.
		for (int32 n = 1; n <= 3; ++n)
		{
			const FUiSagaSummary S = FDragonUIData::SagaSummary(n);
			FRowPtr R = MakeShared<FUiSaveRow>();
			R->Header.Saga = n;
			R->Slot = S.LatestSlot;
			R->bEmpty = !S.bExists;
			FFormatNamedArguments A;
			A.Add(TEXT("n"), FText::FromString(RomanSaga(n)));
			R->KindLine = FDragonStrings::Format(TEXT("ui.slots.saga"), A);
			R->Place = S.bExists ? S.ChapterLine : Str(TEXT("ui.slots.saga_empty"));
			R->When = S.bExists ? S.Meta : FText::GetEmpty();
			if (S.bExists)
			{
				// The saga's newest header carries its thumbnail.
				TArray<FUiSaveRow> Latest;
				FDragonUIData::ListSlots(n, EDragonSlotsMode::Load, Latest);
				if (Latest.Num() > 0) R->Header = Latest[0].Header;
				R->Header.Saga = n;
			}
			Rows.Add(R);
		}
	}
	else
	{
		TArray<FUiSaveRow> Data;
		FDragonUIData::ListSlots(Saga, Mode, Data);
		for (FUiSaveRow& D : Data) Rows.Add(MakeShared<FUiSaveRow>(MoveTemp(D)));
	}
	Summary = FDragonUIData::SagaSummary(Mode == EDragonSlotsMode::NewSaga ? FDragonUIData::MostRecentSaga() : Saga);
	if (List.IsValid()) List->RequestListRefresh();

	// Keep the same row focused across a refresh (a rename, a save landing); else the first.
	FRowPtr Select;
	for (const FRowPtr& R : Rows)
	{
		if (Mode == EDragonSlotsMode::NewSaga ? R->Header.Saga == KeepSaga : (!Keep.IsEmpty() && R->Slot == Keep)) { Select = R; break; }
	}
	if (!Select.IsValid() && Rows.Num() > 0) Select = Rows[0];
	Focused.Reset();
	if (Select.IsValid() && List.IsValid())
	{
		List->SetSelection(Select, ESelectInfo::Direct);
		List->RequestScrollIntoView(Select);
	}
	SelectRow(Select, false);
}

void SDragonSlots::SelectIndex(int32 Index)
{
	if (!Rows.IsValidIndex(Index) || !List.IsValid()) return;
	List->SetSelection(Rows[Index], ESelectInfo::Direct);
	List->RequestScrollIntoView(Rows[Index]);
	SelectRow(Rows[Index], false);
	// A held thumbnail for the gallery: no crossfade in the frame.
	ThumbT.Snap(1.f);
}

FString SDragonSlots::ThumbKey(const FUiSaveRow& Row)
{
	return FString::Printf(TEXT("%s_%lld"), *Row.Slot, Row.Header.RealDate.GetTicks());
}

void SDragonSlots::SelectRow(TSharedPtr<FUiSaveRow> Row, bool bFromUser)
{
	if (Row == Focused) return;
	PrevRow = Focused;
	PrevThumbKey = PrevRow.IsValid() ? ThumbKey(*PrevRow) : FString();
	Focused = Row;
	OnRowFocused(Row);
	if (bFromUser) DragonWidgets::Sound(EUiSfx::Focus);
}

void SDragonSlots::OnRowFocused(TSharedPtr<FUiSaveRow> Row)
{
	// The thumbnail crossfades from the previous row's (200 ms, a fade: kept under Reduce Motion).
	ThumbT.Snap(0.f);
	ThumbT.Play(FDragonUIStyle::Motion(EDragonMotion::Small), false);
}

FText SDragonSlots::HeaderTitle() const
{
	switch (Mode)
	{
	case EDragonSlotsMode::Save: return Str(TEXT("ui.slots.title.save"));
	case EDragonSlotsMode::NewSaga: return Str(TEXT("ui.slots.title.newsaga"));
	default: return Str(TEXT("ui.slots.title.load"));
	}
}

// ------------------------------------------------------------------------------------------------
// Actions
// ------------------------------------------------------------------------------------------------

void SDragonSlots::Activate(TSharedPtr<FUiSaveRow> Row)
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI || !Row.IsValid()) return;
	TWeakPtr<SDragonSlots> Weak = SharedThis(this);

	if (Mode == EDragonSlotsMode::NewSaga)
	{
		const int32 N = Row->Header.Saga;
		if (Row->bEmpty)
		{
			ChooseSaga(N);
			return;
		}
		// Giving up a whole saga is the most destructive thing on any screen: hold to confirm.
		FDragonModalSpec M;
		M.Id = TEXT("slots_overwrite_saga");
		FFormatNamedArguments A;
		A.Add(TEXT("saga"), Row->KindLine);
		A.Add(TEXT("chapter"), Row->Place);
		M.Title = FDragonStrings::Format(TEXT("ui.slots.giveup.title"), A);
		M.Body = FDragonStrings::Format(TEXT("ui.slots.giveup.body"), A);
		FDragonModalOption Keep; Keep.Label = Str(TEXT("ui.slots.keep")); Keep.bDefault = true;
		FDragonModalOption Give; Give.Label = Str(TEXT("ui.slots.giveup.confirm")); Give.bHoldToConfirm = true;
		M.Options = { Keep, Give };
		M.OnChoice = [Weak, N](int32 Choice, bool) { if (Choice == 1) if (TSharedPtr<SDragonSlots> S = Weak.Pin()) S->ChooseSaga(N); };
		UI->ShowModal(M);
		return;
	}

	if (Mode == EDragonSlotsMode::Save)
	{
		if (Row->bEmpty)
		{
			DoSave(Row, FString());
			return;
		}
		AskOverwrite(Row, Row->Header.Label);
		return;
	}

	// Load.
	if (Row->bEmpty || Row->Slot.IsEmpty())
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	if (ScreenArgs.bFromFrontEnd)
	{
		DragonWidgets::Sound(EUiSfx::Accept);
		FDragonUIFlow::LoadSlot(*UI, Row->Slot);
		return;
	}
	// In the middle of a saga, loading throws away the flight since the last save: ask.
	FDragonModalSpec M;
	M.Id = TEXT("slots_load");
	M.Title = Str(TEXT("ui.slots.load.title"));
	const FText Last = FDragonUIFlow::LastSavedLine(UI);
	M.Body = Last.IsEmpty() ? Str(TEXT("ui.slots.load.body")) : FText::Format(FText::FromString(TEXT("{0} {1}")), Last, Str(TEXT("ui.slots.load.body")));
	FDragonModalOption Stay; Stay.Label = Str(TEXT("ui.slots.stay")); Stay.bDefault = true;
	FDragonModalOption Load; Load.Label = Str(TEXT("ui.slots.load.confirm"));
	M.Options = { Stay, Load };
	const FString Slot = Row->Slot;
	TWeakObjectPtr<UDragonUISubsystem> WeakUI = UI;
	M.OnChoice = [WeakUI, Slot](int32 Choice, bool) { if (Choice == 1 && WeakUI.IsValid()) FDragonUIFlow::LoadSlot(*WeakUI.Get(), Slot); };
	UI->ShowModal(M);
}

void SDragonSlots::AskOverwrite(TSharedPtr<FUiSaveRow> Row, const FString& Label)
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI || !Row.IsValid()) return;
	TWeakPtr<SDragonSlots> Weak = SharedThis(this);
	FDragonModalSpec M;
	M.Id = TEXT("slots_overwrite");
	FFormatNamedArguments A;
	A.Add(TEXT("slot"), Row->KindLine);
	A.Add(TEXT("when"), Row->When);
	M.Title = Str(TEXT("ui.slots.overwrite.title"));
	M.Body = FDragonStrings::Format(TEXT("ui.slots.overwrite.body"), A);
	FDragonModalOption Keep; Keep.Label = Str(TEXT("ui.slots.keep")); Keep.bDefault = true;
	FDragonModalOption Over; Over.Label = Str(TEXT("ui.slots.overwrite.confirm"));
	M.Options = { Keep, Over };
	M.OnChoice = [Weak, Row, Label](int32 Choice, bool) { if (Choice == 1) if (TSharedPtr<SDragonSlots> S = Weak.Pin()) S->DoSave(Row, Label); };
	UI->ShowModal(M);
}

bool SDragonSlots::RefuseReadOnly()
{
	if (FDragonUIFlow::AreSlotsWritable(GetUI())) return false;
	UE_LOG(LogDragon, Log, TEXT("[UI] slots: rename/delete refused (-NoSave, a replayed dump, an unattended run or -UiFake)"));
	DragonWidgets::Sound(EUiSfx::Deny);
	if (UDragonUISubsystem* UI = GetUI())
	{
		FDragonModalSpec M;
		M.Id = TEXT("slots_readonly");
		M.Title = Str(TEXT("ui.slots.save_blocked.title"));
		M.Body = Str(TEXT("ui.slots.readonly"));
		FDragonModalOption Ok; Ok.Label = Str(TEXT("ui.fe.ok")); Ok.bDefault = true;
		M.Options = { Ok };
		UI->ShowModal(M);
	}
	return true;
}

void SDragonSlots::DoSave(TSharedPtr<FUiSaveRow> Row, const FString& Label)
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI || !Row.IsValid()) return;
	FText Why;
	if (!FDragonUIFlow::SaveManual(*UI, Row->Header.Index, Label, &Why))
	{
		FDragonModalSpec M;
		M.Id = TEXT("slots_save_blocked");
		M.Title = Str(TEXT("ui.slots.save_blocked.title"));
		M.Body = Why;
		FDragonModalOption Ok; Ok.Label = Str(TEXT("ui.fe.ok")); Ok.bDefault = true;
		M.Options = { Ok };
		UI->ShowModal(M);
		return;
	}
	// The write lands a moment later (async); Tick refreshes the rows when it has.
	bWasSaving = true;
}

void SDragonSlots::ChooseSaga(int32 InSaga)
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI) return;
	TSharedPtr<SDragonNewSaga> NewSaga;
	for (int32 i = UI->GetStack().Num() - 1; i >= 0; --i)
	{
		const FDragonScreenEntry& E = UI->GetStack()[i];
		if (E.Screen == EDragonScreen::NewSaga && E.Widget.IsValid())
		{
			NewSaga = StaticCastSharedPtr<SDragonNewSaga>(E.Widget);
			break;
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[UI] slots: saga %d chosen for a new saga"), InSaga);
	// Close this screen first: New Saga's Begin runs the veil, whose ResetTo must find a clean stack.
	UI->Pop();
	if (NewSaga.IsValid()) NewSaga->OnSagaChosen(InSaga);
}

void SDragonSlots::AskDelete(TSharedPtr<FUiSaveRow> Row)
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI || !Row.IsValid() || Row->bEmpty || Row->Slot.IsEmpty() || Mode != EDragonSlotsMode::Load)
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	if (RefuseReadOnly()) return;
	FDragonModalSpec M;
	M.Id = TEXT("slots_delete");
	FFormatNamedArguments A;
	A.Add(TEXT("slot"), Row->KindLine);
	A.Add(TEXT("place"), Row->Place);
	A.Add(TEXT("when"), Row->When);
	M.Title = Str(TEXT("ui.slots.delete.title"));
	M.Body = FDragonStrings::Format(TEXT("ui.slots.delete.body"), A);
	FDragonModalOption Keep; Keep.Label = Str(TEXT("ui.slots.keep")); Keep.bDefault = true;
	FDragonModalOption Del; Del.Label = Str(TEXT("ui.slots.delete.confirm")); Del.bHoldToConfirm = true;
	M.Options = { Keep, Del };
	TWeakPtr<SDragonSlots> Weak = SharedThis(this);
	const FString Slot = Row->Slot;
	M.OnChoice = [Weak, Slot](int32 Choice, bool)
	{
		if (Choice != 1) return;
		TSharedPtr<SDragonSlots> S = Weak.Pin();
		if (!S.IsValid() || !FDragonUIFlow::AreSlotsWritable(S->GetUI())) return;
		if (UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(S->GetUI()))
		{
			const bool bOk = Saves->DeleteSlot(Slot);
			UE_LOG(LogDragon, Log, TEXT("[UI] slots: delete %s %s"), *Slot, bOk ? TEXT("done") : TEXT("FAILED"));
		}
		S->Focused.Reset();
		S->Refresh();
	};
	UI->ShowModal(M);
}

void SDragonSlots::AskRename(TSharedPtr<FUiSaveRow> Row)
{
	if (!Row.IsValid()) return;
	// Load: only the player's own (manual) saves carry a name. Save: any manual slot, empty or not.
	const bool bManual = Row->Header.Kind == EDragonSaveKind::Manual;
	if (!bManual || Mode == EDragonSlotsMode::NewSaga || (Mode == EDragonSlotsMode::Load && Row->bEmpty))
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	// Load mode rewrites the file: not where saves must stay as they are.
	if (Mode == EDragonSlotsMode::Load && RefuseReadOnly()) return;
	Renaming = Row;
	bRenaming = true;
	RenameT.Snap(0.f);
	RenameT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Sound(EUiSfx::Accept);
	if (RenameField.IsValid() && FSlateApplication::IsInitialized()) FSlateApplication::Get().SetUserFocus(0, RenameField, EFocusCause::SetDirectly);
}

void SDragonSlots::CommitRename(const FText& Text)
{
	if (!bRenaming || !Renaming.IsValid()) return;
	const FString Label = Text.ToString().TrimStartAndEnd().Left(24);
	TSharedPtr<FUiSaveRow> Row = Renaming;
	CloseRename();
	if (Mode == EDragonSlotsMode::Save)
	{
		// Y on a filled slot is a save over it, named: the same question A asks first.
		if (Row->bEmpty) DoSave(Row, Label);
		else AskOverwrite(Row, Label);
		return;
	}
	if (RefuseReadOnly())
	{
		Refresh();
		return;
	}
	// Load mode: rewrite the existing save with its new name (headers live inside the save file).
	UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(GetUI());
	UDragonSaveGame* Save = Saves ? Saves->LoadSlot(Row->Slot) : nullptr;
	if (Save)
	{
		Save->Header.Label = Label;
		const bool bOk = Saves->WriteSync(Save, Row->Slot);
		UE_LOG(LogDragon, Log, TEXT("[UI] slots: renamed %s to \"%s\" %s"), *Row->Slot, *Label, bOk ? TEXT("") : TEXT("(FAILED)"));
		DragonWidgets::Sound(bOk ? EUiSfx::Saved : EUiSfx::Deny);
	}
	Refresh();
}

void SDragonSlots::CloseRename()
{
	if (!bRenaming) return;
	bRenaming = false;
	Renaming.Reset();
	if (List.IsValid() && FSlateApplication::IsInitialized()) FSlateApplication::Get().SetUserFocus(0, List, EFocusCause::SetDirectly);
}

// ------------------------------------------------------------------------------------------------
// Screen
// ------------------------------------------------------------------------------------------------

EDragonScreenPause SDragonSlots::GetPausePolicy() const
{
	return EDragonScreenPause::Inherit;
}

bool SDragonSlots::WantsBlur() const
{
	// Blurred from the hub and the front end alike: the sharp flyover read through the list's glass
	// (round 1, item 10).
	return true;
}

TSharedPtr<SWidget> SDragonSlots::GetInitialFocus() const
{
	if (bRenaming && RenameField.IsValid()) return RenameField;
	if (List.IsValid()) return List;
	return ConstCastSharedRef<SDragonSlots>(SharedThis(this));
}

FReply SDragonSlots::OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	const FKey Key = InKeyEvent.GetKey();
	// Only while the field itself has focus: Enter on the Cancel button must still cancel.
	const bool bConfirm = Key == EKeys::Enter || (Key.IsGamepadKey() && DragonWidgets::IsAccept(InKeyEvent));
	if (bRenaming && bConfirm && FDragonNavConfig::IsTextFieldFocused() && RenameField.IsValid())
	{
		CommitRename(RenameField->GetText());
		return FReply::Handled();
	}
	return SDragonScreen::OnPreviewKeyDown(MyGeometry, InKeyEvent);
}

bool SDragonSlots::HandleBack()
{
	if (bRenaming)
	{
		DragonWidgets::Sound(EUiSfx::Back);
		CloseRename();
		return true;
	}
	return false;
}

bool SDragonSlots::HandleMenuAction(EDragonAction Action)
{
	if (bRenaming)
	{
		switch (Action)
		{
		case EDragonAction::MenuSecondary:
			// On a pad there is no typing: X cycles the suggested names into the field.
			// (A typed "x" is text: on the keyboard the field must not be holding focus.)
			if ((DragonWidgets::GlyphDevice() == EUiInputDevice::Gamepad || !FDragonNavConfig::IsTextFieldFocused()) && RenameField.IsValid()) RenameField->CyclePreset();
			return true;
		case EDragonAction::MenuAccept:
			// Enter in the field commits through OnCommitted; Space there is a space, not Accept.
			if (!FDragonNavConfig::IsTextFieldFocused() && RenameField.IsValid()) CommitRename(RenameField->GetText());
			return true;
		default:
			return true;
		}
	}
	switch (Action)
	{
	case EDragonAction::MenuTabPrev:
		if (Mode != EDragonSlotsMode::Load) return false;
		SetSaga(Saga - 1);
		return true;
	case EDragonAction::MenuTabNext:
		if (Mode != EDragonSlotsMode::Load) return false;
		SetSaga(Saga + 1);
		return true;
	case EDragonAction::MenuSecondary:
		AskDelete(Focused);
		return true;
	case EDragonAction::MenuTertiary:
		AskRename(Focused);
		return true;
	case EDragonAction::MenuAccept:
		Activate(Focused);
		return true;
	default:
		return false;
	}
}

void SDragonSlots::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	auto Add = [&Out](EDragonAction A, const TCHAR* Key, bool bEnabled = true, bool bHold = false)
	{
		FDragonActionBarItem I;
		I.Action = (uint8)A;
		I.Label = FDragonStrings::Get(FName(Key));
		I.bEnabled = bEnabled;
		I.bHold = bHold;
		Out.Add(I);
	};
	if (bRenaming)
	{
		Add(EDragonAction::MenuAccept, TEXT("ui.slots.rename.keep"));
		if (DragonWidgets::GlyphDevice() == EUiInputDevice::Gamepad) Add(EDragonAction::MenuSecondary, TEXT("ui.slots.bar.suggest"));
		Add(EDragonAction::MenuBack, TEXT("ui.slots.rename.cancel"));
		return;
	}
	const bool bRow = Focused.IsValid();
	const bool bFull = bRow && !Focused->bEmpty;
	const bool bManual = bRow && Focused->Header.Kind == EDragonSaveKind::Manual;
	switch (Mode)
	{
	case EDragonSlotsMode::Save:
		Add(EDragonAction::MenuAccept, TEXT("ui.slots.bar.save"), bRow);
		Add(EDragonAction::MenuTertiary, TEXT("ui.slots.bar.save_named"), bRow);
		break;
	case EDragonSlotsMode::NewSaga:
		Add(EDragonAction::MenuAccept, TEXT("ui.slots.bar.choose"), bRow);
		break;
	default:
		Add(EDragonAction::MenuAccept, TEXT("ui.slots.bar.load"), bFull);
		Add(EDragonAction::MenuSecondary, TEXT("ui.slots.bar.delete"), bFull);
		if (bManual) Add(EDragonAction::MenuTertiary, TEXT("ui.slots.bar.rename"), bFull);
		break;
	}
	Add(EDragonAction::MenuBack, TEXT("ui.fe.bar.back"));
}

void SDragonSlots::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (List.IsValid()) Out.Add(List.ToSharedRef());
}

void SDragonSlots::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (bWasSaving)
	{
		const UDragonSaveSubsystem* Saves = UDragonSaveSubsystem::Get(GetUI());
		if (!Saves || !Saves->ShouldShowSavingKnot())
		{
			bWasSaving = false;
			Refresh();
		}
	}
}

int32 SDragonSlots::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const FLinearColor Clear = FDragonUIStyle::Color(EDragonColor::Night, 0.f);
	P.PushAlpha(1.f);   // presence comes from the base (render opacity on the whole screen)

	// Over the flyover (front end) the screen brings its own dark; over the hub the root's scrim
	// and blur already do.
	if (ScreenArgs.bFromFrontEnd)
	{
		P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Night, 0.45f));
		P.RectV(0.f, 0.f, W, 260.f, FDragonUIStyle::Color(EDragonColor::Night, 0.35f), Clear);
	}
	P.RectV(0.f, H - 160.f, W, 160.f, Clear, FDragonUIStyle::Color(EDragonColor::Night, 0.45f));
	P.NextLayer();

	const float TY0 = ThumbY(), LY0 = ListY();

	// --- the right column's head line: the saga at a glance, and a hairline over the list --------
	const float ListW = W - ListX - 96.f;
	FString Head = Summary.bExists ? Summary.ChapterLine.ToString() : FString();
	if (Summary.bExists && !Summary.Place.IsEmpty()) Head += FString(TEXT("  ·  ")) + Summary.Place.ToString();
	if (Mode == EDragonSlotsMode::NewSaga) Head = Str(TEXT("ui.slots.newsaga.head")).ToString();
	P.Txt(Head, ListX + 28.f, LY0 - 54.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::None);
	P.Line(ListX, LY0 - 16.f, ListX + ListW, LY0 - 16.f, FDragonUIStyle::Color(EDragonColor::BronzeDim));
	P.Diamond(ListX, LY0 - 16.f, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze), true);

	// --- the thumbnail: the previous row's fading out under the focused one's --------------------
	const float T = ThumbT.Value();
	P.Rect(LeftX, TY0, ThumbW, ThumbH, FDragonUIStyle::Color(EDragonColor::Night, 0.9f));
	P.NextLayer();
	UDragonUIAssets* Assets = UDragonUIAssets::Get(GetUI());
	auto DrawThumb = [&](const TSharedPtr<FUiSaveRow>& Row, float Alpha)
	{
		if (!Row.IsValid() || Alpha <= 0.f) return;
		const FSlateBrush* Brush = (Assets && Row->Header.ThumbnailJpeg.Num() > 0) ? Assets->ThumbnailBrush(ThumbKey(*Row), Row->Header.ThumbnailJpeg) : nullptr;
		if (Brush && Brush->GetResourceObject())
		{
			P.ImgBrush(Brush, LeftX, TY0, ThumbW, ThumbH, FLinearColor(1.f, 1.f, 1.f, Alpha));
		}
		else
		{
			// No picture (an empty slot, a save from before thumbnails): the knot, quietly.
			P.Knot(LeftX + ThumbW * 0.5f, TY0 + ThumbH * 0.5f, 56.f, FDragonUIStyle::Color(EDragonColor::BronzeDim, Alpha));
		}
	};
	DrawThumb(PrevRow, 1.f - T);
	P.NextLayer();
	DrawThumb(Focused, T);
	P.NextLayer();
	// No ring-chain corners round the picture: they belong to hero surfaces only (round 1, item 4).
	P.Line(LeftX, TY0, LeftX + ThumbW, TY0, FDragonUIStyle::Color(EDragonColor::Bronze, 0.35f));
	P.Line(LeftX, TY0 + ThumbH, LeftX + ThumbW, TY0 + ThumbH, FDragonUIStyle::Color(EDragonColor::BronzeDim));

	// --- the focused save, in words --------------------------------------------------------------
	if (Focused.IsValid() && !Focused->bEmpty)
	{
		const FDragonSaveHeader& Hd = Focused->Header;
		float Y = TY0 + ThumbH + 26.f;
		FFormatNamedArguments A;
		A.Add(TEXT("n"), FText::FromString(RomanSaga(Hd.Saga > 0 ? Hd.Saga : Saga)));
		P.Txt(FDragonStrings::Format(TEXT("ui.slots.saga"), A).ToString(), LeftX, Y, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Bronze), 0.f, EDragonTextFx::None);
		Y += 26.f;
		// Story titles in a header are already resolved text; a raw "@key" never reaches the screen.
		const FString Chapter = (!Hd.ChapterTitle.IsEmpty() && !Hd.ChapterTitle.StartsWith(TEXT("@"))) ? Hd.ChapterTitle : Summary.ChapterLine.ToString();
		P.PushClip(FSlateRect(LeftX, Y - 4.f, LeftX + ThumbW, Y + 40.f));
		P.Txt(Chapter, LeftX, Y, EDragonType::H3, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::None);
		P.PopClip();
		Y += 36.f;
		const FString Line1 = FString::Printf(TEXT("%s  ·  %s"), *FDragonUIFormat::Day(Hd.Day).ToString(), *FDragonUIFormat::Playtime(Hd.PlaytimeSeconds).ToString());
		P.Txt(Line1, LeftX, Y, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::None);
		Y += 24.f;
		FString Line2 = Summary.Difficulty.ToString();
		if (Hd.CompletionPct > 0.f) Line2 += FString::Printf(TEXT("%s%d %%"), Line2.IsEmpty() ? TEXT("") : TEXT("  ·  "), FMath::RoundToInt(Hd.CompletionPct));
		P.Txt(Line2, LeftX, Y, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::None);
		if (!Hd.Label.IsEmpty())
		{
			Y += 30.f;
			P.Txt(FString::Printf(TEXT("“%s”"), *Hd.Label), LeftX, Y, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::None);
		}
	}
	P.PopAlpha();
	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
