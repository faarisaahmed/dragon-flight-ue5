#pragma once

#include "CoreMinimal.h"
#include "Engine/EngineBaseTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DragonPromptQueue.h"
#include "DragonPrompts.generated.h"

/** SYS_UI §5.9 priorities: lower is more important (same values as DragonCore::PromptPriority). */
UENUM(BlueprintType)
enum class EDragonPromptPriority : uint8
{
	Struggle = 0,
	Story = 1,
	Movement = 2,
	Tutorial = 3,
	WorldEdge = 4
};

/** One prompt (SYS_UI §14.4 FUiPrompt). */
struct DRAGONFLIGHT_API FDragonPrompt
{
	/** Who offers it ("pawn", "story"). One live prompt per source; it is also the queue key. */
	FName Source;
	FText Text;
	/** The action whose glyph the pill shows (M1C: FDragonActions); NAME_None = text only. */
	FName Action;
	/** >= 0: hold progress 0..1 (an Ember hairline along the pill). */
	float Hold = -1.f;
	bool bBlocked = false;
	/** Why it is blocked, with the key that fixes it ("Too fast to land: slow down [S]"). */
	FText Reason;
	EDragonPromptPriority Priority = EDragonPromptPriority::Movement;
};

/**
 * The prompt bus (ROADMAP M1A; SYS_OpenWorld §12.3): every system pushes its prompt each frame
 * it wants one; the HUD shows the most important (DragonCore::PromptQueue decides). Replaces the
 * pawn's last-writer-wins FString.
 *
 * Shim, so nothing changes on screen in M1A: the pawn keeps writing its FString Prompt exactly as
 * before and, at the end of its Tick, pushes it here (source "pawn", Movement, or WorldEdge for the
 * edge-of-the-chart lines). The HUD draws GetPrimaryString(), which is that same text whenever the
 * pawn is the only source, so the AutoShot frames are identical.
 *
 * A prompt lives for the frame it was pushed in (GFrameCounter); while the world is paused the
 * last frame's prompts stay. One per world.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonPromptBus : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonPromptBus* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** Offers P for this frame (replaces the same source's earlier push this frame). Source must be set. */
	void Push(const FDragonPrompt& P);
	void PushText(FName Source, const FText& Text, EDragonPromptPriority Priority, float Hold = -1.f, bool bBlocked = false);
	/** Withdraws a source's prompt before the frame ends. */
	void Withdraw(FName Source);

	/** The pill (nullptr: none). Resolved once per frame on first read. */
	const FDragonPrompt* GetPrimary() const;
	/** The smaller line under it (a different source), nullptr when none. */
	const FDragonPrompt* GetSecondary() const;
	/** GetPrimary()'s text as a string, "" when none: what the canvas HUD draws today. */
	FString GetPrimaryString() const;

private:
	void ResolveIfStale() const;
	/** FWorldDelegates::OnWorldTickStart: remembers a frame that began paused (nothing pushed in it). */
	void OnWorldTickStart(UWorld* World, ELevelTick TickType, float DeltaSeconds);

	TMap<FName, FDragonPrompt> Live;
	mutable DragonCore::PromptQueue Queue;
	mutable uint64 ResolvedFrame = MAX_uint64;
	mutable bool bDirty = true;
	uint64 PausedTickFrame = MAX_uint64;
	FDelegateHandle TickStartHandle;
};
