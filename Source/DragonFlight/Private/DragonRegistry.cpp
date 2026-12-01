#include "DragonRegistry.h"
#include "DragonFlight.h"
#include "DragonFX.h"
#include "DragonPawn.h"
#include "DragonScatter.h"
#include "DragonSceneDirector.h"
#include "DragonSea.h"
#include "DragonSky.h"
#include "DragonVillage.h"
#include "DragonWake.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "Kismet/GameplayStatics.h"

namespace
{
	/**
	 * Keeps the first live actor of a kind. There is one of each in the game; if a second ever
	 * appears, the first one stays, matching what the old "first TActorIterator hit" getters did
	 * for actors that were present from the start.
	 */
	template <typename T>
	void DragonReg_Keep(TWeakObjectPtr<T>& Slot, T* A)
	{
		if (!Slot.IsValid()) Slot = A;
		else if (Slot.Get() != A) UE_LOG(LogDragon, Verbose, TEXT("[Registry] a second %s (%s) ignored"), *T::StaticClass()->GetName(), *A->GetName());
	}

	template <typename T>
	void DragonReg_Drop(TWeakObjectPtr<T>& Slot, const AActor* A)
	{
		if (Slot.Get() == A) Slot.Reset();
	}
}

UDragonRegistry* UDragonRegistry::Get(const UObject* WorldContext)
{
	if (!WorldContext) return nullptr;
	UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDragonRegistry>() : nullptr;
}

bool UDragonRegistry::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Game and PIE worlds only: the editor builder's and preview worlds have no singletons to find.
	const UWorld* W = Cast<UWorld>(Outer);
	return W && (W->WorldType == EWorldType::Game || W->WorldType == EWorldType::PIE);
}

void UDragonRegistry::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// Listen from the start: the game mode spawns the sky and the villages in StartPlay, which runs
	// after OnWorldBeginPlay's scan.
	if (UWorld* W = GetWorld())
		SpawnedHandle = W->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateUObject(this, &UDragonRegistry::OnActorSpawned));
}

void UDragonRegistry::Deinitialize()
{
	if (UWorld* W = GetWorld())
		if (SpawnedHandle.IsValid()) W->RemoveOnActorSpawnedHandler(SpawnedHandle);
	SpawnedHandle.Reset();
	Sky.Reset();
	Sea.Reset();
	Wake.Reset();
	FX.Reset();
	Village.Reset();
	SceneDirector.Reset();
	Scatters.Reset();
	Super::Deinitialize();
}

void UDragonRegistry::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	ScanWorld(InWorld);
}

void UDragonRegistry::ScanWorld(UWorld& InWorld)
{
	// The one full scan: everything placed in the map or spawned before BeginPlay.
	for (TActorIterator<AActor> It(&InWorld); It; ++It) Register(*It);
	UE_LOG(LogDragon, Verbose, TEXT("[Registry] scan: sky=%d sea=%d wake=%d fx=%d village=%d scatters=%d"),
		Sky.IsValid() ? 1 : 0, Sea.IsValid() ? 1 : 0, Wake.IsValid() ? 1 : 0, FX.IsValid() ? 1 : 0, Village.IsValid() ? 1 : 0, Scatters.Num());
}

void UDragonRegistry::OnActorSpawned(AActor* A)
{
	Register(A);
}

void UDragonRegistry::Register(AActor* A)
{
	if (!IsValid(A)) return;
	// Cheapest first for the common case (props, projectiles): a handful of IsA checks and out.
	if (ADragonSky* S = Cast<ADragonSky>(A)) { DragonReg_Keep(Sky, S); return; }
	if (ADragonSea* S = Cast<ADragonSea>(A)) { DragonReg_Keep(Sea, S); return; }
	if (ADragonWake* W = Cast<ADragonWake>(A)) { DragonReg_Keep(Wake, W); return; }
	if (ADragonFX* F = Cast<ADragonFX>(A)) { DragonReg_Keep(FX, F); return; }
	if (ADragonVillage* V = Cast<ADragonVillage>(A)) { DragonReg_Keep(Village, V); return; }
	if (ADragonSceneDirector* D = Cast<ADragonSceneDirector>(A)) { DragonReg_Keep(SceneDirector, D); return; }
	if (ADragonScatter* Sc = Cast<ADragonScatter>(A))
	{
		// Several scatter actors (one per kind): drop the dead ones while we are here.
		Scatters.RemoveAll([](const TWeakObjectPtr<ADragonScatter>& P) { return !P.IsValid(); });
		Scatters.AddUnique(TWeakObjectPtr<ADragonScatter>(Sc));
	}
}

void UDragonRegistry::Unregister(AActor* A)
{
	if (!A) return;
	DragonReg_Drop(Sky, A);
	DragonReg_Drop(Sea, A);
	DragonReg_Drop(Wake, A);
	DragonReg_Drop(FX, A);
	DragonReg_Drop(Village, A);
	DragonReg_Drop(SceneDirector, A);
	Scatters.RemoveAll([A](const TWeakObjectPtr<ADragonScatter>& P) { return !P.IsValid() || P.Get() == A; });
}

ADragonPawn* UDragonRegistry::GetPawn() const
{
	// Not cached: the controller can possess another pawn at any time, and this lookup is cheap.
	UWorld* W = GetWorld();
	return W ? Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(W, 0)) : nullptr;
}

TArray<ADragonScatter*> UDragonRegistry::GetScatters() const
{
	TArray<ADragonScatter*> Out;
	Out.Reserve(Scatters.Num());
	for (const TWeakObjectPtr<ADragonScatter>& P : Scatters)
		if (ADragonScatter* S = P.Get()) Out.Add(S);
	return Out;
}
