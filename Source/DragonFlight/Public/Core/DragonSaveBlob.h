#pragma once

// UE-free (see DragonCoreTypes.h). The save file's schema and its versioning, kept here so that
// Tests/Core checks every blob's round trip and every migration on the dev Mac. UDragonSaveGame
// (DragonSaveGame.h) is only the UE container: a header plus one versioned JSON blob per system.
//
// The exact JSON of each blob is specified in Docs/Design/IMPL_M1AB.md §4.

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Core/DragonRegard.h"
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Save
	{
		/** Version of the file as a whole (UDragonSaveGame::FileVersion). Blobs version separately. */
		constexpr int FileVersion = 1;

		// Blob keys (ROADMAP C28). Hunt, Atlas and Needs have no owner until M2+: they are written
		// as {} at version 1 and carried verbatim through load and re-save.
		extern const char* const KeyWorld;   // "World": clock, weather, calendar, regard, flags, hoard, discoveries, dragon pose
		extern const char* const KeyStory;   // "Story": chapter, beat, beat-local progress, choices, lines said
		extern const char* const KeyHunt;    // "Hunt"
		extern const char* const KeyAtlas;   // "Atlas"
		extern const char* const KeyNeeds;   // "Needs"

		/** Every blob key, in the order dumps list them. */
		const std::vector<std::string>& AllKeys();
		/** The version this build writes for a key (1 for all five today); 0 for an unknown key. */
		int CurrentVersion(const std::string& Key);

		// --- slots (SYS_UI §3.5: 3 sagas x {3 auto, 5 rest, 5 manual}) -------------------------
		enum class SlotKind : uint8_t { Auto, Rest, Manual };

		constexpr int MaxSaga = 3;       // sagas 1..3 are the player's
		constexpr int TestSaga = 9;      // automation tests and -SaveSelfTest write here, and delete after
		int RingSize(SlotKind Kind);     // Auto 3, Rest 5, Manual 5
		const char* KindName(SlotKind Kind);   // "auto", "rest", "manual"
		bool KindFromName(const std::string& Name, SlotKind& Out);

		/** "saga1_auto0". Saga 1..3 or TestSaga, Index 0..RingSize-1. */
		std::string SlotName(int Saga, SlotKind Kind, int Index);
		bool ParseSlotName(const std::string& Name, int& OutSaga, SlotKind& OutKind, int& OutIndex);
		/** True for a saga number the save system accepts (1..MaxSaga or TestSaga). */
		bool IsValidSaga(int Saga);

		/**
		 * Which ring index the next save of a kind overwrites. Stamps[i] is that slot's save time
		 * (any monotonic number, e.g. unix seconds) or 0 when the slot is empty. The first empty
		 * index wins; otherwise the oldest (smallest stamp; ties: lowest index).
		 */
		int NextRingIndex(const std::vector<int64_t>& Stamps);

		// --- blob data -----------------------------------------------------------------------

		/** Where the dragon is (World blob "pose"). */
		struct DragonPose
		{
			Vec3 PosM;                // feet, metres, UE axes (ADragonPawn::GetPosM)
			double YawDeg = 0.0;      // UE yaw of his heading
			bool bGrounded = false;
			bool bSwimming = false;

			bool operator==(const DragonPose& O) const { return PosM == O.PosM && YawDeg == O.YawDeg && bGrounded == O.bGrounded && bSwimming == O.bSwimming; }
		};

		/** The World blob, version 1. */
		struct WorldStateData
		{
			// clock
			int64_t Day = 0;                 // saga day index (0 = the day the saga began)
			double Hours = 15.5;             // ADragonSky::Hours
			double PlaytimeS = 0.0;          // unpaused game seconds since the saga began
			bool bClockHeld = false;         // a beat's sky "hold" froze the clock (it outlives the beat that set it)
			// weather (EDragonWeather as int: 0 Clear .. 5 Fog)
			int Weather = 1;
			bool bAutoWeather = true;
			int WeatherLock = -1;            // -1: not held; else the weather a beat holds ("lockWeather")
			// calendar
			std::string ChapterId;           // "" in free flight: the calendar is inactive
			double SeasonShift = 0.0;
			// people and things
			RegardBook Regard;
			std::map<std::string, int> Flags;
			std::set<std::string> Hoard;
			std::set<std::string> Discovered;
			// the dragon
			bool bHasPose = false;
			DragonPose Pose;

			Json ToJson() const;
			/** Reads a version-1 World blob. Missing members keep their defaults; wrong types are errors. */
			static bool FromJson(const Json& J, WorldStateData& Out, std::string* OutError = nullptr);
			bool operator==(const WorldStateData& O) const;
			bool operator!=(const WorldStateData& O) const { return !(*this == O); }
		};

		/** The Story blob, version 1. Written by StoryRunner::Snapshot, read by StoryRunner::Resume. */
		struct StoryStateData
		{
			bool bActive = false;            // a chapter is running (false: free flight)
			std::string ChapterId;
			std::string BeatId;
			double BeatTimeS = 0.0;          // seconds the beat had run when saved (hints resume from here)
			Json BeatLocal;                  // archetype progress (an object; see StoryRunner), null when none
			std::vector<std::string> Visited;            // beat ids entered this chapter, in order
			std::map<std::string, std::string> Choices;  // choice beat id -> option id
			std::set<std::string> Said;                  // dialogue line ids that finished playing
			std::set<std::string> ScenesSeen;            // scene ids that finished (or were skipped)
			std::set<std::string> Journal;               // journal entry ids unlocked
			bool bComplete = false;          // the story reached an end
			std::string EndingId;

			Json ToJson() const;
			static bool FromJson(const Json& J, StoryStateData& Out, std::string* OutError = nullptr);
			bool operator==(const StoryStateData& O) const;
			bool operator!=(const StoryStateData& O) const { return !(*this == O); }
		};

		/** The save header without its thumbnail (FDragonSaveHeader mirrors it; UI §3.5). */
		struct HeaderData
		{
			int Saga = 0;
			std::string Kind = "auto";       // KindName()
			int Index = 0;
			std::string Reason;              // "checkpoint", "calm", "rest", "manual", "quit", "test", "dump"
			std::string Label;               // manual saves: the player's name for it
			std::string ChapterId;
			std::string BeatId;
			std::string ChapterTitle;        // resolved display text at save time (the list shows it without loading story data)
			std::string RegionId;            // "isle_vardey" (DragonIds), "" over open sea
			int64_t Day = 0;
			double Hours = 0.0;
			double PlaytimeS = 0.0;
			int64_t UnixTime = 0;            // real date, UTC seconds
			std::string Difficulty = "normal";
			double CompletionPct = 0.0;
			std::string BuildId;             // DragonReport::BuildId()
			int SavedFileVersion = FileVersion;   // the file version that wrote it (JSON "fileVersion")

			Json ToJson() const;
			static bool FromJson(const Json& J, HeaderData& Out, std::string* OutError = nullptr);
			bool operator==(const HeaderData& O) const;
		};

		// --- migration -------------------------------------------------------------------------

		/** One upgrade step: rewrites a blob from version N to N+1 in place. */
		using MigrateStep = bool (*)(Json& InOut, std::string* OutError);

		/**
		 * Registers the step that upgrades Key from FromVersion to FromVersion+1. The built-in steps
		 * (World 0->1) are registered on first use of Upgrade(); later systems add theirs the same
		 * way from their own .cpp (a static registrar). Returns false if that step already exists.
		 */
		bool RegisterMigration(const std::string& Key, int FromVersion, MigrateStep Step);

		/**
		 * Upgrades a blob to CurrentVersion(Key), one registered step at a time. Fails (leaving the
		 * blob as far as it got) when a step is missing or fails, or when the blob is NEWER than
		 * this build (a save from a later version: never guess).
		 */
		bool Upgrade(const std::string& Key, int& InOutVersion, Json& InOut, std::string* OutError = nullptr);

		/**
		 * A World blob as version 0 would have written it: the shape SYS_Tech §5 first proposed
		 * (dragon x/y/z + health + shots, sky hours/days, "trust" per settlement). Used by the
		 * migration tests here and in DragonFlight.Save; v0 was never shipped.
		 */
		Json WorldV0Example();
		/** What WorldV0Example() must upgrade to. */
		WorldStateData WorldV0ExampleExpected();

		// --- dumps (DF.SaveDump, F8 "save.json", DF.LoadDump, -LoadDump=) ------------------------

		struct BlobText
		{
			int Version = 0;
			std::string JsonText;     // the blob, compact JSON
			bool operator==(const BlobText& O) const { return Version == O.Version && JsonText == O.JsonText; }
		};

		struct DumpData
		{
			HeaderData Header;
			std::map<std::string, BlobText> Blobs;
		};

		/**
		 * The whole save as one readable document:
		 *   { "format": "dragonflight.save", "fileVersion": 1, "header": {...},
		 *     "blobs": { "World": { "v": 1, "data": {...} }, ... } }
		 * (blob data embedded as JSON, not as strings, so a person can read and edit it).
		 */
		std::string WriteDump(const DumpData& In, bool bPretty = true);
		/** Reads a dump; blob JsonText comes back compact. Does NOT migrate (callers Upgrade()). */
		bool ReadDump(const std::string& Utf8, DumpData& Out, std::string* OutError = nullptr);
	}
}
