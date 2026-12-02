#include "DragonStoryDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonMarkers.h"
#include "DragonPawn.h"
#include "DragonPrompts.h"
#include "DragonSaveGame.h"
#include "DragonSceneDirector.h"
#include "DragonSky.h"
#include "DragonStoryTypes.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonHearths.h"
#include "DragonHuntSubsystem.h"
#include "DragonLair.h"
#include "DragonMusicDirector.h"
#include "DragonNeedsComponent.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSettlementDirector.h"
#include "DragonSketch.h"
#include "DragonStoryRefs.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include <string>

// FDragonStoryActionSink: what the story runner's decisions do to the game (DragonCore::StoryActions).
// Each call is routed to the one system that owns it: lines to dialogue, scenes to the scene
// director, markers to the marker subsystem, prompts to the prompt bus, flags / regard / hoard /
// discoveries / sky / calendar to world state, checkpoints to the save subsystem, and the objective
// and toasts to the director's own view-models. Positions arrive in metres.

namespace
{
	/** The source every story marker and prompt is filed under, so one call can withdraw them all. */
	const FName StorySource(TEXT("story"));

	bool StartsWith(const std::string& S, const char* Prefix)
	{
		return S.compare(0, std::char_traits<char>::length(Prefix), Prefix) == 0;
	}
}

UWorld* FDragonStoryActionSink::SinkWorld() const
{
	if (UWorld* W = World.Get()) return W;
	return Owner ? Owner->ResolveWorld() : nullptr;
}

UDragonWorldStateSubsystem* FDragonStoryActionSink::GetWorldState() const
{
	return Owner ? UDragonWorldStateSubsystem::Get(Owner) : nullptr;
}

void FDragonStoryActionSink::Say(const std::string& LineId)
{
	UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(SinkWorld());
	if (!D || !D->Say(DragonBridge::ToName(LineId)))
	{
		// An unknown line must not hold up a listen beat for ever: count it as heard.
		DragonStoryTrace::Log(FString::Printf(TEXT("error: line %s could not be said (no dialogue system or no such line)"), *DragonBridge::ToF(LineId)), true);
		if (Owner) Owner->NotifyLineFinished(DragonBridge::ToName(LineId));
	}
}

void FDragonStoryActionSink::PlayScene(const std::string& SceneId)
{
	const FName Id = DragonBridge::ToName(SceneId);
	ADragonSceneDirector* Dir = ADragonSceneDirector::GetOrSpawn(SinkWorld());
	if (!Dir || !Dir->Play(Id))
	{
		// Never soft-lock: a beat waiting on {"sceneDone": id} goes on as if it had been skipped.
		DragonStoryTrace::Log(FString::Printf(TEXT("error: scene %s could not play; counted as seen"), *Id.ToString()), true);
		if (Owner) Owner->NotifySceneFinished(Id);
	}
}

void FDragonStoryActionSink::SetMarker(const std::string& Id, const DragonCore::Vec3& AtM, double RadiusM, const std::string& LabelKey, bool bPrecise)
{
	UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(SinkWorld());
	if (!M) return;
	FDragonMarker Marker;
	Marker.Id = DragonBridge::ToName(Id);
	Marker.Kind = EDragonMarkerKind::Story;
	Marker.PosM = DragonBridge::ToFVector(AtM);
	Marker.RadiusM = static_cast<float>(RadiusM);
	Marker.Label = (Owner && !LabelKey.empty()) ? Owner->ResolveText(LabelKey) : FText::GetEmpty();
	Marker.bPrecise = bPrecise;
	Marker.bVisible = true;
	Marker.Source = StorySource;
	M->Set(Marker);
}

void FDragonStoryActionSink::RemoveMarker(const std::string& Id)
{
	UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(SinkWorld());
	if (!M) return;
	if (Id == "*") M->RemoveSource(StorySource);
	else M->Remove(DragonBridge::ToName(Id));
}

void FDragonStoryActionSink::SetFlag(const std::string& Name, int Value)
{
	if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->SetFlag(DragonBridge::ToName(Name), Value);
}

void FDragonStoryActionSink::AddFlag(const std::string& Name, int Delta)
{
	if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->AddFlag(DragonBridge::ToName(Name), Delta);
}

void FDragonStoryActionSink::AddRegard(const std::string& PlaceId, double Delta)
{
	if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->AddRegard(DragonBridge::ToName(PlaceId), static_cast<float>(Delta));
}

void FDragonStoryActionSink::SetSky(const DragonCore::SkySpec& Sky)
{
	UDragonWorldStateSubsystem* WS = GetWorldState();
	if (!WS) return;
	if (Sky.bHasHour) WS->SetHour(static_cast<float>(Sky.Hour));
	if (!Sky.Weather.empty())
	{
		EDragonWeather Weather;
		if (!UDragonWorldStateSubsystem::ParseWeather(DragonBridge::ToF(Sky.Weather), Weather))
			DragonStoryTrace::Log(FString::Printf(TEXT("error: unknown weather %s"), *DragonBridge::ToF(Sky.Weather)), true);
		else if (Sky.bLockWeather) WS->LockWeather(Weather);
		else if (ADragonSky* S = ADragonSky::Get(SinkWorld())) S->SetWeather(Weather);
	}
	if (Sky.bHasHold) WS->HoldClock(Sky.bHold);
}

void FDragonStoryActionSink::UnlockWeather()
{
	if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->UnlockWeather();
}

void FDragonStoryActionSink::Toast(const std::string& Kind, const std::string& TextKey)
{
	if (Owner) Owner->AddToast(DragonBridge::ToName(Kind), Owner->ResolveText(TextKey), FText::GetEmpty());
}

void FDragonStoryActionSink::Journal(const std::string& Id)
{
	if (Owner) Owner->AddToast(TEXT("journal"), Owner->ResolveText(TEXT("@toast.journal")), Owner->ResolveIdText(Id));
}

void FDragonStoryActionSink::Hoard(const std::string& Id)
{
	UDragonWorldStateSubsystem* WS = GetWorldState();
	// Only a new treasure is news.
	if (WS && WS->AddHoard(DragonBridge::ToName(Id)) && Owner)
		Owner->AddToast(TEXT("hoard"), Owner->ResolveText(TEXT("@toast.hoard")), Owner->ResolveIdText(Id));
}

void FDragonStoryActionSink::Discover(const std::string& Id)
{
	UDragonWorldStateSubsystem* WS = GetWorldState();
	if (WS && WS->AddDiscovery(DragonBridge::ToName(Id)) && Owner)
		Owner->AddToast(TEXT("discovery"), Owner->ResolveText(TEXT("@toast.discovery")), Owner->ResolveIdText(Id));
}

void FDragonStoryActionSink::Checkpoint(const std::string& Reason)
{
	// The save subsystem decides whether saving is allowed now (no saga, a scene, -NoSave...) and
	// logs why not; the story never waits for it.
	UDragonSaveSubsystem* SS = Owner ? UDragonSaveSubsystem::Get(Owner) : nullptr;
	if (SS && SS->RequestSave(EDragonSaveKind::Auto, EDragonSaveReason::Checkpoint))
	{
		++Owner->CheckpointsRequested;
		DragonStoryTrace::Log(FString::Printf(TEXT("checkpoint %s"), *DragonBridge::ToF(Reason)));
	}
}

void FDragonStoryActionSink::Teleport(const DragonCore::Vec3& AtM, double YawDeg, bool bGround, double AglM)
{
	ADragonPawn* P = Owner ? Owner->GetPawn() : nullptr;
	if (!P) return;
	const double GroundM = UDragonStoryDirector::GroundZM(SinkWorld(), AtM.X, AtM.Y);
	if (bGround) P->PhotoGround(FVector(AtM.X, AtM.Y, GroundM), static_cast<float>(YawDeg));
	else P->PhotoPose(FVector(AtM.X, AtM.Y, GroundM + AglM), static_cast<float>(YawDeg));
}

void FDragonStoryActionSink::ShowObjective(const DragonCore::ObjectiveView& View)
{
	if (Owner) Owner->ApplyObjective(View);
}

void FDragonStoryActionSink::ShowPrompt(const DragonCore::PromptView& View)
{
	UDragonPromptBus* Bus = UDragonPromptBus::Get(SinkWorld());
	if (!Bus || !Owner) return;
	FDragonPrompt P;
	P.Source = StorySource;
	P.Text = Owner->ResolveText(View.Text);
	P.Hold = static_cast<float>(View.Hold01);
	P.bBlocked = View.bBlocked;
	P.Reason = View.Reason.empty() ? FText::GetEmpty() : Owner->ResolveText(View.Reason);
	P.Priority = EDragonPromptPriority::Story;
	Bus->Push(P);
}

void FDragonStoryActionSink::ApplyCalendar(const DragonCore::Calendar::ChapterDate& Date)
{
	// World state pins the sun's declination for the chapter (Saga mode only; free flight keeps 18).
	if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->SetChapter(DragonBridge::ToName(Date.ChapterId));
}

void FDragonStoryActionSink::ChapterEnded(const std::string& ChapterId, const std::string& EndingId)
{
	if (Owner) Owner->OnChapterEnded(ChapterId, EndingId);
}

void FDragonStoryActionSink::Trace(const std::string& Line)
{
	// Without -StoryTrace only errors and chapter start/end reach the log (IMPL §6.10).
	const bool bAlways = StartsWith(Line, "error") || StartsWith(Line, "start chapter=") || StartsWith(Line, "end chapter=");
	DragonStoryTrace::Log(DragonBridge::ToF(Line), bAlways);
}

// =================================================================================================
// M5 (IMPL_M5 §3.2): the actions the game carries out for the runner
// =================================================================================================

void FDragonStoryActionSink::Perform(const DragonCore::Action& A)
{
	UWorld* W = SinkWorld();
	if (!W) return;
	using T = DragonCore::ActionType;
	switch (A.Type)
	{
	case T::Hunt:
		// M6a (IMPL_M6 §5.1): reach, the camp's sleep, Gauti and the hounds, the set piece, a gear-read.
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(W)) Hunt->StoryCommand(DragonBridge::ToF(A.Id));
		DragonStoryTrace::Log(FString::Printf(TEXT("hunt %s"), *DragonBridge::ToF(A.Id)), true);
		break;
	case T::Beacon:
		if (ADragonHearths* H = ADragonHearths::Get(W)) H->SetBeaconLit(DragonBridge::ToName(A.Id), A.bFlag);
		if (A.Id == "place_austrvarda")
			if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->SetFlag(TEXT("austrvarda_lit"), A.bFlag ? 1 : 0);
		DragonStoryTrace::Log(FString::Printf(TEXT("beacon %s %s"), *DragonBridge::ToF(A.Id), A.bFlag ? TEXT("lit") : TEXT("out")), true);
		break;
	case T::ChartInk:
		// UDragonAtlasSubsystem watches the flag: Mór's ink takes over at the next chart open (its reveal plays).
		if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->SetFlag(TEXT("chart_inked"), 1);
		DragonStoryTrace::Log(TEXT("chart inked: Mór's hand takes over the chart"), true);
		break;
	case T::Rest:
	{
		const FName Id = DragonStoryRefs::ResolveLairId(W, DragonBridge::ToF(A.Id));
		ADragonLair* L = ADragonLair::Find(W, Id);
		ADragonPawn* P = Owner ? Owner->GetPawn() : nullptr;
		if (!L || !P) { DragonStoryTrace::Log(FString::Printf(TEXT("error: rest: no lair %s"), *Id.ToString()), true); break; }
		if (L->IsBuilt())
		{
			// On the bed, under the lip (PhotoGround's trace from the sky would stand him on the overhang).
			P->PhotoGround(L->GetBedM(), L->GetBedYawDeg());
			P->TeleportToM(L->GetBedM() + FVector(0.0, 0.0, 0.05), false);
		}
		L->Rest(true);
		break;
	}
	case T::Music:
		if (UDragonMusicDirector* M = UDragonMusicDirector::Get(W)) M->StoryCue(DragonBridge::ToF(A.Id));
		break;
	case T::Cast:
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(W))
			SD->Cast(DragonBridge::ToName(A.Id), DragonBridge::ToFVector(A.At.Literal), static_cast<float>(A.YawDeg), DragonBridge::ToName(A.Text),
				A.Extra.empty() ? NAME_None : DragonBridge::ToName(A.Extra));
		break;
	case T::Uncast:
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(W)) SD->Uncast(DragonBridge::ToName(A.Id));
		break;
	case T::Deed:
		// Mór's deed-post (STORY_BIBLE §5.4): one carving per notable deed, kept in the World flags (saved).
		if (UDragonWorldStateSubsystem* WS = GetWorldState())
		{
			const FName F(*(TEXT("deed.") + DragonBridge::ToF(A.Id)));
			if (WS->GetFlag(F) == 0)
			{
				WS->SetFlag(F, WS->AddFlag(TEXT("deed.count"), 1));
				if (Owner) Owner->AddToast(TEXT("deed"), Owner->ResolveText(TEXT("@toast.deed")), Owner->ResolveText("@deed." + A.Id));
				DragonStoryTrace::Log(FString::Printf(TEXT("deed-post: carving %d, %s"), WS->GetFlag(TEXT("deed.count")), *DragonBridge::ToF(A.Id)), true);
			}
		}
		break;
	case T::Sketch:
		DragonSketch::Capture(W, DragonBridge::ToName(A.Id));
		if (UDragonWorldStateSubsystem* WS = GetWorldState()) WS->SetFlag(FName(*(TEXT("sketch.") + DragonBridge::ToF(A.Id))), WS->AddFlag(TEXT("sketch.count"), 1));
		break;
	case T::Needs:
		if (ADragonPawn* P = Owner ? Owner->GetPawn() : nullptr)
			if (UDragonNeedsComponent* N = P->GetNeeds()) N->DebugSet(static_cast<float>(A.Value), -1.f, static_cast<float>(A.Value2), -1.f);
		break;
	case T::Perch:
	{
		ADragonPawn* P = Owner ? Owner->GetPawn() : nullptr;
		const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(W);
		if (!P || !PS) break;
		const DragonCore::Places::Place* Pl = A.Id.empty() ? PS->GetIndex().Nearest(P->GetPosM().X, P->GetPosM().Y, 120.0, DragonCore::Places::KindBit(DragonCore::Places::Kind::Perch))
			: PS->FindPlace(DragonBridge::ToName(A.Id));
		if (!Pl) { DragonStoryTrace::Log(FString::Printf(TEXT("error: perch: no perch %s"), *DragonBridge::ToF(A.Id)), true); break; }
		P->BeginPerch(FVector(Pl->PosM.X, Pl->PosM.Y, Pl->PosM.Z), static_cast<float>(Pl->YawDeg), DragonBridge::ToName(Pl->Id));
		break;
	}
	default:
		break;
	}
}
