#include "UI/DragonUISettings.h"
#include "DragonFlight.h"
#include "UI/DragonUIStyle.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/GameUserSettings.h"
#include "Misc/ConfigCacheIni.h"

// Every player setting (IMPL_M1C §6), stored one key per field in GameUserSettings.ini under
// [/Script/DragonFlight.DragonUISettings], so a tester can read and edit the file by hand like the
// existing DragonControls/DragonGraphics sections. Enums are written by name ("HudMode=Minimal").
//
// Settings that already have an owner are not duplicated here: mouse sensitivity and invert Y stay
// in [/Script/DragonFlight.DragonControls] (ADragonPlayerController::Get/SetMouseScale, Get/SetInvertY),
// the render resolution in DragonGraphics (ADragonPlayerController::RenderRes / GetRenderResMode),
// quality, fullscreen and vsync in UGameUserSettings. The Settings page reads and writes those owners
// directly; the frame limit is the one value mirrored here (from UGameUserSettings on first run).

namespace
{
	const TCHAR* Section = TEXT("/Script/DragonFlight.DragonUISettings");

	using EG = EDragonSettingsGroup;

	FDragonUISettings& Mutable()
	{
		static FDragonUISettings S;
		return S;
	}

	// Enum names as written to the ini (index = the enum's value).
	const TCHAR* const NDifficulty[] = { TEXT("Gentle"), TEXT("Watchful"), TEXT("Relentless"), TEXT("Custom") };
	const TCHAR* const NGuidance[] = { TEXT("Marked"), TEXT("Told") };
	const TCHAR* const NStruggle[] = { TEXT("Alternate"), TEXT("HoldAssist"), TEXT("Auto") };
	const TCHAR* const NAimAssist[] = { TEXT("Off"), TEXT("Light"), TEXT("Strong") };
	const TCHAR* const NUnits[] = { TEXT("MphMetres"), TEXT("Metric"), TEXT("Imperial") };
	const TCHAR* const NHudMode[] = { TEXT("Contextual"), TEXT("Full"), TEXT("Minimal"), TEXT("Off") };
	const TCHAR* const NRule[] = { TEXT("Auto"), TEXT("Always"), TEXT("Never") };
	const TCHAR* const NReticle[] = { TEXT("AimOnly"), TEXT("Always"), TEXT("Dot") };
	const TCHAR* const NUltrawide[] = { TEXT("FullWidth"), TEXT("Clamp16x9") };
	const TCHAR* const NFrameLimit[] = { TEXT("AutoPacer"), TEXT("Fps30"), TEXT("Fps60"), TEXT("Fps120"), TEXT("Off") };
	const TCHAR* const NDynRange[] = { TEXT("Wide"), TEXT("Night") };
	const TCHAR* const NColourBlind[] = { TEXT("Off"), TEXT("Protan"), TEXT("Deutan"), TEXT("Tritan") };
	const TCHAR* const NSubSize[] = { TEXT("S"), TEXT("M"), TEXT("L"), TEXT("XL") };
	const TCHAR* const NAmbient[] = { TEXT("Off"), TEXT("NearOnly"), TEXT("All") };
	const TCHAR* const NPrompt[] = { TEXT("Auto"), TEXT("Keyboard"), TEXT("Xbox"), TEXT("PlayStation") };
	const TCHAR* const NElement[] = { TEXT("Compass"), TEXT("Region"), TEXT("Clock"), TEXT("Objective"), TEXT("Instruments"), TEXT("Condition"),
		TEXT("Prompts"), TEXT("Toasts"), TEXT("Subtitles"), TEXT("Reticle"), TEXT("Stamina"), TEXT("Markers") };
	static_assert(UE_ARRAY_COUNT(NElement) == (int32)EHudElement::Count, "one ini key per HUD element");

	/** One stored field. Every enum in DragonUISettings.h is uint8-based, so they share one kind. */
	struct FSettingField
	{
		enum class EKind : uint8 { Float, Bool, Int, Enum };
		EG Group = EG::None;
		FString Key;
		EKind Kind = EKind::Float;
		void* Ptr = nullptr;
		const TCHAR* const* Names = nullptr;
		int32 NumNames = 0;
	};

	template <typename TEnum, int32 N>
	void AddEnum(TArray<FSettingField>& Out, EG Group, const TCHAR* Key, TEnum& V, const TCHAR* const (&Names)[N])
	{
		static_assert(sizeof(TEnum) == 1, "settings enums are uint8");
		FSettingField F; F.Group = Group; F.Key = Key; F.Kind = FSettingField::EKind::Enum; F.Ptr = &V; F.Names = Names; F.NumNames = N;
		Out.Add(MoveTemp(F));
	}

	void AddFloat(TArray<FSettingField>& Out, EG Group, const TCHAR* Key, float& V)
	{
		FSettingField F; F.Group = Group; F.Key = Key; F.Kind = FSettingField::EKind::Float; F.Ptr = &V;
		Out.Add(MoveTemp(F));
	}

	void AddBool(TArray<FSettingField>& Out, EG Group, const TCHAR* Key, bool& V)
	{
		FSettingField F; F.Group = Group; F.Key = Key; F.Kind = FSettingField::EKind::Bool; F.Ptr = &V;
		Out.Add(MoveTemp(F));
	}

	void AddInt(TArray<FSettingField>& Out, EG Group, const TCHAR* Key, int32& V)
	{
		FSettingField F; F.Group = Group; F.Key = Key; F.Kind = FSettingField::EKind::Int; F.Ptr = &V;
		Out.Add(MoveTemp(F));
	}

	/**
	 * Every field of S, in a fixed order (ResetGroup walks the defaults and the live struct side by
	 * side). The group is the Settings page category; the Style flag marks what rebuilds fonts/tokens.
	 */
	void Fields(FDragonUISettings& S, TArray<FSettingField>& Out)
	{
		Out.Reset();
		// Gameplay
		AddEnum(Out, EG::Gameplay, TEXT("Difficulty"), S.Difficulty, NDifficulty);
		AddFloat(Out, EG::Gameplay, TEXT("HuntSight"), S.HuntSight);
		AddFloat(Out, EG::Gameplay, TEXT("HuntAim"), S.HuntAim);
		AddFloat(Out, EG::Gameplay, TEXT("HuntGrip"), S.HuntGrip);
		AddFloat(Out, EG::Gameplay, TEXT("HuntPursuit"), S.HuntPursuit);
		AddEnum(Out, EG::Gameplay, TEXT("Guidance"), S.Guidance, NGuidance);
		AddEnum(Out, EG::Gameplay, TEXT("Struggle"), S.Struggle, NStruggle);
		AddBool(Out, EG::Gameplay, TEXT("LandingAssist"), S.bLandingAssist);
		AddEnum(Out, EG::Gameplay, TEXT("AimAssist"), S.AimAssist, NAimAssist);
		AddFloat(Out, EG::Gameplay, TEXT("CamTrailDelayS"), S.CamTrailDelayS);
		AddFloat(Out, EG::Gameplay, TEXT("CamDistance"), S.CamDistance);
		AddEnum(Out, EG::Gameplay, TEXT("Units"), S.Units, NUnits);
		AddBool(Out, EG::Gameplay, TEXT("Clock24"), S.bClock24);
		// HUD
		AddEnum(Out, EG::Hud, TEXT("HudMode"), S.HudMode, NHudMode);
		for (int32 i = 0; i < (int32)EHudElement::Count; ++i)
		{
			FSettingField F; F.Group = EG::Hud; F.Key = FString::Printf(TEXT("Element.%s"), NElement[i]); F.Kind = FSettingField::EKind::Enum;
			F.Ptr = &S.ElementRules[i]; F.Names = NRule; F.NumNames = UE_ARRAY_COUNT(NRule);
			Out.Add(MoveTemp(F));
		}
		AddBool(Out, EG::Hud, TEXT("Minimap"), S.bMinimap);
		static const TCHAR* NChartStyle[] = { TEXT("Ink"), TEXT("Eagle") };
		AddEnum(Out, EG::Hud, TEXT("ChartStyle"), S.ChartStyle, NChartStyle);
		AddBool(Out, EG::Hud, TEXT("VisionCones"), S.bVisionCones);
		AddEnum(Out, EG::Hud, TEXT("Reticle"), S.Reticle, NReticle);
		AddFloat(Out, EG::Hud, TEXT("UiScale"), S.UiScale);
		AddFloat(Out, EG::Hud, TEXT("SafeArea"), S.SafeArea);
		AddEnum(Out, EG::Hud, TEXT("Ultrawide"), S.Ultrawide, NUltrawide);
		AddBool(Out, EG::Hud, TEXT("ShowHud"), S.bShowHud);
		// Display
		AddFloat(Out, EG::Display, TEXT("FieldOfView"), S.FieldOfView);
		AddFloat(Out, EG::Display, TEXT("MotionBlur"), S.MotionBlur);
		AddFloat(Out, EG::Display, TEXT("CameraShake"), S.CameraShake);
		AddBool(Out, EG::Display, TEXT("FilmGrain"), S.bFilmGrain);
		AddEnum(Out, EG::Display, TEXT("FrameLimit"), S.FrameLimit, NFrameLimit);
		AddFloat(Out, EG::Display, TEXT("BrightnessEV"), S.BrightnessEV);
		AddBool(Out, EG::Display, TEXT("BrightnessCalibrated"), S.bBrightnessCalibrated);
		// Audio
		AddFloat(Out, EG::Audio, TEXT("VolMaster"), S.VolMaster);
		AddFloat(Out, EG::Audio, TEXT("VolMusic"), S.VolMusic);
		AddFloat(Out, EG::Audio, TEXT("VolEffects"), S.VolEffects);
		AddFloat(Out, EG::Audio, TEXT("VolWorld"), S.VolWorld);
		AddFloat(Out, EG::Audio, TEXT("VolVoices"), S.VolVoices);
		AddFloat(Out, EG::Audio, TEXT("VolUI"), S.VolUI);
		AddEnum(Out, EG::Audio, TEXT("DynRange"), S.DynRange, NDynRange);
		AddBool(Out, EG::Audio, TEXT("Mono"), S.bMono);
		AddBool(Out, EG::Audio, TEXT("SoundCaptions"), S.bSoundCaptions);
		// Controls
		AddBool(Out, EG::Controls, TEXT("InvertYPad"), S.bInvertYPad);
		AddFloat(Out, EG::Controls, TEXT("StickInner"), S.StickInner);
		AddFloat(Out, EG::Controls, TEXT("StickOuter"), S.StickOuter);
		AddFloat(Out, EG::Controls, TEXT("TakeoffTrigger"), S.TakeoffTrigger);
		AddFloat(Out, EG::Controls, TEXT("DoubleTapS"), S.DoubleTapS);
		AddBool(Out, EG::Controls, TEXT("ToggleLand"), S.bToggleLand);
		AddBool(Out, EG::Controls, TEXT("ToggleAim"), S.bToggleAim);
		AddBool(Out, EG::Controls, TEXT("ToggleSprint"), S.bToggleSprint);
		AddBool(Out, EG::Controls, TEXT("ToggleInteract"), S.bToggleInteract);
		AddFloat(Out, EG::Controls, TEXT("Vibration"), S.Vibration);
		AddEnum(Out, EG::Controls, TEXT("PromptStyle"), S.PromptStyle, NPrompt);
		AddBool(Out, EG::Controls, TEXT("ConfirmCircle"), S.bConfirmCircle);
		AddBool(Out, EG::Controls, TEXT("PadClimbOnR2"), S.bPadClimbOnR2);
		AddBool(Out, EG::Controls, TEXT("Southpaw"), S.bSouthpaw);
		// Accessibility (the last four also rebuild the look: the Style flag)
		AddBool(Out, EG::Access, TEXT("Subtitles"), S.bSubtitles);
		AddEnum(Out, EG::Access, TEXT("SubtitleSize"), S.SubtitleSize, NSubSize);
		AddFloat(Out, EG::Access, TEXT("SubtitleBackground"), S.SubtitleBackground);
		AddBool(Out, EG::Access, TEXT("SpeakerNames"), S.bSpeakerNames);
		AddBool(Out, EG::Access, TEXT("SpeakerColours"), S.bSpeakerColours);
		AddBool(Out, EG::Access, TEXT("SubtitleDirection"), S.bSubtitleDirection);
		AddEnum(Out, EG::Access, TEXT("AmbientSubs"), S.AmbientSubs, NAmbient);
		AddEnum(Out, EG::Access | EG::Style, TEXT("ColourBlind"), S.ColourBlind, NColourBlind);
		AddBool(Out, EG::Access | EG::Style, TEXT("HighContrast"), S.bHighContrast);
		AddBool(Out, EG::Access | EG::Style, TEXT("ReduceMotion"), S.bReduceMotion);
		AddBool(Out, EG::Access, TEXT("ReduceFlashes"), S.bReduceFlashes);
		AddBool(Out, EG::Access, TEXT("HoldToToggleAll"), S.bHoldToToggleAll);
		AddFloat(Out, EG::Access, TEXT("SnareSlowTime"), S.SnareSlowTime);
		AddFloat(Out, EG::Access | EG::Style, TEXT("TextScale"), S.TextScale);
		// Data & privacy
		AddBool(Out, EG::Data, TEXT("CrashReports"), S.bCrashReports);
		AddBool(Out, EG::Data, TEXT("F8Reports"), S.bF8Reports);
		// First-run flags: no group (never reset by a category's "Reset all")
		AddInt(Out, EG::None, TEXT("FlightsStarted"), S.FlightsStarted);
	}

	void ReadField(const FSettingField& F)
	{
		switch (F.Kind)
		{
		case FSettingField::EKind::Float: GConfig->GetFloat(Section, *F.Key, *static_cast<float*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Bool: GConfig->GetBool(Section, *F.Key, *static_cast<bool*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Int: GConfig->GetInt(Section, *F.Key, *static_cast<int32*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Enum:
		{
			FString V;
			if (!GConfig->GetString(Section, *F.Key, V, GGameUserSettingsIni)) break;
			V.TrimStartAndEndInline();
			uint8& Out = *static_cast<uint8*>(F.Ptr);
			for (int32 i = 0; i < F.NumNames; ++i)
			{
				if (V.Equals(F.Names[i], ESearchCase::IgnoreCase)) { Out = (uint8)i; return; }
			}
			// a hand-edited number is accepted too
			if (V.IsNumeric()) { Out = (uint8)FMath::Clamp(FCString::Atoi(*V), 0, F.NumNames - 1); return; }
			UE_LOG(LogDragon, Warning, TEXT("[UI] settings: %s=%s is not one of its values (default kept)"), *F.Key, *V);
			break;
		}
		}
	}

	void WriteField(const FSettingField& F)
	{
		switch (F.Kind)
		{
		case FSettingField::EKind::Float: GConfig->SetFloat(Section, *F.Key, *static_cast<const float*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Bool: GConfig->SetBool(Section, *F.Key, *static_cast<const bool*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Int: GConfig->SetInt(Section, *F.Key, *static_cast<const int32*>(F.Ptr), GGameUserSettingsIni); break;
		case FSettingField::EKind::Enum:
		{
			const int32 V = FMath::Clamp<int32>(*static_cast<const uint8*>(F.Ptr), 0, F.NumNames - 1);
			GConfig->SetString(Section, *F.Key, F.Names[V], GGameUserSettingsIni);
			break;
		}
		}
	}

	void CopyField(const FSettingField& From, const FSettingField& To)
	{
		switch (From.Kind)
		{
		case FSettingField::EKind::Float: *static_cast<float*>(To.Ptr) = *static_cast<const float*>(From.Ptr); break;
		case FSettingField::EKind::Bool: *static_cast<bool*>(To.Ptr) = *static_cast<const bool*>(From.Ptr); break;
		case FSettingField::EKind::Int: *static_cast<int32*>(To.Ptr) = *static_cast<const int32*>(From.Ptr); break;
		case FSettingField::EKind::Enum: *static_cast<uint8*>(To.Ptr) = *static_cast<const uint8*>(From.Ptr); break;
		}
	}

	/** The world settings apply to: the game viewport's (nullptr before one exists: Apply copes). */
	UWorld* SettingsWorld()
	{
		return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	/** After any change: persist, rebuild the look if it depends on the change, push to the engine, tell listeners. */
	void Commit(EG Groups)
	{
		FDragonUISettings& S = Mutable();
		S.Sanitize();
		FDragonUISettings::Save();
		if (EnumHasAnyFlags(Groups, EG::Style | EG::Access | EG::Hud)) FDragonUIStyle::Invalidate();
		FDragonSettingsApply::Apply(S, Groups, SettingsWorld());
		FDragonUISettings::OnChanged().Broadcast(Groups);
	}

	template <typename TEnum>
	void ClampEnum(TEnum& V, TEnum Last)
	{
		if ((uint8)V > (uint8)Last) V = Last;
	}
}

const FDragonUISettings& FDragonUISettings::Get()
{
	// A mutable static behind a const reference: AutoShot's in-memory overrides (text scale for the
	// 150 % gallery) may const_cast it without undefined behaviour, and never save.
	return Mutable();
}

void FDragonUISettings::Edit(EDragonSettingsGroup Group, TFunctionRef<void(FDragonUISettings&)> Change)
{
	Change(Mutable());
	Commit(Group);
}

void FDragonUISettings::Load()
{
	FDragonUISettings& S = Mutable();
	S = FDragonUISettings();
	if (!GConfig)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] settings: no config system yet, defaults used"));
		return;
	}
	TArray<FSettingField> List;
	Fields(S, List);
	for (const FSettingField& F : List) ReadField(F);

	// First run: the frame limit a player already set in the engine's own settings carries over.
	FString Ignored;
	if (!GConfig->GetString(Section, TEXT("FrameLimit"), Ignored, GGameUserSettingsIni))
	{
		if (const UGameUserSettings* GUS = GEngine ? GEngine->GetGameUserSettings() : nullptr)
		{
			const float L = GUS->GetFrameRateLimit();
			if (FMath::IsNearlyEqual(L, 30.f, 1.f)) S.FrameLimit = EDragonFrameLimit::Fps30;
			else if (FMath::IsNearlyEqual(L, 60.f, 1.f)) S.FrameLimit = EDragonFrameLimit::Fps60;
			else if (FMath::IsNearlyEqual(L, 120.f, 1.f)) S.FrameLimit = EDragonFrameLimit::Fps120;
		}
	}
	// (M3 round 2) Metric became the default. A file written before that holds MphMetres because it was the
	// default then, not because anyone chose it: move it once (the key marks the file as seen).
	bool bUnitsSeen = false;
	if (!GConfig->GetBool(Section, TEXT("UnitsDefaultMetric"), bUnitsSeen, GGameUserSettingsIni) || !bUnitsSeen)
	{
		if (S.Units == EDragonUnits::MphMetres) S.Units = EDragonUnits::Metric;
		GConfig->SetBool(Section, TEXT("UnitsDefaultMetric"), true, GGameUserSettingsIni);
		GConfig->SetString(Section, TEXT("Units"), NUnits[(int32)S.Units], GGameUserSettingsIni);
	}
	S.Sanitize();
	FDragonUIStyle::Invalidate();
	UE_LOG(LogDragon, Log, TEXT("[UI] settings: text %.0f %%, ui %.0f %%, hud %s, units %s, clock %s%s%s"),
		S.TextScale * 100.f, S.UiScale * 100.f, NHudMode[(int32)S.HudMode], NUnits[(int32)S.Units], S.bClock24 ? TEXT("24 h") : TEXT("12 h"),
		S.bReduceMotion ? TEXT(", reduce motion") : TEXT(""), S.ColourBlind != EDragonColourBlind::Off ? TEXT(", colour-blind remap") : TEXT(""));
}

void FDragonUISettings::Save()
{
	if (!GConfig) return;
	TArray<FSettingField> List;
	Fields(Mutable(), List);
	for (const FSettingField& F : List) WriteField(F);
	GConfig->Flush(false, GGameUserSettingsIni);
}

void FDragonUISettings::ResetGroup(EDragonSettingsGroup Group)
{
	// Walk the defaults and the live struct side by side (Fields lists both in the same order).
	FDragonUISettings Def = Defaults();
	TArray<FSettingField> From, To;
	Fields(Def, From);
	Fields(Mutable(), To);
	check(From.Num() == To.Num());
	for (int32 i = 0; i < To.Num(); ++i)
	{
		if (EnumHasAnyFlags(To[i].Group, Group)) CopyField(From[i], To[i]);
	}
	Commit(Group);
}

const FDragonUISettings& FDragonUISettings::Defaults()
{
	static const FDragonUISettings D;
	return D;
}

FDragonUISettings::FOnChanged& FDragonUISettings::OnChanged()
{
	static FOnChanged Delegate;
	return Delegate;
}

void FDragonUISettings::Sanitize()
{
	// Every range from IMPL_M1C §6.1 (a hand-edited ini must never produce a broken screen).
	ClampEnum(Difficulty, EDragonDifficulty::Custom);
	HuntSight = FMath::Clamp(HuntSight, 0.5f, 1.5f);
	HuntAim = FMath::Clamp(HuntAim, 0.5f, 1.5f);
	HuntGrip = FMath::Clamp(HuntGrip, 0.5f, 1.5f);
	HuntPursuit = FMath::Clamp(HuntPursuit, 0.5f, 1.5f);
	ClampEnum(Guidance, EDragonGuidance::Told);
	ClampEnum(Struggle, EDragonStruggle::Auto);
	ClampEnum(AimAssist, EDragonAimAssist::Strong);
	CamTrailDelayS = FMath::Clamp(CamTrailDelayS, 0.3f, 3.f);
	CamDistance = FMath::Clamp(CamDistance, 0.7f, 1.4f);
	ClampEnum(Units, EDragonUnits::Imperial);

	ClampEnum(HudMode, EDragonHudMode::Off);
	for (EHudElementRule& R : ElementRules) ClampEnum(R, EHudElementRule::Never);
	ClampEnum(Reticle, EDragonReticle::Dot);
	UiScale = FMath::Clamp(UiScale, 0.8f, 1.5f);
	SafeArea = FMath::Clamp(SafeArea, 0.85f, 1.f);
	ClampEnum(Ultrawide, EDragonUltrawide::Clamp16x9);

	FieldOfView = FMath::Clamp(FieldOfView, 70.f, 110.f);
	MotionBlur = FMath::Clamp(MotionBlur, 0.f, 1.f);
	CameraShake = FMath::Clamp(CameraShake, 0.f, 1.f);
	ClampEnum(FrameLimit, EDragonFrameLimit::Off);
	BrightnessEV = FMath::Clamp(BrightnessEV, -1.f, 1.f);

	VolMaster = FMath::Clamp(VolMaster, 0.f, 1.f);
	VolMusic = FMath::Clamp(VolMusic, 0.f, 1.f);
	VolEffects = FMath::Clamp(VolEffects, 0.f, 1.f);
	VolWorld = FMath::Clamp(VolWorld, 0.f, 1.f);
	VolVoices = FMath::Clamp(VolVoices, 0.f, 1.f);
	VolUI = FMath::Clamp(VolUI, 0.f, 1.f);
	ClampEnum(DynRange, EDragonDynRange::Night);

	StickInner = FMath::Clamp(StickInner, 0.f, 0.4f);
	StickOuter = FMath::Clamp(StickOuter, FMath::Max(0.6f, StickInner + 0.1f), 1.f);
	TakeoffTrigger = FMath::Clamp(TakeoffTrigger, 0.1f, 1.f);
	DoubleTapS = FMath::Clamp(DoubleTapS, 0.15f, 0.6f);
	Vibration = FMath::Clamp(Vibration, 0.f, 1.f);
	ClampEnum(PromptStyle, EDragonPromptStyle::PlayStation);

	ClampEnum(SubtitleSize, EDragonSubtitleSize::XL);
	SubtitleBackground = FMath::Clamp(SubtitleBackground, 0.f, 1.f);
	ClampEnum(AmbientSubs, EDragonAmbientSubs::All);
	ClampEnum(ColourBlind, EDragonColourBlind::Tritan);
	SnareSlowTime = SnareSlowTime >= 0.25f ? 0.5f : 0.f;   // Off or 50 %: nothing in between
	TextScale = FMath::Clamp(TextScale, 0.8f, 1.5f);

	FlightsStarted = FMath::Max(0, FlightsStarted);
}

float FDragonUISettings::HuntMultiplier(int32 Index) const
{
	// SYS_UI §3.4: Gentle sight 0.7, accuracy 0.6, bind gain 0.6, alarm 9 s; Watchful 1.0, alarm 14 s;
	// Relentless 1.25 / 1.2 / 1.3, alarm 20 s. Pursuit is the alarm as a multiple of Watchful's 14 s.
	static const float Gentle[4] = { 0.7f, 0.6f, 0.6f, 9.f / 14.f };
	static const float Relentless[4] = { 1.25f, 1.2f, 1.3f, 20.f / 14.f };
	const int32 I = FMath::Clamp(Index, 0, 3);
	switch (Difficulty)
	{
	case EDragonDifficulty::Gentle: return Gentle[I];
	case EDragonDifficulty::Relentless: return Relentless[I];
	case EDragonDifficulty::Custom:
	{
		const float Custom[4] = { HuntSight, HuntAim, HuntGrip, HuntPursuit };
		return Custom[I];
	}
	default: return 1.f;
	}
}
