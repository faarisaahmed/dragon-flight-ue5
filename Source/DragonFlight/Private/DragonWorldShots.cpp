#include "DragonWorldShots.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHearths.h"
#include "DragonNeedsShots.h"
#include "DragonAnimalShots.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonPlacesCore.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "TimerManager.h"

// The M3 world gallery (IMPL_M3 §7.1): Varðvík re-themed, two settlements, the Tíund works in the Kettle, and
// the dragon's new look. Plan resolves every position from UDragonPlacesSubsystem (a re-run settlements.py moves
// the cameras with the houses); the photo director frames each shot and calls Stage once and Finish after the
// shutter (integrator edit I). Place shots orbit their target by the table's rule; the dragon shots reuse the
// director's portrait and side cameras.

namespace
{
	const TCHAR* const ShotNames[] = {
		TEXT("vardvik_harbour_dusk"), TEXT("vardvik_approach"), TEXT("vardvik_austrvarda_lit"), TEXT("vardvik_hall"), TEXT("world_skarfasker"),
		TEXT("world_hagey"), TEXT("ketill_pit"), TEXT("dragon_close_eyes"), TEXT("dragon_spark") };

	const FName AustrvardaFlag(TEXT("austrvarda_lit"));
	const FName HeadBone(TEXT("Head.1"));
	constexpr uint8 WeatherFair = 1;        // EDragonWeather::Fair
	constexpr uint8 WeatherOvercast = 2;    // EDragonWeather::Overcast
	constexpr double CamClearM = 15.0;      // a camera never closer to the ground (or the sea) than this

	/** What the shot in progress changed, so Finish can put it back (one shot at a time). */
	struct FWorldShotState
	{
		FString Name;
		TArray<TPair<FName, int32>> SavedFlags;
		bool bHid = false;
		FTimerHandle AimTimer;
		FVector LastAim = FVector::ZeroVector;
	};
	FWorldShotState GWorldShot;

	ADragonPawn* WorldShots_Pawn(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	/** Ground (metres) at UE metres (X, Y), the sea counting as ground: cameras stay above both. */
	double WorldShots_Surface(const UDragonWorldSubsystem* W, double XM, double YM)
	{
		const double G = W ? W->HeightAt(XM * DragonUnits::M, YM * DragonUnits::M) / DragonUnits::M : 0.0;
		return FMath::Max(G, 0.0);
	}

	/**
	 * The table's orbit rule: camera = target + (compass bearing from the target, distance, height above it),
	 * bearing 0 = north = -Y, clamped >= 15 m over the ground; it looks at the target.
	 */
	void WorldShots_Orbit(FDragonWorldShotSpec& S, const UDragonWorldSubsystem* W, const FVector& TargetM, float BearingDeg, double DistM, double UpM)
	{
		const double B = FMath::DegreesToRadians((double)BearingDeg);
		FVector Cam = TargetM + FVector(FMath::Sin(B) * DistM, -FMath::Cos(B) * DistM, UpM);
		Cam.Z = FMath::Max(Cam.Z, WorldShots_Surface(W, Cam.X, Cam.Y) + CamClearM);
		S.CamM = Cam;
		S.CamRot = (TargetM - Cam).Rotation();
	}

	/**
	 * The nearest dry, level ground to (X, Y) (metres): the portrait needs him standing on land, and the table's
	 * spot (5400, 6100) is under water in this bake (an inlet, -102 m). Rings every 25 m out to 1.5 km.
	 */
	bool WorldShots_DryGround(const UDragonWorldSubsystem* W, double X, double Y, FVector& OutM)
	{
		if (!W) return false;
		auto H = [W](double PX, double PY) { return W->HeightAt(PX * DragonUnits::M, PY * DragonUnits::M) / DragonUnits::M; };
		for (double R = 0.0; R <= 1500.0; R += 25.0)
		{
			const int32 N = R <= 0.0 ? 1 : FMath::Max(8, FMath::RoundToInt(2.0 * PI * R / 25.0));
			for (int32 k = 0; k < N; ++k)
			{
				const double A = 2.0 * PI * k / N;
				const double PX = X + FMath::Sin(A) * R, PY = Y - FMath::Cos(A) * R;
				const double C = H(PX, PY);
				if (C < 3.0 || W->IsInLake(PX * DragonUnits::M, PY * DragonUnits::M, C * DragonUnits::M)) continue;
				double Lo = C, Hi = C;
				for (int32 j = -1; j <= 1; ++j)
					for (int32 i = -1; i <= 1; ++i)
					{
						const double V = H(PX + i * 12.0, PY + j * 12.0);
						Lo = FMath::Min(Lo, V);
						Hi = FMath::Max(Hi, V);
					}
				if (Hi - Lo > 2.5) continue;
				OutM = FVector(PX, PY, C);
				return true;
			}
		}
		return false;
	}

	/** A place's position (UE metres) and fire height, or the bible's fallback when the bake has no such place. */
	bool WorldShots_Place(const UDragonPlacesSubsystem* P, const TCHAR* Id, FVector& OutM, double* OutFireH = nullptr)
	{
		const DragonCore::Places::Place* Pl = P ? P->FindPlace(FName(Id)) : nullptr;
		if (!Pl) return false;
		OutM = DragonBridge::ToFVector(Pl->PosM);
		if (OutFireH) *OutFireH = Pl->FireHeightM;
		return true;
	}

	bool WorldShots_Settlement(const UDragonPlacesSubsystem* P, const TCHAR* Id, FVector& OutM)
	{
		const DragonCore::Places::Settlement* S = P ? P->FindSettlement(FName(Id)) : nullptr;
		if (!S) return false;
		OutM = DragonBridge::ToFVector(S->CentreM);
		return true;
	}

	/**
	 * The portrait camera from his head: CloseAim = the head bone (else root + (540, 0, 160) cm in his frame),
	 * the camera at aim + (220, 150, 30) cm in his frame (forward, right, up). False when nothing moved.
	 */
	bool WorldShots_AimPortrait(UWorld* World, const FDragonWorldShotSpec& Spec)
	{
		ADragonPawn* Pawn = WorldShots_Pawn(World);
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ACameraActor* Cam = PC ? Cast<ACameraActor>(PC->GetViewTarget()) : nullptr;
		if (!Pawn || !Cam) return false;
		const FVector F = Pawn->GetActorForwardVector(), R = Pawn->GetActorRightVector();
		FVector Aim = Pawn->GetActorLocation() + F * Spec.CloseAim.X + R * Spec.CloseAim.Y + FVector(0.0, 0.0, Spec.CloseAim.Z);
		UPoseableMeshComponent* Mesh = Pawn->DragonMesh;
		if (Mesh && Mesh->IsVisible() && Mesh->GetNumBones() > 0 && Mesh->GetBoneIndex(HeadBone) != INDEX_NONE)
		{
			// Only when the bone is where a head can be (within 8 m of him, not under his feet).
			const FVector B = Mesh->GetBoneLocation(HeadBone, EBoneSpaces::WorldSpace);
			// Only when the bone is where a head can be (within 8 m of him, not under his feet).
			if (FVector::Dist(B, Pawn->GetActorLocation()) < 800.0 && B.Z > Pawn->GetActorLocation().Z - 100.0) Aim = B;
		}
		if (Aim.Equals(GWorldShot.LastAim, 3.0)) return false;
		GWorldShot.LastAim = Aim;
		const FVector Off = Spec.CloseOffset - Spec.CloseAim;   // (220, 150, 30): the table's offset from the aim
		const FVector From = Aim + F * Off.X + R * Off.Y + FVector(0.0, 0.0, Off.Z);
		Cam->SetActorLocationAndRotation(From, (Aim - From).Rotation());
		Cam->GetCameraComponent()->SetFieldOfView(Spec.CloseFov);
		return true;
	}
}

bool DragonWorldShots::IsRequested()
{
	if (FParse::Param(FCommandLine::Get(), TEXT("WorldShots"))) return true;
	if (DragonNeedsShots::IsRequested()) return true;   // M4: the needs shots ride this gallery
	if (DragonAnimalShots::IsRequested()) return true;  // M4b: the animal shots too
	FString Only;
	if (!FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only)) return false;
	// The director keeps the shots whose names start with one of the '+'-separated keys, so a key that
	// begins any of these names (vardvik, world_, ketill, dragon_ ...) asks for this gallery.
	TArray<FString> Keys;
	Only.ParseIntoArray(Keys, TEXT("+"));
	for (const FString& K : Keys)
		for (const TCHAR* N : ShotNames)
			if (!K.IsEmpty() && FString(N).StartsWith(K)) return true;
	return false;
}

void DragonWorldShots::Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out)
{
	Out.Reset();
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonPlacesSubsystem* Places = UDragonPlacesSubsystem::Get(World);
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!Places || !Places->HasM3Data())
		UE_LOG(LogDragon, Warning, TEXT("[WorldShots] no Settlements.json / Places.json (a pre-M3 bake): the place shots fall back to the story bible's coordinates or are skipped"));

	auto Add = [&Out](const TCHAR* Name, float Hours, uint8 Weather, float Settle) -> FDragonWorldShotSpec&
	{
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name;
		S.Hours = Hours;
		S.Weather = Weather;
		S.SettleS = Settle;
		return S;
	};
	auto Ground = [W](double X, double Y) { return W ? W->HeightAt(X * DragonUnits::M, Y * DragonUnits::M) / DragonUnits::M : 0.0; };

	{
		// From the sea off the harbour mouth at 21:36, Austrvarða cold, the lamps lit. 12 s: the eye adapts down.
		FDragonWorldShotSpec& S = Add(TEXT("vardvik_harbour_dusk"), 21.6f, WeatherFair, 12.f);
		WorldShots_Orbit(S, W, FVector(-20.0, -1900.0, 15.0), 180.f, 1000.0, 30.0);
		S.CamFov = 50.f;
	}
	{
		// (M3 round 2) The hero approach by day: 70 m over the sea 1 km south of the bay, looking north up it to the
		// shore band at Naust-torg (the critique's 60:-950:70:0:11 spot, without the dragon and the HUD).
		FDragonWorldShotSpec& S = Add(TEXT("vardvik_approach"), 11.f, WeatherFair, 8.f);
		WorldShots_Orbit(S, W, FVector(60.0, -1950.0, 30.0), 180.f, 1000.0, 40.0);
		S.CamFov = 55.f;
	}
	{
		// The east headland at 23:24 with the fire-basket burning; 10 s for the fire's smoke to stand up.
		FVector At(145.0, -1480.0, 18.4);
		double FireH = 41.5;
		if (!WorldShots_Place(Places, TEXT("place_austrvarda"), At, &FireH)) UE_LOG(LogDragon, Warning, TEXT("[WorldShots] place_austrvarda not in Places.json: the bible's (145, -1480)"));
		if (FireH < 0.0) FireH = 41.5;
		FDragonWorldShotSpec& S = Add(TEXT("vardvik_austrvarda_lit"), 23.4f, WeatherFair, 10.f);
		WorldShots_Orbit(S, W, At + FVector(0.0, 0.0, FireH), 140.f, 420.0, -5.0);
		S.CamFov = 45.f;
		S.Flags.Add(AustrvardaFlag);
	}
	{
		// Fjallskáli's cluster (hall, byre, smithy round the walled yard) from the south-east, above.
		FVector At(-320.0, -2790.0, 0.0);
		if (!WorldShots_Place(Places, TEXT("place_fjallskali"), At))
		{
			At.Z = Ground(At.X, At.Y);
			UE_LOG(LogDragon, Warning, TEXT("[WorldShots] place_fjallskali not in Places.json: the bible's (-320, -2790)"));
		}
		FDragonWorldShotSpec& S = Add(TEXT("vardvik_hall"), 15.f, WeatherFair, 8.f);
		// (Integration: from +45 m the forest between hid the hall; from +130 m the camera looks down into its yard.)
		WorldShots_Orbit(S, W, At + FVector(0.0, 0.0, 8.0), 140.f, 230.0, 130.0);
		S.CamFov = 50.f;
	}
	struct FSettlementShot { const TCHAR* Name; const TCHAR* Id; float Up; float Bearing; double Dist; double Height; float Hours; uint8 Weather; float Fov; };
	const FSettlementShot Settled[] = {
		{ TEXT("world_skarfasker"), TEXT("place_skarfasker"), 5.f, 200.f, 350.0, 120.0, 14.f, WeatherFair, 50.f },
		{ TEXT("world_hagey"), TEXT("place_hagey"), 5.f, 160.f, 420.0, 140.0, 11.f, WeatherFair, 50.f },
		{ TEXT("ketill_pit"), TEXT("works_ketill"), 10.f, 180.f, 450.0, 160.0, 16.5f, WeatherOvercast, 55.f } };
	for (const FSettlementShot& T : Settled)
	{
		FVector At;
		if (!WorldShots_Settlement(Places, T.Id, At))
		{
			UE_LOG(LogDragon, Warning, TEXT("[WorldShots] %s: no settlement %s in Settlements.json (run Tools/WorldBake/settlements.py): skipped"), T.Name, T.Id);
			continue;
		}
		FDragonWorldShotSpec& S = Add(T.Name, T.Hours, T.Weather, 8.f);
		WorldShots_Orbit(S, W, At + FVector(0.0, 0.0, T.Up), T.Bearing, T.Dist, T.Height);
		S.CamFov = T.Fov;
	}
	{
		// A portrait of his head at 10:00 (amber eyes, round pupils, the tide-mark throat), standing on dry
		// ground at (or nearest) the table's spot, facing compass 200 (UE yaw = bearing - 90).
		FDragonWorldShotSpec& S = Add(TEXT("dragon_close_eyes"), 10.f, WeatherFair, 4.f);
		FVector Stand(5400.0, 6100.0, 0.0);
		if (!WorldShots_DryGround(W, 5400.0, 6100.0, Stand)) Stand.Z = Ground(Stand.X, Stand.Y);
		if (!Stand.Equals(FVector(5400.0, 6100.0, Stand.Z), 1.0))
			UE_LOG(LogDragon, Display, TEXT("[WorldShots] dragon_close_eyes: (5400, 6100) is under water; standing at (%.0f, %.0f) h %.1f m"), Stand.X, Stand.Y, Stand.Z);
		S.bDragonClose = true;
		S.bHideDragon = false;
		S.PoseM = Stand;
		S.PoseYawDeg = 200.f - 90.f;
		S.bPoseGround = true;
		S.PoseSpeed = -1.f;
		// (Integration: the director's proven 51g_face_3q framing for a grounded dragon: the face is ~2.7 m ahead
		// of the root. The head-bone re-aim keeps this offset from the bone when the bone is where a head can be.)
		S.CloseAim = FVector(270.0, 0.0, 95.0);
		S.CloseOffset = FVector(760.0, 330.0, 120.0);
		S.CloseFov = 20.f;
	}
	{
		// Hovering 60 m over the sea south of the harbour mouth, facing south; the bolt leaves and flies white-gold
		// with its copper fringe to a sea point 260 m ahead (shutter mid-flight).
		FDragonWorldShotSpec& S = Add(TEXT("dragon_spark"), 17.f, WeatherFair, 4.f);
		const FVector Over(-400.0, -700.0, 0.0);
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = Over + FVector(0.0, 0.0, WorldShots_Surface(W, Over.X, Over.Y) + 60.0);
		S.PoseYawDeg = 90.f;
		S.PoseSpeed = 0.f;
		// (Critique round 1: from behind, the bolt was never seen as a bolt. A wide side camera abeam of the
		// first ~120 m of the shot (him at the left), the shutter 0.14 s after the press (the bolt leaves
		// 0.045 s after it): the white-hot core ~60 m out with its ~30 m streak back toward the mouth. Flight 266.8 m / 600 m/s = 0.445 s.)
		S.bSide = true;
		// (the AutoShot runs at ~18 fps, so the bolt moves ~33 m a frame: the frame takes in -10 .. 120 m)
		S.SideOffset = FVector(5500.0, 7500.0, 500.0);
		S.SideAim = FVector(5500.0, 0.0, -1000.0);
		S.SideFov = 80.f;
		S.bFire = true;
		S.TargetM = FVector(Over.X, Over.Y + 260.0, 0.0);
		S.FireLead = -(266.8f / 600.f - 0.14f);
	}
	// M4: fish_plunge, lift_ridge, dry_sprawl (the director keeps only the names -AutoShotOnly asks for).
	if (DragonNeedsShots::IsRequested()) DragonNeedsShots::Plan(World, Out);
	if (DragonAnimalShots::IsRequested()) DragonAnimalShots::Plan(World, Out);
	for (const FDragonWorldShotSpec& S : Out)
		UE_LOG(LogDragon, Display, TEXT("[WorldShots] plan %s %.1fh cam=(%.0f, %.0f, %.0f) m%s"), *S.Name, S.Hours, S.CamM.X, S.CamM.Y, S.CamM.Z,
			S.bDragonClose ? TEXT(" portrait") : S.bChase ? TEXT(" side") : TEXT(""));
	UE_LOG(LogDragon, Display, TEXT("[WorldShots] planned %d shots"), Out.Num());
}

void DragonWorldShots::Stage(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	if (!World) return;
	if (!GWorldShot.Name.IsEmpty()) Finish(World, Spec);   // a shot never finished: put its changes back first
	GWorldShot = FWorldShotState();
	GWorldShot.Name = Spec.Name;

	// Flags: the shot's own set; Austrvarða cold unless the shot lights it (a save could have it lit).
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(World))
	{
		auto Set = [WS](FName F, int32 V)
		{
			for (const TPair<FName, int32>& Saved : GWorldShot.SavedFlags) if (Saved.Key == F) { WS->SetFlag(F, V); return; }
			GWorldShot.SavedFlags.Emplace(F, WS->GetFlag(F));
			WS->SetFlag(F, V);
		};
		Set(AustrvardaFlag, 0);
		for (const FName& F : Spec.Flags) Set(F, 1);
	}

	APlayerController* PC = World->GetFirstPlayerController();
	ADragonPawn* Pawn = WorldShots_Pawn(World);
	if (Spec.bDragonClose)
	{
		// The director framed the portrait from wherever he was: stand him at the spot, then aim at his head,
		// again every 0.2 s while the shot settles (his idle and the rig's first evaluation move the bone).
		if (Pawn)
		{
			Pawn->SetActorHiddenInGame(false);
			Pawn->PhotoGround(Spec.PoseM, Spec.PoseYawDeg);
		}
		WorldShots_AimPortrait(World, Spec);
		TWeakObjectPtr<UWorld> WeakWorld(World);
		const FDragonWorldShotSpec Copy = Spec;
		World->GetTimerManager().SetTimer(GWorldShot.AimTimer, FTimerDelegate::CreateLambda([WeakWorld, Copy]()
		{
			if (UWorld* Wd = WeakWorld.Get()) WorldShots_AimPortrait(Wd, Copy);
		}), 0.2f, true);
	}
	else if (Spec.bChase)
	{
		if (Pawn) Pawn->SetActorHiddenInGame(false);
	}
	else
	{
		// A place shot: the fixed camera at the table's FOV (the director sets 60 for any fixed view), and the
		// dragon out of the frame: parked 4 km north, 400 m up, hidden.
		if (ACameraActor* Cam = PC ? Cast<ACameraActor>(PC->GetViewTarget()) : nullptr) Cam->GetCameraComponent()->SetFieldOfView(Spec.CamFov);
		if (Pawn && Spec.bHideDragon)
		{
			Pawn->PhotoPose(Spec.CamM + FVector(0.0, -4000.0, 400.0), 90.f);
			Pawn->PhotoSpeed(0.f);
			Pawn->SetActorHiddenInGame(true);
			GWorldShot.bHid = true;
		}
	}

	// Smoke already risen, the lamps as the hour has them, the beacons as the flags have them.
	if (ADragonHearths* Hearths = ADragonHearths::Get(World)) Hearths->Prewarm();
	DragonNeedsShots::Stage(World, Spec);   // M4: the needs shots set his meters (a no-op for the others)
	DragonAnimalShots::Stage(World, Spec);  // M4b
	UE_LOG(LogDragon, Display, TEXT("[WorldShots] stage %s%s"), *Spec.Name, Spec.Flags.Num() ? *FString::Printf(TEXT(" flags=%d"), Spec.Flags.Num()) : TEXT(""));
}

void DragonWorldShots::Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS)
{
	DragonNeedsShots::Hold(World, Spec, SinceS);
	DragonAnimalShots::Hold(World, Spec, SinceS);
}

void DragonWorldShots::Finish(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	DragonNeedsShots::Finish(World, Spec);
	DragonAnimalShots::Finish(World, Spec);
	if (World) World->GetTimerManager().ClearTimer(GWorldShot.AimTimer);
	if (UDragonWorldStateSubsystem* WS = World ? UDragonWorldStateSubsystem::Get(World) : nullptr)
		for (const TPair<FName, int32>& Saved : GWorldShot.SavedFlags) WS->SetFlag(Saved.Key, Saved.Value);
	if (ADragonPawn* Pawn = WorldShots_Pawn(World)) Pawn->SetActorHiddenInGame(false);
	UE_LOG(LogDragon, Display, TEXT("[WorldShots] finish %s"), GWorldShot.Name.IsEmpty() ? *Spec.Name : *GWorldShot.Name);
	GWorldShot = FWorldShotState();
}
