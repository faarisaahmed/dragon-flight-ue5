#include "Core/DragonPromptQueue.h"
#include "DragonCompiler.h"

#include <algorithm>

namespace DragonCore
{
	namespace
	{
		/** Display order: more important first, then the most recent push. */
		bool PromptBefore(const PromptQueue::Entry& A, const PromptQueue::Entry& B)
		{
			if (A.Priority != B.Priority) return A.Priority < B.Priority;
			return A.Seq > B.Seq;
		}
	}

	void PromptQueue::Push(const std::string& Source, uint8_t Priority, uint64_t Frame)
	{
		if (Source.empty()) return;
		const uint8_t MaxPriority = static_cast<uint8_t>(PromptPriority::WorldEdge);
		if (Priority > MaxPriority) Priority = MaxPriority;

		// Seq is only compared, never shown: before it would wrap (years of pushes), renumber
		// the live entries in their current push order so "later" keeps meaning later.
		if (NextSeq == UINT32_MAX)
		{
			std::vector<Entry*> ByAge;
			for (Entry& E : Entries) ByAge.push_back(&E);
			std::sort(ByAge.begin(), ByAge.end(), [](const Entry* A, const Entry* B) { return A->Seq < B->Seq; });
			NextSeq = 1;
			for (Entry* E : ByAge) E->Seq = NextSeq++;
		}

		// One entry per source. Within a frame this is the pawn's own last-writer-wins; across
		// frames the old entry would be dropped by Resolve() anyway (or, frozen, superseded).
		for (Entry& E : Entries)
		{
			if (E.Source != Source) continue;
			E.Priority = Priority;
			E.Frame = Frame;
			E.Seq = NextSeq++;
			bSorted = false;
			return;
		}
		Entry E;
		E.Source = Source;
		E.Priority = Priority;
		E.Frame = Frame;
		E.Seq = NextSeq++;
		Entries.push_back(E);
		bSorted = false;
	}

	void PromptQueue::Resolve(uint64_t Frame, bool bFrozen)
	{
		if (!bFrozen)
		{
			Entries.erase(std::remove_if(Entries.begin(), Entries.end(), [Frame](const Entry& E) { return E.Frame != Frame; }), Entries.end());
		}
		std::sort(Entries.begin(), Entries.end(), &PromptBefore);
		bSorted = true;
	}

	const PromptQueue::Entry* PromptQueue::Primary() const
	{
		if (Entries.empty()) return nullptr;
		if (bSorted) return &Entries[0];
		// Pushed since the last Resolve(): answer in display order anyway rather than return a
		// stale or arbitrary entry (the frame filter still waits for Resolve()).
		const Entry* Best = &Entries[0];
		for (const Entry& E : Entries)
			if (PromptBefore(E, *Best)) Best = &E;
		return Best;
	}

	const PromptQueue::Entry* PromptQueue::Secondary() const
	{
		const Entry* First = Primary();
		if (!First) return nullptr;
		if (bSorted)
		{
			for (size_t i = 1; i < Entries.size(); ++i)
				if (Entries[i].Source != First->Source) return &Entries[i];
			return nullptr;
		}
		const Entry* Best = nullptr;
		for (const Entry& E : Entries)
		{
			if (&E == First || E.Source == First->Source) continue;
			if (!Best || PromptBefore(E, *Best)) Best = &E;
		}
		return Best;
	}

	void PromptQueue::Remove(const std::string& Source)
	{
		// erase keeps the order of the rest, so a sorted queue stays sorted
		Entries.erase(std::remove_if(Entries.begin(), Entries.end(), [&Source](const Entry& E) { return E.Source == Source; }), Entries.end());
	}
}
