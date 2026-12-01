#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCaptivity.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "DragonPerson.h"
#include "DragonRestraintComponent.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"

// Hunt.* developer cheats (IMPL_M2 §11 P3). Not in Shipping: they put nets on him, skip captivity and
// rewrite tuning, none of which a player may do.
//
//   Hunt.Off [0|1]          the hunt does nothing and the camp is hidden (toggle without an argument)
//   Hunt.Reload             re-read Hunt.json and respawn the camp
//   Hunt.Alert              the camp is alerted now (as if the watch had sounded "Sighted")
//   Hunt.Capture            skip to captivity (the last struggle lost)
//   Hunt.Escape             end captivity: free, where he is
//   Hunt.Net [l|r|body]     a hand net on the left/right wing, or a throw-net over him
//   Hunt.Reset              the camp back to the hour's routine
//   Hunt.Freeze [0|1]       hold the hunt still (AutoShot staging); toggle without an argument
//   Hunt.Tune <key> <v>     set a Hunt.json "tuning" value live (HandNetBind, SightMul, ...)

#if !UE_BUILD_SHIPPING

namespace
{
	/** The hunt of a running game world, or nullptr with the reason in the log. */
	UDragonHuntSubsystem* HuntConsole_For(UWorld* World, const TCHAR* Cmd)
	{
		if (!World || !World->IsGameWorld())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Hunt] %s: only in a running game"), Cmd);
			return nullptr;
		}
		UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
		if (!Hunt) UE_LOG(LogDragon, Warning, TEXT("[Hunt] %s: no hunt subsystem in this world"), Cmd);
		return Hunt;
	}

	/** "1"/"on"/"true" or "0"/"off"/"false"; Toggle when absent or unreadable. */
	bool HuntConsole_Flag(const TArray<FString>& Args, bool bCurrent)
	{
		if (Args.Num() == 0) return !bCurrent;
		const FString A = Args[0].ToLower();
		if (A == TEXT("1") || A == TEXT("on") || A == TEXT("true")) return true;
		if (A == TEXT("0") || A == TEXT("off") || A == TEXT("false")) return false;
		return !bCurrent;
	}

	void HuntConsole_SetHidden(UDragonHuntSubsystem* Hunt, bool bHidden)
	{
		for (const TWeakObjectPtr<ADragonHuntStructure>& S : Hunt->GetStructures())
			if (ADragonHuntStructure* A = S.Get())
			{
				A->SetActorHiddenInGame(bHidden);
				A->SetActorEnableCollision(!bHidden);
			}
		for (int32 i = 0; i < Hunt->GetPeople().Num(); ++i)
			if (ADragonPerson* P = Hunt->GetActorFor(i)) P->SetActorHiddenInGame(bHidden);
	}

	void OffCmd(const TArray<FString>& Args, UWorld* World)
	{
		IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(TEXT("Hunt.Disabled"));
		if (!Var) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Off: Hunt.Disabled is not registered")); return; }
		const bool bOff = HuntConsole_Flag(Args, Var->GetInt() != 0);
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Off"));
		if (Hunt && bOff)
		{
			// Leave nothing half-done: no encounter, no nets, no captivity, then hide the camp.
			Hunt->ResetCamp();
			HuntConsole_SetHidden(Hunt, true);
		}
		Var->Set(bOff ? 1 : 0, ECVF_SetByConsole);
		if (Hunt && !bOff) HuntConsole_SetHidden(Hunt, false);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Off: the hunt is %s (the forest clearing stays until the next world)"), bOff ? TEXT("off") : TEXT("on"));
	}

	void ReloadCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Reload"));
		if (!Hunt) return;
		// LoadData takes the old camp down first (the cart points into the old roads), then it is
		// spawned again from the new file. A file with errors leaves no camp (logged).
		if (Hunt->LoadData()) Hunt->SpawnStaticSites();
		else UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Reload: Hunt.json did not load: no camp until it does"));
	}

	void AlertCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Alert"));
		if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return;
		const FName Camp = Args.Num() > 0 ? FName(*Args[0]) : Hunt->GetWorldDef().Camps[0].Id;
		Hunt->ForceAlert(Camp);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Alert: %s roused"), *Camp.ToString());
	}

	void CaptureCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Capture"));
		if (!Hunt) return;
		if (Hunt->GetCaptivity() && Hunt->GetCaptivity()->IsActive())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Capture: already taken"));
			return;
		}
		// As if the last struggle had been lost (the Taken card follows; Break Free plays it out).
		Hunt->OnStruggleEnded(false);
	}

	void EscapeCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Escape"));
		if (!Hunt) return;
		UDragonCaptivity* C = Hunt->GetCaptivity();
		if (!C || !C->IsActive())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Escape: not taken"));
			return;
		}
		// A test shortcut, not an escape: no consequences (no "escapes" count, no flag, no autosave).
		ADragonCageCart* Cart = C->GetCart();
		C->Cancel();
		if (ADragonPawn* Pawn = Hunt->GetPawn())
		{
			if (UDragonRestraintComponent* Rc = Pawn->GetRestraint()) Rc->ClearAll();
			if (Pawn->IsCaptive())
			{
				const FVector At = Cart ? Cart->GetActorLocation() / DragonUnits::M + FVector(0.0, 6.0, 0.0) : Pawn->GetPosM();
				const FVector Ground(At.X, At.Y, Hunt->GetTerrain().HeightAt(At.X, At.Y));
				Pawn->ReleaseCaptive(Ground, Cart ? (float)Cart->GetActorRotation().Yaw : 0.f, Hunt->GetTerrain().DepthAt(At.X, At.Y) > 0.8);
			}
		}
		Hunt->ResetCamp();
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Escape: freed (no consequences)"));
	}

	void NetCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Net"));
		if (!Hunt) return;
		ADragonPawn* Pawn = Hunt->GetPawn();
		UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
		if (!Rc) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Net: no dragon")); return; }
		const FString Where = Args.Num() > 0 ? Args[0].ToLower() : TEXT("l");
		ERestraintKind Kind = ERestraintKind::HandNet;
		ERestraintAttach Attach = ERestraintAttach::WingL;
		EHuntGear Gear = EHuntGear::HandNet;
		if (Where.StartsWith(TEXT("r"))) Attach = ERestraintAttach::WingR;
		else if (Where.StartsWith(TEXT("b"))) { Kind = ERestraintKind::ThrowNet; Attach = ERestraintAttach::Body; Gear = EHuntGear::ThrowNet; }
		else if (!Where.StartsWith(TEXT("l"))) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Net [l|r|body] (got '%s')"), *Where); return; }
		const int32 Id = Rc->DebugAdd(Kind, Attach);
		if (Id <= 0) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Net: refused (captive or struggling)")); return; }
		// A net to drape, so the restraint is seen (and falls or burns when it is shed).
		const FHuntDragonGeometry& G = Hunt->GetGeometry();
		const FVector At = Attach == ERestraintAttach::WingR ? (G.WingRootM[1] + G.WingTipM[1]) * 0.5
			: Attach == ERestraintAttach::WingL ? (G.WingRootM[0] + G.WingTipM[0]) * 0.5 : G.BodyM;
		const int32 Net = Hunt->GetProjectiles().StageNet(Gear, EHuntNetState::Drape, At, G.VelM, 1.f, Attach);
		if (Net != INDEX_NONE) Hunt->GetProjectiles().Drape(Net, Attach, Id);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Net: %s on %s (restraint %d, net %d, bind=%.0f)"), Kind == ERestraintKind::ThrowNet ? TEXT("throw-net") : TEXT("hand net"),
			*Where, Id, Net, Rc->GetBind());
	}

	void ResetCmd(const TArray<FString>& Args, UWorld* World)
	{
		if (UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Reset"))) Hunt->ResetCamp();
	}

	void FreezeCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Freeze"));
		if (!Hunt) return;
		const bool bFreeze = HuntConsole_Flag(Args, Hunt->IsFrozen());
		Hunt->SetFrozen(bFreeze);
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Freeze: %s"), bFreeze ? TEXT("frozen") : TEXT("running"));
	}

	void TuneCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonHuntSubsystem* Hunt = HuntConsole_For(World, TEXT("Hunt.Tune"));
		if (!Hunt) return;
		if (Args.Num() < 2 || !Args[1].IsNumeric())
		{
			FString Now;
			for (const TPair<FName, float>& KV : Hunt->GetWorldDef().Tuning) Now += FString::Printf(TEXT(" %s=%g"), *KV.Key.ToString(), KV.Value);
			UE_LOG(LogDragon, Warning, TEXT("[Hunt] Hunt.Tune <key> <value>   now:%s"), Now.IsEmpty() ? TEXT(" (none)") : *Now);
			return;
		}
		// GetWorldDef is the read API every package uses; a live dial is the one writer, and the def is
		// the subsystem's own non-const member, so writing through it is well defined.
		FHuntWorldDef& Def = const_cast<FHuntWorldDef&>(Hunt->GetWorldDef());
		Def.Tuning.Add(FName(*Args[0]), FCString::Atof(*Args[1]));
		Hunt->RefreshTuning();
		UE_LOG(LogDragon, Log, TEXT("[Hunt] Hunt.Tune %s = %s"), *Args[0], *Args[1]);
	}

	FAutoConsoleCommandWithWorldAndArgs GHuntOffCmd(TEXT("Hunt.Off"),
		TEXT("Hunt.Off [0|1]: the hunt does no work and the camp is hidden (toggles without an argument)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&OffCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntReloadCmd(TEXT("Hunt.Reload"),
		TEXT("Re-read Data/World/Hunt.json and respawn the camp."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&ReloadCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntAlertCmd(TEXT("Hunt.Alert"),
		TEXT("Hunt.Alert [camp]: the camp is alerted now, as if the watch had sounded Sighted."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&AlertCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntCaptureCmd(TEXT("Hunt.Capture"),
		TEXT("Skip to captivity, as if the last struggle had been lost."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CaptureCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntEscapeCmd(TEXT("Hunt.Escape"),
		TEXT("End captivity now: free where the cart is (a test shortcut: no consequences)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&EscapeCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntNetCmd(TEXT("Hunt.Net"),
		TEXT("Hunt.Net [l|r|body]: a hand net on the left or right wing, or a throw-net over him."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&NetCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntResetCmd(TEXT("Hunt.Reset"),
		TEXT("The camp back to the hour's routine (no encounter, no nets, no captivity)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&ResetCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntFreezeCmd(TEXT("Hunt.Freeze"),
		TEXT("Hunt.Freeze [0|1]: hold the hunt still (people, nets, lights); toggles without an argument."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&FreezeCmd));
	FAutoConsoleCommandWithWorldAndArgs GHuntTuneCmd(TEXT("Hunt.Tune"),
		TEXT("Hunt.Tune <key> <value>: a Hunt.json tuning value live (HandNetBind, ThrowNetBind, HandNetRangeM, WindUpS, SightMul, RateMul, ...)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&TuneCmd));
}

#endif
