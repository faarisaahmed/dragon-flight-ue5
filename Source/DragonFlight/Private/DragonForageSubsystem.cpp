#include "DragonForageSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// The herring shoals (DragonForageSubsystem.h; Docs/Design/IMPL_M4.md §4).

namespace
{
	struct FForageHeights final : public DragonCore::Lift::HeightQuery
	{
		const UDragonWorldSubsystem* W = nullptr;
		explicit FForageHeights(const UDragonWorldSubsystem* InW) : W(InW) {}
		double HeightAt(double X, double Y) const override { return W ? W->HeightAt(X * 100.0, Y * 100.0) / 100.0 : 0.0; }
	};
}

UDragonForageSubsystem* UDragonForageSubsystem::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonForageSubsystem>() : nullptr;
}

bool UDragonForageSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && World->IsGameWorld();
}

double UDragonForageSubsystem::Now() const
{
	const UWorld* World = GetWorld();
	return World ? (double)World->GetTimeSeconds() : 0.0;
}

void UDragonForageSubsystem::EnsureBuilt()
{
	if (bBuilt) return;
	const UWorld* World = GetWorld();
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS || !WS->IsLoaded()) return;   // try again on the next read
	bBuilt = true;
	std::vector<DragonCore::Forage::Isle> Isles;
	for (const FDragonIsland& I : WS->GetIslands())
	{
		DragonCore::Forage::Isle Is;
		Is.Id = DragonBridge::ToStd(I.Id.IsNone() ? FName(*I.Name) : I.Id);
		Is.X = I.Centre.X / 100.0;
		Is.Y = I.Centre.Y / 100.0;
		Is.RadiusM = I.Radius / 100.0;
		Isles.push_back(Is);
	}
	std::vector<DragonCore::Forage::Shoal> Spots;
	const FForageHeights H(WS);
	DragonCore::Forage::SeedCoastal(Isles, DragonCore::Forage::DefaultPick(), H, 6.0, Spots);
	Field.Clear();
	for (const DragonCore::Forage::Shoal& S : Spots) Field.Add(S);
	LastStockS = Now();
	UE_LOG(LogDragon, Log, TEXT("[Forage] %d herring shoals"), Field.Num());
	if (FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry")))
		for (int32 i = 0; i < Field.Num(); ++i)
			UE_LOG(LogDragon, Display, TEXT("[Forage] shoal %s at (%.0f, %.0f) m r=%.0f"), *DragonBridge::ToF(Field.Get(i).Id), Field.Get(i).SpotM.X, Field.Get(i).SpotM.Y, Field.Get(i).RadiusM);
}

int32 UDragonForageSubsystem::ShoalAt(const FVector& PosM, float SlackM)
{
	EnsureBuilt();
	return Field.IndexAt(DragonBridge::ToVec3(PosM), Now(), SlackM);
}

int32 UDragonForageSubsystem::TakeCatch(int32 Shoal)
{
	EnsureBuilt();
	const double T = Now();
	Field.Tick(T - LastStockS);
	LastStockS = T;
	return Field.TakeCatch(Shoal);
}

int32 UDragonForageSubsystem::NumShoals()
{
	EnsureBuilt();
	return Field.Num();
}

FVector UDragonForageSubsystem::GetShoalPosM(int32 I)
{
	EnsureBuilt();
	return DragonBridge::ToFVector(Field.PositionAt(I, Now()));
}

FName UDragonForageSubsystem::GetShoalId(int32 I)
{
	EnsureBuilt();
	return (I >= 0 && I < Field.Num()) ? DragonBridge::ToName(Field.Get(I).Id) : NAME_None;
}

float UDragonForageSubsystem::GetShoalRadiusM(int32 I)
{
	EnsureBuilt();
	return (I >= 0 && I < Field.Num()) ? (float)Field.Get(I).RadiusM : 0.f;
}
