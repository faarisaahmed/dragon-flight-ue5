#include "DragonStoryDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonSceneDirector.h"
#include "DragonSky.h"
#include "DragonNeedsComponent.h"
#include "DragonStoryRefs.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include <cmath>
#include <string>

// FDragonStoryWorld: the world as story conditions see it (DragonCore::StoryContext). Every getter
// is called many times a tick, so BeginTick caches the pawn, world state and the interact key once
// and the getters only read. Positions are metres on UE axes, the pawn's own GetPosM frame.

void FDragonStoryWorld::BeginTick(UWorld* InWorld)
{
	World = InWorld;
	Pawn.Reset();
	WorldState.Reset();
	bInteractKey = false;
	if (!InWorld) return;

	APlayerController* PC = InWorld->GetFirstPlayerController();
	if (PC) Pawn = Cast<ADragonPawn>(PC->GetPawn());
	if (UGameInstance* GI = InWorld->GetGameInstance()) WorldState = GI->GetSubsystem<UDragonWorldStateSubsystem>();
	if (!Sky.IsValid() || Sky->GetWorld() != InWorld) Sky = ADragonSky::Get(InWorld);
	// Interact = R or the pad's top face button (SYS_UI §5.9), held on player 0. M1C moves this to
	// FDragonActions; until then the keys are read here, once per tick.
	if (PC) bInteractKey = PC->IsInputKeyDown(EKeys::R) || PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Top);
}

ADragonPawn* FDragonStoryWorld::GetPawn() const
{
	if (ADragonPawn* P = Pawn.Get()) return P;
	// Outside a tick (a resume while a save applies) nothing is cached yet: ask the world.
	const UWorld* W = World.Get();
	const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
	return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
}

UDragonWorldStateSubsystem* FDragonStoryWorld::GetWorldState() const
{
	if (UDragonWorldStateSubsystem* WS = WorldState.Get()) return WS;
	return Owner ? UDragonWorldStateSubsystem::Get(Owner) : nullptr;
}

DragonCore::Vec3 FDragonStoryWorld::DragonPosM() const
{
	const ADragonPawn* P = GetPawn();
	return P ? DragonBridge::ToVec3(P->GetPosM()) : DragonCore::Vec3();
}

double FDragonStoryWorld::DragonAglM() const
{
	const ADragonPawn* P = GetPawn();
	return P ? static_cast<double>(P->GetAGL()) : 0.0;
}

double FDragonStoryWorld::DragonSpeedMS() const
{
	// On foot GetSpeedMS is the signed walk speed along his heading: backing up is still moving.
	const ADragonPawn* P = GetPawn();
	return P ? std::fabs(static_cast<double>(P->GetSpeedMS())) : 0.0;
}

bool FDragonStoryWorld::IsGrounded() const
{
	const ADragonPawn* P = GetPawn();
	return P && P->IsGrounded();
}

bool FDragonStoryWorld::IsSwimming() const
{
	const ADragonPawn* P = GetPawn();
	return P && P->IsSwimming();
}

double FDragonStoryWorld::HourOfDay() const
{
	const ADragonSky* S = Sky.Get();
	return S ? static_cast<double>(S->Hours) : 12.0;
}

bool FDragonStoryWorld::IsInteractDown() const
{
	return bInteractKey || bAutoInteract;
}

int FDragonStoryWorld::GetFlag(const std::string& Name) const
{
	const UDragonWorldStateSubsystem* WS = GetWorldState();
	return WS ? WS->GetFlag(DragonBridge::ToName(Name)) : 0;
}

double FDragonStoryWorld::GetRegard(const std::string& PlaceId) const
{
	const UDragonWorldStateSubsystem* WS = GetWorldState();
	return WS ? static_cast<double>(WS->GetRegard(DragonBridge::ToName(PlaceId))) : 0.0;
}

int FDragonStoryWorld::CountKin() const
{
	const UDragonWorldStateSubsystem* WS = GetWorldState();
	return WS ? WS->CountAtLeast(EDragonRegardTier::Kin) : 0;
}

bool FDragonStoryWorld::IsDiscovered(const std::string& Id) const
{
	const UDragonWorldStateSubsystem* WS = GetWorldState();
	return WS && WS->IsDiscovered(DragonBridge::ToName(Id));
}

bool FDragonStoryWorld::IsScenePlaying() const
{
	const UWorld* W = World.Get();
	return W && ADragonSceneDirector::IsScenePlaying(W);
}

bool FDragonStoryWorld::IsLinePlaying() const
{
	const UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(World.Get());
	return D && D->IsBusy();
}

bool FDragonStoryWorld::ResolvePoint(const std::string& Ref, DragonCore::Vec3& OutM) const
{
	const UWorld* W = World.Get();
	const UGameInstance* GI = W ? W->GetGameInstance() : (Owner ? Owner->GetGameInstance() : nullptr);
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS || !WS->IsLoaded()) return false;

	// World.json is in centimetres; story data is in metres.
	if (Ref == "home") { OutM = DragonBridge::ToVec3(WS->GetHome() / DragonUnits::M); return true; }
	if (Ref == "spawn") { OutM = DragonBridge::ToVec3(WS->GetSpawn() / DragonUnits::M); return true; }
	if (Ref.compare(0, 5, "isle:") == 0)
	{
		// Islands are still named by the bake (World.json); WorldKeys.csv maps our ids onto them.
		const FString WorldName = FDragonIds::ToWorldIsland(DragonBridge::ToName(Ref.substr(5)));
		if (WorldName.IsEmpty()) return false;
		for (const FDragonIsland& I : WS->GetIslands())
		{
			if (I.Name != WorldName) continue;
			OutM = DragonCore::Vec3(I.Centre.X / DragonUnits::M, I.Centre.Y / DragonUnits::M, 0.0);
			return true;
		}
	}
	// M5: "lair:<id>[.part]" and "place:<id>" (DragonStoryRefs).
	if (Ref.compare(0, 5, "lair:") == 0 || Ref.compare(0, 6, "place:") == 0)
	{
		FVector P;
		const UObject* Ctx = W ? static_cast<const UObject*>(W) : static_cast<const UObject*>(Owner);
		if (!DragonStoryRefs::Resolve(Ctx, DragonBridge::ToF(Ref), P)) return false;
		OutM = DragonBridge::ToVec3(P);
		return true;
	}
	return false;
}

bool FDragonStoryWorld::IsPerched() const
{
	const ADragonPawn* P = GetPawn();
	return P && P->IsPerched();
}

bool FDragonStoryWorld::IsSprawled() const
{
	const ADragonPawn* P = GetPawn();
	return P && P->IsSprawled();
}

double FDragonStoryWorld::GetNeed(const std::string& Name) const
{
	const ADragonPawn* P = GetPawn();
	const UDragonNeedsComponent* N = P ? P->GetNeeds() : nullptr;
	if (!N) return 0.0;
	if (Name == "fed") return N->GetFed01() * 100.0;
	if (Name == "wind") return N->GetWind01() * 100.0;
	if (Name == "wear") return N->GetWeariness01() * 100.0;
	if (Name == "wet") return N->GetWet01();
	return 0.0;
}
