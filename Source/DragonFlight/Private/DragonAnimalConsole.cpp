#include "DragonFlight.h"
#include "DragonFlock.h"
#include "DragonGrabComponent.h"
#include "DragonLair.h"
#include "DragonPawn.h"
#include "DragonPlaces.h"
#include "DragonPlacesSubsystem.h"
#include "Core/DragonLairCore.h"
#include "Core/DragonPerchCore.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

// Developer console commands for M4b (Docs/Design/IMPL_M4.md §11.8). Not in Shipping.

#if !UE_BUILD_SHIPPING

namespace
{
	ADragonPawn* ConsolePawn(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	// DF.Perch: the perch assist onto the nearest perch top within 300 m (from wherever he is).
	void PerchCmd(const TArray<FString>&, UWorld* World)
	{
		ADragonPawn* P = ConsolePawn(World);
		const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(World);
		if (!P || !PS) return;
		const DragonCore::Places::Place* Top = PS->GetIndex().Nearest(P->GetPosM().X, P->GetPosM().Y, 300.0, DragonCore::Perch::PerchKinds());
		if (!Top) { UE_LOG(LogDragon, Display, TEXT("[Places] DF.Perch: no perch within 300 m")); return; }
		P->BeginPerch(FVector(Top->PosM.X, Top->PosM.Y, Top->PosM.Z), P->GetActorRotation().Yaw, FName(*FString(Top->Id.c_str())));
	}

	void ShakeCmd(const TArray<FString>&, UWorld* World)
	{
		if (ADragonPawn* P = ConsolePawn(World)) P->ShakeSpray(true);
	}

	// DF.Rest [lair id]: onto that lair's bed (default: the nearest) and to sleep.
	void RestCmd(const TArray<FString>& Args, UWorld* World)
	{
		ADragonPawn* P = ConsolePawn(World);
		if (!P || !World) return;
		ADragonLair* Best = nullptr;
		double BestD = 1e18;
		for (TActorIterator<ADragonLair> It(World); It; ++It)
		{
			if (Args.Num() && It->GetLairId() != FName(*Args[0])) continue;
			const double D = FVector::Dist2D(It->GetBedM(), P->GetPosM());
			if (It->IsBuilt() && D < BestD) { BestD = D; Best = *It; }
		}
		if (!Best) { UE_LOG(LogDragon, Display, TEXT("[Lair] DF.Rest: no lair built")); return; }
		P->PhotoGround(Best->GetBedM(), Best->GetBedYawDeg());
		P->TeleportToM(Best->GetBedM() + FVector(0.0, 0.0, 0.05), false);   // under the lip, not on it
		Best->Rest(true);
	}

	// DF.Startle: the nearest colony's wave, from the nest nearest him.
	void StartleCmd(const TArray<FString>&, UWorld* World)
	{
		ADragonPawn* P = ConsolePawn(World);
		ADragonFlocks* F = ADragonFlocks::Get(World);
		if (!P || !F) return;
		double D = 0.0;
		const int32 I = F->NearestColony(P->GetPosM(), &D);
		if (I >= 0) F->StartleColony(I, P->GetPosM());
		UE_LOG(LogDragon, Display, TEXT("[Flock] DF.Startle: colony %d at %.0f m"), I, D);
	}

	// DF.Creel: a creel (with a passenger) at his feet, or into his claws if he is flying.
	void CreelCmd(const TArray<FString>&, UWorld* World)
	{
		ADragonPawn* P = ConsolePawn(World);
		if (!P || !World) return;
		ADragonCreel* C = World->SpawnActor<ADragonCreel>();
		if (!C) return;
		if (!P->IsGrounded() && P->GetGrab()) P->GetGrab()->PickUp(C);
		else C->PlaceOnGround(P->GetPosM() + FVector(4.0, 0.0, 0.0), P->GetActorRotation().Yaw);
	}

	FAutoConsoleCommandWithWorldAndArgs GPerchCmd(TEXT("DF.Perch"), TEXT("The perch assist onto the nearest perch top within 300 m."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&PerchCmd));
	FAutoConsoleCommandWithWorldAndArgs GShakeCmd(TEXT("DF.Shake"), TEXT("He shakes the spray off (sheds a third of the wet)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&ShakeCmd));
	FAutoConsoleCommandWithWorldAndArgs GRestCmd(TEXT("DF.Rest"), TEXT("Onto a lair's bed and to sleep (rest-to-time, rest-save): DF.Rest [lair_mavastakkr]."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&RestCmd));
	FAutoConsoleCommandWithWorldAndArgs GStartleCmd(TEXT("DF.Startle"), TEXT("Start the nearest seabird colony's startle wave."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&StartleCmd));
	FAutoConsoleCommandWithWorldAndArgs GCreelCmd(TEXT("DF.Creel"), TEXT("A creel with a passenger at his feet (or in his claws when flying)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CreelCmd));
}

#endif
