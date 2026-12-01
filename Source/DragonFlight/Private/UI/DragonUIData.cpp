#include "UI/DragonUIData.h"
#include "DragonFlight.h"
#include "DragonAtlasSubsystem.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonIds.h"
#include "DragonReport.h"
#include "DragonSaveGame.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonStoryModel.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include <string>

// Front-end and hub data (IMPL_M1C §2.3, §8). Screens call these when they open, never while
// painting: a slot list reads save headers from disk. Under -UiFake the rows come from
// FDragonUIFake but go through the same formatting here, so the gallery shows exactly what a
// player with those saves would see.

namespace
{
	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	/** The game's instance without a world context: screens and the loading screen have none. */
	UGameInstance* FindGI(const UObject* WorldContext = nullptr)
	{
		const UWorld* World = (WorldContext && GEngine) ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
		if (World && World->GetGameInstance()) return World->GetGameInstance();
		if (GEngine && GEngine->GameViewport && GEngine->GameViewport->GetGameInstance()) return GEngine->GameViewport->GetGameInstance();
		if (GEngine)
		{
			for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			{
				if (Ctx.OwningGameInstance && (Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE)) return Ctx.OwningGameInstance;
			}
		}
		return nullptr;
	}

	UDragonSaveSubsystem* Saves()
	{
		UGameInstance* GI = FindGI();
		return GI ? GI->GetSubsystem<UDragonSaveSubsystem>() : nullptr;
	}

	UDragonStoryDirector* Story()
	{
		UGameInstance* GI = FindGI();
		UDragonStoryDirector* SD = GI ? GI->GetSubsystem<UDragonStoryDirector>() : nullptr;
		// The chapter list needs story.json; load it on demand, except in unattended runs, which
		// must not touch the story at all (UDragonGameInstance::IsUnattendedRun).
		if (SD && !SD->IsLoaded() && !UDragonGameInstance::IsUnattendedRun()) SD->LoadAll();
		return SD;
	}

	TArray<FDragonSaveHeader> SagaHeaders(int32 Saga)
	{
		const UDragonSaveSubsystem* S = Saves();
		return S ? S->ListSaga(Saga) : TArray<FDragonSaveHeader>();
	}

	FString SlotOf(const FDragonSaveHeader& H)
	{
		static const DragonCore::Save::SlotKind Kinds[] = { DragonCore::Save::SlotKind::Auto, DragonCore::Save::SlotKind::Rest, DragonCore::Save::SlotKind::Manual };
		return DragonBridge::ToF(DragonCore::Save::SlotName(H.Saga, Kinds[FMath::Clamp((int32)H.Kind, 0, 2)], H.Index));
	}

	FText PlaceText(FName RegionId)
	{
		if (RegionId.IsNone()) return Str(TEXT("ui.data.open_sea"));
		const FText T = FDragonIds::Display(RegionId);
		return T.IsEmpty() ? Str(TEXT("ui.data.open_sea")) : T;
	}

	/** The chapter's number from the story table (the header stores only its id and title). */
	int32 ChapterNumber(FName ChapterId)
	{
		const UDragonStoryDirector* SD = Story();
		if (!SD || ChapterId.IsNone()) return -1;
		const DragonCore::Chapter* C = SD->GetData().FindChapter(DragonBridge::ToStd(ChapterId));
		return C ? C->Number : -1;
	}

	FText ChapterLine(FName ChapterId, const FString& Title)
	{
		if (ChapterId.IsNone() && Title.IsEmpty()) return FText::GetEmpty();
		const int32 N = ChapterNumber(ChapterId);
		FFormatNamedArguments A;
		A.Add(TEXT("title"), FText::FromString(Title));
		if (N == 0) return FDragonStrings::Format(TEXT("ui.data.prologue_line"), A);
		if (N < 0) return FText::FromString(Title);
		A.Add(TEXT("numeral"), FDragonUIFormat::Roman(N));
		return FDragonStrings::Format(TEXT("ui.data.chapter_line"), A);
	}

	FText DifficultyText(const FString& Id)
	{
		const FString L = Id.ToLower();
		if (L == TEXT("gentle")) return Str(TEXT("ui.data.diff.gentle"));
		if (L == TEXT("relentless")) return Str(TEXT("ui.data.diff.relentless"));
		if (L == TEXT("custom")) return Str(TEXT("ui.data.diff.custom"));
		return Str(TEXT("ui.data.diff.watchful"));     // "watchful", and M1A's "normal"
	}

	/** Kind line, place and age of a row (SYS_UI §3.5): the newest row says Latest whatever its ring. */
	void FormatRow(FUiSaveRow& R)
	{
		const FDragonSaveHeader& H = R.Header;
		if (R.bEmpty)
		{
			R.KindLine = Str(TEXT("ui.data.empty"));
			return;
		}
		R.Place = PlaceText(H.RegionId);
		R.When = FDragonUIFormat::Ago(H.RealDate);
		if (R.bLatest)
		{
			R.KindLine = Str(TEXT("ui.data.latest"));
			return;
		}
		FFormatNamedArguments A;
		switch (H.Kind)
		{
		case EDragonSaveKind::Rest:
			if (H.RegionId.IsNone()) { R.KindLine = Str(TEXT("ui.data.rest_plain")); break; }
			A.Add(TEXT("place"), R.Place);
			R.KindLine = FDragonStrings::Format(TEXT("ui.data.rest"), A);
			break;
		case EDragonSaveKind::Manual:
			if (H.Label.IsEmpty()) { R.KindLine = Str(TEXT("ui.data.manual")); break; }
			A.Add(TEXT("label"), FText::FromString(H.Label));
			R.KindLine = FDragonStrings::Format(TEXT("ui.data.manual_label"), A);
			break;
		case EDragonSaveKind::Auto:
		default:
			R.KindLine = Str(TEXT("ui.data.auto"));
			break;
		}
	}

	FUiSagaSummary SummaryFrom(int32 Saga, const FDragonSaveHeader& H)
	{
		FUiSagaSummary S;
		S.Saga = Saga;
		S.bExists = true;
		S.LatestSlot = SlotOf(H);
		S.ChapterLine = ChapterLine(H.ChapterId, H.ChapterTitle);
		S.Place = PlaceText(H.RegionId);
		FFormatNamedArguments A;
		A.Add(TEXT("day"), FText::AsNumber(H.Day));
		A.Add(TEXT("played"), FDragonUIFormat::Playtime(H.PlaytimeSeconds));
		A.Add(TEXT("ago"), FDragonUIFormat::Ago(H.RealDate));
		S.Meta = FDragonStrings::Format(H.ChapterId.IsNone() ? TEXT("ui.data.meta_free") : TEXT("ui.data.meta"), A);
		S.Difficulty = DifficultyText(H.Difficulty);
		S.CompletionPct = H.CompletionPct;
		return S;
	}

	/** Where the saga's story stands: the live director when it is the saga being played, else its latest save's Story blob. */
	bool SagaStory(int32 Saga, DragonCore::Save::StoryStateData& Out)
	{
		const UGameInstance* GI = FindGI();
		const UDragonGameInstance* DGI = Cast<UDragonGameInstance>(GI);
		if (DGI && DGI->GetPlayMode() == EDragonPlayMode::Saga && DGI->GetActiveSaga() == Saga)
		{
			if (const UDragonStoryDirector* SD = GI->GetSubsystem<UDragonStoryDirector>())
			{
				Out = SD->CaptureData();
				return true;
			}
		}
		UDragonSaveSubsystem* S = Saves();
		const FString Slot = S ? S->FindLatestSlot(Saga) : FString();
		if (Slot.IsEmpty()) return false;
		const UDragonSaveGame* Save = S->LoadSlot(Slot);
		DragonCore::Json J;
		FString Err;
		if (!Save || !Save->GetBlob(FName(DragonCore::Save::KeyStory), J, &Err))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] data: saga %d story state unreadable (%s)"), Saga, *Err);
			return false;
		}
		std::string StdErr;
		return DragonCore::Save::StoryStateData::FromJson(J, Out, &StdErr);
	}

	/** A key's text, or empty when the table has no such key (no "[key]" placeholders on a card). */
	FText Optional(const FString& Key)
	{
		return FDragonStrings::Find(FName(*Key)) ? FDragonStrings::Get(FName(*Key)) : FText::GetEmpty();
	}

	int32 CountKeys(const TCHAR* Prefix)
	{
		int32 N = 0;
		while (N < 64 && FDragonStrings::Find(FName(*FString::Printf(TEXT("%s%d"), Prefix, N + 1)))) ++N;
		return N;
	}

	FText Pick(const TCHAR* Prefix, int32 Seed)
	{
		const int32 N = CountKeys(Prefix);
		if (N == 0) return FText::GetEmpty();
		const int32 I = (int32)(((uint32)Seed * 2654435761u) % (uint32)N) + 1;
		return FDragonStrings::Get(FName(*FString::Printf(TEXT("%s%d"), Prefix, I)));
	}

	FText Resolve(const FString& KeyOrText)
	{
		// "@key" is a string-table key; anything else is shown as written (names are not translated)
		return KeyOrText.StartsWith(TEXT("@")) ? FDragonStrings::Get(FName(*KeyOrText.RightChop(1))) : FText::FromString(KeyOrText);
	}
}

bool FDragonUIData::HasAnySave()
{
	if (FDragonUIFake::IsOn()) return true;
	for (int32 Saga = 1; Saga <= DragonCore::Save::MaxSaga; ++Saga)
	{
		if (SagaHeaders(Saga).Num() > 0) return true;
	}
	return false;
}

int32 FDragonUIData::MostRecentSaga()
{
	int32 Best = 0;
	FDateTime BestDate = FDateTime::MinValue();
	for (int32 Saga = 1; Saga <= DragonCore::Save::MaxSaga; ++Saga)
	{
		TArray<FUiSaveRow> Rows;
		ListSlots(Saga, EDragonSlotsMode::Load, Rows);
		if (Rows.Num() > 0 && Rows[0].Header.RealDate > BestDate)
		{
			BestDate = Rows[0].Header.RealDate;
			Best = Saga;
		}
	}
	return Best;
}

int32 FDragonUIData::FirstFreeSaga()
{
	for (int32 Saga = 1; Saga <= DragonCore::Save::MaxSaga; ++Saga)
	{
		TArray<FUiSaveRow> Rows;
		ListSlots(Saga, EDragonSlotsMode::Load, Rows);
		if (Rows.Num() == 0) return Saga;
	}
	return 0;
}

FUiSagaSummary FDragonUIData::SagaSummary(int32 Saga)
{
	if (FDragonUIFake::IsOn()) return FDragonUIFake::FillSaga(Saga);
	const TArray<FDragonSaveHeader> Headers = SagaHeaders(Saga);
	if (Headers.Num() == 0)
	{
		FUiSagaSummary S;
		S.Saga = Saga;
		return S;
	}
	return SummaryFrom(Saga, Headers[0]);
}

void FDragonUIData::ListSlots(int32 Saga, EDragonSlotsMode Mode, TArray<FUiSaveRow>& Out)
{
	Out.Reset();
	if (FDragonUIFake::IsOn())
	{
		FDragonUIFake::FillSlots(Saga, Mode, Out);
		for (FUiSaveRow& R : Out) FormatRow(R);
		return;
	}
	const TArray<FDragonSaveHeader> Headers = SagaHeaders(Saga);     // newest first
	if (Mode == EDragonSlotsMode::Save)
	{
		// The five manual slots in order, empty ones included: a manual save names its slot.
		const int32 Ring = DragonCore::Save::RingSize(DragonCore::Save::SlotKind::Manual);
		for (int32 I = 0; I < Ring; ++I)
		{
			FUiSaveRow R;
			const FDragonSaveHeader* Found = Headers.FindByPredicate([I](const FDragonSaveHeader& H) { return H.Kind == EDragonSaveKind::Manual && H.Index == I; });
			if (Found)
			{
				R.Header = *Found;
				R.Slot = SlotOf(*Found);
			}
			else
			{
				R.bEmpty = true;
				R.Header.Saga = Saga;
				R.Header.Kind = EDragonSaveKind::Manual;
				R.Header.Index = I;
			}
			FormatRow(R);
			Out.Add(MoveTemp(R));
		}
		return;
	}
	for (int32 I = 0; I < Headers.Num(); ++I)
	{
		FUiSaveRow R;
		R.Header = Headers[I];
		R.Slot = SlotOf(Headers[I]);
		R.bLatest = I == 0;
		FormatRow(R);
		Out.Add(MoveTemp(R));
	}
}

void FDragonUIData::ChapterCards(int32 Saga, TArray<FUiChapterCard>& Out)
{
	Out.Reset();
	if (FDragonUIFake::IsOn())
	{
		FDragonUIFake::FillChapters(Out);
		return;
	}
	const UDragonStoryDirector* SD = Story();
	if (!SD || !SD->IsLoaded()) return;
	TArray<const DragonCore::Chapter*> Chapters;
	for (const DragonCore::Chapter& C : SD->GetData().Chapters) Chapters.Add(&C);
	Chapters.Sort([](const DragonCore::Chapter& A, const DragonCore::Chapter& B) { return A.Number < B.Number; });

	// Where the saga stands: chapters before the current one are done, the current one played (or
	// just reached), the rest locked; a finished story (an ending, nothing running) is all done.
	DragonCore::Save::StoryStateData State;
	const bool bKnown = Saga > 0 && SagaStory(Saga, State);
	const int32 Current = bKnown && !State.ChapterId.empty() ? ChapterNumber(DragonBridge::ToName(State.ChapterId)) : -1;
	const bool bFinished = bKnown && !State.bActive && !State.EndingId.empty();

	for (const DragonCore::Chapter* C : Chapters)
	{
		FUiChapterCard Card;
		Card.Id = DragonBridge::ToName(C->Id);
		Card.Number = C->Number;
		Card.Numeral = C->Number == 0 ? Str(TEXT("ui.data.prologue")) : FDragonUIFormat::Roman(C->Number);
		Card.Title = SD->ResolveText(C->Title);
		if (bFinished || (Current >= 0 && C->Number < Current)) Card.State = EUiChapterState::Done;
		else if (Current >= 0 && C->Number == Current) Card.State = State.Visited.size() > 1 ? EUiChapterState::Played : EUiChapterState::Reached;
		else Card.State = EUiChapterState::Locked;
		if (Card.State != EUiChapterState::Locked)
		{
			// the blurb lives beside the title in the dialogue tables: "<title key>.blurb"
			const FString TitleKey = DragonBridge::ToF(C->Title);
			if (TitleKey.StartsWith(TEXT("@"))) Card.Blurb = Optional(TitleKey.RightChop(1) + TEXT(".blurb"));
		}
		const FString Art = FString::Printf(TEXT("Chapters/Ch%02d.jpg"), C->Number);
		if (FPaths::FileExists(FPaths::ProjectContentDir() / TEXT("UI") / Art)) Card.ArtPath = Art;
		Out.Add(MoveTemp(Card));
	}
}

FUiJourneyView FDragonUIData::Journey(const UObject* WorldContext)
{
	if (FDragonUIFake::IsOn()) return FDragonUIFake::FillJourney();
	FUiJourneyView J;
	J.bSaga = IsSagaMode(WorldContext);
	J.bOpenSkies = !J.bSaga;
	UGameInstance* GI = FindGI(WorldContext);

	// Condition: the frame the HUD built this frame (vigour, ghost, injuries): one source of truth.
	if (const UDragonUISubsystem* UI = UDragonUISubsystem::Get(WorldContext))
	{
		J.Condition = UI->GetHudFrame().Condition;
	}
	if (J.Condition.IsNominal()) J.ConditionNote = Str(TEXT("ui.data.condition.nominal"));

	if (!J.bSaga)
	{
		J.Eyebrow = Str(TEXT("ui.data.journey.free_eyebrow"));
		J.Line = Str(TEXT("ui.data.journey.free_line"));
		J.Sub = Str(TEXT("ui.data.journey.free_sub"));
		J.bCanSave = false;
		J.SaveBlockedWhy = Str(TEXT("ui.data.save_blocked.free"));
		return J;
	}

	const UDragonStoryDirector* SD = GI ? GI->GetSubsystem<UDragonStoryDirector>() : nullptr;
	if (SD && SD->GetObjective().IsVisible())
	{
		const FDragonObjective& O = SD->GetObjective();
		J.Eyebrow = O.Chapter;
		J.Line = O.Line;
		J.Sub = O.Sub;
	}
	else
	{
		J.Line = Str(TEXT("ui.data.journey.no_objective"));
	}

	if (const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(WorldContext))
	{
		FFormatNamedArguments A;
		A.Add(TEXT("day"), FText::AsNumber(WS->GetDay()));
		A.Add(TEXT("played"), FDragonUIFormat::Playtime((float)WS->GetPlaytimeSeconds()));
		// M3: the share of land on Mór's Chart he has seen (saga mode only; free flight returned above).
		if (const UDragonAtlasSubsystem* Atlas = UDragonAtlasSubsystem::Get(WorldContext))
		{
			A.Add(TEXT("pct"), FText::AsNumber(FMath::RoundToInt(Atlas->GetChartedFraction() * 100.f)));
			J.SagaStats = FDragonStrings::Format(TEXT("ui.data.journey.stats_charted"), A);
		}
		else J.SagaStats = FDragonStrings::Format(TEXT("ui.data.journey.stats"), A);
	}

	if (const UDragonSaveSubsystem* S = GI ? GI->GetSubsystem<UDragonSaveSubsystem>() : nullptr)
	{
		FString Why;
		J.bCanSave = !S->IsSaveBlocked(&Why);
		if (!J.bCanSave)
		{
			// the save system's reasons are for logs; the player gets one of a few plain sentences
			const FString L = Why.ToLower();
			J.SaveBlockedWhy = L.Contains(TEXT("scene")) ? Str(TEXT("ui.data.save_blocked.scene"))
				: (L.Contains(TEXT("beat")) || L.Contains(TEXT("nosave"))) ? Str(TEXT("ui.data.save_blocked.story"))
				: L.Contains(TEXT("saga")) ? Str(TEXT("ui.data.save_blocked.free"))
				: Str(TEXT("ui.data.save_blocked"));
		}
		const UDragonGameInstance* DGI = Cast<UDragonGameInstance>(GI);
		const int32 Saga = DGI ? DGI->GetActiveSaga() : 0;
		const TArray<FDragonSaveHeader> Headers = Saga > 0 ? S->ListSaga(Saga) : TArray<FDragonSaveHeader>();
		if (Headers.Num() > 0) J.LastSavedAgo = FDragonUIFormat::Ago(Headers[0].RealDate);
	}
	J.bCanRest = false;     // lairs arrive in M3
	return J;
}

void FDragonUIData::Credits(TArray<FUiCreditSection>& Out)
{
	Out.Reset();
	const FString Path = FPaths::ProjectContentDir() / TEXT("UI/Credits.json");
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *Path)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] data: %s missing or not JSON; the credits keep the model credit only"), *Path);
		// The model credit must never disappear (it left the Settings page for here).
		FUiCreditSection S;
		S.Heading = Str(TEXT("ui.credits.heading.model"));
		S.Lines.Add(Str(TEXT("ui.credits.line.model")));
		S.Lines.Add(Str(TEXT("ui.credits.line.model_link")));
		Out.Add(MoveTemp(S));
		return;
	}
	const TArray<TSharedPtr<FJsonValue>>* Sections = nullptr;
	if (!Root->TryGetArrayField(TEXT("sections"), Sections)) return;
	for (const TSharedPtr<FJsonValue>& V : *Sections)
	{
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (!V.IsValid() || !V->TryGetObject(O)) continue;
		FUiCreditSection S;
		FString Heading;
		if ((*O)->TryGetStringField(TEXT("heading"), Heading)) S.Heading = Resolve(Heading);
		const TArray<TSharedPtr<FJsonValue>>* Lines = nullptr;
		if ((*O)->TryGetArrayField(TEXT("lines"), Lines))
		{
			for (const TSharedPtr<FJsonValue>& L : *Lines)
			{
				FString Line;
				if (L.IsValid() && L->TryGetString(Line)) S.Lines.Add(Resolve(Line));
			}
		}
		Out.Add(MoveTemp(S));
	}
}

FText FDragonUIData::Proverb(int32 Seed)
{
	return Pick(TEXT("ui.boot.proverb."), Seed);
}

FText FDragonUIData::Tip(int32 Seed)
{
	// a different stride from the proverb, so a seed never pairs the same two lines every time
	return Pick(TEXT("ui.tip."), Seed * 7 + 3);
}

FText FDragonUIData::BuildLabel()
{
	FFormatNamedArguments A;
	A.Add(TEXT("id"), FText::FromString(DragonReport::BuildId()));
	return FDragonStrings::Format(TEXT("ui.data.build"), A);
}

bool FDragonUIData::IsSagaMode(const UObject* WorldContext)
{
	if (FDragonUIFake::IsOn()) return FDragonUIFake::IsSagaMode();
	const UDragonGameInstance* GI = Cast<UDragonGameInstance>(FindGI(WorldContext));
	return GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
}
