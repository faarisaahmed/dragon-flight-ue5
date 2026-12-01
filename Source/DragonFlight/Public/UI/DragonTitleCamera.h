#pragma once

#include "CoreMinimal.h"
#include "Camera/CameraActor.h"
#include "DragonTitleCamera.generated.h"

class APlayerController;
class ADragonPawn;

/**
 * The title screen's live flyover (SYS_UI §3.3). Spawned by FDragonUIFlow::StageTitleWorld.
 *
 * It flies the dragon AND films him:
 *  - Flying: each tick it sets the pawn's scripted input (ADragonPawn::SetScript) to hold an orbit
 *    of OrbitRadiusM around OrbitCentreM at OrbitAglM (a small P-controller on AGL drives
 *    Script.Vertical; a constant Turn holds the ~18° bank), with a 6 s low skim over water once
 *    per lap. Tune.json "Title.*" keys tune the gains. No keys reach the pawn while it flies.
 *  - Filming: cycles four shots every ShotSeconds, blended with SetViewTargetWithBlend over
 *    BlendSeconds: 0 wide crane (420 m back, 60 m up, 28 mm), 1 side track (90 m abeam, 85 mm),
 *    2 low water chase (2 m over the sea, 35 m behind), 3 sun silhouette (camera on the sun's
 *    bearing, the dragon crossing the disc).
 *  - AutoShot: HoldShot(Type) freezes the cycle on one shot type (ui_title_a/b) so the gallery is
 *    repeatable.
 *
 * Ticks on game time: the title never pauses (front-end screens use EDragonScreenPause::NoPause).
 * End() hands the view back to the pawn (blend) and clears the pawn's script.
 */
UCLASS()
class DRAGONFLIGHT_API ADragonTitleCamera : public ACameraActor
{
	GENERATED_BODY()

public:
	ADragonTitleCamera();

	/** Spawns (or returns the existing one) and starts flying and filming. */
	static ADragonTitleCamera* Begin(UWorld* World, const FVector& OrbitCentreM, float OrbitRadiusM = 1100.f, float OrbitAglM = 140.f);
	static ADragonTitleCamera* Get(const UObject* WorldContext);
	/** Gives the view back to the pawn (bBlend: 1 s blend) and lets go of its controls; destroys the actor. */
	void End(bool bBlend);

	/** -1 = cycle (default); 0-3 = hold that shot type (AutoShot). */
	void HoldShot(int32 ShotType);

	virtual void Tick(float DeltaSeconds) override;
	virtual void BeginPlay() override;

	UPROPERTY(EditAnywhere, Category = "Title") float ShotSeconds = 14.f;
	UPROPERTY(EditAnywhere, Category = "Title") float BlendSeconds = 2.5f;
	UPROPERTY(EditAnywhere, Category = "Title") float OrbitRadiusM = 1100.f;
	UPROPERTY(EditAnywhere, Category = "Title") float OrbitAglM = 140.f;

private:
	void FlyPawn(float Dt);
	void PlaceShot(int32 ShotType, bool bSnap);
	ADragonPawn* GetPawn() const;
	APlayerController* GetPC() const;

	FVector OrbitCentreM = FVector::ZeroVector;
	int32 Shot = 0;
	int32 Held = -1;
	float ShotT = 0.f;
	float LapT = 0.f;
	bool bFlying = false;
	/** A second camera actor so a blend always goes from one camera to another. */
	UPROPERTY(Transient) TObjectPtr<ACameraActor> Other;

	// Implementation state (P5). Index 0 is this actor, 1 is Other.
	ACameraActor* Cam(int32 Index) const;
	void UpdateCamera(int32 Index, float Dt, bool bSnap);
	void CopyLookFromPawn();
	int32 ActiveCam = 0;
	int32 CamShot[2] = { 0, 0 };
	FVector CamPos[2] = { FVector::ZeroVector, FVector::ZeroVector };     // smoothed, cm
	FVector CamLook[2] = { FVector::ZeroVector, FVector::ZeroVector };    // smoothed look-at, cm
	FVector LastPosM = FVector::ZeroVector;
	FVector VelM = FVector::ZeroVector;
	bool bHaveLast = false;
	float SkimT = -1.f;                 // >= 0 while the water skim runs
	bool bSkimmedThisLap = false;
	float PrevAngle = 0.f;
};
