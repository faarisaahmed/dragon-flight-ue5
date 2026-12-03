#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DragonRescueCore.h"
#include "DragonActTwo.generated.h"

class ADragonCreel;
class ADragonHeatherFire;
class ADragonPawn;
class UStaticMeshComponent;

/**
 * Act II, Chapter VI "Fuglabjarg" (ROADMAP M8 (M8a); STORY_BIBLE §8 VI; Docs/Design/IMPL_M8.md). Inert until the story (or
 * a shot, the bench, the console) asks: nothing here ticks, spawns or touches the hunt's golden run otherwise.
 *
 *   Mýrey        "myrey:brands": the turf-cutters on the peat banks behind the cliff-ledge (Data/Sites/myrey.json) fire the
 *                heather round him with tar-brands (three fires 18 m inland of the ledge) - the near thing - and the fire
 *                runs on inland on the wind as a heather-fire event (ADragonHeatherFire, DragonCore::Fire's 64 m grid)
 *                that he can put out (downwash, wet wings) or leave. "fire:douse" (autoplay) works the front; "fire:off".
 *   Fuglabjarg   "fowlers:on": the hired fowlers braced on ropes down the sheer east face (Data/Sites/fuglabjarg.json),
 *                Tóki on rope_3, the lag-leader on the top, Kolbeinn leading from his own rope further north over the surf;
 *                skimming past within 60 m the fowlers swing their nets and Tóki does not (flag toki.refused, his
 *                lag-leader shouts). The four others cast real hand fleyg-nets (the hunt's FDragonHuntProjectiles: a hit
 *                drapes a wing exactly as a hunt net does, a roll sheds it, a miss falls to the sea) when he is within 50 m
 *                and out from the face: three nets each, 9 s between one man's casts, 2.5 s between any two, one in the
 *                air at a time and none while he is netted (IMPL_M8 §15; flags fowl.casts/hits/misses/sheds). "capelin:on": the capelin boil offshore. "storm:on": the storm locked, lightning
 *                reveals every 7-12 s on the cliff while he is within 3 km (ADragonSky::StrikeNear). The surf-height run
 *                along the face (flag run.points: run points passed under 30 m). "kolbeinn:part": his rope parts
 *                (DragonCore::Rescue): he falls into the surf, the timed choice opens: hover over him (saved by hover),
 *                pluck him (ADragonCreel in rescue mode in DragonGrabComponent's carry, the short-lift band; saved by
 *                pluck when set down) or leave him (his crew boathook him into their færing). "kolbeinn:auto"
 *                (autoplay): a real pluck and set-down on the ledge, or with -Ch06Leave the window closes. "sinker:wash":
 *                the net-sinker on the ledge. "act2:off" clears it all.
 * World flags: myrey.brands, fire.* (DragonFire.h), fowlers.on, toki.refused, fowl.*, run.points, storm.on, kolbeinn.fell,
 * kolbeinn_saved (and kolbeinn.how 1 hover, 2 pluck) or kolbeinn_left, sinker.washed.
 * Logs: "[Fowl] ...", "[Storm] ...", "[Rescue] ...", "[Story] flag kolbeinn_saved=1 → ketill_regard +6 ...".
 */
UCLASS()
class DRAGONFLIGHT_API UDragonActTwoSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonActTwoSubsystem* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** A story hunt command of Act II (see above); false if it is not one of ours. */
	bool StoryCommand(const FString& Cmd);
	/** Points from the two sites: ledge, cutter0-2, brand0-2, roofs (Mýrey); rope0-4 (hang), anchor0-4, toki, kolbeinn, fall,
	 *  cliff_ledge, sinker, boat, capelin, run0..N, lagleader (Fuglabjarg). Metres; Z the ground's or the hang's. */
	bool GetPoint(FName Id, FVector& OutM) const;
	const DragonCore::Rescue::Swimmer& GetKolbeinn() const { return Kolbeinn; }
	bool IsActive() const { return bFowlers || bStorm || bMyrey || bKolbeinnLive; }
	float GetLastTickMs() const { return LastTickMs; }
	/** Shots: hold Kolbeinn's fall at a height (metres above the sea), the rope just parted. */
	void DebugHoldFall(float ZM);
	/** Shots and the bench: one lightning reveal now on the cliff in front of the camera. */
	void DebugStrike(const FVector* AtM = nullptr);
	/** The fowlers' real nets (IMPL_M8 §15): casts, hits (on him), misses (fell away) and sheds (a hit that came off) since fowlers:on. */
	int32 GetFowlCasts() const { return FowlCasts; }
	int32 GetFowlHits() const { return FowlHits; }
	int32 GetFowlMisses() const { return FowlMisses; }
	int32 GetFowlSheds() const { return FowlSheds; }
	/** The id (FDragonHuntProjectiles) of the last net a fowler cast, or INDEX_NONE. */
	int32 GetLastFowlNet() const { return LastFowlNet; }

private:
	bool LoadSites();
	ADragonPawn* GetPawn() const;
	double GroundM(double X, double Y) const;
	void StartMyrey();
	void StartFowlers();
	void StopFowlers();
	void StopAll();
	void DrawRope(int32 Slot, const FVector& A, const FVector& B, float RadiusM);
	void HideRopes();
	void TickFowlers(float Dt, ADragonPawn* Pawn);
	/** The fowlers' casts: wind up, cast a real hand fleyg-net (the hunt's projectile) with a lead, follow it to a hit or a miss. */
	void TickFowlNets(float Dt, ADragonPawn* Pawn, const FVector& P);
	void ResetFowlNets();
	void TickKolbeinn(float Dt, ADragonPawn* Pawn);
	void TickStorm(float Dt, ADragonPawn* Pawn);
	void Saved(DragonCore::Rescue::How H, const FVector& AtM);
	void Left();

	struct FRope { FName Id; FVector AnchorM, LipM, HangM, FootM; FName Cast; };
	/** Draws a rope from its anchor over its lip to To (slots 2i, 2i+1). */
	void DrawRopeOver(int32 Index, const FRope& R, const FVector& To);
	bool bLoaded = false;
	// Mýrey
	FVector LedgeM = FVector::ZeroVector, RoofsM = FVector::ZeroVector;
	FVector2D GridOrigin = FVector2D::ZeroVector, Wind = FVector2D::ZeroVector;
	int32 GridNx = 0, GridNy = 0;
	float GridCell = 64.f;
	TArray<float> GridFuel, GridWet;
	TArray<FVector> Cutters, Brands;
	// Fuglabjarg
	TArray<FRope> Ropes;
	int32 TokiRope = 2;
	FRope KolRope;
	FVector FallM = FVector::ZeroVector, CliffLedgeM = FVector::ZeroVector, SinkerM = FVector::ZeroVector, BoatM = FVector::ZeroVector, CapelinM = FVector::ZeroVector;
	TArray<FVector> Run;

	bool bMyrey = false, bFowlers = false, bStorm = false, bCapelin = false, bKolbeinnLive = false, bRefusedLogged = false;
	bool bAutoplayPluck = false, bAutoLeave = false, bFallHeld = false, bSinkerKit = false, bHoldLoad = false;
	float SwingT = 0.f, StrikeT = 3.f, CapelinT = 0.f, AutoT = 0.f, LastTickMs = 0.f, HeldFallZ = 0.f;
	int32 RunNext = 0;
	/** One fowler's cast state (Ropes index). */
	struct FFowlCast
	{
		float CoolT = 0.f;          // until he may wind up again
		float WindT = -1.f;         // winding up (>= 0): casts at 0
		float PoseT = 0.f;          // the throw's follow-through, then braced again
		int32 Nets = 0;             // nets left on his belt
		int32 NetId = INDEX_NONE;   // the net he cast that is still being followed
		int32 RestraintId = 0;      // ... and the restraint it became on him
		bool bHit = false;
		int32 Seq = 0;
	};
	TArray<FFowlCast> FowlState;
	float FowlGapT = 0.f, AutoRollT = -1.f, AutoRollWait = 0.f;
	int32 FowlCasts = 0, FowlHits = 0, FowlMisses = 0, FowlSheds = 0, LastFowlNet = INDEX_NONE;
	DragonCore::Rescue::Swimmer Kolbeinn;
	DragonCore::Rescue::Params RescueP;
	FVector FallFromM = FVector::ZeroVector;
	TWeakObjectPtr<ADragonCreel> Creel;
	TWeakObjectPtr<ADragonHeatherFire> Fire;
	TWeakObjectPtr<AActor> RopeHolder;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> RopeMeshes;
	UPROPERTY(Transient) TObjectPtr<UStaticMeshComponent> SinkerMesh;
};
