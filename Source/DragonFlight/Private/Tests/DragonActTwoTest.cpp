#include "DragonActTwo.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFire.h"
#include "DragonFlightModel.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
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
// The nets (DragonFlight.Story.Ch06Nets, IMPL_M8 §15): the fowlers on their ropes; he hovers 34 m out from Tóki's rope (rope_2,
// rope_4, rope_5 in reach): a fowler casts a real hand fleyg-net (the hunt's projectile) off the ledge, it drapes a wing (bind > 0); he flies out to
// sea and rolls: the net comes off (a shed); Tóki never casts (toki.refused).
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

IMPLEMENT_CUSTOM_SIMPLE_AUTOMATION_TEST(FDragonFowlNetsTest, FDragonActTwoTestBase, "DragonFlight.Story.Ch06Nets", DRAGON_ACT2_TEST_FLAGS)

bool FDragonFowlNetsTest::RunTest(const FString& Parameters)
{
	using namespace DragonActTwoTest;
	struct FState
	{
		int32 Step = 0; double T0 = 0.0; int32 Capture0 = 0; FVector HoldM = FVector::ZeroVector, AwayM = FVector::ZeroVector;
		float MaxBind = 0.f; int32 CastsAtHit = 0; float RollT = -1.f, RollCool = 0.f; int32 Rolls = 0;
		ADragonPawn::FDragonScript Script;
	};
	TSharedRef<FState> St = MakeShared<FState>();
	St->T0 = FPlatformTime::Seconds();
	auto Step = [this, St]() -> bool
	{
		const double Now = FPlatformTime::Seconds();
		UWorld* W = GameWorld();
		ADragonPawn* P = Dragon(W);
		UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(W);
		UDragonWorldStateSubsystem* WS = W ? UDragonWorldStateSubsystem::Get(W) : nullptr;
		UDragonRestraintComponent* Rc = P ? P->GetRestraint() : nullptr;
		auto Done = [&]() -> bool
		{
			if (A2) A2->StoryCommand(TEXT("act2:off"));
			if (Rc) Rc->ResetAll();
			if (UDragonHuntSubsystem* H = W ? UDragonHuntSubsystem::Get(W) : nullptr) H->GetProjectiles().Reset();
			Release(P);
			if (WS)
			{
				for (const TCHAR* Fl : { TEXT("fowlers.on"), TEXT("toki.refused"), TEXT("fowl.casts"), TEXT("fowl.hits"), TEXT("fowl.misses"), TEXT("fowl.sheds") }) WS->SetFlag(FName(Fl), 0);
				WS->SetFlag(FName(TEXT("hunt_capture")), St->Capture0);
			}
			return true;
		};
		if (St->Step == 0)
		{
			if (!W || !P || !A2 || !WS || !Rc || !UDragonHuntSubsystem::Get(W))
			{
				if (Now - St->T0 > 30.0) { AddError(TEXT("no game world with a dragon and the hunt after 30 s")); return true; }
				return false;
			}
			if (UDragonHuntSubsystem::IsHuntDisabled()) { AddError(TEXT("the hunt is disabled (-NoHunt): no nets fly")); return true; }
			St->Capture0 = WS->GetFlag(FName(TEXT("hunt_capture")));
			WS->SetFlag(FName(TEXT("hunt_capture")), 1);   // a saga before Ch V lets no net bind (C10); Ch VI is after it
			Rc->ResetAll();
			A2->StoryCommand(TEXT("fowlers:on"));
			// 34 m out from Tóki's rope: rope_2, rope_4 and rope_5 within reach (24-49 m), Tóki's within the 60 m of his refusal
			FVector T3, Anchor;
			if (!A2->GetPoint(FName(TEXT("toki")), T3) || !A2->GetPoint(FName(TEXT("anchor2")), Anchor)) { AddError(TEXT("no Tóki's rope (Data/Sites/fuglabjarg.json?)")); return Done(); }
			const FVector Out = (T3 - Anchor).GetSafeNormal2D();
			St->HoldM = T3 + Out * 34.0;
			St->AwayM = T3 + Out * 3000.0;
			Hover(P, St->HoldM);
			St->Step = 1;
			St->T0 = Now;
			return false;
		}
		if (!P || !A2 || !WS || !Rc) { AddError(TEXT("the world went away")); return true; }
		St->MaxBind = FMath::Max(St->MaxBind, Rc->GetBind());
		if (St->Step == 1)
		{
			// hovering off the face until a fowler's net drapes him
			if (A2->GetFowlHits() >= 1 && Rc->IsBound())
			{
				St->CastsAtHit = A2->GetFowlCasts();
				AddInfo(FString::Printf(TEXT("hit after %d cast(s) (%d missed) in %.1f s, bind %.1f"), St->CastsAtHit, A2->GetFowlMisses(), Now - St->T0, Rc->GetBind()));
				P->PhotoPose(P->GetPosM(), FMath::RadiansToDegrees(FMath::Atan2((float)(St->AwayM.Y - P->GetPosM().Y), (float)(St->AwayM.X - P->GetPosM().X))));
				P->PhotoSpeed(20.f);
				St->Script = ADragonPawn::FDragonScript();
				St->Script.bOn = true;
				St->Step = 2;
				St->T0 = Now;
				return false;
			}
			if (Now - St->T0 > 40.0)
			{
				AddError(FString::Printf(TEXT("no fowler's net held him in 40 s (casts %d, hits %d, misses %d)"), A2->GetFowlCasts(), A2->GetFowlHits(), A2->GetFowlMisses()));
				return Done();
			}
			Hover(P, St->HoldM);
			return false;
		}
		// out to sea at speed; past the hit's snare he rolls (a player's double tap of the knife key) until the net is off
		const float Dt = W->GetDeltaSeconds();
		const FVector D = P->GetPosM();
		ADragonPawn::FDragonScript& Sc = St->Script;
		const FDragonFlightModel& F = P->GetFlight();
		const float Want = FMath::Atan2((float)(St->AwayM.X - D.X), (float)(St->AwayM.Y - D.Y));
		Sc.bOn = true;
		Sc.Turn = FMath::Clamp(FDragonFlightModel::AngleDelta(F.Heading, Want) * 1.2f, -0.5f, 0.5f);
		Sc.Vertical = FMath::Clamp((float)((St->HoldM.Z - D.Z) * 0.06), -0.5f, 0.5f);
		Sc.Move = 0.8f;
		St->RollCool = FMath::Max(0.f, St->RollCool - Dt);
		if (Now - St->T0 > 3.2 && Rc->IsBound() && St->RollT < 0.f && St->RollCool <= 0.f) { St->RollT = 0.f; ++St->Rolls; }
		Sc.Knife = 0;
		if (St->RollT >= 0.f)
		{
			const float RT = St->RollT;
			Sc.Knife = (RT < 0.08f || (RT >= 0.16f && RT < 0.24f)) ? 1 : 0;
			St->RollT += Dt;
			if (St->RollT >= 0.26f) { St->RollT = -1.f; St->RollCool = 0.9f; Sc.Knife = 0; }
		}
		P->EditScript() = Sc;
		if ((A2->GetFowlSheds() >= 1 && !Rc->IsBound()) || Now - St->T0 > 20.0)
		{
			TestTrue(TEXT("a fowler cast a real net (fowl.casts)"), A2->GetFowlCasts() >= 1 && WS->GetFlag(FName(TEXT("fowl.casts"))) >= 1);
			TestTrue(TEXT("it hit and bound him (bind > 0)"), A2->GetFowlHits() >= 1 && St->MaxBind > 0.f);
			TestTrue(*FString::Printf(TEXT("he rolled it off (sheds %d after %d roll(s), bind %.1f)"), A2->GetFowlSheds(), St->Rolls, Rc->GetBind()), A2->GetFowlSheds() >= 1 && !Rc->IsBound());
			TestEqual(TEXT("Tóki refused (toki.refused)"), WS->GetFlag(FName(TEXT("toki.refused"))), 1);
			TestEqual(TEXT("no net cast while he was netted"), A2->GetFowlCasts(), St->CastsAtHit);
			AddInfo(FString::Printf(TEXT("casts %d hits %d misses %d sheds %d, rolls %d, max bind %.1f, %.1f s after the hit"), A2->GetFowlCasts(), A2->GetFowlHits(),
				A2->GetFowlMisses(), A2->GetFowlSheds(), St->Rolls, St->MaxBind, Now - St->T0));
			return Done();
		}
		return false;
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

#endif
