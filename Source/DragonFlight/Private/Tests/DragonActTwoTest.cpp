#include "DragonActTwo.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFire.h"
#include "DragonPawn.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonFireCore.h"
#include "Core/DragonRescueCore.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Misc/AutomationTest.h"

// DragonFlight.Story.Ch06Fire and DragonFlight.Story.Ch06Hover (IMPL_M8 §9): the two Ch VI counters the story's autoplay does not
// exercise, flown for real in the game world. The fire: Mýrey's heather fired by the turf-cutters' brands; the dragon posed
// hovering 6 m over a burning cell (his own downwash, ADragonPawn::GetDownwash, does the work) until he has put a cell out.
// The rescue: Kolbeinn's rope parted; once he is in the surf the dragon hovers 8 m over him (too high to pluck) until the
// crew haul him up on the trailing rope: saved by hover, Ketill's harbour's Regard +6.
// Run on the mini: Tools/mini.sh test DragonFlight.Story.Ch06 act2.

#if WITH_DEV_AUTOMATION_TESTS

#define DRAGON_ACT2_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

// They teleport him to Mýrey and Fuglabjarg, so (as DragonFlight.Story.Autoplay does, FIX_Pass2 §1 item 9) UE 5.8's one
// renderer ensure on evicted ray-tracing geometry after a teleport is downgraded to info; any other error still fails them.
// Named DragonFlight.Story.Ch06* so they run after the hunt scenarios (the run order is alphabetical).
class FDragonActTwoTestBase : public FAutomationTestBase
{
public:
	FDragonActTwoTestBase(const FString& InName, const bool bInComplexTask) : FAutomationTestBase(InName, bInComplexTask) {}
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

namespace DragonActTwoTest
{
	UWorld* GameWorld()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World()) return Ctx.World();
		return nullptr;
	}
	ADragonPawn* Dragon(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
	double Ground(UWorld* W, double X, double Y)
	{
		const UDragonWorldSubsystem* WS = W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		return WS ? FMath::Max(0.0, WS->HeightAt(X * 100.0, Y * 100.0) / 100.0) : 0.0;
	}
	void Hover(ADragonPawn* P, const FVector& AtM)
	{
		P->PhotoPose(AtM, 90.f);
		P->PhotoSpeed(0.f);
		ADragonPawn::FDragonScript Sc;
		Sc.bOn = true;
		Sc.Move = 0.f;
		P->SetScript(Sc);
	}
	void Release(ADragonPawn* P) { if (P) P->SetScript(ADragonPawn::FDragonScript()); }
}

IMPLEMENT_CUSTOM_SIMPLE_AUTOMATION_TEST(FDragonFireDownwashTest, FDragonActTwoTestBase, "DragonFlight.Story.Ch06Fire", DRAGON_ACT2_TEST_FLAGS)

bool FDragonFireDownwashTest::RunTest(const FString& Parameters)
{
	using namespace DragonActTwoTest;
	struct FState { int32 Step = 0; double T0 = 0.0; float MaxWash = 0.f; };
	TSharedRef<FState> St = MakeShared<FState>();
	St->T0 = FPlatformTime::Seconds();
	auto Step = [this, St]() -> bool
	{
		const double Now = FPlatformTime::Seconds();
		UWorld* W = GameWorld();
		ADragonPawn* P = Dragon(W);
		UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(W);
		if (St->Step == 0)
		{
			if (!W || !P || !A2)
			{
				if (Now - St->T0 > 30.0) { AddError(TEXT("no game world with a dragon after 30 s")); return true; }
				return false;
			}
			A2->StoryCommand(TEXT("myrey:brands"));
			if (!ADragonHeatherFire::Find(W)) { AddError(TEXT("no heather fire after myrey:brands (Data/Sites/myrey.json?)")); return true; }
			St->Step = 1;
			St->T0 = Now;
			return false;
		}
		ADragonHeatherFire* F = ADragonHeatherFire::Find(W);
		if (!F || !P || !A2) { AddError(TEXT("the fire or the dragon went away")); return true; }
		const DragonCore::Fire::Grid& G = F->GetGrid();
		// over the burning cell nearest him, 6 m up, still: his downwash on it
		int32 Best = -1;
		double BestD = 1e18;
		for (int32 k = 0; k < G.Num(); ++k)
			if (G.At(k).S == DragonCore::Fire::CellState::Burning)
			{
				const DragonCore::Vec3 C = G.CellCentre(k);
				const double D = FVector::Dist2D(P->GetPosM(), FVector(C.X, C.Y, 0.0));
				if (D < BestD) { BestD = D; Best = k; }
			}
		FVector WashC;
		St->MaxWash = FMath::Max(St->MaxWash, P->GetDownwash(WashC));
		if (G.GetPutOutCount() >= 1 || Best < 0 || Now - St->T0 > 45.0)
		{
			TestTrue(TEXT("his downwash reached the fire (Wash01 > 0.15 hovering 6 m up)"), St->MaxWash > 0.15f);
			TestTrue(*FString::Printf(TEXT("he put out a burning cell with his wings (put out %d, burning %d, %.0f s)"), G.GetPutOutCount(), G.CountBurning(), Now - St->T0),
				G.GetPutOutCount() >= 1);
			AddInfo(FString::Printf(TEXT("downwash max %.2f, put out %d, burning %d, burnt %d"), St->MaxWash, G.GetPutOutCount(), G.CountBurning(), G.CountBurnt()));
			A2->StoryCommand(TEXT("act2:off"));
			Release(P);
			if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(W))
				for (const TCHAR* Fl : { TEXT("fire.putout"), TEXT("fire.out"), TEXT("fire.burntout"), TEXT("fire.burning"), TEXT("myrey.brands") }) WS->SetFlag(FName(Fl), 0);
			return true;
		}
		const DragonCore::Vec3 C = G.CellCentre(Best);
		Hover(P, FVector(C.X, C.Y, Ground(W, C.X, C.Y) + 6.0));
		return false;
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

IMPLEMENT_CUSTOM_SIMPLE_AUTOMATION_TEST(FDragonRescueHoverTest, FDragonActTwoTestBase, "DragonFlight.Story.Ch06Hover", DRAGON_ACT2_TEST_FLAGS)

bool FDragonRescueHoverTest::RunTest(const FString& Parameters)
{
	using namespace DragonActTwoTest;
	namespace Re = DragonCore::Rescue;
	struct FState { int32 Step = 0; double T0 = 0.0; float Regard0 = 0.f; };
	TSharedRef<FState> St = MakeShared<FState>();
	St->T0 = FPlatformTime::Seconds();
	auto Step = [this, St]() -> bool
	{
		const double Now = FPlatformTime::Seconds();
		UWorld* W = GameWorld();
		ADragonPawn* P = Dragon(W);
		UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(W);
		UDragonWorldStateSubsystem* WS = W ? UDragonWorldStateSubsystem::Get(W) : nullptr;
		auto Done = [&]() -> bool
		{
			if (A2) A2->StoryCommand(TEXT("act2:off"));
			Release(P);
			if (WS)
			{
				for (const TCHAR* Fl : { TEXT("kolbeinn_saved"), TEXT("kolbeinn_left"), TEXT("kolbeinn.how"), TEXT("kolbeinn.fell"), TEXT("fowlers.on") }) WS->SetFlag(FName(Fl), 0);
				WS->AddRegard(FName(TEXT("place_ketilshofn")), St->Regard0 - WS->GetRegard(FName(TEXT("place_ketilshofn"))));
			}
			return true;
		};
		if (St->Step == 0)
		{
			if (!W || !P || !A2 || !WS)
			{
				if (Now - St->T0 > 30.0) { AddError(TEXT("no game world with a dragon after 30 s")); return true; }
				return false;
			}
			St->Regard0 = WS->GetRegard(FName(TEXT("place_ketilshofn")));
			FVector K;
			A2->GetPoint(FName(TEXT("kolbeinn")), K);
			Hover(P, K + FVector(40.0, 0.0, 30.0));   // out over the swell, clear of him while he falls
			A2->StoryCommand(TEXT("kolbeinn:part"));
			St->Step = 1;
			St->T0 = Now;
			return false;
		}
		if (!P || !A2 || !WS) { AddError(TEXT("the world went away")); return true; }
		const Re::Phase Ph = A2->GetKolbeinn().GetPhase();
		if (Ph == Re::Phase::Falling || Ph == Re::Phase::Hanging)
		{
			if (Now - St->T0 > 20.0) { AddError(TEXT("Kolbeinn never reached the surf")); return Done(); }
			return false;
		}
		if (A2->GetKolbeinn().IsDone() || Now - St->T0 > 60.0)
		{
			TestEqual(TEXT("saved"), WS->GetFlag(FName(TEXT("kolbeinn_saved"))), 1);
			TestEqual(TEXT("by hover (kolbeinn.how 1)"), WS->GetFlag(FName(TEXT("kolbeinn.how"))), 1);
			TestEqual(TEXT("not left"), WS->GetFlag(FName(TEXT("kolbeinn_left"))), 0);
			TestTrue(TEXT("Ketill's harbour's Regard +6"), WS->GetRegard(FName(TEXT("place_ketilshofn"))) >= St->Regard0 + 5.9f);
			AddInfo(FString::Printf(TEXT("phase %hs by %hs after %.1f s"), Re::PhaseName(A2->GetKolbeinn().GetPhase()), Re::HowName(A2->GetKolbeinn().GetHow()), Now - St->T0));
			return Done();
		}
		// in the surf: hover 8 m over him (above the pluck band, inside the hold band), following his drift
		const FVector K = DragonBridge::ToFVector(A2->GetKolbeinn().GetPos());
		Hover(P, FVector(K.X + 1.0, K.Y, 8.0));
		return false;
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

#endif
