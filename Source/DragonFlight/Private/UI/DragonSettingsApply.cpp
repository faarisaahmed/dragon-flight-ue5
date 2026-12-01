#include "UI/DragonUISettings.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "UI/DragonUISound.h"
#include "AudioDevice.h"
#include "AudioDeviceHandle.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PostProcessComponent.h"
#include "Engine/Engine.h"
#include "Engine/EngineBaseTypes.h"
#include "Engine/UserInterfaceSettings.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/GameUserSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

// FDragonSettingsApply (IMPL_M1C §6.2): the engine side of the settings that can apply in M1C.
//
// The rule that keeps -Bench and AutoShot 40-44 where they are: at the default value every setting
// here leaves the engine exactly as the game left it before M1C. Nothing is pushed when it already
// matches (no ApplySettings at start-up), motion blur at its default does not override the sky's own
// post-process value, and brightness at 0 EV adds no post-process blend at all.
//
// Settings with an owner of their own (quality preset, render resolution, fullscreen, vsync, mouse
// sensitivity and invert) are not stored in FDragonUISettings and so never pass through here: the
// Settings page calls those owners directly (DragonSettingsRows.cpp), exactly as the canvas menu did.
// Everything not listed below is stored only; its consumer reads FDragonUISettings::Get() itself
// (HUD layer, style, format, nav config, input preprocessor).
//
// Brightness. The sky's unbound post-process component (ADragonSky::Post) rewrites its
// AutoExposureBias every tick for weather and dusk, and a second post-process override of the same
// field would REPLACE that value, not add to it. So the bias is applied as one extra blend in the
// player camera manager's post-process cache (APlayerCameraManager::AddCachedPPBlend, weight 1, the
// last entry, so it wins): AutoExposureBias = the sky's bias this frame + the player's EV. The cache
// is cleared by every camera update (ApplyCameraModifiers), so the blend is re-added each frame from
// FWorldDelegates::OnWorldPostActorTick, which runs after the camera update and before the frame is
// drawn. While the game is paused the camera does not update and the cache is kept as it is, so a
// change made in the paused hub (the calibration's live preview) edits the existing entry in place.
// r.ExposureOffset would have been additive, but it is a cheat variable (read-only in Shipping).

namespace
{
	/** A frame limit of "Off": high enough to never bind, and non-zero so the controller's pacer stands down (it runs only while the limit is 0). */
	constexpr float OffLimitFps = 1000.f;
	/** The sky's motion blur amount (DragonSky.cpp): the slider's default (50 %) is this exact look. */
	constexpr float SkyMotionBlur = 0.35f;

	FDelegateHandle GPostTickHandle;
	float GTargetEV = 0.f;                              // the EV the hook keeps applying (preview or saved)
	TWeakObjectPtr<APlayerCameraManager> GBlendOwner;   // where our blend went last
	int32 GBlendIndex = INDEX_NONE;
	float GAppliedMaster = -1.f;

	APlayerController* LocalPC(UWorld* World)
	{
		if (!World && GEngine && GEngine->GameViewport) World = GEngine->GameViewport->GetWorld();
		return World ? World->GetFirstPlayerController() : nullptr;
	}

	float SkyBias(UWorld* World)
	{
		const ADragonSky* Sky = World ? ADragonSky::Get(World) : nullptr;
		if (Sky && Sky->Post && Sky->Post->Settings.bOverride_AutoExposureBias) return Sky->Post->Settings.AutoExposureBias;
		return 0.f;
	}

	FPostProcessSettings BiasBlend(UWorld* World, float EV)
	{
		FPostProcessSettings PP;
		PP.bOverride_AutoExposureBias = true;
		PP.AutoExposureBias = SkyBias(World) + EV;
		return PP;
	}

	/** Adds the bias blend after this frame's camera update (the cache was just cleared). */
	void AddBlend(UWorld* World, APlayerCameraManager* PCM, float EV)
	{
		FPostProcessSettings PP = BiasBlend(World, EV);
		PCM->AddCachedPPBlend(PP, 1.f);
		TArray<FPostProcessSettings> const* Settings = nullptr;
		TArray<float> const* Weights = nullptr;
		PCM->GetCachedPostProcessBlends(Settings, Weights);
		GBlendOwner = PCM;
		GBlendIndex = Settings ? Settings->Num() - 1 : INDEX_NONE;
	}

	/**
	 * Paused: the camera manager keeps last frame's cache, ours included. Edit our entry when it is
	 * still there (same owner, same index, still an exposure override), else add one.
	 */
	void PushBiasWhilePaused(UWorld* World, float EV)
	{
		APlayerController* PC = LocalPC(World);
		APlayerCameraManager* PCM = PC ? PC->PlayerCameraManager.Get() : nullptr;
		if (!PCM) return;
		TArray<FPostProcessSettings> const* Settings = nullptr;
		TArray<float> const* Weights = nullptr;
		PCM->GetCachedPostProcessBlends(Settings, Weights);
		if (Settings && GBlendOwner.Get() == PCM && Settings->IsValidIndex(GBlendIndex) && (*Settings)[GBlendIndex].bOverride_AutoExposureBias)
		{
			// The engine hands the cache out const; this is the one entry we put there ourselves.
			FPostProcessSettings& Ours = const_cast<FPostProcessSettings&>((*Settings)[GBlendIndex]);
			Ours.AutoExposureBias = SkyBias(World) + EV;
			return;
		}
		if (!FMath::IsNearlyZero(EV)) AddBlend(World, PCM, EV);
	}

	/**
	 * Every frame the world ticks (never while paused): the brightness blend, and the pad climb
	 * trigger on whichever pawn is possessed now (a pawn spawned after the setting was applied, or
	 * re-possessed, would otherwise keep its class default).
	 */
	void OnPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds)
	{
		if (!World || !World->IsGameWorld() || TickType == LEVELTICK_TimeOnly) return;
		APlayerController* PC = World->GetFirstPlayerController();
		if (!PC || !PC->IsLocalController()) return;

		if (ADragonPawn* Pawn = Cast<ADragonPawn>(PC->GetPawn()))
		{
			const bool bClimb = FDragonUISettings::Get().bPadClimbOnR2;
			if (Pawn->bPadClimbInvert != bClimb) Pawn->bPadClimbInvert = bClimb;
		}

		if (FMath::IsNearlyZero(GTargetEV)) { GBlendIndex = INDEX_NONE; return; }
		if (APlayerCameraManager* PCM = PC->PlayerCameraManager.Get()) AddBlend(World, PCM, GTargetEV);
	}

	void EnsureHook()
	{
		if (GPostTickHandle.IsValid()) return;
		GPostTickHandle = FWorldDelegates::OnWorldPostActorTick.AddStatic(&OnPostActorTick);
	}

	float FrameLimitFps(EDragonFrameLimit L)
	{
		switch (L)
		{
		case EDragonFrameLimit::Fps30: return 30.f;
		case EDragonFrameLimit::Fps60: return 60.f;
		case EDragonFrameLimit::Fps120: return 120.f;
		case EDragonFrameLimit::Off: return OffLimitFps;
		default: return 0.f;   // AutoPacer: no limit of our own; ADragonPlayerController::TickPacer caps when it must
		}
	}

	void ApplyFrameLimit(const FDragonUISettings& S)
	{
		UGameUserSettings* GUS = GEngine ? GEngine->GetGameUserSettings() : nullptr;
		if (!GUS) return;
		const float Want = FrameLimitFps(S.FrameLimit);
		if (FMath::IsNearlyEqual(GUS->GetFrameRateLimit(), Want, 0.5f)) return;
		// Only the limit: no ApplySettings (it would also re-apply resolution and scalability). The
		// pacer reads GetFrameRateLimit() each frame and takes over again when it is back to 0.
		GUS->SetFrameRateLimit(Want);
		GEngine->SetMaxFPS(Want);
		GUS->SaveSettings();
		UE_LOG(LogDragon, Log, TEXT("[UI] settings: frame limit %s"), Want <= 0.f ? TEXT("auto pacer") : *FString::Printf(TEXT("%.0f fps"), Want));
	}

	void ApplyMotionBlur(const FDragonUISettings& S)
	{
		IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(TEXT("r.MotionBlur.Amount"));
		if (!CV) return;
		// At the default the sky's own amount stays in charge (-1 = no override); elsewhere the slider
		// scales around it, so 50 % is exactly today's 0.35 and 100 % doubles it.
		const bool bDefault = FMath::IsNearlyEqual(S.MotionBlur, FDragonUISettings::Defaults().MotionBlur, 0.005f);
		const float Want = bDefault ? -1.f : S.MotionBlur * (SkyMotionBlur / 0.5f);
		if (FMath::IsNearlyEqual(CV->GetFloat(), Want, 0.001f)) return;
		CV->Set(Want, ECVF_SetByGameSetting);
	}

	void ApplyBrightness(const FDragonUISettings& S, UWorld* World)
	{
		GTargetEV = S.BrightnessEV;
		if (!World && GEngine && GEngine->GameViewport) World = GEngine->GameViewport->GetWorld();
		// Unpaused, the hook re-adds the blend from the next frame on; paused, nothing would until
		// the game resumes, so the live calibration edits the kept cache now.
		if (World && World->IsPaused()) PushBiasWhilePaused(World, GTargetEV);
	}

	void ApplyVolumes(const FDragonUISettings& S, UWorld* World)
	{
		DragonUISfx::SetVolume(S.VolUI * S.VolMaster);
		if (FMath::IsNearlyEqual(GAppliedMaster, S.VolMaster, 0.0005f)) return;
		FAudioDeviceHandle Device = World ? World->GetAudioDevice() : FAudioDeviceHandle();
		if (!Device.IsValid() && GEngine) Device = GEngine->GetMainAudioDevice();
		// -NoSound (tests): no device, nothing to set (and nothing to hear).
		if (!Device.IsValid()) return;
		Device->SetTransientPrimaryVolume(S.VolMaster);
		GAppliedMaster = S.VolMaster;
	}

	void ApplyUiScale(const FDragonUISettings& S)
	{
		UUserInterfaceSettings* UIS = GetMutableDefault<UUserInterfaceSettings>();
		if (!UIS) return;
		if (FMath::IsNearlyEqual(UIS->ApplicationScale, S.UiScale, 0.001f)) return;
		UIS->ApplicationScale = S.UiScale;
		// The game layer's DPI scaler reads the scale through an attribute; a full invalidation makes
		// cached (invalidation-panel) layouts pick it up this frame too. Only on a change.
		if (FSlateApplication::IsInitialized()) FSlateApplication::Get().InvalidateAllWidgets(false);
		UE_LOG(LogDragon, Log, TEXT("[UI] settings: interface scale %.0f %%"), S.UiScale * 100.f);
	}

	void ApplyPadClimb(const FDragonUISettings& S, UWorld* World)
	{
		// The hook keeps every later pawn in step; this is the immediate one (also while paused).
		APlayerController* PC = LocalPC(World);
		if (ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr) Pawn->bPadClimbInvert = S.bPadClimbOnR2;
	}
}

void FDragonSettingsApply::Apply(const FDragonUISettings& S, EDragonSettingsGroup Groups, UWorld* World)
{
	using EG = EDragonSettingsGroup;
	EnsureHook();
	if (!World && GEngine && GEngine->GameViewport) World = GEngine->GameViewport->GetWorld();

	if (EnumHasAnyFlags(Groups, EG::Display))
	{
		ApplyFrameLimit(S);
		ApplyMotionBlur(S);
		ApplyBrightness(S, World);
	}
	if (EnumHasAnyFlags(Groups, EG::Audio)) ApplyVolumes(S, World);
	if (EnumHasAnyFlags(Groups, EG::Controls)) ApplyPadClimb(S, World);
	if (EnumHasAnyFlags(Groups, EG::Hud)) ApplyUiScale(S);
	// Text scale, colour-blind, high contrast and reduce motion (the Style group) are applied by
	// FDragonUIStyle::Invalidate in FDragonUISettings' commit; the HUD, subtitles, units, clock,
	// prompts, confirm button and southpaw are read live by their consumers.
}
