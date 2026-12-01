#pragma once

// UE-free (see DragonCoreTypes.h). The ordering rule behind UDragonPromptBus (DragonPrompts.h):
// many systems offer a prompt each frame, the HUD shows the most important one. This replaces the
// pawn's "last writer wins" FString (ROADMAP M1A, SYS_UI §5.9).

#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	/** SYS_UI §5.9: lower is more important. */
	enum class PromptPriority : uint8_t
	{
		Struggle = 0,     // owned by the struggle widget (M2)
		Story = 1,        // story interact ("Hold R to nuzzle the stone")
		Movement = 2,     // landing, take-off, swimming (the pawn)
		Tutorial = 3,
		WorldEdge = 4
	};
	constexpr int NumPromptPriorities = 5;

	/**
	 * Per-frame prompt arbitration. Payloads (the FText etc.) stay with the caller, keyed by Source.
	 *
	 *  - Push(): a source offers its prompt for this frame. A second push from the same Source in
	 *    the same frame replaces the first (keeps its own last-writer-wins, as the pawn's code has).
	 *  - Resolve(): drops entries not pushed in Frame, except when bFrozen (a paused game keeps the
	 *    last frame's prompts on screen, as the pawn's FString did), then orders them: priority
	 *    ascending, then the most recent push first.
	 *  - Primary() is what the pill shows; Secondary() the next entry from a different source.
	 *
	 * Frame is the caller's frame counter (GFrameCounter in UE): pushes during the world tick and
	 * the HUD's read in the same engine frame share it.
	 */
	class PromptQueue
	{
	public:
		struct Entry
		{
			std::string Source;
			uint8_t Priority = static_cast<uint8_t>(PromptPriority::Movement);
			uint64_t Frame = 0;
			uint32_t Seq = 0;       // push order (larger = later)
		};

		/** Empty Source is ignored. Priority above WorldEdge is clamped to WorldEdge. */
		void Push(const std::string& Source, uint8_t Priority, uint64_t Frame);
		void Resolve(uint64_t Frame, bool bFrozen);
		/** Valid after Resolve(); nullptr when there is none. */
		const Entry* Primary() const;
		const Entry* Secondary() const;
		/** All live entries in display order (after Resolve()). */
		const std::vector<Entry>& Ordered() const { return Entries; }
		void Remove(const std::string& Source);
		void Clear() { Entries.clear(); }

	private:
		std::vector<Entry> Entries;
		uint32_t NextSeq = 1;
		bool bSorted = true;
	};
}
