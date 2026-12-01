#include "DragonStoryDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonSaveGame.h"
#include "Core/DragonCondEval.h"
#include "Core/DragonDialogueCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonSceneCore.h"
#include "Core/DragonStoryModel.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Misc/AutomationTest.h"
#include <set>
#include <string>
#include <vector>

// DragonFlight.Story.* (IMPL_M1AB §8.2). Run on the mini: Tools/mini.sh test DragonFlight.Story story.
// Data checks that Data/Story loads and that every line, scene and "@key" it uses resolves.
// Autoplay plays ch00_test to its end in the running game, in the test saga (9), deleted after.
// The same verdict without the automation controller:
//   Tools/mini.sh game autoplay -Story=ch00_test -StoryAutoplay -StoryAutoplayQuit -StoryTrace -Saga=9

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_STORY_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonStoryTest
{
	/** The running game's world (Game or PIE), nullptr in a bare editor. */
	UWorld* FindGameWorld()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World()) return Ctx.World();
		return nullptr;
	}

	ADragonPawn* FindDragon(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	/** Every text key ("@x") and literal-free reference a story uses, gathered for the Data test. */
	struct Uses
	{
		std::set<std::string> Keys;      // without the '@'
		std::set<std::string> Lines;
		std::set<std::string> SceneIds;

		void Text(const std::string& S)
		{
			if (S.size() > 1 && S[0] == '@') Keys.insert(S.substr(1));
		}

		void Actions(const std::vector<DragonCore::Action>& L)
		{
			for (const DragonCore::Action& A : L)
			{
				switch (A.Type)
				{
				case DragonCore::ActionType::Say: Lines.insert(A.Id); break;
				case DragonCore::ActionType::Scene: SceneIds.insert(A.Id); break;
				case DragonCore::ActionType::Marker:
				case DragonCore::ActionType::Toast: Text(A.Text); break;
				default: break;
				}
			}
		}

		void Conds(const DragonCore::Cond& C)
		{
			std::vector<const DragonCore::Cond*> Nodes;
			C.Collect(Nodes);
			for (const DragonCore::Cond* N : Nodes)
			{
				if (N->Type == DragonCore::CondType::Said) Lines.insert(N->Id);
				if (N->Type == DragonCore::CondType::SceneDone) SceneIds.insert(N->Id);
			}
		}

		void Beat(const DragonCore::Beat& B)
		{
			Text(B.Objective);
			Text(B.Sub);
			Text(B.Directions);
			Text(B.Params.Prompt);
			for (const DragonCore::WarmthBand& W : B.Params.Warmth) Text(W.Word);
			for (const DragonCore::ChoiceOption& O : B.Params.Options) { Text(O.Prompt); Conds(O.When); }
			for (const std::string& L : B.Params.Lines) Lines.insert(L);
			for (const DragonCore::Hint& H : B.Hints) { Text(H.Sub); if (!H.Say.empty()) Lines.insert(H.Say); }
			Actions(B.Enter);
			Actions(B.Exit);
			Actions(B.Fall.Actions);
			Actions(B.Params.OnScare);
			if (B.bHasTrigger) Conds(B.Trigger);
			for (const DragonCore::NextRule& R : B.Next)
				if (R.bHasIf) Conds(R.If);
		}
	};

	/** Keys the runner and the director use on their own (IMPL §5.7). */
	const TCHAR* const BuiltInKeys[] = {
		TEXT("warm.lower"), TEXT("warm.here"), TEXT("hint.compass"), TEXT("ui.prompt.interact"), TEXT("ui.prompt.free"),
		TEXT("dir.n"), TEXT("dir.ne"), TEXT("dir.e"), TEXT("dir.se"), TEXT("dir.s"), TEXT("dir.sw"), TEXT("dir.w"), TEXT("dir.nw"),
		TEXT("toast.journal"), TEXT("toast.hoard"), TEXT("toast.discovery"), TEXT("ui.chapter.eyebrow") };
}

// --- DragonFlight.Story.Data: the data loads and everything it names exists ---------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonStoryDataTest, "DragonFlight.Story.Data", DRAGON_STORY_TEST_FLAGS)

bool FDragonStoryDataTest::RunTest(const FString& Parameters)
{
	using namespace DragonStoryTest;

	UWorld* World = FindGameWorld();
	UDragonStoryDirector* SD = World ? UDragonStoryDirector::Get(World) : nullptr;
	if (!SD)
	{
		AddError(TEXT("no story director: run this in the game (-game) or PIE, where the game instance exists"));
		return false;
	}
	FString Errors;
	if (!SD->LoadAll(&Errors))
	{
		AddError(FString::Printf(TEXT("LoadAll from %s failed:\n%s"), *UDragonStoryDirector::DataDir(), *Errors));
		return false;
	}
	FDragonStrings::Load();

	const DragonCore::StoryData& Data = SD->GetData();
	const DragonCore::DialogueTable& Dialogue = SD->GetDialogue();
	TestTrue(TEXT("story.json lists chapters"), !Data.Chapters.empty());
	TestNotNull(TEXT("the test chapter ch00_test exists"), Data.FindChapter("ch00_test"));

	Uses U;
	U.Text(Data.Title);
	for (const DragonCore::Chapter& C : Data.Chapters)
	{
		U.Text(C.Title);
		U.Text(C.Date.LabelKey);
		for (const DragonCore::Beat& B : C.Beats) U.Beat(B);
	}
	for (const DragonCore::Ending& E : Data.Endings)
	{
		U.Text(E.Title);
		if (E.bHasWhen) U.Conds(E.When);
	}

	for (const std::string& L : U.Lines)
		TestTrue(*FString::Printf(TEXT("line %s exists in the %s dialogue"), *DragonBridge::ToF(L), *SD->GetLanguage()), Dialogue.FindLine(L) != nullptr);
	for (const std::string& S : U.SceneIds)
	{
		const DragonCore::SceneData* Scene = SD->FindScene(DragonBridge::ToName(S));
		TestNotNull(*FString::Printf(TEXT("scene %s exists"), *DragonBridge::ToF(S)), Scene);
		if (!Scene) continue;
		for (const DragonCore::SceneEvent& E : Scene->Events)
			if (E.Type == "say")
				TestTrue(*FString::Printf(TEXT("scene %s: line %s exists"), *DragonBridge::ToF(S), *DragonBridge::ToF(E.Id)), Dialogue.FindLine(E.Id) != nullptr);
	}
	for (const std::string& K : U.Keys)
	{
		const bool bFound = Dialogue.FindString(K) != nullptr || FDragonStrings::Find(DragonBridge::ToName(K)) != nullptr;
		TestTrue(*FString::Printf(TEXT("@%s resolves (dialogue strings or DragonUI.csv)"), *DragonBridge::ToF(K)), bFound);
	}
	for (const TCHAR* K : BuiltInKeys)
	{
		const bool bFound = Dialogue.FindString(DragonBridge::ToStd(FString(K))) != nullptr || FDragonStrings::Find(FName(K)) != nullptr;
		TestTrue(*FString::Printf(TEXT("built-in key %s resolves"), K), bFound);
	}
	AddInfo(FString::Printf(TEXT("%d chapter(s), %d line(s) used, %d scene(s) used, %d key(s) used"),
		static_cast<int32>(Data.Chapters.size()), static_cast<int32>(U.Lines.size()), static_cast<int32>(U.SceneIds.size()), static_cast<int32>(U.Keys.size())));
	return true;
}

// --- DragonFlight.Story.Autoplay: ch00_test plays itself to end_test ---------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonStoryAutoplayTest, "DragonFlight.Story.Autoplay", DRAGON_STORY_TEST_FLAGS)

bool FDragonStoryAutoplayTest::RunTest(const FString& Parameters)
{
	using namespace DragonStoryTest;

	struct FState
	{
		int32 Step = 0;
		double StartedAt = 0.0;
		double PhaseAt = 0.0;
		EDragonPlayMode PrevMode = EDragonPlayMode::FreeFlight;
		int32 PrevSaga = 0;
	};
	TSharedRef<FState> St = MakeShared<FState>();
	St->StartedAt = FPlatformTime::Seconds();

	auto Step = [this, St]() -> bool
	{
		const double Now = FPlatformTime::Seconds();
		UWorld* World = FindGameWorld();
		UDragonGameInstance* GI = World ? UDragonGameInstance::Get(World) : nullptr;
		UDragonStoryDirector* SD = World ? UDragonStoryDirector::Get(World) : nullptr;
		UDragonSaveSubsystem* SS = World ? UDragonSaveSubsystem::Get(World) : nullptr;

		// Always leaves the game as it found it: no story, no test saga on disk, the old play mode.
		auto Cleanup = [&]() -> bool
		{
			if (SD) { SD->SetAutoplay(false); SD->StopStory(); }
			if (SS) SS->DeleteSaga(DragonCore::Save::TestSaga);
			if (GI)
			{
				if (St->PrevMode == EDragonPlayMode::Saga && St->PrevSaga != 0) GI->BeginSaga(St->PrevSaga, false);
				else GI->EndSaga();
			}
			return true;
		};

		switch (St->Step)
		{
		case 0:   // wait for the game and the dragon
		{
			if (!World || !GI || !SD || !SS || !FindDragon(World))
			{
				if (Now - St->StartedAt > 30.0)
				{
					AddError(TEXT("no game world with a dragon after 30 s (run in -game or PIE with the DragonFlight game instance)"));
					return true;
				}
				return false;
			}
			St->PrevMode = GI->GetPlayMode();
			St->PrevSaga = GI->GetActiveSaga();
			SS->DeleteSaga(DragonCore::Save::TestSaga);
			GI->BeginSaga(DragonCore::Save::TestSaga, true);
			SD->SetAutoplay(false);
			if (!SD->StartChapter(TEXT("ch00_test")))
			{
				AddError(TEXT("StartChapter(ch00_test) failed: see the [Story] lines in the log"));
				return Cleanup();
			}
			SD->SetAutoplay(true);
			St->PhaseAt = Now;
			St->Step = 1;
			return false;
		}
		case 1:   // autoplay runs (its own limit is 600 s of game time; this is the real-time guard)
		{
			if (!SD) { AddError(TEXT("the story director went away")); return Cleanup(); }
			if (SD->GetAutoplayResult() == 0)
			{
				if (Now - St->PhaseAt > 660.0)
				{
					AddError(FString::Printf(TEXT("autoplay gave no verdict in 660 s (%s)"), *SD->DescribeForReport()));
					return Cleanup();
				}
				return false;
			}
			TestEqual(TEXT("autoplay verdict"), SD->GetAutoplayResult(), 1);
			TestEqual(TEXT("ending"), SD->GetEndingId().ToString(), FString(TEXT("end_test")));
			AddInfo(SD->GetAutoplayReport());
			St->PhaseAt = Now;
			St->Step = 2;
			return false;
		}
		default:  // the checkpoint writes are asynchronous: let them land, then look on disk
		{
			if (SS && SS->ShouldShowSavingKnot() && Now - St->PhaseAt < 15.0) return false;
			const int32 Written = SS ? SS->ListSaga(DragonCore::Save::TestSaga).Num() : 0;
			TestTrue(*FString::Printf(TEXT("at least one checkpoint written to saga %d (found %d)"), DragonCore::Save::TestSaga, Written), Written >= 1);
			return Cleanup();
		}
		}
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

#endif
