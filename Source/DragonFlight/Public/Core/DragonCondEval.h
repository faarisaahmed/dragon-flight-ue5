#pragma once

// UE-free (see DragonCoreTypes.h). Story conditions (SYS_Tech §6.2 "FDragonCond"): parsed from the
// chapter JSON, evaluated every tick against a StoryContext. Only the vocabulary the test chapter
// needs exists in M1B (ROADMAP M1B risk note); each content milestone adds its own types here.
//
// JSON grammar (one key per condition object):
//   {"all":[c,...]}  {"any":[c,...]}  {"not":c}  {"always":true}  {"never":true}
//   {"near":{"at":P,"r":150,"aglMax":120}}       horizontal distance <= r (aglMax optional)
//   {"aglMax":30}  {"aglMin":200}                 height above ground/water (m)
//   {"grounded":true}  {"airborne":true}  {"swimming":true}     (false negates)
//   {"speedMax":8}  {"speedMin":30}               m/s
//   {"held":{"s":0.8,"cond":c}}                   c true continuously for s seconds
//   {"held":0.8} as a member of an "all"          = the OTHER members held 0.8 s (SYS_Tech's form;
//                                                   the parser rewrites it into the explicit form)
//   {"timeOfDay":{"from":20,"to":4}}              hour span, may wrap midnight
//   {"flag":"name"}                               flag != 0
//   {"flag":{"name":"x","eq|ne|ge|le|gt|lt":1}}
//   {"regard":{"place":"place_vardvik","ge":20}}  (any comparison key)
//   {"kinCount":{"ge":9}}                         settlements at Kin
//   {"interact":true}                             the interact key (R / pad Y) is down this frame
//   {"sceneDone":"test_scene"}                    scene finished or skipped (ever, this saga)
//   {"said":"d.test.001"}                         line finished playing (ever, this saga)
//   {"elapsed":30}                                seconds since the beat was entered
//   {"choice":{"beat":"b05_choice","is":"left"}}
//   {"discovered":"isle_vardey"}
//   {"visited":"b02_search"}                      beat entered this chapter
// M5 (IMPL_M5 §3.1), the animal's state:
//   {"perched":true}                              on a perch top (DragonPlaces' perch assist or a hand landing)
//   {"sprawled":true}                             wings out to dry on his feet (the needs' sprawl)
//   {"need":{"name":"wet","le":0.3}}              a needs meter: fed / wind / wear (0..100), wet (0..1)
// P (a point) is [x,y] or [x,y,z] in metres on UE axes, or a reference string: "pt:<name>"
// (the chapter's "points"), "home", "spawn" (World.json), "isle:<id>" (island centre); M5 adds
// "lair:<id>[.bed|.mouth|.shelf|.seep]" ("lair:home", "lair:near") and "place:<Places.json id>".

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <map>
#include <set>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Save { struct StoryStateData; }

	/** A point in a chapter: a literal position or a reference resolved at runtime. */
	struct PointRef
	{
		bool bLiteral = false;
		Vec3 Literal;              // metres, UE axes (Z 0 when given as [x,y])
		bool bHasZ = false;
		std::string Ref;           // "pt:lair", "home", "spawn", "isle:isle_vardey"; "" when literal

		/** Accepts [x,y], [x,y,z] or a string; anything else is an error. */
		static bool FromJson(const Json& J, PointRef& Out, std::string* OutError = nullptr);
		Json ToJson() const;
		bool IsSet() const { return bLiteral || !Ref.empty(); }
	};

	/**
	 * What the story may ask of the world. The game implements it over the pawn, the sky and the
	 * world-state subsystem (FDragonStoryWorld, DragonStoryConds.cpp); Tests/Core implements a fake.
	 * All positions in metres, UE axes. Every method must be cheap: called many times a tick.
	 */
	class StoryContext
	{
	public:
		virtual ~StoryContext() = default;

		virtual Vec3 DragonPosM() const = 0;
		virtual double DragonAglM() const = 0;          // above ground or water
		virtual double DragonSpeedMS() const = 0;
		virtual bool IsGrounded() const = 0;            // standing, walking or swimming (not landing)
		virtual bool IsSwimming() const = 0;
		virtual double HourOfDay() const = 0;
		virtual bool IsInteractDown() const = 0;        // the interact input is held this frame
		virtual int GetFlag(const std::string& Name) const = 0;
		virtual double GetRegard(const std::string& PlaceId) const = 0;
		virtual int CountKin() const = 0;
		virtual bool IsDiscovered(const std::string& Id) const = 0;
		virtual bool IsScenePlaying() const = 0;
		virtual bool IsLinePlaying() const = 0;         // any story line still on screen or voiced
		/** "home", "spawn", "isle:<id>". "pt:" references never reach here (the runner owns them). */
		virtual bool ResolvePoint(const std::string& Ref, Vec3& OutM) const = 0;

		// M5 (the animal's state, IMPL_M5 §3.1). Defaults so a world without the needs (tests, tools) still links.
		virtual bool IsPerched() const { return false; }
		virtual bool IsSprawled() const { return false; }
		/** "fed", "wind", "wear" (0..100) or "wet" (0..1); 0 for an unknown name. */
		virtual double GetNeed(const std::string& Name) const { (void)Name; return 0.0; }
	};

	enum class CondType : uint8_t
	{
		Always, Never, All, Any, Not,
		Near, AglMax, AglMin, Grounded, Airborne, Swimming, SpeedMax, SpeedMin,
		Held, TimeOfDay, Flag, Regard, KinCount, Interact,
		SceneDone, Said, Elapsed, Choice, Discovered, Visited,
		Perched, Sprawled, Need     // M5
	};
	const char* CondTypeName(CondType Type);

	enum class CompareOp : uint8_t { Eq, Ne, Ge, Le, Gt, Lt };
	bool Compare(double L, CompareOp Op, double R);

	/** A parsed condition tree. Children: All/Any (n), Not and Held (1). */
	struct Cond
	{
		CondType Type = CondType::Always;
		std::vector<Cond> Children;
		PointRef At;               // Near
		std::string Id;            // Flag name, Regard place, scene / line / discovery / beat id, Choice beat, Need name
		std::string Id2;           // Choice option
		double A = 0.0;            // Near r; Agl*/Speed* limit; Held / Elapsed seconds; TimeOfDay from; Flag/Regard/KinCount value
		double B = -1.0;           // Near aglMax (-1 none); TimeOfDay to
		bool bWant = true;         // Grounded/Airborne/Swimming/Interact/Perched/Sprawled: false negates
		CompareOp Op = CompareOp::Ne;   // Flag defaults to "!= 0"; others to Ge when parsed
		int Slot = -1;             // Held: index into CondState::Timers (AssignSlots)

		/** OutError names the offending key ("near: 'r' must be a number"). */
		static bool FromJson(const Json& J, Cond& Out, std::string* OutError = nullptr);
		Json ToJson() const;
		/** Every PointRef / flag / line / scene id it mentions (validation and autoplay). */
		void Collect(std::vector<const Cond*>& OutNodes) const;
	};

	/**
	 * Numbers the Held nodes of a tree depth-first from FirstSlot; returns the next free slot.
	 * The runner gives each beat's trees one CondState.
	 */
	int AssignSlots(Cond& Root, int FirstSlot = 0);

	/** Per-tree mutable state (Held timers). Reset when a beat is entered. */
	struct CondState
	{
		std::vector<double> Timers;
		void Reset(int NumSlots) { Timers.assign(NumSlots > 0 ? NumSlots : 0, 0.0); }
	};

	/** Everything an evaluation can read. Points: chapter "pt:" names resolve through Points first. */
	struct CondEnv
	{
		const StoryContext* World = nullptr;
		const Save::StoryStateData* Story = nullptr;      // choices, said, scenes, visited
		const std::map<std::string, Vec3>* Points = nullptr;
		double BeatTimeS = 0.0;
	};

	/** Resolves a PointRef: literal, "pt:" through Env.Points, else Env.World->ResolvePoint. */
	bool ResolvePoint(const PointRef& P, const CondEnv& Env, Vec3& OutM);

	/**
	 * Evaluates C and advances its Held timers by Dt. All/Any evaluate EVERY child (no short
	 * circuit) so timers inside them stay correct. A Near whose point cannot be resolved is false.
	 * Dt = 0 evaluates without moving timers (validation, UI).
	 */
	bool Evaluate(const Cond& C, const CondEnv& Env, CondState& State, double Dt);
}
