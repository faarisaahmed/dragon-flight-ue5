#include "UI/Screens/SDragonScreen.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUISubsystem.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "Tests/AutomationCommon.h"
#include "UObject/Class.h"
#include "Widgets/SWidget.h"

// DragonFlight.UI.Screens (IMPL_M1C §9.5): under -UiFake data every stacked screen the factory
// knows constructs, names itself, offers an initial focus when it wants a pointer, and leaves the
// stack again (its exit animation finishes and it is dropped); the modal and the veil construct.
// Construction needs no world; the stack half runs on the game world (mini.sh test runs -game) and
// is skipped with a note in a bare editor.

#if WITH_DEV_AUTOMATION_TESTS

#define DRAGON_UI_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonUIScreensTest
{
	/** Every screen that lives on the stack (Veil and Modal have their own layers; Photo has no widget in M1C). */
	const EDragonScreen GStacked[] =
	{
		EDragonScreen::Boot, EDragonScreen::Title, EDragonScreen::MainMenu, EDragonScreen::NewSaga, EDragonScreen::Slots,
		EDragonScreen::Chapters, EDragonScreen::Credits, EDragonScreen::Settings, EDragonScreen::Hub, EDragonScreen::Taken
	};

	FString Name(EDragonScreen S)
	{
		const UEnum* E = StaticEnum<EDragonScreen>();
		return E ? E->GetNameStringByValue((int64)S) : FString::FromInt((int32)S);
	}

	UWorld* FindGameWorld()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World()) return Ctx.World();
		}
		return nullptr;
	}

	FDragonScreenArgs ArgsFor(EDragonScreen S)
	{
		FDragonScreenArgs A;
		A.Saga = 1;
		A.bFromFrontEnd = S != EDragonScreen::Hub && S != EDragonScreen::Taken;
		return A;
	}

	/** The fake switch as the test found it, put back at the end whatever happened. */
	struct FFakeGuard
	{
		bool bWasOn = FDragonUIFake::IsOn();
		EUiFakeScene WasScene = FDragonUIFake::GetScene();
		FFakeGuard()
		{
			FDragonUIFake::SetOn(true);
			FDragonUIFake::SetSagaMode(true);
		}
		void Restore() const
		{
			FDragonUIFake::SetSagaMode(true);
			FDragonUIFake::SetScene(WasScene);
			FDragonUIFake::SetOn(bWasOn);
		}
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonUIScreensTest, "DragonFlight.UI.Screens", DRAGON_UI_TEST_FLAGS)

bool FDragonUIScreensTest::RunTest(const FString& Parameters)
{
	using namespace DragonUIScreensTest;
	FDragonStrings::Load();
	const TSharedRef<FFakeGuard> Fake = MakeShared<FFakeGuard>();

	// --- construction: the factory, with no stack and no world -----------------------------------
	for (const EDragonScreen S : GStacked)
	{
		const TSharedPtr<SDragonScreen> W = FDragonScreenFactory::Make(S, ArgsFor(S));
		if (!TestTrue(FString::Printf(TEXT("%s constructs"), *Name(S)), W.IsValid())) continue;
		TestEqual(FString::Printf(TEXT("%s names itself"), *Name(S)), (int32)W->GetScreenId(), (int32)S);
	}
	TestFalse(TEXT("None has no widget"), FDragonScreenFactory::Make(EDragonScreen::None, FDragonScreenArgs()).IsValid());
	{
		FDragonModalSpec M;
		M.Id = FName(TEXT("test"));
		M.Title = FDragonStrings::Get(FName(TEXT("ui.modal.quit_title.title")));
		FDragonModalOption O;
		O.Label = FDragonStrings::Get(FName(TEXT("ui.modal.stay")));
		O.bDefault = true;
		M.Options.Add(O);
		M.OnChoice = [](int32, bool) {};
		TestTrue(TEXT("the modal constructs"), FDragonScreenFactory::MakeModal(M).IsValid());
		// a veil job that would do nothing: constructing it must not start it (it runs on its layer's tick)
		FDragonVeilJob Job;
		Job.bWaitForWorld = false;
		TestTrue(TEXT("the veil constructs"), FDragonScreenFactory::MakeVeil(Job).IsValid());
	}

	// --- on the stack: open, initial focus, leave --------------------------------------------------
	UWorld* World = FindGameWorld();
	UDragonUISubsystem* UI = World ? UDragonUISubsystem::Get(World) : nullptr;
	if (!UI || !UDragonUISubsystem::IsSlateUI())
	{
		AddInfo(TEXT("no game world with the Slate UI (bare editor or -LegacyHud): the stack half is skipped"));
		Fake->Restore();
		return true;
	}
	const bool bWasShotMode = UI->IsShotMode();
	UI->SetShotMode(true);      // nothing pauses while the test walks the screens
	TArray<TPair<EDragonScreen, TWeakPtr<SDragonScreen>>> Left;
	for (const EDragonScreen S : GStacked)
	{
		UI->ResetTo(S, ArgsFor(S));
		const TSharedPtr<SDragonScreen> Top = UI->GetTopWidget();
		if (!TestTrue(FString::Printf(TEXT("%s is on top after ResetTo"), *Name(S)), Top.IsValid() && UI->GetTop() == S)) continue;
		if (Top->WantsPointer())
		{
			TestTrue(FString::Printf(TEXT("%s has an initial focus"), *Name(S)), Top->GetInitialFocus().IsValid());
			TestTrue(FString::Printf(TEXT("%s gives the subsystem a focus target"), *Name(S)), UI->GetFocusTarget().IsValid());
		}
		Left.Emplace(S, Top);
	}
	UI->ResetTo(EDragonScreen::None);
	TestTrue(TEXT("ResetTo(None) leaves nothing on the stack"), UI->GetTop() == EDragonScreen::None && UI->GetStack().Num() == 0);
	TestFalse(TEXT("flying again: no focus target"), UI->GetFocusTarget().IsValid());

	// The exit animation (Screen, 420 ms) runs on the subsystem's tick: wait, then every screen must
	// be finished with (dropped, or done exiting).
	TWeakObjectPtr<UDragonUISubsystem> WeakUI(UI);
	ADD_LATENT_AUTOMATION_COMMAND(FWaitLatentCommand(1.0f));
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, Left, WeakUI, bWasShotMode, Fake]() -> bool
	{
		for (const TPair<EDragonScreen, TWeakPtr<SDragonScreen>>& P : Left)
		{
			const TSharedPtr<SDragonScreen> W = P.Value.Pin();
			TestTrue(FString::Printf(TEXT("%s finished its exit"), *Name(P.Key)), !W.IsValid() || W->IsExitDone());
		}
		if (UDragonUISubsystem* U = WeakUI.Get()) U->SetShotMode(bWasShotMode);
		Fake->Restore();
		return true;
	}));
	return true;
}

#endif
