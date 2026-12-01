#include "DragonDialogue.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonIds.h"
#include "DragonStoryDirector.h"
#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Sound/SoundWaveProcedural.h"
#include "Stats/Stats.h"
#include <string>
#include <vector>

// Lines and subtitles (IMPL_M1AB.md §7.2). The queue, timing and card layout are DragonCore
// (DragonDialogueCore, tested on the dev Mac); this file looks lines up, plays an optional wav and
// turns the queue into FDragonSubtitle view-models for the HUD.

namespace
{
	/** SYS_UI §5.12: lines farther than this are tagged [distant]; ambient chatter hides past the second. */
	constexpr double DistantM = 35.0;
	constexpr double AmbientHideM = 80.0;
	constexpr float CardSeconds = 3.5f;
}

UDragonDialogueSubsystem* UDragonDialogueSubsystem::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonDialogueSubsystem>() : nullptr;
}

bool UDragonDialogueSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Game and PIE only: the editor's builder and preview worlds never speak.
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonDialogueSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// FDragonSpeakerCard defaults to a live 3.5 s card; no card until someone speaks.
	Card = FDragonSpeakerCard();
	Card.Duration = 0.f;
}

void UDragonDialogueSubsystem::Deinitialize()
{
	StopAll();
	Super::Deinitialize();
}

TStatId UDragonDialogueSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonDialogueSubsystem, STATGROUP_Tickables);
}

void UDragonDialogueSubsystem::Tick(float DeltaTime)
{
	// A held scene (AutoShot) steps the lines itself, to the exact moment it shows.
	if (bHeldByScene) return;
	TickLines(DeltaTime);
}

void UDragonDialogueSubsystem::TickLines(float DeltaTime)
{
	const bool bCard = Card.Duration > 0.f && Card.Age < Card.Duration;
	if (!Queue.IsBusy() && !bCard && Visible.Num() == 0 && PendingVoiceLine.IsNone()) return;   // idle
	if (bCard) Card.Age += DeltaTime;

	// Copied out before anyone hears about it: the story may Say() the next line from inside
	// NotifyLineFinished, which changes the queue.
	const std::vector<std::string> Finished = Queue.Tick(DeltaTime);
	UDragonStoryDirector* SD = Finished.empty() ? nullptr : UDragonStoryDirector::Get(this);
	for (const std::string& IdS : Finished)
	{
		const FName Id = DragonBridge::ToName(IdS);
		Sources.Remove(Id);
		const bool bAdHoc = AdHoc.Remove(Id) > 0;
		AdHocSpeakers.Remove(Id);
		// A line cut short takes its voice with it.
		if (Id == VoiceLine) StopVoice();
		if (!bAdHoc && SD) SD->NotifyLineFinished(Id);
	}
	StartPendingVoice();
	RebuildVisible();
}

bool UDragonDialogueSubsystem::Say(FName LineId, const FVector* SourceM)
{
	if (LineId.IsNone()) return false;
	UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
	if (!SD)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Dialogue] %s: no story director"), *LineId.ToString());
		return false;
	}
	if (!SD->IsLoaded()) SD->LoadAll();
	const std::string IdS = DragonBridge::ToStd(LineId);
	const DragonCore::DialogueLine* Line = SD->GetDialogue().FindLine(IdS);
	if (!Line)
	{
		if (!WarnedLines.Contains(LineId))
		{
			WarnedLines.Add(LineId);
			UE_LOG(LogDragon, Warning, TEXT("[Dialogue] unknown line %s"), *LineId.ToString());
		}
		return false;
	}
	// Already on screen or waiting: a second copy would only stack the same words.
	if (Queue.IsShowing(IdS)) return true;

	if (SourceM) Sources.Add(LineId, *SourceM);
	else Sources.Remove(LineId);

	const float VoiceS = PlayVoice(*Line);
	// IMPL §7.2: max(reading time or the voice, the line's own "dur"); "dur" can lengthen a line
	// but never cut it below the time it takes to read.
	const double Seconds = FMath::Max(DragonCore::SubtitleSeconds(Line->Text, VoiceS), Line->DurS);
	Queue.Push(IdS, Seconds, Line->bInterrupt);
	StartPendingVoice();
	RebuildVisible();
	UE_LOG(LogDragon, Log, TEXT("[Dialogue] %s %.1f s%s%s"), *LineId.ToString(), Seconds, VoiceS > 0.f ? TEXT(" voiced") : TEXT(""), Line->bInterrupt ? TEXT(" interrupt") : TEXT(""));
	return true;
}

void UDragonDialogueSubsystem::SayText(FName SpeakerId, const FText& Text, float Seconds)
{
	const FName Id(*FString::Printf(TEXT("adhoc.%u"), ++AdHocCounter));
	AdHoc.Add(Id, Text);
	AdHocSpeakers.Add(Id, SpeakerId);
	const double Dur = Seconds > 0.f ? static_cast<double>(Seconds) : DragonCore::SubtitleSeconds(DragonBridge::ToStd(Text.ToString()));
	Queue.Push(DragonBridge::ToStd(Id), Dur, false);
	RebuildVisible();
}

void UDragonDialogueSubsystem::StopAll()
{
	// A hard reset (world end, a held AutoShot scene): nothing is reported as finished.
	Queue.Clear();
	Sources.Reset();
	AdHoc.Reset();
	AdHocSpeakers.Reset();
	Visible.Reset();
	Card = FDragonSpeakerCard();
	Card.Duration = 0.f;
	StopVoice();
	PendingVoiceLine = NAME_None;
	PendingPcm.Empty();
}

bool UDragonDialogueSubsystem::IsLinePlaying(FName LineId) const
{
	return !LineId.IsNone() && Queue.IsShowing(DragonBridge::ToStd(LineId));
}

// =================================================================================================
// Voice
// =================================================================================================

float UDragonDialogueSubsystem::PlayVoice(const DragonCore::DialogueLine& Line)
{
	if (Line.Audio.empty()) return 0.f;
	const FName Id = DragonBridge::ToName(Line.Id);
	const FString Path = FPaths::ProjectContentDir() / TEXT("Audio") / DragonBridge::ToF(Line.Audio);
	// No voice recorded yet is the normal case in M1B: subtitles only, no warning.
	if (!FPaths::FileExists(Path)) return 0.f;
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *Path, FILEREAD_Silent))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Dialogue] %s: cannot read %s"), *Id.ToString(), *Path);
		return 0.f;
	}
	const std::vector<uint8_t> Buf(Bytes.GetData(), Bytes.GetData() + Bytes.Num());
	DragonCore::WavData Wav;
	std::string Err;
	if (!DragonCore::ParseWav(Buf, Wav, &Err))
	{
		if (!WarnedLines.Contains(Id))
		{
			WarnedLines.Add(Id);
			UE_LOG(LogDragon, Warning, TEXT("[Dialogue] %s: %s: %s"), *Id.ToString(), *Path, *DragonBridge::ToF(Err));
		}
		return 0.f;
	}
	if (Wav.Samples.empty()) return 0.f;
	// Played once the subtitle shows (StartPendingVoice): a line waiting for room keeps its voice back.
	PendingVoiceLine = Id;
	PendingPcm = TArray<int16>(Wav.Samples.data(), static_cast<int32>(Wav.Samples.size()));
	PendingRate = Wav.SampleRate;
	PendingChannels = Wav.Channels;
	return static_cast<float>(Wav.Seconds());
}

void UDragonDialogueSubsystem::StartPendingVoice()
{
	if (PendingVoiceLine.IsNone()) return;
	const std::string IdS = DragonBridge::ToStd(PendingVoiceLine);
	if (!Queue.IsShowing(IdS))
	{
		// Cut or cleared before it ever showed.
		PendingVoiceLine = NAME_None;
		PendingPcm.Empty();
		return;
	}
	bool bOnScreen = false;
	for (const DragonCore::SubtitleQueue::Item& It : Queue.Items())
		if (!It.bLeaving && It.LineId == IdS) bOnScreen = true;
	if (!bOnScreen) return;

	StopVoice();
	UWorld* World = GetWorld();
	if (!World || PendingPcm.Num() == 0 || PendingRate <= 0 || PendingChannels <= 0) return;
	// The DragonSfx pattern: a procedural wave fed the decoded PCM, no audio assets. Held in a
	// UPROPERTY (VoiceWave) for as long as it plays.
	USoundWaveProcedural* Wave = NewObject<USoundWaveProcedural>(this);
	Wave->SetSampleRate(PendingRate);
	Wave->NumChannels = PendingChannels;
	Wave->Duration = static_cast<float>(PendingPcm.Num()) / static_cast<float>(PendingRate * PendingChannels);
	Wave->bLooping = false;
	Wave->SoundGroup = SOUNDGROUP_Voice;
	Wave->QueueAudio(reinterpret_cast<const uint8*>(PendingPcm.GetData()), PendingPcm.Num() * sizeof(int16));
	VoiceWave = Wave;
	Voice = UGameplayStatics::SpawnSound2D(this, Wave, 1.f, 1.f, 0.f, nullptr, false, true);
	VoiceLine = PendingVoiceLine;
	PendingVoiceLine = NAME_None;
	PendingPcm.Empty();
}

void UDragonDialogueSubsystem::StopVoice()
{
	if (IsValid(Voice)) Voice->Stop();
	Voice = nullptr;
	VoiceWave = nullptr;
	VoiceLine = NAME_None;
}

// =================================================================================================
// View-model
// =================================================================================================

void UDragonDialogueSubsystem::RebuildVisible()
{
	Visible.Reset();
	const UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
	const DragonCore::DialogueTable* Table = SD ? &SD->GetDialogue() : nullptr;

	FVector ListenerM = FVector::ZeroVector;
	bool bListener = false;
	if (const APawn* P = UGameplayStatics::GetPlayerPawn(this, 0))
	{
		ListenerM = P->GetActorLocation() / DragonUnits::M;
		bListener = true;
	}

	for (const DragonCore::SubtitleQueue::Item& It : Queue.Items())
	{
		const FName Id = DragonBridge::ToName(It.LineId);
		FDragonSubtitle Sub;
		Sub.LineId = Id;
		Sub.Alpha = static_cast<float>(It.Alpha);
		Sub.Age = static_cast<float>(It.Age);
		Sub.Duration = static_cast<float>(It.Duration);

		std::string Text;
		FName SpeakerId;
		if (const FText* Ad = AdHoc.Find(Id))
		{
			Text = DragonBridge::ToStd(Ad->ToString());
			SpeakerId = AdHocSpeakers.FindRef(Id);
		}
		else if (const DragonCore::DialogueLine* L = Table ? Table->FindLine(It.LineId) : nullptr)
		{
			Text = L->Text;
			SpeakerId = DragonBridge::ToName(L->Speaker);
			Sub.bAmbient = L->bAmbient;
			if (!L->Tag.empty() && SD) Sub.Tag = SD->ResolveText(L->Tag);
		}
		else
		{
			continue;   // the data was reloaded under a line still showing
		}

		const DragonCore::SpeakerInfo* Spk = (Table && !SpeakerId.IsNone()) ? Table->FindSpeaker(DragonBridge::ToStd(SpeakerId)) : nullptr;
		const bool bWordless = Spk && Spk->bWordless;
		Sub.SpeakerId = SpeakerId;
		Sub.ColourIdx = Spk ? FMath::Clamp(Spk->Colour, 0, 5) : 0;
		// The dragon never speaks: his lines are captions ("[a low rumble]") with no name before them.
		if (!SpeakerId.IsNone() && !bWordless) Sub.Speaker = FDragonIds::Display(SpeakerId);

		// More than two rows: consecutive cards, each given an equal share of the line's time.
		const std::vector<std::vector<std::string>> Cards = DragonCore::SplitCards(Text);
		if (Cards.empty()) continue;
		const int32 NumCards = static_cast<int32>(Cards.size());
		const int32 CardIdx = FMath::Clamp(It.Duration > 0.0 ? static_cast<int32>(It.Age / It.Duration * NumCards) : 0, 0, NumCards - 1);
		std::string Rows;
		for (size_t R = 0; R < Cards[CardIdx].size(); ++R)
		{
			if (R) Rows += '\n';
			Rows += Cards[CardIdx][R];
		}
		Sub.Text = FText::FromString(DragonBridge::ToF(Rows));

		if (const FVector* Src = Sources.Find(Id))
		{
			Sub.SourceM = *Src;
			Sub.bHasSource = true;
			if (bListener)
			{
				const double D = FVector::Dist(*Src, ListenerM);
				Sub.bDistant = D > DistantM;
				// "Ambient chatter subtitles: All" does not exist before M1C: far barks stay hidden.
				if (Sub.bAmbient && D > AmbientHideM) continue;
			}
		}

		// The card: the first time each named speaker talks since the scene began.
		if (!Sub.Speaker.IsEmpty() && !It.bLeaving && !SpeakersCarded.Contains(SpeakerId))
		{
			SpeakersCarded.Add(SpeakerId);
			Card.SpeakerId = SpeakerId;
			Card.Name = Sub.Speaker;
			Card.Role = (Spk && !Spk->Role.empty() && SD) ? SD->ResolveText(Spk->Role) : FDragonIds::Gloss(SpeakerId);
			Card.Age = 0.f;
			Card.Duration = CardSeconds;
		}
		Visible.Add(MoveTemp(Sub));
	}
}

// =================================================================================================
// Console (development builds)
// =================================================================================================

#if !UE_BUILD_SHIPPING
namespace
{
	void CmdSay(const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Args.Num() < 1)
		{
			UE_LOG(LogDragon, Display, TEXT("[Dialogue] usage: DF.Say <line id>"));
			return;
		}
		if (UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(World))
			if (!D->Say(FName(*Args[0]))) UE_LOG(LogDragon, Display, TEXT("[Dialogue] DF.Say: %s not said"), *Args[0]);
	}

	FAutoConsoleCommandWithWorldAndArgs GSayCmd(TEXT("DF.Say"), TEXT("DF.Say <line id>: show a dialogue line (and play its wav if there is one)"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&CmdSay));
}
#endif
