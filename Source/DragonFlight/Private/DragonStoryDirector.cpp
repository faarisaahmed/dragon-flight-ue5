#include "DragonStoryDirector.h"
#include "DragonAtlasSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonIds.h"
#include "DragonMarkers.h"
#include "DragonPawn.h"
#include "DragonPrompts.h"
#include "DragonSceneDirector.h"
#include "DragonStoryTypes.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonDialogueCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonSceneCore.h"
#include "Core/DragonStoryModel.h"
#include "Core/DragonStoryRunner.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Stats/Stats.h"
#include <string>
#include <vector>

// The UE half of the story runner (IMPL_M1AB §6). Everything with rules in it lives in
// DragonCore::StoryRunner (tested on the dev Mac); this file loads Data/Story, feeds the runner a
// tick on game time, turns its views into FText for the HUD, and drives autoplay.

namespace
{
	/** IMPL §6.9: autoplay gives up on a beat after this much beat time, and on the run after this much. */
	constexpr double AutoplayStallS = 90.0;
	constexpr double AutoplayLimitS = 600.0;
	/** Scenes are skipped this long in, so their start (camera, letterbox, first event) still runs. */
	constexpr float AutoplaySceneSkipS = 1.f;

	TAutoConsoleVariable<int32> CVarStoryTrace(
		TEXT("df.StoryTrace"), 0,
		TEXT("1: log every story beat enter, exit, hint and action as [Story] lines (same as -StoryTrace)."),
		ECVF_Default);
}

// =================================================================================================
// Trace
// =================================================================================================

bool DragonStoryTrace::IsOn()
{
	static const bool bCommandLine = FParse::Param(FCommandLine::Get(), TEXT("StoryTrace"));
	return bCommandLine || CVarStoryTrace.GetValueOnGameThread() != 0;
}

void DragonStoryTrace::Log(const FString& Line, bool bAlways)
{
	// Display level: mini.sh greps "[Story] " out of the log, and Display reaches it in every build.
	if (bAlways || IsOn()) UE_LOG(LogDragon, Display, TEXT("[Story] %s"), *Line);
}

// =================================================================================================
// Lifetime
// =================================================================================================

UDragonStoryDirector* UDragonStoryDirector::Get(const UObject* WorldContext)
{
	if (!WorldContext) return nullptr;
	const UGameInstance* GI = Cast<UGameInstance>(WorldContext);
	if (!GI)
		if (const UGameInstanceSubsystem* S = Cast<UGameInstanceSubsystem>(WorldContext)) GI = S->GetGameInstance();
	if (!GI)
	{
		const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
		GI = W ? W->GetGameInstance() : nullptr;
	}
	return GI ? GI->GetSubsystem<UDragonStoryDirector>() : nullptr;
}

FString UDragonStoryDirector::DataDir()
{
	// The reverse of UDragonWorldSubsystem::DataDir on purpose: during development Data/Story is
	// what people edit, and a stale staged copy under Content must never shadow it. A packaged
	// game has only Content/StoryData. Not cached: DF.StoryReload may follow a sync.
	const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Story"));
	if (FPaths::FileExists(Dev / TEXT("story.json"))) return Dev;
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("StoryData"));
}

void UDragonStoryDirector::Initialize(FSubsystemCollectionBase& Collection)
{
	// LoadAll hands the calendar to world state, so it must exist first.
	Collection.InitializeDependency<UDragonWorldStateSubsystem>();
	Super::Initialize(Collection);
	WorldAdapter.SetOwner(this);
	ActionSink.SetOwner(this);
	bAutoplayQuit = FParse::Param(FCommandLine::Get(), TEXT("StoryAutoplayQuit"));
}

void UDragonStoryDirector::Deinitialize()
{
	Runner.Stop();
	Runner.SetData(nullptr);
	bAutoplay = false;
	BoundWorld.Reset();
	MarkersWorld.Reset();
	Super::Deinitialize();
}

UWorld* UDragonStoryDirector::ResolveWorld() const
{
	if (UWorld* W = BoundWorld.Get()) return W;
	UGameInstance* GI = GetGameInstance();
	UWorld* W = GI ? GI->GetWorld() : nullptr;
	return (W && W->IsGameWorld()) ? W : nullptr;
}

void UDragonStoryDirector::BindWorld(UWorld* World)
{
	BoundWorld = World;
	ActionSink.SetWorld(World);
	if (World) WorldAdapter.BeginTick(World);
}

// =================================================================================================
// Data
// =================================================================================================

bool UDragonStoryDirector::LoadAll(FString* OutErrors)
{
	const double T0 = FPlatformTime::Seconds();
	const FString Dir = DataDir();
	std::vector<std::string> Errors, Warnings;
	const DragonCore::StoryFileReader Reader = [Dir](const std::string& Rel, std::string& Out)
	{
		return DragonBridge::ReadFileUtf8(Dir / DragonBridge::ToF(Rel), Out);
	};

	DragonCore::StoryData NewData;
	DragonCore::LoadStory(Reader, NewData, Errors);

	// Dialogue for the current language: "{lang}" in each listed path.
	DragonCore::DialogueTable NewDialogue;
	const std::string Lang = DragonBridge::ToStd(Language);
	for (std::string Rel : NewData.DialogueFiles)
	{
		const size_t At = Rel.find("{lang}");
		if (At != std::string::npos) Rel.replace(At, 6, Lang);
		std::string Text;
		if (!Reader(Rel, Text)) { Errors.push_back(Rel + ": cannot be read"); continue; }
		NewDialogue.LoadFile(Text, Rel, Errors, &Warnings);
	}
	NewDialogue.Lang = Lang;

	TMap<FName, DragonCore::SceneData> NewScenes;
	for (const std::string& Rel : NewData.SceneFiles)
	{
		std::string Text, Err;
		DragonCore::Json J;
		if (!Reader(Rel, Text)) { Errors.push_back(Rel + ": cannot be read"); continue; }
		if (!DragonCore::Json::Parse(Text, J, &Err)) { Errors.push_back(Rel + ": " + Err); continue; }
		DragonCore::SceneData Scene;
		if (!DragonCore::SceneData::FromJson(J, Scene, Rel, Errors)) continue;
		const FName Id = DragonBridge::ToName(Scene.Id);
		if (NewScenes.Contains(Id)) Errors.push_back(Rel + ": scene id '" + Scene.Id + "' is used twice");
		NewScenes.Add(Id, MoveTemp(Scene));
	}

	for (const std::string& W : Warnings) UE_LOG(LogDragon, Warning, TEXT("[Story] %s"), *DragonBridge::ToF(W));
	if (!Errors.empty())
	{
		FString Joined;
		for (const std::string& E : Errors)
		{
			const FString Line = DragonBridge::ToF(E);
			UE_LOG(LogDragon, Error, TEXT("[Story] %s"), *Line);
			Joined += Line + TEXT("\n");
		}
		DragonStoryTrace::Log(FString::Printf(TEXT("error: %d problem(s) loading %s; %s"), static_cast<int32>(Errors.size()), *Dir,
			bLoaded ? TEXT("keeping the previous data") : TEXT("no story data")), true);
		if (OutErrors) *OutErrors = Joined;
		return false;
	}

	// The runner points into Data: stop it before the swap and put it back on the same beat after.
	const bool bWasRunning = Runner.IsRunning();
	const DragonCore::Save::StoryStateData Snap = Runner.Snapshot();
	Runner.SetData(nullptr);
	Data = MoveTemp(NewData);
	Dialogue = MoveTemp(NewDialogue);
	Scenes = MoveTemp(NewScenes);
	Runner.SetData(&Data);
	bLoaded = true;
	MissingKeysLogged.Reset();

	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetCalendar(Data.Calendar);

	UE_LOG(LogDragon, Log, TEXT("[Story] loaded %d chapter(s), %d line(s), %d scene(s) from %s in %.1f ms"),
		static_cast<int32>(Data.Chapters.size()), static_cast<int32>(Dialogue.NumLines()), Scenes.Num(), *Dir, (FPlatformTime::Seconds() - T0) * 1000.0);

	if (bWasRunning)
	{
		BindWorld(ResolveWorld());
		ClearStoryMarkers();
		if (Runner.Resume(Snap, WorldAdapter, ActionSink))
		{
			MarkersWorld = BoundWorld;
			NoteBeat();
		}
		else DragonStoryTrace::Log(FString::Printf(TEXT("error: after the reload chapter=%s beat=%s no longer exists; the story stopped"),
			*DragonBridge::ToF(Snap.ChapterId), *DragonBridge::ToF(Snap.BeatId)), true);
	}
	if (OutErrors) OutErrors->Reset();
	return true;
}

const DragonCore::SceneData* UDragonStoryDirector::FindScene(FName SceneId) const
{
	return Scenes.Find(SceneId);
}

FText UDragonStoryDirector::ResolveText(const FString& KeyOrText, const FString& Arg) const
{
	FString Text;
	if (!KeyOrText.StartsWith(TEXT("@"))) Text = KeyOrText;
	else
	{
		const FString Key = KeyOrText.Mid(1);
		if (const std::string* S = Dialogue.FindString(DragonBridge::ToStd(Key))) Text = DragonBridge::ToF(*S);
		else if (const FString* U = FDragonStrings::Find(FName(*Key))) Text = *U;
		else
		{
			// A gap shows on screen as [key] instead of hiding, and is logged once.
			if (!MissingKeysLogged.Contains(Key))
			{
				MissingKeysLogged.Add(Key);
				UE_LOG(LogDragon, Warning, TEXT("[Story] no text for @%s (dialogue strings or DragonUI.csv)"), *Key);
			}
			Text = TEXT("[") + Key + TEXT("]");
		}
	}
	if (!Arg.IsEmpty() && Text.Contains(TEXT("{dir}")))
	{
		const FText Dir = ResolveText(TEXT("@dir.") + Arg);
		Text.ReplaceInline(TEXT("{dir}"), *Dir.ToString());
	}
	return FText::FromString(Text);
}

FText UDragonStoryDirector::ResolveText(const std::string& KeyOrText, const std::string& Arg) const
{
	return ResolveText(DragonBridge::ToF(KeyOrText), DragonBridge::ToF(Arg));
}

FText UDragonStoryDirector::ResolveIdText(const std::string& Id) const
{
	if (Dialogue.FindString(Id)) return ResolveText("@" + Id);
	// M5: Saga and Lore entries carry a title ("j.ch01.ice.title").
	if (Dialogue.FindString(Id + ".title")) return ResolveText("@" + Id + ".title");
	const FName N = DragonBridge::ToName(Id);
	if (FDragonIds::IsKnown(N)) return FDragonIds::Display(N);
	return FText::FromString(DragonBridge::ToF(Id));
}

// =================================================================================================
// Running
// =================================================================================================

void UDragonStoryDirector::OnWorldStarted(UWorld* World)
{
	if (!World || !World->IsGameWorld()) return;
	BindWorld(World);
	// -AutoShot / -Bench without a saga: the gallery must stay pixel-identical, so nothing starts.
	if (UDragonGameInstance::IsUnattendedRun()) return;

	UDragonGameInstance* GI = UDragonGameInstance::Get(this);
	const FName Pending = GI ? GI->ConsumePendingChapter() : NAME_None;
	if (!Pending.IsNone())
	{
		const bool bStarted = StartChapter(Pending);
		if (GI->IsAutoplayRequested())
		{
			// A run that cannot start still owes the mini a verdict (and, with -StoryAutoplayQuit, an exit).
			SetAutoplay(true);
			if (!bStarted) FinishAutoplay(false, FString::Printf(TEXT("chapter %s did not start"), *Pending.ToString()));
		}
		return;
	}
	if (Runner.IsRunning() && MarkersWorld.Get() != World)
	{
		// The story crossed a map load: markers and the objective belong to the old world. Re-enter
		// the beat in place (only markers and sky are replayed, nothing is said twice).
		const DragonCore::Save::StoryStateData Snap = Runner.Snapshot();
		if (Runner.Resume(Snap, WorldAdapter, ActionSink))
		{
			MarkersWorld = World;
			NoteBeat();
		}
	}
}

bool UDragonStoryDirector::StartChapter(FName ChapterId)
{
	if (!bLoaded && !LoadAll())
	{
		DragonStoryTrace::Log(FString::Printf(TEXT("error: cannot start %s: the story data did not load"), *ChapterId.ToString()), true);
		return false;
	}
	if (!Data.FindChapter(DragonBridge::ToStd(ChapterId)))
	{
		DragonStoryTrace::Log(FString::Printf(TEXT("error: cannot start %s: no such chapter in %s"), *ChapterId.ToString(), *DataDir()), true);
		return false;
	}
	// A chapter is Saga mode: saves, the calendar. Saga 1 unless one was chosen already (-Saga=, a test).
	if (UDragonGameInstance* GI = UDragonGameInstance::Get(this); GI && GI->GetPlayMode() != EDragonPlayMode::Saga) GI->BeginSaga(1, true);
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetChapter(ChapterId);

	BindWorld(ResolveWorld());
	ClearStoryMarkers();
	Toasts.Reset();
	LastBeatsEntered = -1;
	LastBeatSeen = NAME_None;
	CheckpointsRequested = 0;
	if (!Runner.StartChapter(DragonBridge::ToStd(ChapterId), WorldAdapter, ActionSink)) return false;
	MarkersWorld = BoundWorld;
	if (bAutoplay) SetAutoplay(true);   // a fresh verdict for the new chapter
	NoteBeat();
	return true;
}

bool UDragonStoryDirector::RestoreFromSave(const DragonCore::Save::StoryStateData& Saved)
{
	if (!Saved.bActive)
	{
		StopStory();
		Runner.RestoreIdle(Saved);
		if (Runner.IsComplete())
			DragonStoryTrace::Log(FString::Printf(TEXT("restored a finished saga: chapter=%s ending=%s"), *DragonBridge::ToF(Saved.ChapterId), *DragonBridge::ToF(Saved.EndingId)), true);
		return true;
	}
	if (!bLoaded && !LoadAll()) return false;
	BindWorld(ResolveWorld());
	ClearStoryMarkers();
	Toasts.Reset();
	if (!Runner.Resume(Saved, WorldAdapter, ActionSink)) return false;
	MarkersWorld = BoundWorld;
	LastBeatsEntered = -1;
	NoteBeat();
	DragonStoryTrace::Log(FString::Printf(TEXT("resumed chapter=%s beat=%s t=%.2f"), *DragonBridge::ToF(Saved.ChapterId), *DragonBridge::ToF(Saved.BeatId), Saved.BeatTimeS), true);
	return true;
}

DragonCore::Save::StoryStateData UDragonStoryDirector::CaptureData() const
{
	return Runner.Snapshot();
}

void UDragonStoryDirector::StopStory()
{
	const bool bWas = Runner.IsRunning();
	Runner.Stop();
	ClearStoryMarkers();
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(ResolveWorld())) Bus->Withdraw(TEXT("story"));
	Objective = FDragonObjective();
	if (bAutoplay) SetAutoplay(false);
	if (bWas) DragonStoryTrace::Log(TEXT("stopped"), true);
}

EDragonStoryState UDragonStoryDirector::GetState() const
{
	if (Runner.IsComplete()) return EDragonStoryState::Complete;
	if (!Runner.IsRunning()) return EDragonStoryState::Inactive;
	if (ADragonSceneDirector::IsScenePlaying(ResolveWorld())) return EDragonStoryState::Scene;
	return EDragonStoryState::Running;
}

FName UDragonStoryDirector::GetChapterId() const
{
	return (Runner.IsRunning() || Runner.IsComplete()) ? DragonBridge::ToName(Runner.ChapterId()) : NAME_None;
}

FName UDragonStoryDirector::GetBeatId() const
{
	return Runner.IsRunning() ? DragonBridge::ToName(Runner.BeatId()) : NAME_None;
}

FName UDragonStoryDirector::GetEndingId() const
{
	return DragonBridge::ToName(Runner.EndingId());
}

bool UDragonStoryDirector::IsSaveBlocked(FString* OutWhy) const
{
	FString Why;
	if (Runner.IsSaveBlocked())
	{
		const DragonCore::Beat* B = Runner.CurrentBeat();
		Why = (B && B->bNoSave) ? FString::Printf(TEXT("beat %s says noSave"), *DragonBridge::ToF(B->Id)) : FString(TEXT("beat changing"));
	}
	else if (Runner.IsRunning() && ADragonSceneDirector::IsScenePlaying(ResolveWorld())) Why = TEXT("scene playing");
	if (OutWhy) *OutWhy = Why;
	return !Why.IsEmpty();
}

void UDragonStoryDirector::DebugFillSaga()
{
	if (!bLoaded) LoadAll();
	for (const DragonCore::Chapter& C : Data.Chapters)
	{
		if (C.Id == "ch00_test") continue;
		for (const DragonCore::Beat& B : C.Beats)
			for (const std::vector<DragonCore::Action>* L : { &B.Enter, &B.Exit })
				for (const DragonCore::Action& A : *L)
					if (A.Type == DragonCore::ActionType::Journal) Runner.DebugAddJournal(A.Id);
	}
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this))
	{
		WS->SetFlag(TEXT("deed.deed_herring"), 1);
		WS->SetFlag(TEXT("deed.deed_guest"), 2);
		WS->SetFlag(TEXT("deed.count"), 2);
		WS->SetFlag(TEXT("gestr_named"), 1);
		for (const TCHAR* H : { TEXT("hoard_tarpot_lid"), TEXT("hoard_egg_basket"), TEXT("hoard_tholepin") }) WS->AddHoard(H);
	}
	DragonStoryTrace::Log(TEXT("debug: the saga filled to the end of Chapter II (ui_saga shots)"), true);
}

bool UDragonStoryDirector::WantsQuietAmbient() const
{
	if (!Runner.IsRunning()) return false;
	const DragonCore::Beat* B = Runner.CurrentBeat();
	return (B && B->Type == DragonCore::BeatType::Listen) || ADragonSceneDirector::IsScenePlaying(ResolveWorld());
}

void UDragonStoryDirector::GetJournal(TArray<FString>& OutSaga, TArray<FString>& OutLore) const
{
	// The runner's journal set is ordered by id; the Saga reads in the order the story wrote it: the chapters'
	// beats in order, each beat's journal actions in order (a fixed order, so a load reads the same page).
	const DragonCore::Save::StoryStateData S = Runner.Snapshot();
	TSet<FString> Seen;
	auto Add = [&](const std::string& Id)
	{
		if (!S.Journal.count(Id)) return;
		const FString F = DragonBridge::ToF(Id);
		if (Seen.Contains(F)) return;
		Seen.Add(F);
		(F.StartsWith(TEXT("lore.")) ? OutLore : OutSaga).Add(F);
	};
	for (const DragonCore::Chapter& C : Data.Chapters)
		for (const DragonCore::Beat& B : C.Beats)
			for (const std::vector<DragonCore::Action>* L : { &B.Enter, &B.Exit, &B.Fall.Actions })
				for (const DragonCore::Action& A : *L)
					if (A.Type == DragonCore::ActionType::Journal) Add(A.Id);
	for (const std::string& Id : S.Journal) Add(Id);   // anything else (older data, debug)
}

void UDragonStoryDirector::NoteBeat()
{
	const int32 N = Runner.BeatsEntered();
	const FName Beat = GetBeatId();
	if (N == LastBeatsEntered && Beat == LastBeatSeen) return;
	LastBeatsEntered = N;
	LastBeatSeen = Beat;
	if (!Beat.IsNone()) OnBeatEntered.Broadcast(GetChapterId(), Beat);
}

// =================================================================================================
// View-models
// =================================================================================================

void UDragonStoryDirector::ApplyObjective(const DragonCore::ObjectiveView& View)
{
	FDragonObjective O;
	if (!View.Line.empty())
	{
		O.Line = ResolveText(View.Line);
		O.Sub = ResolveText(View.Sub, View.SubArg);
		O.Directions = View.Directions.empty() ? FText::GetEmpty() : ResolveText(View.Directions);
		if (!View.ChapterTitle.empty())
		{
			const FText Title = ResolveText(View.ChapterTitle);
			const DragonCore::Chapter* C = Runner.CurrentChapter();
			if (C && FDragonStrings::Find(TEXT("ui.chapter.eyebrow")))
			{
				FFormatNamedArguments Args;
				Args.Add(TEXT("n"), FText::AsNumber(C->Number));
				Args.Add(TEXT("title"), Title);
				O.Chapter = FDragonStrings::Format(TEXT("ui.chapter.eyebrow"), Args);
			}
			else O.Chapter = Title;
		}
		O.bHasTarget = View.bHasTarget;
		O.TargetM = DragonBridge::ToFVector(View.TargetM);
		O.AreaRadiusM = static_cast<float>(View.AreaRadiusM);
		O.bDone = View.bDone;
		O.HintLevel = View.HintLevel;
	}
	O.Serial = Objective.Serial + 1;
	// M3: a new objective target takes Mór's Chart's track back (unless the player tracked something < 2 min ago).
	const bool bNewTarget = O.bHasTarget && (!Objective.bHasTarget || !Objective.TargetM.Equals(O.TargetM, 1.0));
	Objective = MoveTemp(O);
	if (bNewTarget)
		if (UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(this)) A->OnStoryObjectiveChanged(TEXT("story_objective"), Objective.TargetM);
	// ...and a beat with no target (or the chapter's end) lets the story's track go, or the minimap and
	// the chart would keep pointing at the objective just finished (fix round 2).
	if (!Objective.bHasTarget)
		if (UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(this)) A->OnStoryObjectiveLost();
}

void UDragonStoryDirector::AddToast(FName Kind, const FText& Line1, const FText& Line2)
{
	for (FDragonToast& T : Toasts)
	{
		if (T.Kind == Kind && T.Line1.EqualTo(Line1) && T.Line2.EqualTo(Line2))
		{
			++T.Count;
			T.Age = 0.f;
			return;
		}
	}
	FDragonToast T;
	T.Kind = Kind;
	T.Line1 = Line1;
	T.Line2 = Line2;
	Toasts.Add(T);
	// SYS_UI §5.10: a short stack; the oldest goes first.
	while (Toasts.Num() > 4) Toasts.RemoveAt(0);
}

void UDragonStoryDirector::TickToasts(float DeltaTime)
{
	for (int32 i = Toasts.Num() - 1; i >= 0; --i)
	{
		Toasts[i].Age += DeltaTime;
		if (Toasts[i].Age >= Toasts[i].Duration) Toasts.RemoveAt(i);
	}
}

void UDragonStoryDirector::OnChapterEnded(const std::string& ChapterId, const std::string& EndingId)
{
	DragonStoryTrace::Log(FString::Printf(TEXT("chapter end chapter=%s ending=%s"), *DragonBridge::ToF(ChapterId), EndingId.empty() ? TEXT("(next chapter)") : *DragonBridge::ToF(EndingId)), true);
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(ResolveWorld())) Bus->Withdraw(TEXT("story"));
}

void UDragonStoryDirector::ClearStoryMarkers()
{
	if (UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(ResolveWorld())) M->RemoveSource(TEXT("story"));
	if (UWorld* Old = MarkersWorld.Get(); Old && Old != ResolveWorld())
		if (UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(Old)) M->RemoveSource(TEXT("story"));
}

// =================================================================================================
// Notifications
// =================================================================================================

void UDragonStoryDirector::NotifyLineFinished(FName LineId)
{
	if (!LineId.IsNone()) Runner.NotifyLineFinished(DragonBridge::ToStd(LineId));
}

void UDragonStoryDirector::NotifySceneFinished(FName SceneId)
{
	if (SceneId.IsNone()) return;
	Runner.NotifySceneFinished(DragonBridge::ToStd(SceneId));
	DragonStoryTrace::Log(FString::Printf(TEXT("scene done %s"), *SceneId.ToString()));
}

// =================================================================================================
// Tick
// =================================================================================================

bool UDragonStoryDirector::IsTickable() const
{
	// Nothing to do in free flight: no tick work unless a chapter runs or a toast is fading.
	return !IsTemplate() && BoundWorld.IsValid() && (Runner.IsRunning() || Toasts.Num() > 0);
}

TStatId UDragonStoryDirector::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonStoryDirector, STATGROUP_Tickables);
}

UWorld* UDragonStoryDirector::GetTickableGameObjectWorld() const
{
	return BoundWorld.Get();
}

void UDragonStoryDirector::Tick(float DeltaTime)
{
	TickToasts(DeltaTime);
	UWorld* World = BoundWorld.Get();
	if (!World || !Runner.IsRunning()) return;
	ActionSink.SetWorld(World);
	WorldAdapter.BeginTick(World);
	// Autoplay first: the pose and the interact key it sets are what the runner reads this tick.
	if (bAutoplay && AutoplayResult == 0) TickAutoplay(DeltaTime);
	if (!Runner.IsRunning()) return;
	Runner.Tick(DeltaTime, WorldAdapter, ActionSink);
	NoteBeat();
	if (bAutoplay && AutoplayResult == 0 && Runner.IsComplete()) FinishAutoplay(true, FString());
}

// =================================================================================================
// Autoplay (IMPL §6.9)
// =================================================================================================

ADragonPawn* UDragonStoryDirector::GetPawn() const
{
	const UWorld* World = BoundWorld.Get();
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
}

double UDragonStoryDirector::GroundZM(const UObject* WorldContext, double XM, double YM)
{
	const UWorld* World = (WorldContext && GEngine) ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	// Sea level is 0: over water he hovers above the water, not the sea floor.
	if (!WS || !WS->IsLoaded()) return 0.0;
	return FMath::Max(0.0, WS->HeightAt(XM * DragonUnits::M, YM * DragonUnits::M) / DragonUnits::M);
}

void UDragonStoryDirector::ReleasePawnScript()
{
	WorldAdapter.bAutoInteract = false;
	if (!bScriptOn) return;
	bScriptOn = false;
	if (ADragonPawn* P = GetPawn()) P->SetScript(ADragonPawn::FDragonScript());
}

void UDragonStoryDirector::SetAutoplay(bool bOn)
{
	bAutoplay = bOn;
	if (bOn)
	{
		AutoplayResult = 0;
		AutoplayReport.Reset();
		AutoplayStartedAt = FPlatformTime::Seconds();
		AutoplayElapsedS = 0.0;
		AutoplaySceneS = 0.f;
		AutoplayTeleportCooldown = 0.f;
		AutoplayChapterS = 0.0;
		AutoplayChapter = GetChapterId();
		DragonStoryTrace::Log(FString::Printf(TEXT("autoplay on chapter=%s"), *GetChapterId().ToString()), true);
	}
	else ReleasePawnScript();
}

void UDragonStoryDirector::TickAutoplay(float DeltaTime)
{
	UWorld* World = BoundWorld.Get();
	if (!World) return;
	AutoplayElapsedS += DeltaTime;
	AutoplayTeleportCooldown = FMath::Max(0.f, AutoplayTeleportCooldown - DeltaTime);

	// M5: the limit is per chapter (New Saga autoplays the Prologue, Chapter I and Chapter II in one run).
	if (GetChapterId() != AutoplayChapter) { AutoplayChapter = GetChapterId(); AutoplayChapterS = 0.0; }
	AutoplayChapterS += DeltaTime;
	if (AutoplayChapterS > AutoplayLimitS)
	{
		FinishAutoplay(false, FString::Printf(TEXT("%.0f s in chapter %s without reaching its end"), AutoplayLimitS, *AutoplayChapter.ToString()));
		return;
	}
	if (Runner.Phase() == DragonCore::RunPhase::Active && Runner.BeatTime() > AutoplayStallS)
	{
		FinishAutoplay(false, FString::Printf(TEXT("no progress in %.0f s of beat time"), AutoplayStallS));
		return;
	}

	// Scenes are watched for a second, then skipped (the beat clock is frozen while they play).
	if (ADragonSceneDirector* Scene = ADragonSceneDirector::Get(World); Scene && Scene->IsPlaying())
	{
		// Scenes freeze only the dragon (CustomTimeDilation), not the world, so game time still runs here.
		AutoplaySceneS += DeltaTime;
		if (AutoplaySceneS >= AutoplaySceneSkipS)
		{
			AutoplaySceneS = 0.f;
			DragonStoryTrace::Log(FString::Printf(TEXT("autoplay skips scene %s"), *Scene->GetSceneId().ToString()));
			Scene->Skip();
		}
		return;
	}
	AutoplaySceneS = 0.f;

	// M5: the beat's own "autoplay" actions (a rest, a perch, the needs a trigger asks for), once, 0.3 s in.
	if (Runner.AutoplayAssist(0.3, WorldAdapter, ActionSink)) AutoplayTeleportCooldown = 1.5f;
	DragonCore::AutoplayGoal Goal;
	if (!Runner.GetAutoplayGoal(WorldAdapter, Goal)) return;
	WorldAdapter.bAutoInteract = Goal.bInteract;
	ADragonPawn* P = GetPawn();
	if (!P) return;
	// A perch arc (or a perch) the assist began is his way onto the roof: never teleport him out of it. A beat
	// that wants him perched is the assist's job: no ground teleport there (the ground under a roof is the floor
	// inside); if he slipped off, the assist runs again after a moment.
	if (P->IsPerchArc() || (P->IsPerched() && Goal.bGround)) { AutoplayOffPerchS = 0.f; return; }
	bool bPerchBeat = false;
	if (const DragonCore::Beat* PB = Runner.CurrentBeat(); PB && PB->bHasTrigger)
	{
		std::vector<const DragonCore::Cond*> Nodes;
		PB->Trigger.Collect(Nodes);
		for (const DragonCore::Cond* N : Nodes) bPerchBeat = bPerchBeat || (N->Type == DragonCore::CondType::Perched && N->bWant);
	}
	if (bPerchBeat && Runner.BeatTime() > 1.0)
	{
		AutoplayOffPerchS += DeltaTime;
		if (AutoplayOffPerchS > 3.f) { AutoplayOffPerchS = 0.f; Runner.RearmAutoplayAssist(); DragonStoryTrace::Log(TEXT("autoplay: off the perch, the assist again")); }
		return;
	}
	if (!bScriptOn)
	{
		// Scripted input with nothing pressed: stray keys (or a cat on the keyboard) change nothing.
		ADragonPawn::FDragonScript S;
		S.bOn = true;
		P->SetScript(S);
		bScriptOn = true;
	}
	if (!Goal.bMove) return;

	const FVector Pos = P->GetPosM();
	const DragonCore::Beat* B = Runner.CurrentBeat();
	const double Tol = FMath::Max(2.0, (B ? B->Params.R : 6.0) / 3.0);
	const bool bFar = FVector::Dist2D(Pos, DragonBridge::ToFVector(Goal.PosM)) > Tol;
	const bool bWrongMode = Goal.bGround != P->IsGrounded();
	if (!bFar && (!bWrongMode || AutoplayTeleportCooldown > 0.f)) return;

	const double GroundM = GroundZM(World, Goal.PosM.X, Goal.PosM.Y);
	const float Yaw = static_cast<float>(Goal.YawDeg);
	if (Goal.bGround)
	{
		P->PhotoGround(FVector(Goal.PosM.X, Goal.PosM.Y, GroundM), Yaw);
		// Under an overhang (a lair's lip, Kistan's roof) PhotoGround's trace from the sky stands him on the rock
		// above: put him back on the floor, as the lair shots do (M5 fix: the shelter and the cleft beds).
		if (P->GetPosM().Z > GroundM + 2.5) P->TeleportToM(FVector(Goal.PosM.X, Goal.PosM.Y, GroundM + 0.05), false);
	}
	else
	{
		P->PhotoPose(FVector(Goal.PosM.X, Goal.PosM.Y, GroundM + Goal.AglM), Yaw);
		P->PhotoSpeed(0.f);
	}
	// A landing may take a frame to read as grounded: do not teleport again for that alone.
	AutoplayTeleportCooldown = 0.5f;
	DragonStoryTrace::Log(FString::Printf(TEXT("autoplay %s -> (%.0f, %.0f) %s"), *DragonBridge::ToF(Goal.Note), Goal.PosM.X, Goal.PosM.Y,
		Goal.bGround ? TEXT("on foot") : *FString::Printf(TEXT("at %.0f m"), Goal.AglM)));
}

void UDragonStoryDirector::FinishAutoplay(bool bPass, const FString& Why)
{
	if (AutoplayResult != 0) return;
	AutoplayResult = bPass ? 1 : -1;
	const FString Chapter = DragonBridge::ToF(Runner.ChapterId());
	AutoplayReport = bPass
		? FString::Printf(TEXT("AUTOPLAY PASS chapter=%s beats=%d ending=%s s=%.1f"), *Chapter, Runner.BeatsEntered(), *DragonBridge::ToF(Runner.EndingId()), AutoplayElapsedS)
		: FString::Printf(TEXT("AUTOPLAY FAIL chapter=%s beat=%s why=%s"), *Chapter, *DragonBridge::ToF(Runner.BeatId()), *Why);
	DragonStoryTrace::Log(AutoplayReport, true);
	bAutoplay = false;
	ReleasePawnScript();
	if (bAutoplayQuit)
	{
		// The exit code carries the verdict for scripts on the mini (0 pass, 1 fail).
		FPlatformMisc::RequestExitWithStatus(false, static_cast<uint8>(bPass ? 0 : 1), TEXT("StoryAutoplay"));
	}
}

// =================================================================================================
// Debug
// =================================================================================================

bool UDragonStoryDirector::Reload()
{
	FString Errors;
	const bool bOk = LoadAll(&Errors);
	DragonStoryTrace::Log(bOk ? FString::Printf(TEXT("reloaded %s"), *DataDir()) : TEXT("reload failed: the previous data is kept"), true);
	return bOk;
}

bool UDragonStoryDirector::JumpToBeat(FName BeatId)
{
	if (!Runner.IsRunning()) return false;
	BindWorld(ResolveWorld());
	if (!Runner.JumpTo(DragonBridge::ToStd(BeatId), WorldAdapter, ActionSink))
	{
		DragonStoryTrace::Log(FString::Printf(TEXT("error: no beat %s in %s"), *BeatId.ToString(), *GetChapterId().ToString()), true);
		return false;
	}
	NoteBeat();
	return true;
}

void UDragonStoryDirector::SkipBeat()
{
	Runner.ForceDone();
}

FString UDragonStoryDirector::DescribeForReport() const
{
	if (!Runner.IsRunning() && !Runner.IsComplete()) return TEXT("inactive");
	if (Runner.IsComplete())
		return FString::Printf(TEXT("chapter=%s complete ending=%s"), *DragonBridge::ToF(Runner.ChapterId()), *DragonBridge::ToF(Runner.EndingId()));
	return FString::Printf(TEXT("chapter=%s beat=%s t=%.1f hint=%d phase=%s"), *DragonBridge::ToF(Runner.ChapterId()), *DragonBridge::ToF(Runner.BeatId()),
		Runner.BeatTime(), Runner.HintLevel(), ANSI_TO_TCHAR(DragonCore::RunPhaseName(Runner.Phase())));
}

// =================================================================================================
// Console (non-Shipping)
// =================================================================================================

#if !UE_BUILD_SHIPPING
namespace
{
	UDragonStoryDirector* StoryCmdDirector(UWorld* World)
	{
		UDragonStoryDirector* SD = World ? UDragonStoryDirector::Get(World) : nullptr;
		if (!SD) UE_LOG(LogDragon, Display, TEXT("[Story] no story director (not in a game world)"));
		return SD;
	}

	void CmdStoryStart(const TArray<FString>& Args, UWorld* World)
	{
		UDragonStoryDirector* SD = StoryCmdDirector(World);
		if (!SD) return;
		FName Chapter = Args.Num() > 0 ? FName(*Args[0]) : NAME_None;
		if (Chapter.IsNone())
		{
			if (!SD->IsLoaded()) SD->LoadAll();
			Chapter = DragonBridge::ToName(SD->GetData().StartChapter);
		}
		if (Chapter.IsNone()) { UE_LOG(LogDragon, Display, TEXT("[Story] usage: DF.StoryStart <chapter>")); return; }
		SD->StartChapter(Chapter);
	}

	void CmdStoryStop(const TArray<FString>&, UWorld* World)
	{
		if (UDragonStoryDirector* SD = StoryCmdDirector(World)) SD->StopStory();
	}

	void CmdStoryReload(const TArray<FString>&, UWorld* World)
	{
		if (UDragonStoryDirector* SD = StoryCmdDirector(World)) SD->Reload();
	}

	void CmdStoryAutoplay(const TArray<FString>& Args, UWorld* World)
	{
		UDragonStoryDirector* SD = StoryCmdDirector(World);
		if (!SD) return;
		const bool bOn = Args.Num() > 0 ? FCString::Atoi(*Args[0]) != 0 : !SD->IsAutoplay();
		SD->SetAutoplay(bOn);
		if (bOn && !SD->IsRunning()) UE_LOG(LogDragon, Display, TEXT("[Story] autoplay is on; it acts once a chapter runs (DF.StoryStart)"));
	}

	void CmdStorySkip(const TArray<FString>&, UWorld* World)
	{
		if (UDragonStoryDirector* SD = StoryCmdDirector(World)) SD->SkipBeat();
	}

	void CmdStoryJump(const TArray<FString>& Args, UWorld* World)
	{
		UDragonStoryDirector* SD = StoryCmdDirector(World);
		if (!SD) return;
		if (Args.Num() < 1) { UE_LOG(LogDragon, Display, TEXT("[Story] usage: DF.StoryJump <beat>")); return; }
		SD->JumpToBeat(FName(*Args[0]));
	}

	void CmdStoryState(const TArray<FString>&, UWorld* World)
	{
		UDragonStoryDirector* SD = StoryCmdDirector(World);
		if (!SD) return;
		const FDragonObjective& O = SD->GetObjective();
		UE_LOG(LogDragon, Display, TEXT("[Story] %s autoplay=%d result=%d"), *SD->DescribeForReport(), SD->IsAutoplay() ? 1 : 0, SD->GetAutoplayResult());
		if (O.IsVisible())
			UE_LOG(LogDragon, Display, TEXT("[Story] objective \"%s\" / \"%s\" target=%d (%.0f, %.0f) area=%.0f hint=%d"), *O.Line.ToString(), *O.Sub.ToString(),
				O.bHasTarget ? 1 : 0, O.TargetM.X, O.TargetM.Y, O.AreaRadiusM, O.HintLevel);
	}

	FAutoConsoleCommandWithWorldAndArgs GStoryStartCmd(TEXT("DF.StoryStart"), TEXT("DF.StoryStart [chapter]: start a story chapter (default: story.json's start)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryStart));
	FAutoConsoleCommandWithWorldAndArgs GStoryStopCmd(TEXT("DF.StoryStop"), TEXT("DF.StoryStop: end the running chapter (no ending)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryStop));
	FAutoConsoleCommandWithWorldAndArgs GStoryReloadCmd(TEXT("DF.StoryReload"), TEXT("DF.StoryReload: re-read Data/Story and re-enter the current beat"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryReload));
	FAutoConsoleCommandWithWorldAndArgs GStoryAutoplayCmd(TEXT("DF.StoryAutoplay"), TEXT("DF.StoryAutoplay [0|1]: let the story play itself (toggles without an argument)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryAutoplay));
	FAutoConsoleCommandWithWorldAndArgs GStorySkipCmd(TEXT("DF.StorySkip"), TEXT("DF.StorySkip: count the current beat as done"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStorySkip));
	FAutoConsoleCommandWithWorldAndArgs GStoryJumpCmd(TEXT("DF.StoryJump"), TEXT("DF.StoryJump <beat>: enter a beat of the current chapter"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryJump));
	FAutoConsoleCommandWithWorldAndArgs GStoryStateCmd(TEXT("DF.StoryState"), TEXT("DF.StoryState: log the chapter, beat, phase and objective"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdStoryState));
}
#endif
