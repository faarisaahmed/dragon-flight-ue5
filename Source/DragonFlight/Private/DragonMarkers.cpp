#include "DragonMarkers.h"
#include "DragonFlight.h"
#include "Engine/World.h"

// World markers (ROADMAP M1B). Systems write, the UI reads. A plain list: there are a handful of
// markers at a time, so linear scans beat any index, and the order stays the order they were set.

UDragonMarkerSubsystem* UDragonMarkerSubsystem::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonMarkerSubsystem>() : nullptr;
}

bool UDragonMarkerSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Game and PIE only: the editor's builder and preview worlds have no markers.
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonMarkerSubsystem::Set(const FDragonMarker& Marker)
{
	if (Marker.Id.IsNone())
	{
		UE_LOG(LogDragon, Warning, TEXT("[Markers] a marker without an id was ignored (source %s)"), *Marker.Source.ToString());
		return;
	}
	if (FDragonMarker* Existing = Markers.FindByPredicate([&Marker](const FDragonMarker& M) { return M.Id == Marker.Id; }))
		*Existing = Marker;
	else
		Markers.Add(Marker);
	++Serial;
}

bool UDragonMarkerSubsystem::Remove(FName Id)
{
	const int32 Removed = Markers.RemoveAll([Id](const FDragonMarker& M) { return M.Id == Id; });
	if (Removed > 0) ++Serial;
	return Removed > 0;
}

void UDragonMarkerSubsystem::RemoveKind(EDragonMarkerKind Kind)
{
	if (Markers.RemoveAll([Kind](const FDragonMarker& M) { return M.Kind == Kind; }) > 0) ++Serial;
}

void UDragonMarkerSubsystem::RemoveSource(FName Source)
{
	if (Markers.RemoveAll([Source](const FDragonMarker& M) { return M.Source == Source; }) > 0) ++Serial;
}

void UDragonMarkerSubsystem::Clear()
{
	if (Markers.Num() == 0) return;
	Markers.Reset();
	++Serial;
}

const FDragonMarker* UDragonMarkerSubsystem::Find(FName Id) const
{
	return Markers.FindByPredicate([Id](const FDragonMarker& M) { return M.Id == Id; });
}

void UDragonMarkerSubsystem::GetNearest(const FVector& FromM, int32 Max, TArray<const FDragonMarker*>& Out, const EDragonMarkerKind* OnlyKind) const
{
	Out.Reset();
	if (Max <= 0) return;
	for (const FDragonMarker& M : Markers)
	{
		if (!M.bVisible) continue;
		if (OnlyKind && M.Kind != *OnlyKind) continue;
		Out.Add(&M);
	}
	// Horizontal distance, as the story measures "near" (height has its own tests). Ties go by id
	// so the order never flickers between frames.
	Out.Sort([&FromM](const FDragonMarker& A, const FDragonMarker& B)
	{
		const double Da = FVector::DistSquared2D(A.PosM, FromM);
		const double Db = FVector::DistSquared2D(B.PosM, FromM);
		if (Da != Db) return Da < Db;
		return A.Id.LexicalLess(B.Id);
	});
	if (Out.Num() > Max) Out.SetNum(Max);
}
