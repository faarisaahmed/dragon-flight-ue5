// DragonCore dialogue: the table loader, subtitle timing and layout, the subtitle queue, WAV reading.

#include "dtest.h"
#include "Core/DragonDialogueCore.h"

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

using DragonCore::DialogueTable;
using DragonCore::SubtitleQueue;
using DragonCore::WavData;

namespace
{
	bool Has(const std::vector<std::string>& V, const std::string& Needle)
	{
		for (const std::string& S : V)
			if (S.find(Needle) != std::string::npos) return true;
		return false;
	}

	std::string Join(const std::vector<std::string>& V)
	{
		std::string Out;
		for (size_t I = 0; I < V.size(); ++I) Out += (I ? "|" : "") + V[I];
		return Out;
	}

	// --- a tiny WAV writer, so the reader is tested against bytes built here -------------------
	void Put32(std::vector<uint8_t>& B, uint32_t V) { for (int I = 0; I < 4; ++I) B.push_back(static_cast<uint8_t>(V >> (8 * I))); }
	void Put16(std::vector<uint8_t>& B, uint16_t V) { B.push_back(static_cast<uint8_t>(V)); B.push_back(static_cast<uint8_t>(V >> 8)); }
	void PutTag(std::vector<uint8_t>& B, const char* T) { B.insert(B.end(), T, T + 4); }

	std::vector<uint8_t> MakeWav(uint16_t Format, uint16_t Channels, uint32_t Rate, uint16_t Bits, const std::vector<uint8_t>& Data, bool bListChunk)
	{
		std::vector<uint8_t> B;
		PutTag(B, "RIFF");
		Put32(B, 0);                       // patched below
		PutTag(B, "WAVE");
		if (bListChunk)
		{
			// An odd-sized unknown chunk before fmt: must be skipped, padding byte included.
			PutTag(B, "LIST");
			Put32(B, 3);
			B.push_back('a'); B.push_back('b'); B.push_back('c'); B.push_back(0);
		}
		PutTag(B, "fmt ");
		Put32(B, 16);
		Put16(B, Format);
		Put16(B, Channels);
		Put32(B, Rate);
		Put32(B, Rate * Channels * (Bits / 8));
		Put16(B, static_cast<uint16_t>(Channels * (Bits / 8)));
		Put16(B, Bits);
		PutTag(B, "data");
		Put32(B, static_cast<uint32_t>(Data.size()));
		B.insert(B.end(), Data.begin(), Data.end());
		const uint32_t Riff = static_cast<uint32_t>(B.size() - 8);
		std::memcpy(&B[4], &Riff, 4);      // little-endian host (dev Mac)
		return B;
	}

	const char* const FileA = R"({
		"format": 1, "lang": "en", "_note": "fixture",
		"speakers": { "npc_mor": { "colour": 2, "role": "@role.mor" }, "dragon_gestr": { "wordless": true } },
		"strings": { "story.title": "Gestr", "ch00.title": "A Test of the Runner" },
		"lines": {
			"d.test.001": { "speaker": "npc_mor", "text": "Keep low over the water.", "audio": "VO/en/d.test.001.wav",
			                "mood": "calm", "dur": 0, "priority": 1, "interrupt": false, "ambient": false, "tag": "" },
			"d.test.002": { "speaker": "dragon_gestr", "text": "[a low rumble]", "interrupt": true, "priority": 0 },
			"d.test.003": { "speaker": "npc_mor", "text": "Þórr sees ǫll.", "ambient": true, "dur": 4.5, "tag": "*in the old tongue*" }
		} })";

	const char* const FileB = R"({
		"format": 1, "lang": "en",
		"strings": { "ch00.title": "A Second Title" },
		"lines": { "d.test.001": { "speaker": "npc_mor", "text": "Stay low." }, "d.test.100": { "speaker": "npc_mor", "text": "New." } } })";
}

// =================================================================================================
// Table
// =================================================================================================

TEST_CASE("dialogue: table loads every field")
{
	DialogueTable T;
	std::vector<std::string> Errors, Warnings;
	REQUIRE_MSG(T.LoadFile(FileA, "dialogue/en/test.json", Errors, &Warnings), Join(Errors));
	CHECK(Errors.empty());
	CHECK(Warnings.empty());
	CHECK_EQ_STR(T.Lang, "en");
	CHECK_EQ(T.NumLines(), 3u);

	const DragonCore::DialogueLine* L1 = T.FindLine("d.test.001");
	REQUIRE(L1 != nullptr);
	CHECK_EQ_STR(L1->Id, "d.test.001");
	CHECK_EQ_STR(L1->Speaker, "npc_mor");
	CHECK_EQ_STR(L1->Text, "Keep low over the water.");
	CHECK_EQ_STR(L1->Audio, "VO/en/d.test.001.wav");
	CHECK_EQ_STR(L1->Mood, "calm");
	CHECK_EQ(L1->Priority, 1);
	CHECK(!L1->bInterrupt);
	CHECK(!L1->bAmbient);

	const DragonCore::DialogueLine* L2 = T.FindLine("d.test.002");
	REQUIRE(L2 != nullptr);
	CHECK(L2->bInterrupt);
	CHECK_EQ(L2->Priority, 0);
	CHECK_EQ_STR(L2->Audio, "");

	const DragonCore::DialogueLine* L3 = T.FindLine("d.test.003");
	REQUIRE(L3 != nullptr);
	CHECK(L3->bAmbient);
	CHECK_NEAR(L3->DurS, 4.5, 0.0);
	CHECK_EQ_STR(L3->Tag, "*in the old tongue*");

	const DragonCore::SpeakerInfo* Mor = T.FindSpeaker("npc_mor");
	REQUIRE(Mor != nullptr);
	CHECK_EQ(Mor->Colour, 2);
	CHECK_EQ_STR(Mor->Role, "@role.mor");
	CHECK(!Mor->bWordless);
	const DragonCore::SpeakerInfo* Dragon = T.FindSpeaker("dragon_gestr");
	REQUIRE(Dragon != nullptr);
	CHECK(Dragon->bWordless);

	REQUIRE(T.FindString("story.title") != nullptr);
	CHECK_EQ_STR(*T.FindString("story.title"), "Gestr");
	REQUIRE(T.FindString("@ch00.title") != nullptr);   // the reference form works too
	CHECK(T.FindString("nope") == nullptr);
	CHECK(T.FindLine("nope") == nullptr);
	CHECK_EQ_STR(Join(T.LineIds()), "d.test.001|d.test.002|d.test.003");
	CHECK_EQ_STR(Join(T.StringKeys()), "ch00.title|story.title");
}

TEST_CASE("dialogue: later files win and duplicates are reported")
{
	DialogueTable T;
	std::vector<std::string> Errors, Warnings;
	REQUIRE(T.LoadFile(FileA, "a.json", Errors, &Warnings));
	REQUIRE_MSG(T.LoadFile(FileB, "b.json", Errors, &Warnings), Join(Errors));
	CHECK_EQ(T.NumLines(), 4u);
	CHECK_EQ_STR(T.FindLine("d.test.001")->Text, "Stay low.");
	CHECK_EQ_STR(*T.FindString("ch00.title"), "A Second Title");
	CHECK_EQ(Warnings.size(), 2u);
	CHECK_MSG(Has(Warnings, "b.json: line 'd.test.001' redefined"), Join(Warnings));
	CHECK_MSG(Has(Warnings, "b.json: string 'ch00.title' redefined"), Join(Warnings));
	// Without a warnings sink the merge still happens.
	CHECK(T.LoadFile(FileA, "a2.json", Errors));
	CHECK_EQ_STR(T.FindLine("d.test.001")->Text, "Keep low over the water.");
	T.Clear();
	CHECK_EQ(T.NumLines(), 0u);
	CHECK(T.Lang.empty());
}

TEST_CASE("dialogue: errors name the file and leave the table alone")
{
	DialogueTable T;
	std::vector<std::string> Errors;
	REQUIRE(T.LoadFile(FileA, "a.json", Errors));

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":1,"lang":"en","lines":{"d.x":{"speaker":"npc_mor","text":"hi","volume":2}}})", "bad.json", Errors));
	CHECK_MSG(Has(Errors, "bad.json: line 'd.x': unknown key 'volume'"), Join(Errors));
	CHECK(T.FindLine("d.x") == nullptr);   // nothing from a broken file is merged

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":1,"lang":"en","colour":3})", "top.json", Errors));
	CHECK_MSG(Has(Errors, "unknown key 'colour'"), Join(Errors));

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":1,"lang":"is","lines":{}})", "is.json", Errors));
	CHECK_MSG(Has(Errors, "does not match"), Join(Errors));

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":2,"lang":"en"})", "f2.json", Errors));
	CHECK_MSG(Has(Errors, "'format' must be 1"), Join(Errors));

	Errors.clear();
	CHECK(!T.LoadFile("{\"format\":1,\"lang\":\"en\",}", "comma.json", Errors));
	CHECK_MSG(Has(Errors, "comma.json: "), Join(Errors));

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":1,"lang":"en","strings":{"@x":"y"},"lines":{"d.p":{"speaker":"npc_mor","text":"t","priority":7}}})", "keys.json", Errors));
	CHECK_MSG(Has(Errors, "without its '@'"), Join(Errors));
	CHECK_MSG(Has(Errors, "'priority' must be a whole number 0..3"), Join(Errors));

	Errors.clear();
	CHECK(!T.LoadFile(R"({"format":1,"lang":"en","lines":{"d.q":{"text":"no speaker"}},"speakers":{"s":{"colour":9}}})", "miss.json", Errors));
	CHECK_MSG(Has(Errors, "'speaker' must be a speaker id"), Join(Errors));
	CHECK_MSG(Has(Errors, "'colour' must be a whole number 0..5"), Join(Errors));
	CHECK_EQ(T.NumLines(), 3u);
}

// =================================================================================================
// Timing and layout
// =================================================================================================

TEST_CASE("dialogue: UTF-8 length counts code points")
{
	CHECK_EQ(DragonCore::Utf8Length(""), 0u);
	CHECK_EQ(DragonCore::Utf8Length("abc"), 3u);
	CHECK_EQ(DragonCore::Utf8Length("Þórr ðǫ"), 7u);       // 11 bytes
	CHECK_EQ(std::string("Þórr ðǫ").size(), 11u);
	CHECK_EQ(DragonCore::Utf8Length("\xF0\x9F\x98\x80!"), 2u);   // a 4-byte character
}

TEST_CASE("dialogue: subtitle seconds = max(1.6, 0.065 per char + 0.6, voice)")
{
	CHECK_NEAR(DragonCore::SubtitleSeconds(""), 1.6, 1e-12);
	CHECK_NEAR(DragonCore::SubtitleSeconds("0123456789"), 1.6, 1e-12);                // 1.25 < 1.6
	const std::string Forty(40, 'x');
	CHECK_NEAR(DragonCore::SubtitleSeconds(Forty), 0.065 * 40 + 0.6, 1e-12);          // 3.2
	CHECK_NEAR(DragonCore::SubtitleSeconds(Forty, 5.0), 5.0, 1e-12);                  // the voice is longer
	CHECK_NEAR(DragonCore::SubtitleSeconds(Forty, 1.0), 3.2, 1e-12);
	// Non-ASCII counts as one character each, not per byte.
	std::string Thorns;
	for (int I = 0; I < 40; ++I) Thorns += "Þ";
	CHECK_NEAR(DragonCore::SubtitleSeconds(Thorns), DragonCore::SubtitleSeconds(Forty), 1e-12);
}

TEST_CASE("dialogue: split at 42 characters by words")
{
	const std::vector<std::string> L = DragonCore::SplitSubtitle("Keep low over the water and nobody on the shore will see you come in before the tide turns.");
	REQUIRE(L.size() == 3u);
	CHECK_EQ_STR(L[0], "Keep low over the water and nobody on the");   // 41
	CHECK_EQ_STR(L[1], "shore will see you come in before the tide");  // exactly 42
	CHECK_EQ_STR(L[2], "turns.");
	for (const std::string& S : L) CHECK(DragonCore::Utf8Length(S) <= 42u);

	// Multi-byte letters count once: 42 code points fit even though they are 84 bytes.
	std::string Wide;
	for (int I = 0; I < 20; ++I) Wide += "ð";
	const std::string Text = Wide + " " + Wide + " ǫ";   // 20 + 1 + 20 = 41, then ǫ makes 43
	const std::vector<std::string> W = DragonCore::SplitSubtitle(Text);
	REQUIRE(W.size() == 2u);
	CHECK_EQ(DragonCore::Utf8Length(W[0]), 41u);
	CHECK_EQ_STR(W[1], "ǫ");

	// Extra spaces collapse; an author's newline is a break.
	CHECK_EQ_STR(Join(DragonCore::SplitSubtitle("  a   b \n c ")), "a b|c");
	CHECK(DragonCore::SplitSubtitle("").empty());
	CHECK(DragonCore::SplitSubtitle("   ").empty());
}

TEST_CASE("dialogue: long words split hard at code points")
{
	CHECK_EQ_STR(Join(DragonCore::SplitSubtitle("abcdefghij", 4)), "abcd|efgh|ij");
	CHECK_EQ_STR(Join(DragonCore::SplitSubtitle("xy abcdefghij z", 4)), "xy|abcd|efgh|ij z");
	CHECK_EQ_STR(Join(DragonCore::SplitSubtitle("ÞÞÞÞÞ", 2)), "ÞÞ|ÞÞ|Þ");
	CHECK_EQ_STR(Join(DragonCore::SplitSubtitle("abcd", 4)), "abcd");
}

TEST_CASE("dialogue: cards hold two lines each")
{
	const std::string Text = "one two three four five six seven eight nine";   // width 10
	const auto Lines = DragonCore::SplitSubtitle(Text, 10);
	CHECK_EQ_STR(Join(Lines), "one two|three four|five six|seven|eight nine");
	const auto Cards = DragonCore::SplitCards(Text, 10, 2);
	REQUIRE(Cards.size() == 3u);
	CHECK_EQ_STR(Join(Cards[0]), "one two|three four");
	CHECK_EQ_STR(Join(Cards[1]), "five six|seven");
	CHECK_EQ_STR(Join(Cards[2]), "eight nine");
	CHECK(DragonCore::SplitCards("").empty());
	CHECK_EQ(DragonCore::SplitCards("short").size(), 1u);
}

// =================================================================================================
// Queue
// =================================================================================================

TEST_CASE("dialogue: queue fades in, finishes, fades out")
{
	SubtitleQueue Q;
	CHECK(!Q.IsBusy());
	Q.Push("a", 2.0, false);
	REQUIRE(Q.Items().size() == 1u);
	CHECK_NEAR(Q.Items()[0].Alpha, 0.0, 0.0);
	CHECK(Q.IsShowing("a"));
	CHECK(Q.Tick(0.075).empty());
	CHECK_NEAR(Q.Items()[0].Alpha, 0.5, 1e-9);
	CHECK(Q.Tick(0.075).empty());
	CHECK_NEAR(Q.Items()[0].Alpha, 1.0, 1e-9);
	CHECK(Q.Tick(1.0).empty());
	const auto Done = Q.Tick(0.9);    // age 2.05: its full time has run
	REQUIRE(Done.size() == 1u);
	CHECK_EQ_STR(Done[0], "a");
	CHECK(!Q.IsShowing("a"));
	CHECK(Q.IsBusy());                // still fading
	REQUIRE(Q.Items().size() == 1u);
	CHECK(Q.Items()[0].bLeaving);
	CHECK(Q.Tick(0.15).empty());
	CHECK_NEAR(Q.Items()[0].Alpha, 0.5, 1e-9);   // 300 ms fade
	CHECK(Q.Tick(0.15).empty());
	CHECK(Q.Items().empty());
	CHECK(!Q.IsBusy());
	CHECK(Q.Tick(1.0).empty());       // reported once only
}

TEST_CASE("dialogue: at most two showing, the rest wait, finish in order")
{
	SubtitleQueue Q;
	Q.Push("a", 2.0, false);
	Q.Push("b", 3.0, false);
	Q.Push("c", 2.0, false);
	CHECK_EQ(Q.Items().size(), 2u);
	CHECK_EQ(Q.NumWaiting(), 1u);
	CHECK(Q.IsShowing("c"));          // waiting counts as playing
	CHECK_EQ_STR(Q.Items()[0].LineId, "a");
	CHECK_EQ_STR(Q.Items()[1].LineId, "b");

	// Past 1.6 s "a" has been readable long enough: it is pushed up for "c" and reported.
	CHECK(Q.Tick(1.0).empty());
	auto Done = Q.Tick(0.7);
	REQUIRE(Done.size() == 1u);
	CHECK_EQ_STR(Done[0], "a");
	CHECK_EQ(Q.NumWaiting(), 0u);
	REQUIRE(Q.Items().size() == 3u);  // "a" fading in its old place, "c" new at the bottom
	CHECK(Q.Items()[0].bLeaving);
	CHECK_EQ_STR(Q.Items()[2].LineId, "c");
	CHECK_NEAR(Q.Items()[2].Age, 0.0, 0.0);

	// "b" (3 s) finishes by 3.1, "c" (2 s from 1.7) by 3.8.
	Done = Q.Tick(1.4);
	REQUIRE(Done.size() == 1u);
	CHECK_EQ_STR(Done[0], "b");
	Done = Q.Tick(0.7);
	REQUIRE(Done.size() == 1u);
	CHECK_EQ_STR(Done[0], "c");
	Q.Tick(0.5);
	CHECK(!Q.IsBusy());
}

TEST_CASE("dialogue: lines finish in order of their time")
{
	SubtitleQueue Q;
	Q.Push("long", 3.0, false);
	Q.Push("short", 1.7, false);
	std::vector<std::string> Order;
	for (int I = 0; I < 400; ++I)
		for (const std::string& Id : Q.Tick(0.01)) Order.push_back(Id);
	CHECK_EQ_STR(Join(Order), "short|long");
	CHECK(!Q.IsBusy());
}

TEST_CASE("dialogue: an interrupting line clears the rest at once")
{
	SubtitleQueue Q;
	Q.Push("a", 5.0, false);
	Q.Push("b", 5.0, false);
	Q.Push("c", 5.0, false);           // waiting
	Q.Tick(0.5);
	Q.Push("urgent", 2.0, true);
	CHECK_EQ(Q.NumWaiting(), 0u);
	CHECK(!Q.IsShowing("a"));
	CHECK(!Q.IsShowing("b"));
	CHECK(!Q.IsShowing("c"));
	CHECK(Q.IsShowing("urgent"));
	REQUIRE(Q.Items().size() == 3u);   // a, b leaving; urgent showing
	CHECK(Q.Items()[0].bLeaving);
	CHECK(Q.Items()[1].bLeaving);
	CHECK(!Q.Items()[2].bLeaving);
	// The cut lines are still reported, so nothing that waits on them hangs.
	const auto Done = Q.Tick(0.01);
	CHECK_EQ_STR(Join(Done), "a|b|c");
	Q.Tick(0.3);
	REQUIRE(Q.Items().size() == 1u);
	CHECK_EQ_STR(Q.Items()[0].LineId, "urgent");
	Q.Clear();
	CHECK(!Q.IsBusy());
	CHECK(Q.Tick(0.1).empty());
}

// =================================================================================================
// WAV
// =================================================================================================

TEST_CASE("dialogue: wav PCM 16-bit stereo, unknown chunk skipped")
{
	std::vector<uint8_t> Data;
	const int16_t S[] = { 0, 1000, -1000, 32767, -32768, 7, 8, -9 };
	for (int16_t V : S) Put16(Data, static_cast<uint16_t>(V));
	const std::vector<uint8_t> Bytes = MakeWav(1, 2, 22050, 16, Data, true);
	WavData W;
	std::string Err;
	REQUIRE_MSG(DragonCore::ParseWav(Bytes, W, &Err), Err);
	CHECK_EQ(W.SampleRate, 22050);
	CHECK_EQ(W.Channels, 2);
	REQUIRE(W.Samples.size() == 8u);
	for (size_t I = 0; I < 8; ++I) CHECK_EQ(W.Samples[I], S[I]);
	CHECK_NEAR(W.Seconds(), 4.0 / 22050.0, 1e-12);
}

TEST_CASE("dialogue: wav float 32-bit mono converts and clamps")
{
	std::vector<uint8_t> Data;
	const float F[] = { 0.f, 0.5f, -1.f, 2.f, -0.25f };
	for (float V : F)
	{
		uint32_t U = 0;
		std::memcpy(&U, &V, 4);
		Put32(Data, U);
	}
	WavData W;
	std::string Err;
	REQUIRE_MSG(DragonCore::ParseWav(MakeWav(3, 1, 48000, 32, Data, false), W, &Err), Err);
	CHECK_EQ(W.Channels, 1);
	CHECK_EQ(W.SampleRate, 48000);
	REQUIRE(W.Samples.size() == 5u);
	CHECK_EQ(W.Samples[0], 0);
	CHECK_EQ(W.Samples[1], 16384);     // round(0.5 * 32767)
	CHECK_EQ(W.Samples[2], -32767);
	CHECK_EQ(W.Samples[3], 32767);     // clamped
	CHECK_EQ(W.Samples[4], -8192);
}

TEST_CASE("dialogue: wav errors say what was found")
{
	WavData W;
	std::string Err;
	CHECK(!DragonCore::ParseWav(std::vector<uint8_t>{ 1, 2, 3 }, W, &Err));
	CHECK_MSG(Err.find("RIFF") != std::string::npos, Err);

	std::vector<uint8_t> Three(9, 0);
	CHECK(!DragonCore::ParseWav(MakeWav(1, 1, 44100, 24, Three, false), W, &Err));
	CHECK_MSG(Err.find("24-bit") != std::string::npos, Err);

	std::vector<uint8_t> Six(12, 0);
	CHECK(!DragonCore::ParseWav(MakeWav(1, 3, 44100, 16, Six, false), W, &Err));
	CHECK_MSG(Err.find("channel") != std::string::npos, Err);

	CHECK(!DragonCore::ParseWav(MakeWav(2, 1, 44100, 4, Six, false), W, &Err));   // ADPCM
	CHECK_MSG(Err.find("unsupported") != std::string::npos, Err);

	// Header only: no data chunk.
	std::vector<uint8_t> NoData = MakeWav(1, 1, 44100, 16, {}, false);
	NoData.resize(NoData.size() - 8);
	CHECK(!DragonCore::ParseWav(NoData, W, &Err));
	CHECK_MSG(Err.find("data") != std::string::npos, Err);
	CHECK(W.Samples.empty());
}
