#include "DragonHoard.h"
#include "DragonCoreBridge.h"
#include "DragonIds.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonLairCore.h"
#include "Engine/StaticMesh.h"
#include <set>

// The Hoard's items, their shelf order and memory lines (DragonHoard.h; Docs/Design/IMPL_M4.md §11.2).

void DragonHoard::GetHeld(const UObject* WorldContext, TArray<FItem>& Out, const TArray<FName>* Override)
{
	Out.Reset();
	std::set<std::string> Held;
	if (Override && Override->Num())
		for (const FName& N : *Override) Held.insert(DragonBridge::ToStd(N));
	else if (const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(WorldContext))
		for (const std::string& Id : WS->GetData().Hoard) Held.insert(Id);
	for (const std::pair<std::string, int>& P : DragonCore::Lair::ShelfLayout(Held))
	{
		FItem& I = Out.AddDefaulted_GetRef();
		I.Id = DragonBridge::ToName(P.first);
		I.Socket = P.second;
		const DragonCore::Lair::HoardItem* C = DragonCore::Lair::FindItem(P.first);
		I.Shape = C ? FString(ANSI_TO_TCHAR(C->Shape)) : FString();
		// An item the catalogue does not know (a later story's) still shows: its id as its name, no memory.
		const FString* Name = FDragonStrings::Find(FName(*DragonBridge::ToF(DragonCore::Lair::ItemKey(P.first, 0))));
		I.Name = Name ? FText::FromString(*Name) : FText::FromString(DragonBridge::ToF(P.first));
		for (int32 L = 0; L < 3; ++L)
		{
			const FString* Line = FDragonStrings::Find(FName(*DragonBridge::ToF(DragonCore::Lair::ItemKey(P.first, L + 1))));
			I.Lines[L] = Line ? FText::FromString(*Line) : FText::GetEmpty();
		}
	}
}

UStaticMesh* DragonHoard::LoadKitMesh(const FString& Root, const FString& N)
{
	for (const FString& P : { FString::Printf(TEXT("%s/%s/%s.%s"), *Root, *N, *N, *N), FString::Printf(TEXT("%s/%s/StaticMeshes/%s.%s"), *Root, *N, *N, *N),
		FString::Printf(TEXT("%s/%s/%s/StaticMeshes/%s.%s"), *Root, *N, *N, *N, *N) })
		if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet)) return M;
	return nullptr;
}

UStaticMesh* DragonHoard::MeshFor(const FString& Shape)
{
	return Shape.IsEmpty() ? nullptr : LoadKitMesh(TEXT("/Game/World/Lair"), TEXT("hoard_") + Shape);
}
