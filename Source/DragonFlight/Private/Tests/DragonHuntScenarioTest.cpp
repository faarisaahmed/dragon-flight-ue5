#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "DragonHuntSubsystem.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Misc/AutomationTest.h"

// DragonFlight.Hunt.Scenario.* (FIX_Pass2 §1): M6b's gear exercised in the running game by the scripted scenarios of
// DragonHuntScenario.cpp (the harpoon and its drogue, a drop-net on a plunge, a net-curtain, Bracketing's pairs, the
// word-boats, Gauti's hounds and his reading of tracks, a Reach 2 falcon patrol). Each starts its scenario and waits for
// the verdict; the steps are in the log as "[Scenario] <name> ...". Run on the mini:
//   Tools/mini.sh test DragonFlight.Hunt.Scenario scen
// (the same in a game run, one after another: Tools/mini.sh game scen -HuntScenario=all -HuntScenarioQuit -NoSound)

#if WITH_DEV_AUTOMATION_TESTS

#define DRAGON_SCN_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonHuntScenarioTest
{
	UWorld* FindGameWorld()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World()) return Ctx.World();
		return nullptr;
	}

	/** Starts the scenario once the hunt's M6b sites are up, then waits for its verdict (free flight only). */
	void Run(FAutomationTestBase* Test, const FString& Name, double LimitS)
	{
		struct FState { bool bStarted = false; double T0 = 0.0; double StartedAt = 0.0; };
		TSharedRef<FState> St = MakeShared<FState>();
		St->T0 = FPlatformTime::Seconds();
		auto Step = [Test, Name, LimitS, St]() -> bool
		{
			UWorld* World = FindGameWorld();
			UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
			if (UDragonHuntSubsystem::IsHuntDisabled()) { Test->AddWarning(TEXT("the hunt is off (-NoHunt)")); return true; }
			if (!St->bStarted)
			{
				const UDragonGameInstance* GI = World ? Cast<UDragonGameInstance>(World->GetGameInstance()) : nullptr;
				if (!Hunt || !Hunt->IsScenarioReady() || (GI && GI->GetPlayMode() == EDragonPlayMode::Saga))
				{
					if (FPlatformTime::Seconds() - St->T0 > 60.0) { Test->AddError(TEXT("no free-flight world with the M6b sites after 60 s (run it in -game)")); return true; }
					return false;
				}
				if (!Hunt->StartScenario(Name)) { Test->AddError(FString::Printf(TEXT("could not start scenario %s"), *Name)); return true; }
				St->bStarted = true;
				St->StartedAt = FPlatformTime::Seconds();
				return false;
			}
			if (!Hunt) { Test->AddError(TEXT("the world went away")); return true; }
			FString Verdict;
			const int32 Status = Hunt->GetScenarioStatus(&Verdict);
			if (Status == 0)
			{
				if (FPlatformTime::Seconds() - St->StartedAt > LimitS) { Test->AddError(FString::Printf(TEXT("%s: no verdict after %.0f s (real time)"), *Name, LimitS)); return true; }
				return false;
			}
			if (Status > 0) Test->AddInfo(FString::Printf(TEXT("%s: %s"), *Name, *Verdict));
			else Test->AddError(FString::Printf(TEXT("%s FAILED: %s"), *Name, *Verdict));
			return true;
		};
		FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShareable(new FFunctionLatentCommand(Step)));
	}
}

// (M8a) UE 5.8's renderer ensure on evicted ray-tracing geometry (`!Geometry->IsEvicted()`: here the curtain's net sheet,
// "Sheet6", made visible on its first frame) began failing Curtain on the mini on 2026-12-03 - on the committed build as
// well as M8a's (IMPL_M8 §10) - although the scenario itself passes. As DragonFlight.Story.Autoplay does (FIX_Pass2 §1
// item 9), that one engine ensure (its header, condition, "is evicted" line and stack) is downgraded to info; any other
// error, including any other ensure, still fails the scenario.
class FDragonScnTestBase : public FAutomationTestBase
{
public:
	FDragonScnTestBase(const FString& InName, const bool bInComplexTask) : FAutomationTestBase(InName, bInComplexTask) {}
	virtual void AddEvent(const FAutomationEvent& InEvent, int32 StackOffset = 0, bool bCaptureStack = false) override
	{
		if (InEvent.Type == EAutomationEventType::Error && InEvent.Message.StartsWith(TEXT("LogOutputDevice:")))
		{
			const FString M = InEvent.Message.Mid(16).TrimStartAndEnd();
			const bool bEvictedEnsure = M.IsEmpty() || M.Contains(TEXT("Handled ensure")) || M.Contains(TEXT("!Geometry->IsEvicted()"))
				|| (M.Contains(TEXT("ray tracing instance skipped")) && M.Contains(TEXT("is evicted"))) || M.StartsWith(TEXT("Stack:")) || M.StartsWith(TEXT("[Callstack]"));
			if (bEvictedEnsure)
			{
				FAutomationEvent Info = InEvent;
				Info.Type = EAutomationEventType::Info;
				FAutomationTestBase::AddEvent(Info, StackOffset, bCaptureStack);
				return;
			}
		}
		FAutomationTestBase::AddEvent(InEvent, StackOffset, bCaptureStack);
	}
};

#define DRAGON_SCN_TEST(Class, Pretty, Scn, Limit) \
	IMPLEMENT_CUSTOM_SIMPLE_AUTOMATION_TEST(Class, FDragonScnTestBase, "DragonFlight.Hunt.Scenario." Pretty, DRAGON_SCN_TEST_FLAGS) \
	bool Class::RunTest(const FString& Parameters) { DragonHuntScenarioTest::Run(this, TEXT(Scn), Limit); return true; }

DRAGON_SCN_TEST(FDragonScnHarpoon, "Harpoon", "harpoon", 400.0)
DRAGON_SCN_TEST(FDragonScnHarpoonRoll, "HarpoonRoll", "harpoon_roll", 400.0)
DRAGON_SCN_TEST(FDragonScnDropNet, "DropNet", "dropnet", 400.0)
DRAGON_SCN_TEST(FDragonScnCurtain, "Curtain", "curtain", 400.0)
DRAGON_SCN_TEST(FDragonScnBracketing, "Bracketing", "bracketing", 400.0)
DRAGON_SCN_TEST(FDragonScnWordBoat, "WordBoat", "wordboat", 400.0)
DRAGON_SCN_TEST(FDragonScnHounds, "Hounds", "hounds", 700.0)
DRAGON_SCN_TEST(FDragonScnFalconPatrol, "FalconPatrol", "falcon_patrol", 700.0)

#endif // WITH_DEV_AUTOMATION_TESTS
