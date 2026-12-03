#pragma once

// UE-free (see DragonCoreTypes.h). The parsed form of Data/Story: story.json, chapters/*.json and
// endings.json (formats: Docs/Design/IMPL_M1AB.md §5). Dialogue and scenes have their own models
// (DragonDialogueCore.h, DragonSceneCore.h). Parsing reports every problem it finds, with file and
// beat, so a typo in data never reaches the mini as a silent soft-lock.

#include "Core/DragonCalendar.h"
#include "Core/DragonCondEval.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	// --- actions (SYS_Tech §6.2 "FDragonAction"; M1B subset) -------------------------------------
	//
	// JSON: an array of one-key objects, run in order:
	//   {"say":"d.test.001"}                      a dialogue line (subtitle; voice if its wav exists)
	//   {"scene":"test_scene"}                    play a cutscene (beat timers pause while it plays)
	//   {"marker":{"id":"m_cairn","at":P,"label":"@m.cairn","r":40,"precise":true}}
	//   {"unmarker":"m_cairn"}                    "*" removes every story marker
	//   {"flag":{"name":1,"other":0}}             set flags (one action per member)
	//   {"flagAdd":{"name":1}}                    add to flags
	//   {"regard":{"place":"place_vardvik","delta":5}}
	//   {"sky":{"hour":6.5,"weather":"fog","lockWeather":true,"hold":false}}
	//   {"unlockWeather":true}
	//   {"toast":{"kind":"hint","text":"@toast.x"}}
	//   {"journal":"j.test_runner"}  {"hoard":"hoard_test_feather"}  {"discover":"isle_vardey"}
	//   {"checkpoint":"why"}                      save now (beat entry checkpoints are automatic)
	//   {"teleport":{"at":P,"yaw":90,"ground":true,"agl":0}}   test and debug content only
	//   {"log":"text"}                            a -StoryTrace line
	// M5 (IMPL_M5 §3.2); the game carries them out through StoryActions::Perform:
	//   {"beacon":{"id":"place_austrvarda","lit":true}}   light or put out a beacon (Places.json fireH)
	//   {"chartInk":true}                         Mór's ink takes over the chart (the flag chart_inked)
	//   {"rest":"home"}                           he sleeps at a lair ("home" = his claimed lair) to dawn or dusk
	//   {"music":"wonder"}                        the music director: explore | wonder | silence | a cue id
	//   {"cast":{"id":"npc_mor","at":P,"yaw":90,"act":"tend","body":"islander_gaelwoman"}}   a story person
	//   {"uncast":"npc_mor"}                      "*" removes every story person
	//   {"deed":"deed_herring"}                   a carving on Mór's deed-post
	//   {"sketch":"sk_kistan"}                    an ink sketch of the moment for the Saga page
	//   {"needs":{"fed":40,"wet":1}}              sets needs meters (autoplay and shots; -1 or absent = keep)
	//   {"perch":"perch_0601"}                    the perch assist onto a perch ("" = the nearest)
	// M6a (IMPL_M6 §5.1); the hunt carries it out (UDragonHuntSubsystem, DragonStoryActions.cpp):
	//   {"hunt":"hounds"}                         one hunt command: reach:<0-4>, quiet, wake, kennel, hounds, recall,
	//                                             thoka (Ch III's set piece), off, gear:<fleyg|harpoon|sinker>; M6b (IMPL_M6 §19.1):
	//                                             ketill:night|day, snuff:N, falcon:fonn|recall, dropnets:on|off,
	//                                             lure:arm|off|spring, relay:<post>|off, douse:next, boats:chase|home
	enum class ActionType : uint8_t
	{
		Say, Scene, Marker, Unmarker, Flag, FlagAdd, Regard, Sky, UnlockWeather,
		Toast, Journal, Hoard, Discover, Checkpoint, Teleport, Log,
		Beacon, ChartInk, Rest, Music, Cast, Uncast, Deed, Sketch, Needs, Perch,  // M5
		Hunt                                                                  // M6a
	};
	const char* ActionTypeName(ActionType Type);

	struct SkySpec
	{
		bool bHasHour = false;
		double Hour = 12.0;
		std::string Weather;           // "" keep; else clear|fair|overcast|rain|storm|fog
		bool bLockWeather = false;     // hold that weather (the sky's auto weather off) until unlockWeather
		bool bHold = false;            // freeze the clock (DayLengthMinutes 0) until a sky action with hold false
		bool bHasHold = false;
	};

	struct Action
	{
		ActionType Type = ActionType::Log;
		std::string Id;                // say: line id; scene; marker id; unmarker; flag name; regard place; journal/hoard/discover id; toast kind; checkpoint reason
		std::string Text;              // marker label key; toast text key; log text
		double Value = 0.0;            // flag value / flagAdd delta / regard delta / marker r / teleport agl
		bool bFlag = false;            // marker precise; teleport ground
		double YawDeg = 0.0;           // teleport
		PointRef At;                   // marker, teleport, cast
		SkySpec Sky;
		double Value2 = -1.0;          // needs: wet (Value: fed); -1 keep
		std::string Extra;             // cast: body id ("" = by the id)

		/**
		 * True for actions that only set up state and may run again when a saved beat is resumed
		 * (marker, unmarker, sky, unlockWeather; M5: beacon, music, cast, uncast). Everything else
		 * (say, scene, flag, regard, toast, journal, hoard, discover, checkpoint, teleport, log, ...)
		 * runs once, on first entry only.
		 */
		bool IsReplayedOnResume() const;

		/** Parses an action array; one JSON object may expand to several actions (flag). */
		static bool ParseList(const Json& J, std::vector<Action>& Out, std::string* OutError = nullptr);
	};

	// --- beats ---------------------------------------------------------------------------------

	/** The parameterised beat archetypes (SYS_Tech §6.2, plus Listen from ROADMAP M1B). */
	enum class BeatType : uint8_t
	{
		Custom,     // only "trigger"
		Search,     // find a place: warmth words, 30 s compass hint, 60 s precise marker, timed fallback
		Approach,   // come close slowly: moving fast near it startles it (the skittish rule)
		Recon,      // mark n of the points by lingering near each
		Liberate,   // free n of N targets by holding interact at each
		Escape,     // get a distance away from a point
		Choice,     // the first option whose condition holds decides the branch
		Interact,   // hold interact at a spot
		Inspect,    // visit n objects on foot, then rest
		Deliver,    // arrive low at a destination (optionally needing a flag)
		Listen      // perch still near people and hear lines out (perch-and-listen)
	};
	const char* BeatTypeName(BeatType Type);
	bool BeatTypeFromName(const std::string& Name, BeatType& Out);

	/** A sub-line replacement by distance: within R metres the sub-line reads Word. */
	struct WarmthBand
	{
		double R = 0.0;
		std::string Word;              // string key, "@warm.close"
	};

	struct ChoiceOption
	{
		std::string Id;
		Cond When;
		std::string Goto;              // beat id
		std::string Prompt;            // optional prompt key while it is the nearest/likeliest option
	};

	/**
	 * Archetype parameters ("params" in JSON). One flat struct: each archetype reads its own
	 * fields (listed per type) and the parser rejects fields that do not belong to the beat's type.
	 */
	struct BeatParams
	{
		// Search: At, R, AglMax, Warmth.  Approach: At, R, SpeedMax, ScareR, ScareSpeed, OnScare.
		// Interact: At, R, HoldS, bGrounded, Prompt.  Listen: At, R, Lines, StillSpeed, GapS.
		PointRef At;
		double R = 30.0;
		double AglMax = -1.0;                  // -1: any height
		std::vector<WarmthBand> Warmth;        // Search; sorted widest first by the parser
		double SpeedMax = 8.0;                 // Approach: m/s to count as slow
		double ScareR = 120.0;                 // Approach
		double ScareSpeed = 30.0;              // Approach: faster than this inside ScareR startles it
		std::vector<Action> OnScare;           // Approach
		double HoldS = 1.0;                    // Interact / Liberate: interact hold seconds
		bool bGrounded = true;                 // Interact / Liberate: must be on his feet
		std::string Prompt;                    // Interact / Liberate prompt key ("@ui.prompt.nuzzle")

		// Recon: Points, R, DwellS, Need, bShowMarks.  Liberate: Points, R, Need, HoldS, Prompt.
		// Inspect: Points, R (objects), RestAt, RestR, RestS.
		std::vector<PointRef> Points;
		int Need = 0;                          // 0 = all of Points
		double DwellS = 1.5;                   // Recon
		bool bShowMarks = true;                // Recon / Liberate / Inspect: a marker on each open point
		PointRef RestAt;                       // Inspect
		double RestR = 25.0;
		double RestS = 3.0;

		// Escape: From ("start" = his position on entry), Distance, TimeLimitS, FailGoto.
		PointRef From;
		bool bFromStart = false;
		double Distance = 500.0;
		double TimeLimitS = 0.0;               // 0: none
		std::string FailGoto;                  // beat taken when the time runs out ("" = restart the beat)

		// Choice: Options, DefaultOption (autoplay and the timed fallback take it).
		std::vector<ChoiceOption> Options;
		std::string DefaultOption;

		// Deliver: At (destination), R, AglMax, RequireFlag.
		std::string RequireFlag;

		// Listen: Lines in order, StillSpeed (m/s under which he counts as still), GapS between lines.
		std::vector<std::string> Lines;
		double StillSpeed = 1.0;
		double GapS = 0.6;
	};

	struct Hint
	{
		double AfterS = 30.0;          // beat time
		int Level = 1;                 // 1, 2, ... (in file order)
		std::string Sub;               // replaces the sub-line ("@hint.compass" gets {dir})
		std::string Say;               // a line to play
		bool bCompass = false;         // sub-line: "{dir}" = the eight-wind direction to the target
		bool bPreciseMarker = false;   // the beat's marker moves onto the true spot
	};

	/** The never-soft-lock rule: after AfterS the Actions run, and with bComplete the beat counts as done. */
	struct Fallback
	{
		double AfterS = 0.0;           // 0: none
		std::vector<Action> Actions;
		bool bComplete = true;
	};

	struct NextRule
	{
		bool bHasIf = false;
		Cond If;
		std::string Goto;              // beat id
		bool bEnd = false;             // end the chapter
		std::string Ending;            // with bEnd: an ending id, or "auto" (endings.json decides), or "" (chapter's "next" chapter)
	};

	struct Beat
	{
		std::string Id;
		BeatType Type = BeatType::Custom;
		std::string Objective;         // why  ("@ch00.b01.obj")
		std::string Sub;               // what
		std::string Directions;        // told guidance (optional)
		bool bHasSky = false;
		SkySpec Sky;                   // applied on entry (and on resume)
		BeatParams Params;
		std::vector<Action> Enter;
		bool bHasTrigger = false;
		Cond Trigger;                  // Custom: the whole completion test; others: ANDed with the archetype's own
		double HoldS = 0.35;           // done must hold this long
		double AdvanceS = 1.4;         // then exit actions, then this pause, then next
		std::vector<Hint> Hints;
		Fallback Fall;
		std::vector<Action> Exit;
		std::vector<NextRule> Next;    // first rule whose If holds; none matching = end of chapter, ending "auto"
		bool bNoSave = false;          // no checkpoint on entry and no saves during this beat
		std::vector<std::string> Incidents;   // validator pacing: ambient incidents seeded on the leg here
		/** M5: run once by autoplay when it takes the beat on (a rest, a perch, the needs a trigger asks for). */
		std::vector<Action> Autoplay;
		/** M5: validator only, seconds of player activity it cannot derive (fishing passes, drying, herding). */
		double ParS = 0.0;
		int NumCondSlots = 0;          // Held timers across Trigger, Choice options and Next (AssignSlots)
	};

	struct Chapter
	{
		std::string Id;
		std::string Title;             // key
		int Act = 0;
		int Number = 0;
		std::string Start;             // first beat id
		std::string NextChapter;       // "" = the story ends after this chapter
		Calendar::ChapterDate Date;
		std::map<std::string, Vec3> Points;   // "points": name -> [x,y(,z)] metres, UE axes
		std::vector<Beat> Beats;

		const Beat* FindBeat(const std::string& BeatId) const;
		int BeatIndex(const std::string& BeatId) const;
	};

	struct Ending
	{
		std::string Id;                // end_peace, end_coffer, end_hunted, end_kings_hall, end_test
		std::string Title;             // key
		bool bHasWhen = false;
		Cond When;
		int NumCondSlots = 0;
	};

	/** Everything under Data/Story except dialogue and scenes. */
	struct StoryData
	{
		std::string Id;
		std::string Title;
		std::string StartChapter;
		std::vector<Chapter> Chapters;
		Calendar::ChapterCalendar Calendar;
		std::vector<std::string> DialogueFiles;   // relative, "{lang}" placeholder: "dialogue/{lang}/test.json"
		std::vector<std::string> SceneFiles;      // relative: "scenes/test_scene.json"
		std::vector<Ending> Endings;               // in priority order: the first whose When holds
		std::string DefaultEnding;
		int KinHigh = 9, KinMidMin = 5;            // endings.json thresholds (ROADMAP C15)
		double CruiseMS = 55.0, FlatOutMS = 335.0; // validator pacing (ROADMAP C17)

		const Chapter* FindChapter(const std::string& ChapterId) const;
		void Clear();
	};

	/** Reads a file under Data/Story by relative path ("chapters/ch00_test.json") as raw UTF-8 bytes. */
	using StoryFileReader = std::function<bool(const std::string& RelPath, std::string& OutUtf8)>;

	/**
	 * Loads story.json, every chapter it lists and endings.json into Out (cleared first). Every
	 * problem is appended to OutErrors as "chapters/ch00_test.json: beat b03_recon: ..." and loading
	 * continues where it can; returns true only when there were no errors. Also checks every goto,
	 * Start and NextChapter resolves, and assigns Held slots.
	 */
	bool LoadStory(const StoryFileReader& Read, StoryData& Out, std::vector<std::string>& OutErrors);

	/** Parsers for single documents (Tests/Core uses them directly). Errors are appended with Context as prefix. */
	bool ParseChapter(const Json& J, Chapter& Out, const std::string& Context, std::vector<std::string>& OutErrors);
	bool ParseBeat(const Json& J, Beat& Out, const std::string& Context, std::vector<std::string>& OutErrors);
	bool ParseEndings(const Json& J, StoryData& InOut, const std::string& Context, std::vector<std::string>& OutErrors);
}
