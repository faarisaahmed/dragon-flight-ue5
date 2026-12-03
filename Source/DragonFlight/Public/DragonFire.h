#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/DragonFireCore.h"
#include "DragonFire.generated.h"

class UProceduralMeshComponent;
class UMaterialInstanceDynamic;

/**
 * A heather fire on the 64 m grid (ROADMAP M8 "Heather fire spread (a 64 m grid)", "DragonFire.*"; STORY_BIBLE §8 VI beat 0
 * and §9; IMPL_M8 §2). The grid is DragonCore::Fire (UE-free, Tests/Core/test_fire.cpp); this actor gives it a wind, draws it
 * (IMPL_M8 §14: a flame curtain along the front - the edges between burning and unburnt cells, ragged and taller downwind -
 * with a burning line on the ground, charred ground (a draped dark sheet) with embers in the just-burned band behind it, sparks, smoke lit orange at its base and
 * leaning downwind; a glow column over the fire seen from far) and lets him fight it:
 *   Smother   his wing-beat downwash pressed low over the flames (ADragonPawn::GetDownwash: a hover or a flare within
 *             ~20 m of the ground) knocks them down; a few seconds over a cell puts it out.
 *   Douse     wet wings (a skim, a plunge or a swim first: ADragonPawn::GetWet01) shaken down over the fire: each fresh soak
 *             is one load of water, spent as he passes low (under 30 m) over burning cells.
 * Fire never hurts him or anyone (STORY_BIBLE §2.1): the turf-cutters beat it out at their huts if it gets there.
 * World flags: fire.burning (cells now), fire.putout (cells he put out), fire.out 1 (he put it out), fire.burntout 1 (it
 * burned itself out), fire.roofs 1 (it reached the huts' cell).
 * Logs: "[Fire] lit ...", "[Fire] he put out a cell ...", "[Fire] out ...", "[Fire] the fire reached the turf-cutters' huts ...",
 * a "[Fire] burning n cells ..." line every 10 s.
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHeatherFire : public AActor
{
	GENERATED_BODY()

public:
	ADragonHeatherFire();
	virtual void Tick(float DeltaSeconds) override;

	/** The live fire in this world, if any. */
	static ADragonHeatherFire* Find(const UObject* WorldContext);

	/** The grid (origin metres, Nx x Ny cells of CellM; Fuel/Wet row-major, Ny rows of Nx), the watched cell (the huts), the wind (m/s, blowing to). */
	void Setup(FName InId, const FVector2D& OriginM, int32 Nx, int32 Ny, float CellM, const TArray<float>& Fuel, const TArray<float>& Wet,
		const FVector2D& WatchM, const FVector2D& WindToMS);
	bool IgniteAt(const FVector& PosM, float Flame = 0.35f);
	/** Autoplay: he works the fire's front, cell by cell, with the same Douse and Smother the game uses. */
	void AutoplayPutOut();
	/** Shots: run the fire on by Seconds at once (the same Tick, sub-stepped). */
	void DebugAdvance(float Seconds) { std::vector<DragonCore::Fire::Event> Ev; for (float T = 0.f; T < Seconds; T += 10.f) Grid.Tick(FMath::Min(10.f, Seconds - T), Env, &Ev); }
	/** Logs where it burns (the shots' staging). */
	void LogBurning() const;
	/** Shots: no spread and no burning down (the sprites still draw). */
	void SetFrozen(bool bOn) { bFrozen = bOn; }

	const DragonCore::Fire::Grid& GetGrid() const { return Grid; }
	FName GetId() const { return Id; }
	bool IsOut() const { return bLit && Grid.IsOut(); }
	float GetLastTickMs() const { return LastTickMs; }

private:
	void Draw(float Dt);
	/** The front's mesh (curtain, ground line, smoulder band) rebuilt from the grid; Front is filled with (cell, edge) pairs. */
	void DrawFront(bool bNight);
	/** The charred ground: which cells have caught (BuildChar when one does), their embers cooling. */
	void DrawChar(float Dt);
	/** The char overlay: a draped sheet (M_FxSmoke, near black) over every cell that has caught, rebuilt when one catches. */
	void BuildChar();
	/** Points (metres, on the ground) along a front edge: the cell's edge e, displaced by a noise field so the line is ragged. */
	const TArray<FVector>& FrontEdge(int32 Cell, int32 Edge);
	void HandleEvents(const std::vector<DragonCore::Fire::Event>& Ev, bool bByHim);
	double GroundM(double X, double Y) const;

	DragonCore::Fire::Grid Grid;
	DragonCore::Fire::Env Env;
	FName Id;
	bool bLit = false, bFrozen = false, bEnded = false;
	float WaterLoad = 0.f, LastWet = 0.f;
	float LogT = 0.f, FlagT = 0.f, DrawT = 0.f, FarT = 0.f, LastTickMs = 0.f;
	int32 DrawCursor = 0;
	float FrontT = 0.f, CharT = 0.f, Clock = 0.f;
	TArray<FIntPoint> Front;                   // (cell, edge 0..3) along the front this step
	TMap<int32, TArray<FVector>> FrontPts;     // cell * 4 + edge -> its points (static: the ground does not move)
	TArray<float> CharGlow;                    // per cell: its embers' glow 0..1 (-1: never caught)
	UPROPERTY(Transient) TObjectPtr<UProceduralMeshComponent> FrontMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> FrontMIDs;   // curtain, ground line, smoulder band
	TMap<int32, TArray<FVector>> CharPts;      // cell -> its draped sheet's 9 x 9 points (metres)
	UPROPERTY(Transient) TObjectPtr<UProceduralMeshComponent> CharMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> CharSheetMIDs;   // 4 seeds, so no two neighbours match
	int32 PeakBurning = 0;
};
