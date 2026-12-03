#include "DragonMusicDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonGameInstance.h"
#include "DragonSky.h"
#include "Core/DragonDialogueCore.h"
#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Sound/SoundWaveProcedural.h"
#include "Stats/Stats.h"
#include <vector>

namespace
{
	constexpr int32 Rate = 48000;
	constexpr float BufferS = 1.2f;       // queued ahead: the offscreen game ticks at ~3 fps
	constexpr float ChunkS = 0.25f;
	constexpr float VisitS = 166.f;       // one intro pass (mus_x_sea_day: 166.7 s)
	constexpr float DuckGain = 0.5f;      // about -6 dB under a line

	/** Data/Audio/Music/<cue>_<seg>_mix.wav (mini.sh music-assets), else the pipeline's own render. */
	FString FindRender(const FString& Cue, const TCHAR* Seg)
	{
		const FString Name = FString::Printf(TEXT("%s_%s_mix.wav"), *Cue, Seg);
		const FString A = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Audio/Music") / Name);
		if (FPaths::FileExists(A)) return A;
		const FString B = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Downloads/MusicRenders") / Cue / TEXT("deliver") / Name);
		if (FPaths::FileExists(B)) return B;
		const FString C = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Audio/Music") / Name);
		return FPaths::FileExists(C) ? C : FString();
	}

	bool ReadStereo(const FString& Path, TArray<int16>& Out)
	{
		TArray<uint8> Bytes;
		if (Path.IsEmpty() || !FFileHelper::LoadFileToArray(Bytes, *Path)) return false;
		std::vector<uint8_t> B(Bytes.GetData(), Bytes.GetData() + Bytes.Num());
		DragonCore::WavData W;
		std::string Err;
		if (!DragonCore::ParseWav(B, W, &Err) || W.SampleRate != Rate || W.Channels < 1)
		{
			UE_LOG(LogDragon, Warning, TEXT("[Music] %s: not 16-bit 48 kHz PCM (%s)"), *Path, *DragonBridge::ToF(Err));
			return false;
		}
		const int32 Frames = (int32)(W.Samples.size() / (size_t)W.Channels);
		Out.SetNumUninitialized(Frames * 2);
		for (int32 f = 0; f < Frames; ++f)
		{
			const int16 L = W.Samples[(size_t)f * W.Channels];
			const int16 R = W.Samples[(size_t)f * W.Channels + (W.Channels > 1 ? 1 : 0)];
			Out[f * 2] = L;
			Out[f * 2 + 1] = R;
		}
		return true;
	}
}

UDragonMusicDirector* UDragonMusicDirector::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonMusicDirector>() : nullptr;
}

bool UDragonMusicDirector::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonMusicDirector::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Explore.Id = TEXT("mus_x_sea_day");
	Tension.Id = TEXT("mus_tension");
	Hunt.Id = TEXT("mus_hunt");
	Wonder.Id = TEXT("mus_title");
	const TCHAR* Cmd = FCommandLine::Get();
	bDisabled = FParse::Param(Cmd, TEXT("NoSound")) || FParse::Param(Cmd, TEXT("NoMusic"));
	SilenceUntil = 30.0;   // never within 30 s of loading (§5.6 rule 2)
}

void UDragonMusicDirector::Deinitialize()
{
	if (Voice) Voice->Stop();
	Voice = nullptr;
	Wave = nullptr;
	Super::Deinitialize();
}

TStatId UDragonMusicDirector::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonMusicDirector, STATGROUP_Tickables);
}

bool UDragonMusicDirector::CanPlay() const
{
	if (bDisabled) return false;
	const UDragonGameInstance* GI = UDragonGameInstance::Get(this);
	return !(GI && GI->IsUnattendedRun());
}

UDragonMusicDirector::FCue* UDragonMusicDirector::CueFor(EDragonMusicState S)
{
	return S == EDragonMusicState::Explore ? &Explore : S == EDragonMusicState::Wonder ? &Wonder : S == EDragonMusicState::Tension ? &Tension : S == EDragonMusicState::Hunt ? &Hunt : nullptr;
}

bool UDragonMusicDirector::LoadCue(FCue& C)
{
	if (C.bTried) return C.bOk;
	C.bTried = true;
	const double T0 = FPlatformTime::Seconds();
	C.bOk = ReadStereo(FindRender(C.Id, TEXT("intro")), C.Intro) && ReadStereo(FindRender(C.Id, TEXT("loop")), C.Loop);
	if (C.bOk)
	{
		UE_LOG(LogDragon, Display, TEXT("[Music] loaded %s: intro %.1f s, loop %.1f s (%.0f ms)"), *C.Id, C.Intro.Num() / 2.0 / Rate, C.Loop.Num() / 2.0 / Rate, (FPlatformTime::Seconds() - T0) * 1000.0);
	}
	else if (!bWarnedMissing)
	{
		bWarnedMissing = true;
		UE_LOG(LogDragon, Display, TEXT("[Music] no render of %s (Data/Audio/Music or Data/Downloads/MusicRenders): the director runs silent"), *C.Id);
	}
	return C.bOk;
}

void UDragonMusicDirector::Enter(EDragonMusicState S, const TCHAR* Why, bool bStory)
{
	bStoryHeld = bStory && S != EDragonMusicState::Silence;
	if (S == State && S != EDragonMusicState::Silence) return;
	UE_LOG(LogDragon, Display, TEXT("[Music] state %s (%s)%s"), S == EDragonMusicState::Explore ? TEXT("explore") : S == EDragonMusicState::Wonder ? TEXT("wonder")
		: S == EDragonMusicState::Tension ? TEXT("tension") : S == EDragonMusicState::Hunt ? TEXT("hunt") : TEXT("silence"),
		Why, CanPlay() ? TEXT("") : TEXT(" [muted: unattended or -NoSound]"));
	State = S;
	if (S == EDragonMusicState::Silence)
	{
		TargetGain = 0.f;
		GainRate = 0.25f;
		SilenceUntil = FMath::Max(SilenceUntil, Clock + 90.0 + 210.0 * FMath::FRand());
		return;
	}
	FCue* C = CueFor(S);
	if (!CanPlay() || !C || !LoadCue(*C))
	{
		// (M8a) no render for this state yet (tension, hunt): the cue that was playing fades out, the state holds in silence
		if (C && !C->bOk && (S == EDragonMusicState::Tension || S == EDragonMusicState::Hunt))
		{
			TargetGain = 0.f;
			GainRate = 0.25f;
			UE_LOG(LogDragon, Display, TEXT("[Music] %s has no render yet (%s): held in silence"), *C->Id, S == EDragonMusicState::Tension ? TEXT("tension") : TEXT("hunt"));
			return;
		}
		Playing = nullptr;
		return;
	}
	Playing = C;
	bInLoop = false;
	Cursor = 0;
	Played = 0;
	Gain = 0.f;
	TargetGain = 1.f;
	GainRate = 0.5f;
	PassS = VisitS;
	if (!Voice)
	{
		Wave = NewObject<USoundWaveProcedural>(this);
		Wave->SetSampleRate(Rate);
		Wave->NumChannels = 2;
		Wave->Duration = INDEFINITELY_LOOPING_DURATION;
		Wave->bLooping = false;
		Wave->SoundGroup = SOUNDGROUP_Music;
		Voice = UGameplayStatics::CreateSound2D(GetWorld(), Wave, 0.8f, 1.f, 0.f, nullptr, true, false);
		if (Voice) { Voice->bIsUISound = false; Voice->Play(); bVoice = true; }
	}
	UE_LOG(LogDragon, Display, TEXT("[Music] cue %s from its intro"), *C->Id);
}

void UDragonMusicDirector::StoryCue(const FString& Cue)
{
	if (Cue == TEXT("silence")) Enter(EDragonMusicState::Silence, TEXT("story"), true);
	else if (Cue == TEXT("wonder") || Cue == TEXT("mus_title")) Enter(EDragonMusicState::Wonder, TEXT("story"), true);
	else if (Cue == TEXT("tension") || Cue == TEXT("mus_tension")) Enter(EDragonMusicState::Tension, TEXT("story"), true);
	else if (Cue == TEXT("hunt") || Cue == TEXT("mus_hunt")) Enter(EDragonMusicState::Hunt, TEXT("story"), true);
	else Enter(EDragonMusicState::Explore, TEXT("story"), true);
}

void UDragonMusicDirector::NoteReason(const TCHAR* Reason)
{
	if (State != EDragonMusicState::Silence || Clock < SilenceUntil) return;
	if (const ADragonSky* Sky = ADragonSky::Get(GetWorld()))
		if (Sky->Weather == EDragonWeather::Fog || Sky->Weather == EDragonWeather::Storm) return;   // §5.6 rule 4
	Enter(EDragonMusicState::Explore, Reason, false);
}

void UDragonMusicDirector::Feed(float Dt)
{
	if (!Wave || !Voice) return;
	// Duck under dialogue (§5.6 rule 3, simplified to a 6 dB duck).
	const UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(GetWorld());
	const float Duck = (D && D->IsBusy()) ? DuckGain : 1.f;
	const int32 Want = (int32)(BufferS * Rate) * 2 * sizeof(int16);
	while (Wave->GetAvailableAudioByteCount() < Want)
	{
		const int32 Frames = (int32)(ChunkS * Rate);
		TArray<int16> Out;
		Out.SetNumZeroed(Frames * 2);
		const float Step = GainRate / Rate;
		for (int32 f = 0; f < Frames; ++f)
		{
			Gain = Gain < TargetGain ? FMath::Min(TargetGain, Gain + Step) : FMath::Max(TargetGain, Gain - Step);
			if (!Playing || Gain <= 0.f) continue;
			const TArray<int16>& Src = bInLoop ? Playing->Loop : Playing->Intro;
			if (Cursor * 2 + 1 >= Src.Num()) { bInLoop = true; Cursor = 0; }
			const TArray<int16>& S2 = bInLoop ? Playing->Loop : Playing->Intro;
			if (S2.Num() < 2) continue;
			const float G = Gain * Duck;
			Out[f * 2] = (int16)FMath::Clamp(FMath::RoundToInt(S2[Cursor * 2] * G), -32767, 32767);
			Out[f * 2 + 1] = (int16)FMath::Clamp(FMath::RoundToInt(S2[Cursor * 2 + 1] * G), -32767, 32767);
			++Cursor;
			++Played;
		}
		Wave->QueueAudio(reinterpret_cast<const uint8*>(Out.GetData()), Out.Num() * sizeof(int16));
	}
}

void UDragonMusicDirector::Tick(float DeltaTime)
{
	const float Dt = FMath::Clamp(DeltaTime, 0.f, 0.5f);
	Clock += Dt;
	// Dawn and dusk are reasons for a visit (§5.6 rule 2).
	if (const ADragonSky* Sky = ADragonSky::Get(GetWorld()))
	{
		const float H = Sky->Hours;
		if (LastHour >= 0.f && ((LastHour < 5.5f && H >= 5.5f) || (LastHour < 20.5f && H >= 20.5f))) NoteReason(TEXT("dawn or dusk"));
		LastHour = H;
	}
	if (State != EDragonMusicState::Silence && Playing)
	{
		PassS -= Dt;
		if (PassS <= 0.f && TargetGain > 0.f)
		{
			UE_LOG(LogDragon, Display, TEXT("[Music] %s: the visit ends, fading"), *Playing->Id);
			Enter(EDragonMusicState::Silence, TEXT("the visit's pass is over"), false);
		}
	}
	if (State == EDragonMusicState::Silence && Gain <= 0.f) Playing = nullptr;
	Feed(Dt);
}
