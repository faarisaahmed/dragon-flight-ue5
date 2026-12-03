#include "DragonSceneDirector.h"
#include "DragonHearths.h"
#include "DragonMusicDirector.h"
#include "DragonSettlementDirector.h"
#include "DragonStoryRefs.h"
#include "DragonStorySfx.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonRegistry.h"
#include "DragonSky.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "InputCoreTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include <string>
#include <vector>

// The cutscene player (IMPL_M1AB.md §7.1). All timing maths is in DragonCore (DragonSceneCore,
// tested on the dev Mac); this file only moves the camera, the dragon and the sky, and keeps the
// HUD's view-model values. Never SetGamePaused: the scene runs on real time and freezes gameplay
// with the dragon's CustomTimeDilation, as the photo director does.

ADragonSceneDirector::ADragonSceneDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	// Idle directors cost nothing: the tick is switched on by Begin and off at the end.
	PrimaryActorTick.bStartWithTickEnabled = false;
	// A scene keeps its camera through a pause (the clock stops, see Tick).
	PrimaryActorTick.bTickEvenWhenPaused = true;
	// After the pawn (TG_PrePhysics) has moved, so a camera that looks at him sees where he is now.
	PrimaryActorTick.TickGroup = TG_PostPhysics;
	SetCanBeDamaged(false);
}

ADragonSceneDirector* ADragonSceneDirector::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!World) return nullptr;
	// The HUD and the controller ask every frame: the registry answers without a scan.
	if (const UDragonRegistry* R = UDragonRegistry::Get(World)) return R->GetSceneDirector();
	TActorIterator<ADragonSceneDirector> It(World);
	return It ? *It : nullptr;
}

ADragonSceneDirector* ADragonSceneDirector::GetOrSpawn(UWorld* World)
{
	if (!World) return nullptr;
	if (ADragonSceneDirector* Existing = Get(World)) return Existing;
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	P.ObjectFlags |= RF_Transient;
	ADragonSceneDirector* D = World->SpawnActor<ADragonSceneDirector>(P);
	if (D)
		if (UDragonRegistry* R = UDragonRegistry::Get(World)) R->Register(D);
	return D;
}

bool ADragonSceneDirector::IsScenePlaying(const UObject* WorldContext)
{
	const ADragonSceneDirector* D = Get(WorldContext);
	return D && D->IsPlaying();
}

void ADragonSceneDirector::BeginPlay()
{
	Super::BeginPlay();
	if (UDragonRegistry* R = UDragonRegistry::Get(this)) R->Register(this);
}

void ADragonSceneDirector::EndPlay(const EEndPlayReason::Type Reason)
{
	// Destroyed on purpose: put everything back. The world ending (travel, PIE stop, quit): only
	// tell the story, which outlives the world, so it does not wait for this scene forever.
	const bool bWorldStays = Reason == EEndPlayReason::Destroyed || Reason == EEndPlayReason::RemovedFromWorld;
	if (bPlaying) EndScene(true, bWorldStays);
	if (bWorldStays && Camera) Camera->Destroy();
	Camera = nullptr;
	if (UDragonRegistry* R = UDragonRegistry::Get(this)) R->Unregister(this);
	Super::EndPlay(Reason);
}

APlayerController* ADragonSceneDirector::GetPC() const
{
	return UGameplayStatics::GetPlayerController(this, 0);
}

ADragonPawn* ADragonSceneDirector::GetDragon() const
{
	if (const UDragonRegistry* R = UDragonRegistry::Get(this))
		if (ADragonPawn* P = R->GetPawn()) return P;
	return Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(this, 0));
}

// =================================================================================================
// Starting and stopping
// =================================================================================================

bool ADragonSceneDirector::Play(FName InSceneId)
{
	UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
	if (!SD)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: no story director"), *InSceneId.ToString());
		return false;
	}
	if (!SD->IsLoaded()) SD->LoadAll();
	const DragonCore::SceneData* Data = SD->FindScene(InSceneId);
	if (!Data)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: no such scene in %s"), *InSceneId.ToString(), *UDragonStoryDirector::DataDir());
		return false;
	}
	return PlayData(*Data);
}

bool ADragonSceneDirector::PlayData(const DragonCore::SceneData& InScene)
{
	if (!GetWorld()) return false;
	// One scene at a time: the one playing ends properly (the story hears it finished).
	if (bPlaying) Stop();
	if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this)) Dlg->bHeldByScene = false;
	Scene = InScene;
	SceneId = DragonBridge::ToName(Scene.Id);
	bHeld = false;
	Begin();
	// Events at exactly 0 (a fade from black, the first line) belong to the first frame.
	FireEvents(-1.0, 0.0, false);
	UE_LOG(LogDragon, Display, TEXT("[Scene] play %s (%.1f s, anchor %s)"), *SceneId.ToString(), Scene.DurationS,
		Scene.bAnchorLiteral ? TEXT("literal") : *DragonBridge::ToF(Scene.AnchorRef));
	return true;
}

void ADragonSceneDirector::Begin()
{
	T = 0.f;
	SkipHold = 0.f;
	bSkipArmed = false;
	Letterbox = 0.f;
	LetterboxTarget = Scene.bLetterbox ? 1.f : 0.f;
	LetterboxRate = 1.f / FMath::Max(LetterboxSeconds, 0.01f);
	Fade = FadeFrom = FadeTo = FadeT = FadeDur = 0.f;

	ResolveAnchor();
	ApplySky();
	PoseDragonForScene();
	EnsureCamera();

	if (APlayerController* PC = GetPC())
	{
		AActor* Current = PC->GetViewTarget();
		PrevViewTarget = (Current && Current != Camera) ? Current : PC->GetPawn();
		ApplyCamera();   // posed before it becomes the view, so the first frame is already right
		if (Camera) PC->SetViewTarget(Camera);
	}
	else
	{
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: no player controller, the camera is not shown"), *SceneId.ToString());
	}

	if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this)) Dlg->ResetSceneCards();
	bPlaying = true;
	SetActorTickEnabled(true);
}

void ADragonSceneDirector::Stop()
{
	if (!bPlaying) return;
	EndScene(true, true);
}

void ADragonSceneDirector::Cancel()
{
	if (!bPlaying) return;
	UE_LOG(LogDragon, Display, TEXT("[Scene] %s cancelled (no finish reported)"), *SceneId.ToString());
	EndScene(false, true);
}

void ADragonSceneDirector::EndScene(bool bNotify, bool bRestoreWorld)
{
	const FName Ended = SceneId;
	const float EndedAt = T;
	bPlaying = false;
	bHeld = false;
	SetActorTickEnabled(false);

	if (bRestoreWorld)
	{
		if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this)) Dlg->bHeldByScene = false;
		if (APlayerController* PC = GetPC())
		{
			// Only take the view back if it is still ours (the photo director may have moved on already).
			if (Camera && PC->GetViewTarget() == Camera)
			{
				AActor* Back = PrevViewTarget.Get();
				if (!Back) Back = PC->GetPawn();
				if (Back) PC->SetViewTarget(Back);
			}
		}
		if (ADragonPawn* P = PosedPawn.Get())
		{
			if (bPawnScripted) P->SetScript(ADragonPawn::FDragonScript());
			P->CustomTimeDilation = SavedPawnDilation;
		}
		if (bRestoreAutoWeather)
			if (ADragonSky* Sky = WeatherSky.Get()) Sky->bAutoWeather = bSavedAutoWeather;
	}

	SetLamp(false, FVector::ZeroVector, 0.f, 0.f, FLinearColor::White);
	PosedPawn.Reset();
	PrevViewTarget.Reset();
	WeatherSky.Reset();
	bPawnScripted = false;
	bRestoreAutoWeather = false;
	Letterbox = LetterboxTarget = 0.f;
	Fade = FadeFrom = FadeTo = FadeT = FadeDur = 0.f;
	SkipHold = 0.f;
	UE_LOG(LogDragon, Display, TEXT("[Scene] end %s at %.2f s"), *Ended.ToString(), EndedAt);

	if (bNotify)
		if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(this)) SD->NotifySceneFinished(Ended);
}

void ADragonSceneDirector::Skip()
{
	if (!bPlaying) return;
	if (bHeld)
	{
		Stop();
		return;
	}
	const double End = Scene.DurationS;
	// skipTo inside the scene lands there and plays on; otherwise (or once past it) skip ends it.
	const double Target = (Scene.SkipToS >= 0.0 && Scene.SkipToS > T && Scene.SkipToS < End) ? Scene.SkipToS : End;
	UE_LOG(LogDragon, Display, TEXT("[Scene] %s skipped at %.2f s -> %.2f s"), *SceneId.ToString(), T, Target);
	// Only fades and letterbox on the way: the lines and logs in between are dropped.
	Simulate(T, Target, true);
	SkipHold = 0.f;
	bSkipArmed = false;
	if (T >= End - 1e-4) Stop();
	else ApplyCamera();
}

void ADragonSceneDirector::SeekAndHold(const DragonCore::SceneData& InScene, float TimeS)
{
	if (!GetWorld()) return;
	// Re-seeking the scene already held is the same scene, not a new one: no "finished" for it.
	const bool bSameHeld = bPlaying && bHeld && Scene.Id == InScene.Id;
	if (bPlaying) EndScene(!bSameHeld, true);

	// Everything is rebuilt from t = 0 every time, so the frame at TimeS never depends on what was
	// held before it: AutoShot compares these frames between runs.
	UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this);
	if (Dlg)
	{
		Dlg->StopAll();
		Dlg->bHeldByScene = true;
	}
	Scene = InScene;
	SceneId = DragonBridge::ToName(Scene.Id);
	bHeld = true;
	Begin();
	const double Target = FMath::Clamp(static_cast<double>(TimeS), 0.0, Scene.DurationS);
	// Lines are said and aged on the way too, so the subtitles in the frame are the ones that
	// would be on screen at TimeS (a line said at 0.4 s shows at 1.0 s with 0.6 s of age).
	Simulate(-1.0, Target, false);
	ApplyCamera();
	UE_LOG(LogDragon, Display, TEXT("[Scene] hold %s at %.2f s (letterbox %.2f, fade %.2f)"), *SceneId.ToString(), T, Letterbox, Fade);
}

bool ADragonSceneDirector::ShowSkipPrompt() const
{
	return bPlaying && !bHeld && T >= SkipPromptDelay;
}

// =================================================================================================
// Setup helpers
// =================================================================================================

void ADragonSceneDirector::EnsureCamera()
{
	if (Camera) return;
	UWorld* World = GetWorld();
	if (!World) return;
	FActorSpawnParameters P;
	P.Owner = this;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	P.ObjectFlags |= RF_Transient;
	Camera = World->SpawnActor<ACameraActor>(P);
	if (Camera && Camera->GetCameraComponent())
	{
		// As the photo director: fill the viewport whatever its shape (the HUD draws the bars).
		Camera->GetCameraComponent()->bConstrainAspectRatio = false;
		Camera->GetCameraComponent()->SetFieldOfView(50.f);
	}
}

void ADragonSceneDirector::ResolveAnchor()
{
	AnchorM = DragonCore::Vec3();
	AnchorYawDeg = Scene.AnchorYawDeg;
	if (Scene.bAnchorLiteral)
	{
		AnchorM = Scene.AnchorLiteral;
		return;
	}
	const std::string& Ref = Scene.AnchorRef;
	const bool bIsle = Ref.rfind("isle:", 0) == 0;
	// M5: a lair (its part's facing is added to the scene's yaw) or a Places.json place; Z = the ground there.
	if (Ref.rfind("lair:", 0) == 0 || Ref.rfind("place:", 0) == 0)
	{
		FVector P;
		float Yaw = 0.f;
		if (DragonStoryRefs::Resolve(this, DragonBridge::ToF(Ref), P, &Yaw))
		{
			AnchorM = DragonBridge::ToVec3(P);
			if (Ref.rfind("lair:", 0) == 0) AnchorYawDeg += Yaw;
			return;
		}
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: anchor '%s' not found, anchoring on the dragon"), *SceneId.ToString(), *DragonBridge::ToF(Ref));
	}
	if (Ref == "home" || Ref == "spawn" || bIsle)
	{
		UDragonWorldSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		if (WS && !WS->IsLoaded()) WS->Load();
		bool bFound = false;
		FVector Cm = FVector::ZeroVector;
		if (WS && WS->IsLoaded())
		{
			if (Ref == "home") { Cm = WS->GetHome(); bFound = true; }
			else if (Ref == "spawn") { Cm = WS->GetSpawn(); bFound = true; }
			else
			{
				const FString WorldName = FDragonIds::ToWorldIsland(DragonBridge::ToName(Ref.substr(5)));
				for (const FDragonIsland& I : WS->GetIslands())
				{
					if (!WorldName.IsEmpty() && I.Name == WorldName) { Cm = I.Centre; bFound = true; break; }
				}
			}
		}
		if (bFound)
		{
			// Named places anchor at sea level, so a shot's local Z reads as height above the sea
			// for every named anchor alike (an island's Centre.Z is its summit, home's is 0).
			AnchorM = DragonCore::Vec3(Cm.X / DragonUnits::M, Cm.Y / DragonUnits::M, 0.0);
			return;
		}
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: anchor '%s' not found, anchoring on the dragon"), *SceneId.ToString(), *DragonBridge::ToF(Ref));
	}
	// "dragon" (and the fallback): where he is now, and his heading added to the scene's yaw.
	if (const ADragonPawn* P = GetDragon())
	{
		AnchorM = DragonBridge::ToVec3(P->GetPosM());
		AnchorYawDeg += P->GetActorRotation().Yaw;
	}
}

void ADragonSceneDirector::ApplySky()
{
	bRestoreAutoWeather = false;
	WeatherSky.Reset();
	if (!Scene.bHasSky) return;
	ADragonSky* Sky = ADragonSky::Get(this);
	if (!Sky)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: no sky to set"), *SceneId.ToString());
		return;
	}
	Sky->Hours = FMath::Fmod(static_cast<float>(Scene.Hour), 24.f);
	if (Scene.Weather.empty()) return;
	EDragonWeather W = EDragonWeather::Fair;
	if (!UDragonWorldStateSubsystem::ParseWeather(DragonBridge::ToF(Scene.Weather), W))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Scene] %s: unknown weather '%s'"), *SceneId.ToString(), *DragonBridge::ToF(Scene.Weather));
		return;
	}
	// A story that holds the weather keeps holding it (with the scene's weather); otherwise the
	// sky's own weather walk is paused for the scene and resumes after it.
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (WS && WS->IsWeatherLocked())
	{
		WS->LockWeather(W, true);
		return;
	}
	bSavedAutoWeather = Sky->bAutoWeather;
	bRestoreAutoWeather = true;
	WeatherSky = Sky;
	Sky->bAutoWeather = false;
	Sky->SetWeather(W, true);
}

void ADragonSceneDirector::PoseDragonForScene()
{
	ADragonPawn* P = GetDragon();
	PosedPawn = P;
	bPawnScripted = false;
	DragonStartM = AnchorM;
	if (!P) return;
	SavedPawnDilation = P->CustomTimeDilation;
	const std::string& Mode = Scene.Dragon.Mode;
	if (Mode == "air" || Mode == "ground")
	{
		const DragonCore::Vec3 AtM = DragonCore::AnchorToWorld(Scene.Dragon.At, AnchorM, AnchorYawDeg);
		const float Yaw = static_cast<float>(AnchorYawDeg + Scene.Dragon.YawDeg);
		if (Mode == "air")
		{
			P->PhotoPose(DragonBridge::ToFVector(AtM), Yaw);
			P->PhotoSpeed(static_cast<float>(Scene.Dragon.SpeedMS));
		}
		else
		{
			P->PhotoGround(DragonBridge::ToFVector(AtM), Yaw);
		}
		// A script with no input: he holds his hover or stands, and the player's keys do nothing.
		ADragonPawn::FDragonScript S;
		S.bOn = true;
		P->SetScript(S);
		bPawnScripted = true;
		P->CustomTimeDilation = 1.f;
	}
	else
	{
		// "keep": the scene pause. He stops exactly where he is (his tick sees Dt = 0).
		P->CustomTimeDilation = 0.f;
	}
	DragonStartM = DragonBridge::ToVec3(P->GetPosM());
}

// =================================================================================================
// Running
// =================================================================================================

void ADragonSceneDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bPlaying)
	{
		SetActorTickEnabled(false);
		return;
	}
	if (bHeld)
	{
		ApplyCamera();   // frozen at T; re-applied in case anything else touched the camera
		return;
	}
	// A real pause (a menu): the camera stays, the clock waits, as the subtitles (game time) do.
	if (UGameplayStatics::IsGamePaused(this))
	{
		ApplyCamera();
		return;
	}
	// Real time, so the dilation this scene puts on the dragon cannot slow the scene itself. A
	// hitch is capped: events still all fire (windowed), the scene just runs a moment long.
	const float RealDt = FMath::Clamp(static_cast<float>(FApp::GetDeltaTime()), 0.f, 0.1f);
	TickSkipInput(RealDt);
	if (!bPlaying) return;   // skipped to the end

	const double T0 = T;
	T = static_cast<float>(FMath::Min(static_cast<double>(T) + RealDt, Scene.DurationS));
	FireEvents(T0, T, false);
	if (!bPlaying) return;
	TickFades(RealDt);
	ApplyCamera();
	if (T >= Scene.DurationS) Stop();
}

void ADragonSceneDirector::ApplyCamera()
{
	if (!Camera) return;
	DragonCore::Vec3 DragonM = DragonStartM;
	if (!bHeld)
		if (const ADragonPawn* P = PosedPawn.Get()) DragonM = DragonBridge::ToVec3(P->GetPosM());
	const DragonCore::CameraPose Pose = DragonCore::EvaluateCamera(Scene, T, AnchorM, AnchorYawDeg, DragonM);
	FVector Loc = DragonBridge::ToFVector(Pose.PosM) * DragonUnits::M;
	const FVector Look = DragonBridge::ToFVector(Pose.LookAtM) * DragonUnits::M;
	// (FIX_WorldRealism) A scene's camera is placed by the numbers, blind to what stands there: in Kistan's coffer the
	// shelter's rocks and the hill filled every Prologue frame. Like a spring arm, it keeps a clear line to what it
	// looks at - lifted (up to 12 m) to see over what is in the way, else drawn in in front of it.
	if (UWorld* W = GetWorld())
	{
		FCollisionQueryParams Q(SCENE_QUERY_STAT(DragonSceneCam), false);
		if (const ADragonPawn* P = PosedPawn.Get()) Q.AddIgnoredActor(P);
		const FCollisionShape Ball = FCollisionShape::MakeSphere(35.f);
		auto Blocked = [&](const FVector& To, FHitResult& H) { return W->SweepSingleByChannel(H, Look, To, FQuat::Identity, ECC_Camera, Ball, Q) && !H.bStartPenetrating; };
		FHitResult Hit;
		if (Blocked(Loc, Hit))
		{
			bool bLifted = false;
			for (double Up = 300.0; Up <= 1200.0 && !bLifted; Up += 300.0)
			{
				FHitResult H2;
				if (!Blocked(Loc + FVector(0.0, 0.0, Up), H2)) { Loc += FVector(0.0, 0.0, Up); bLifted = true; }
			}
			if (!bLifted) Loc = Hit.Location;
		}
	}
	const FVector Dir = Look - Loc;
	const FRotator Rot = Dir.SizeSquared() > 1.0 ? Dir.Rotation() : Camera->GetActorRotation();
	Camera->SetActorLocationAndRotation(Loc, Rot);
	if (UCameraComponent* C = Camera->GetCameraComponent()) C->SetFieldOfView(static_cast<float>(Pose.FovDeg));
}

void ADragonSceneDirector::FireEvents(double T0, double T1, bool bOnlyVisual)
{
	std::vector<const DragonCore::SceneEvent*> Due;
	DragonCore::EventsBetween(Scene, T0, T1, Due);
	for (const DragonCore::SceneEvent* E : Due)
	{
		FireEvent(*E, bOnlyVisual);
		if (!bPlaying) return;
	}
}

void ADragonSceneDirector::FireEvent(const DragonCore::SceneEvent& E, bool bOnlyVisual)
{
	if (E.Type == "fade")
	{
		StartFade(static_cast<float>(E.Value), static_cast<float>(E.DurS));
	}
	else if (E.Type == "letterbox")
	{
		LetterboxTarget = static_cast<float>(E.Value);
		if (E.DurS > 0.0) LetterboxRate = 1.f / static_cast<float>(E.DurS);
		else Letterbox = LetterboxTarget;
	}
	else if (E.Type == "lamp")   // visual: also on a seek (AutoShot holds) and a skip
	{
		const DragonCore::Json& V = E.Raw["lamp"];
		if (E.Id == "off") SetLamp(false, FVector::ZeroVector, 0.f, 0.f, FLinearColor::White);
		else if (V["at"].IsArray() && V["at"].Size() >= 3)
		{
			const DragonCore::Vec3 Local(V["at"][0].AsNumber(), V["at"][1].AsNumber(), V["at"][2].AsNumber());
			const FVector W = DragonBridge::ToFVector(DragonCore::AnchorToWorld(Local, AnchorM, AnchorYawDeg));
			// anchor-local z is above the ground there (as a cast's feet): the lamp sits that high over the ground under it
			FVector At = W;
			if (const UGameInstance* GI = GetGameInstance())
				if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
					At.Z = FMath::Max(0.0, WS->HeightAt(W.X * DragonUnits::M, W.Y * DragonUnits::M) / DragonUnits::M) + Local.Z;
			FLinearColor C(1.f, 0.62f, 0.32f);   // a tallow lantern
			if (V["color"].IsArray() && V["color"].Size() >= 3) C = FLinearColor((float)V["color"][0].AsNumber(), (float)V["color"][1].AsNumber(), (float)V["color"][2].AsNumber());
			SetLamp(true, At, (float)V.Num("cd", 40.0), (float)V.Num("r", 14.0), C);
		}
	}
	else if (bOnlyVisual)
	{
		return;
	}
	else if (E.Type == "say")
	{
		if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this)) Dlg->Say(DragonBridge::ToName(E.Id));
	}
	else if (E.Type == "log")
	{
		UE_LOG(LogDragon, Display, TEXT("[Scene] %s t=%.2f: %s"), *SceneId.ToString(), E.AtS, *DragonBridge::ToF(E.Id));
	}
	else if (E.Type == "dragon")
	{
		// M5: re-pose him mid-scene (the drop: on the lip, then low over the water, wings open).
		ADragonPawn* P = PosedPawn.Get() ? PosedPawn.Get() : GetDragon();
		const DragonCore::Json& V = E.Raw["dragon"];
		const DragonCore::Json& At = V["at"];
		if (P && At.IsArray() && At.Size() >= 2)
		{
			const DragonCore::Vec3 Local(At[0].AsNumber(), At[1].AsNumber(), At.Size() > 2 ? At[2].AsNumber() : 0.0);
			const DragonCore::Vec3 W = DragonCore::AnchorToWorld(Local, AnchorM, AnchorYawDeg);
			const float Yaw = static_cast<float>(AnchorYawDeg + V.Num("yaw", 0.0));
			if (V.Str("mode", "air") == "ground") P->PhotoGround(DragonBridge::ToFVector(W), Yaw);
			else
			{
				P->PhotoPose(DragonBridge::ToFVector(W), Yaw);
				P->PhotoSpeed(static_cast<float>(V.Num("speed", 0.0)));
			}
			if (!bPawnScripted)
			{
				ADragonPawn::FDragonScript S;
				S.bOn = true;
				P->SetScript(S);
				bPawnScripted = true;
				P->CustomTimeDilation = 1.f;
			}
			PosedPawn = P;
			DragonStartM = DragonBridge::ToVec3(P->GetPosM());   // a held frame looks at him where he is now
			UE_LOG(LogDragon, Display, TEXT("[Scene] %s t=%.2f: dragon to (%.0f, %.0f, %.0f)"), *SceneId.ToString(), E.AtS, W.X, W.Y, W.Z);
		}
	}
	else if (E.Type == "sfx")
	{
		const ADragonPawn* P = GetDragon();
		DragonStorySfx::PlayNamed(this, DragonBridge::ToF(E.Id), P ? P->GetActorLocation() : FVector(AnchorM.X, AnchorM.Y, AnchorM.Z) * DragonUnits::M);
	}
	else if (E.Type == "cast")
	{
		const DragonCore::Json& V = E.Raw["cast"];
		const DragonCore::Json& At = V["at"];
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this); SD && At.IsArray() && At.Size() >= 2)
		{
			auto Local = [](const DragonCore::Json& A) { return DragonCore::Vec3(A[0].AsNumber(), A[1].AsNumber(), A.Size() > 2 ? A[2].AsNumber() : 0.0); };
			const FVector W = DragonBridge::ToFVector(DragonCore::AnchorToWorld(Local(At), AnchorM, AnchorYawDeg));
			FVector To = W;
			const bool bTo = V["to"].IsArray() && V["to"].Size() >= 2;
			if (bTo) To = DragonBridge::ToFVector(DragonCore::AnchorToWorld(Local(V["to"]), AnchorM, AnchorYawDeg));
			const std::string Body = V.Str("body");
			SD->Cast(DragonBridge::ToName(E.Id), W, static_cast<float>(AnchorYawDeg + V.Num("yaw", 0.0)), DragonBridge::ToName(V.Str("act", "idle")),
				Body.empty() ? NAME_None : DragonBridge::ToName(Body), bTo ? &To : nullptr, static_cast<float>(V.Num("speed", 1.3)));
		}
	}
	else if (E.Type == "uncast")
	{
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this)) SD->Uncast(DragonBridge::ToName(E.Id));
	}
	else if (E.Type == "beacon")
	{
		if (ADragonHearths* H = ADragonHearths::Get(this)) H->SetBeaconLit(DragonBridge::ToName(E.Id), E.Value > 0.5);
		if (E.Id == "place_austrvarda")
			if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(TEXT("austrvarda_lit"), E.Value > 0.5 ? 1 : 0);
	}
	else if (E.Type == "music")
	{
		if (UDragonMusicDirector* M = UDragonMusicDirector::Get(this)) M->StoryCue(DragonBridge::ToF(E.Id));
	}
}

void ADragonSceneDirector::SetLamp(bool bOn, const FVector& AtM, float Candela, float RadiusM, const FLinearColor& Color)
{
	if (!bOn) { if (Lamp) Lamp->SetVisibility(false); return; }
	if (!Lamp)
	{
		Lamp = NewObject<UPointLightComponent>(this, TEXT("SceneLamp"), RF_Transient);
		Lamp->SetMobility(EComponentMobility::Movable);
		Lamp->SetUsingAbsoluteLocation(true);
		Lamp->SetIntensityUnits(ELightUnits::Candelas);
		Lamp->SetCastShadows(true);
		Lamp->SetSourceRadius(4.f);
		Lamp->RegisterComponent();
	}
	Lamp->SetWorldLocation(AtM * DragonUnits::M);
	Lamp->SetIntensity(Candela);
	Lamp->SetAttenuationRadius(RadiusM * DragonUnits::M);
	Lamp->SetLightColor(Color);
	Lamp->SetVisibility(true);
	UE_LOG(LogDragon, Display, TEXT("[Scene] %s: lamp %.0f cd r=%.0f m at (%.0f, %.0f, %.1f)"), *SceneId.ToString(), Candela, RadiusM, AtM.X, AtM.Y, AtM.Z);
}

void ADragonSceneDirector::StartFade(float To, float Dur)
{
	FadeFrom = Fade;
	FadeTo = FMath::Clamp(To, 0.f, 1.f);
	FadeT = 0.f;
	FadeDur = FMath::Max(Dur, 0.f);
	if (FadeDur <= 0.f) Fade = FadeTo;
}

void ADragonSceneDirector::TickFades(float RealDt)
{
	if (RealDt <= 0.f) return;
	if (Letterbox != LetterboxTarget)
	{
		const float Step = LetterboxRate * RealDt;
		Letterbox = Letterbox < LetterboxTarget ? FMath::Min(LetterboxTarget, Letterbox + Step) : FMath::Max(LetterboxTarget, Letterbox - Step);
	}
	if (FadeDur > 0.f && FadeT < FadeDur)
	{
		FadeT = FMath::Min(FadeDur, FadeT + RealDt);
		Fade = FMath::Lerp(FadeFrom, FadeTo, FadeT / FadeDur);
	}
}

void ADragonSceneDirector::Simulate(double FromT, double ToT, bool bOnlyVisual)
{
	UDragonDialogueSubsystem* Dlg = bOnlyVisual ? nullptr : UDragonDialogueSubsystem::Get(this);
	std::vector<const DragonCore::SceneEvent*> Due;
	DragonCore::EventsBetween(Scene, FromT, ToT, Due);
	double Cur = FMath::Max(FromT, 0.0);
	for (const DragonCore::SceneEvent* E : Due)
	{
		const float Step = static_cast<float>(E->AtS - Cur);
		TickFades(Step);
		if (Dlg && Step > 0.f) Dlg->TickLines(Step);
		FireEvent(*E, bOnlyVisual);
		Cur = E->AtS;
	}
	const float Rest = static_cast<float>(ToT - Cur);
	TickFades(Rest);
	if (Dlg && Rest > 0.f) Dlg->TickLines(Rest);
	T = static_cast<float>(ToT);
}

void ADragonSceneDirector::TickSkipInput(float RealDt)
{
	const APlayerController* PC = GetPC();
	const bool bDown = PC && (PC->IsInputKeyDown(EKeys::SpaceBar) || PC->IsInputKeyDown(EKeys::Escape)
		|| PC->IsInputKeyDown(EKeys::Enter) || PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Bottom));
	if (!bSkipArmed)
	{
		// Space was probably held to climb when the scene began: that is not a request to skip.
		bSkipArmed = !bDown;
		SkipHold = 0.f;
		return;
	}
	// The ring only fills while its prompt is on screen (SYS_UI §5.13: 0.9 s in).
	if (bDown && ShowSkipPrompt()) SkipHold = FMath::Min(1.f, SkipHold + RealDt / FMath::Max(SkipHoldSeconds, 0.05f));
	else SkipHold = FMath::Max(0.f, SkipHold - RealDt * 4.f);
	if (SkipHold >= 1.f) Skip();
}

// =================================================================================================
// Console (development builds)
// =================================================================================================

#if !UE_BUILD_SHIPPING
namespace
{
	void CmdScenePlay(const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Args.Num() < 1)
		{
			UE_LOG(LogDragon, Display, TEXT("[Scene] usage: DF.ScenePlay <scene id>"));
			return;
		}
		if (ADragonSceneDirector* D = ADragonSceneDirector::GetOrSpawn(World)) D->Play(FName(*Args[0]));
	}

	void CmdSceneStop(const TArray<FString>& /*Args*/, UWorld* World)
	{
		if (ADragonSceneDirector* D = ADragonSceneDirector::Get(World)) D->Stop();
	}

	void CmdSceneSeek(const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Args.Num() < 2)
		{
			UE_LOG(LogDragon, Display, TEXT("[Scene] usage: DF.SceneSeek <scene id> <seconds>"));
			return;
		}
		UDragonStoryDirector* SD = UDragonStoryDirector::Get(World);
		if (SD && !SD->IsLoaded()) SD->LoadAll();
		const DragonCore::SceneData* Data = SD ? SD->FindScene(FName(*Args[0])) : nullptr;
		ADragonSceneDirector* D = ADragonSceneDirector::GetOrSpawn(World);
		if (Data && D) D->SeekAndHold(*Data, FCString::Atof(*Args[1]));
		else UE_LOG(LogDragon, Warning, TEXT("[Scene] DF.SceneSeek: scene %s not found"), *Args[0]);
	}

	FAutoConsoleCommandWithWorldAndArgs GScenePlayCmd(TEXT("DF.ScenePlay"), TEXT("DF.ScenePlay <id>: play a story scene now"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdScenePlay));
	FAutoConsoleCommandWithWorldAndArgs GSceneStopCmd(TEXT("DF.SceneStop"), TEXT("DF.SceneStop: end the scene playing (or held)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdSceneStop));
	FAutoConsoleCommandWithWorldAndArgs GSceneSeekCmd(TEXT("DF.SceneSeek"), TEXT("DF.SceneSeek <id> <t>: pose a scene at t seconds and hold it (DF.SceneStop to leave)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdSceneSeek));
}
#endif
