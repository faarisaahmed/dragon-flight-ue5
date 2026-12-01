// DragonCore::PromptQueue: which prompt the HUD shows when several systems offer one.

#include "dtest.h"
#include "Core/DragonPromptQueue.h"

using DragonCore::PromptQueue;
using DragonCore::PromptPriority;

namespace
{
	uint8_t P(PromptPriority Pr) { return static_cast<uint8_t>(Pr); }
}

TEST_CASE("prompts: empty queue")
{
	PromptQueue Q;
	Q.Resolve(1, false);
	CHECK(Q.Primary() == nullptr);
	CHECK(Q.Secondary() == nullptr);
	CHECK(Q.Ordered().empty());
	Q.Push("", P(PromptPriority::Story), 1);   // no source: ignored
	Q.Resolve(1, false);
	CHECK(Q.Primary() == nullptr);
}

TEST_CASE("prompts: priority wins, then the latest push")
{
	PromptQueue Q;
	Q.Push("pawn", P(PromptPriority::Movement), 10);
	Q.Push("story", P(PromptPriority::Story), 10);
	Q.Push("tutorial", P(PromptPriority::Tutorial), 10);
	Q.Resolve(10, false);
	REQUIRE(Q.Primary() != nullptr);
	CHECK_EQ_STR(Q.Primary()->Source, "story");
	REQUIRE(Q.Secondary() != nullptr);
	CHECK_EQ_STR(Q.Secondary()->Source, "pawn");
	REQUIRE(Q.Ordered().size() == 3u);
	CHECK_EQ_STR(Q.Ordered()[2].Source, "tutorial");

	// equal priority: the most recent push first
	PromptQueue R;
	R.Push("a", P(PromptPriority::Movement), 3);
	R.Push("b", P(PromptPriority::Movement), 3);
	R.Resolve(3, false);
	CHECK_EQ_STR(R.Primary()->Source, "b");
	CHECK_EQ_STR(R.Secondary()->Source, "a");
	CHECK(R.Ordered()[0].Seq > R.Ordered()[1].Seq);
}

TEST_CASE("prompts: the same source replaces its own push within a frame")
{
	PromptQueue Q;
	Q.Push("pawn", P(PromptPriority::Movement), 5);
	Q.Push("story", P(PromptPriority::Story), 5);
	Q.Push("pawn", P(PromptPriority::WorldEdge), 5);   // the pawn's last writer wins
	Q.Resolve(5, false);
	REQUIRE(Q.Ordered().size() == 2u);
	CHECK_EQ_STR(Q.Primary()->Source, "story");
	CHECK_EQ_STR(Q.Secondary()->Source, "pawn");
	CHECK_EQ(Q.Secondary()->Priority, P(PromptPriority::WorldEdge));

	Q.Push("pawn", P(PromptPriority::Struggle), 5);
	Q.Resolve(5, false);
	CHECK_EQ_STR(Q.Primary()->Source, "pawn");
	CHECK_EQ(Q.Primary()->Priority, P(PromptPriority::Struggle));
	CHECK_EQ(Q.Ordered().size(), 2u);
}

TEST_CASE("prompts: priority above WorldEdge is clamped")
{
	PromptQueue Q;
	Q.Push("odd", 200, 1);
	Q.Resolve(1, false);
	REQUIRE(Q.Primary() != nullptr);
	CHECK_EQ(Q.Primary()->Priority, P(PromptPriority::WorldEdge));
	CHECK_EQ(Q.Primary()->Frame, 1u);
}

TEST_CASE("prompts: entries live for their frame only")
{
	PromptQueue Q;
	Q.Push("pawn", P(PromptPriority::Movement), 7);
	Q.Push("story", P(PromptPriority::Story), 7);
	Q.Resolve(7, false);
	CHECK_EQ(Q.Ordered().size(), 2u);

	// next frame only the pawn pushes: the story prompt is gone
	Q.Push("pawn", P(PromptPriority::Movement), 8);
	Q.Resolve(8, false);
	REQUIRE(Q.Ordered().size() == 1u);
	CHECK_EQ_STR(Q.Primary()->Source, "pawn");
	CHECK(Q.Secondary() == nullptr);

	// a frame with no pushes clears everything
	Q.Resolve(9, false);
	CHECK(Q.Primary() == nullptr);
}

TEST_CASE("prompts: a frozen (paused) frame keeps the last prompts")
{
	PromptQueue Q;
	Q.Push("pawn", P(PromptPriority::Movement), 20);
	Q.Push("story", P(PromptPriority::Story), 20);
	Q.Resolve(20, false);
	// paused: frames tick on, nothing pushes, the pill stays
	Q.Resolve(21, true);
	Q.Resolve(22, true);
	REQUIRE(Q.Primary() != nullptr);
	CHECK_EQ_STR(Q.Primary()->Source, "story");
	REQUIRE(Q.Secondary() != nullptr);
	CHECK_EQ_STR(Q.Secondary()->Source, "pawn");
	// unpaused: the old frame's prompts go
	Q.Resolve(23, false);
	CHECK(Q.Primary() == nullptr);

	// frozen with a fresh push: both old and new are kept, and ordered
	Q.Push("a", P(PromptPriority::Tutorial), 30);
	Q.Resolve(30, false);
	Q.Push("b", P(PromptPriority::Movement), 31);
	Q.Resolve(31, true);
	REQUIRE(Q.Ordered().size() == 2u);
	CHECK_EQ_STR(Q.Primary()->Source, "b");
}

TEST_CASE("prompts: remove, clear, and reads before resolve")
{
	PromptQueue Q;
	Q.Push("pawn", P(PromptPriority::Movement), 1);
	Q.Push("story", P(PromptPriority::Story), 1);
	Q.Push("edge", P(PromptPriority::WorldEdge), 1);
	// not yet resolved: still answers in display order
	REQUIRE(Q.Primary() != nullptr);
	CHECK_EQ_STR(Q.Primary()->Source, "story");
	REQUIRE(Q.Secondary() != nullptr);
	CHECK_EQ_STR(Q.Secondary()->Source, "pawn");

	Q.Resolve(1, false);
	Q.Remove("story");
	CHECK_EQ_STR(Q.Primary()->Source, "pawn");
	CHECK_EQ_STR(Q.Secondary()->Source, "edge");
	Q.Remove("nobody");
	CHECK_EQ(Q.Ordered().size(), 2u);
	Q.Clear();
	CHECK(Q.Primary() == nullptr);
	CHECK(Q.Secondary() == nullptr);
}
