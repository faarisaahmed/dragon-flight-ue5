#include "DragonPrompts.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "CoreGlobals.h"
#include "Engine/Engine.h"
#include "Engine/World.h"

// The ordering itself (priority, then the latest push; frame expiry; the paused freeze) lives in
// DragonCore::PromptQueue so Tests/Core can check it on the dev Mac. This file only holds the
// payloads (FText etc.) by source and asks the queue which ones are live.

UDragonPromptBus* UDragonPromptBus::Get(const UObject* WorldContext)
{
	if (!WorldContext || !GEngine) return nullptr;
	const UWorld* World = GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull);
	return World ? World->GetSubsystem<UDragonPromptBus>() : nullptr;
}

bool UDragonPromptBus::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	// Only worlds that play: the editor world, the builder and preview worlds get no bus.
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonPromptBus::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	TickStartHandle = FWorldDelegates::OnWorldTickStart.AddUObject(this, &UDragonPromptBus::OnWorldTickStart);
}

void UDragonPromptBus::Deinitialize()
{
	FWorldDelegates::OnWorldTickStart.Remove(TickStartHandle);
	TickStartHandle.Reset();
	Super::Deinitialize();
}

void UDragonPromptBus::OnWorldTickStart(UWorld* World, ELevelTick TickType, float DeltaSeconds)
{
	// UWorld::Tick decides right after this whether the frame is a pause frame.
	if (World && World == GetWorld() && World->IsPaused()) PausedTickFrame = GFrameCounter;
}

void UDragonPromptBus::Push(const FDragonPrompt& P)
{
	if (P.Source.IsNone())
	{
		// A nameless prompt could never be withdrawn or replaced; say so once rather than every frame.
		static bool bWarned = false;
		if (!bWarned)
		{
			bWarned = true;
			UE_LOG(LogDragon, Warning, TEXT("[Prompt] push without a Source ignored (\"%s\")"), *P.Text.ToString());
		}
		return;
	}
	// One live prompt per source: a second push this frame replaces the first, as the pawn's own
	// FString did. Stale payloads of sources that stopped pushing stay in Live (one per source, a
	// handful at most) but are never shown: the queue alone says what is live.
	Live.Add(P.Source, P);
	Queue.Push(DragonBridge::ToStd(P.Source), static_cast<uint8_t>(P.Priority), GFrameCounter);
	bDirty = true;
}

void UDragonPromptBus::PushText(FName Source, const FText& Text, EDragonPromptPriority Priority, float Hold, bool bBlocked)
{
	FDragonPrompt P;
	P.Source = Source;
	P.Text = Text;
	P.Priority = Priority;
	P.Hold = Hold;
	P.bBlocked = bBlocked;
	Push(P);
}

void UDragonPromptBus::Withdraw(FName Source)
{
	if (Source.IsNone()) return;
	Live.Remove(Source);
	Queue.Remove(DragonBridge::ToStd(Source));
	bDirty = true;
}

void UDragonPromptBus::ResolveIfStale() const
{
	// Lazy: nothing runs while nobody reads (no tick). Pushes and the HUD's read share one
	// GFrameCounter value (actors and tickables run before the viewport draws), so the pawn's
	// prompt is on screen in the frame it was written. A push after a read in the same frame marks
	// the bus dirty, so the next read sees it.
	const uint64 Frame = GFrameCounter;
	if (!bDirty && ResolvedFrame == Frame) return;
	// Paused (menu, chart): nothing pushes, and the last frame's prompts stay on screen, as the
	// pawn's FString did when its Tick stopped. The frame a menu closes counts too: the controller
	// (which ticks while paused) unpauses mid-frame, after the world chose a pause frame, so the
	// pawn did not tick or push in it and its prompt would blink out for that one frame.
	const UWorld* World = GetWorld();
	const bool bFrozen = World && (World->IsPaused() || PausedTickFrame == Frame);
	Queue.Resolve(Frame, bFrozen);
	ResolvedFrame = Frame;
	bDirty = false;
}

const FDragonPrompt* UDragonPromptBus::GetPrimary() const
{
	ResolveIfStale();
	const DragonCore::PromptQueue::Entry* E = Queue.Primary();
	return E ? Live.Find(DragonBridge::ToName(E->Source)) : nullptr;
}

const FDragonPrompt* UDragonPromptBus::GetSecondary() const
{
	ResolveIfStale();
	const DragonCore::PromptQueue::Entry* E = Queue.Secondary();
	return E ? Live.Find(DragonBridge::ToName(E->Source)) : nullptr;
}

FString UDragonPromptBus::GetPrimaryString() const
{
	// Exactly the pushed text: the pawn pushes FText::FromString(Prompt), so with the pawn as the
	// only source the HUD draws its string byte for byte (the AutoShot no-regression rule).
	const FDragonPrompt* P = GetPrimary();
	return P ? P->Text.ToString() : FString();
}
