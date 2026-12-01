#pragma once

// UE-free (see DragonCoreTypes.h). The input binding table behind FDragonActions (UI/DragonInput.h):
// Data/Input/bindings.json holds the defaults (ROADMAP C23/C33, the single source for the game,
// the Controls page and Tools/Input/validate_bindings.py); Saved/Input/bindings.user.json holds
// only the player's changes. Keys are UE FKey names as strings ("W", "SpaceBar",
// "Gamepad_FaceButton_Bottom", "LeftMouseButton", "MouseScrollUp"): this file never needs UE to
// know what they mean, only which device they belong to (DeviceOf).
//
// Why a UE-free model: parsing, merging overrides, diffing and conflict detection are the parts a
// blind compile gets wrong, and they are testable here (Tests/Core/test_bindings.cpp).

#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Bindings
	{
		/**
		 * Where an action is live. "global" means while playing (air or ground); "menu" only while a
		 * UI screen has focus; "dev" is play-time too but compiled out of Shipping (ROADMAP C34).
		 * Conflicts are only conflicts between actions whose contexts overlap (ContextsOverlap).
		 */
		enum ContextBits : uint32_t
		{
			CtxAir = 1u << 0,
			CtxGround = 1u << 1,
			CtxMenu = 1u << 2,
			CtxGlobal = 1u << 3,
			CtxDev = 1u << 4
		};

		/** "air", "ground", "menu", "global", "dev" -> bit; 0 when unknown. */
		uint32_t ContextFromName(const std::string& Name);
		/** Global and Dev expand to Air|Ground before testing, so Pause (global) meets Faster (air). */
		bool ContextsOverlap(uint32_t A, uint32_t B);

		enum class Device : uint8_t
		{
			Keyboard,
			Mouse,
			Pad,
			Unknown
		};
		/** "Gamepad_*" -> Pad; "LeftMouseButton", "RightMouseButton", "MiddleMouseButton", "ThumbMouseButton*", "MouseScroll*", "MouseWheelAxis" -> Mouse; "" -> Unknown; anything else -> Keyboard. */
		Device DeviceOf(const std::string& KeyName);

		/** One action as bindings.json declares it. */
		struct ActionDef
		{
			std::string Id;                     // "Burst": the stable name (EDragonAction's spelling)
			std::string Label;                  // "@ui.act.burst": a DragonUI string key, or literal text
			std::string Group;                  // "flight", "camera", "verbs", "global", "menu", "dev": the Controls page sections
			uint32_t Contexts = 0;              // ContextBits
			bool bRebindable = true;
			bool bProtected = false;            // must keep at least one key per device it had (Pause, Chart, MenuAccept, MenuBack)
			bool bHold = false;                 // a held action: Settings offers Hold/Toggle for it
			std::vector<std::string> Kbm;       // keyboard and mouse keys, in order (slot 0 is the "primary" the glyphs show)
			std::vector<std::string> Pad;       // pad keys, in order
			std::vector<std::string> Shares;    // action ids this one may share a key with on purpose (no conflict)
		};

		/** A raw analog source the pawn reads directly (sticks, triggers). Not rebindable except by the southpaw swap. */
		struct AxisDef
		{
			std::string Id;                     // "MoveY"
			std::string Key;                    // "Gamepad_LeftY"
		};

		struct Table
		{
			int Format = 1;
			std::vector<ActionDef> Actions;
			std::vector<AxisDef> Axes;

			/** Index of the action with Id, -1 when none. */
			int Find(const std::string& Id) const;
			int FindAxis(const std::string& Id) const;
		};

		/**
		 * Parses bindings.json (strict JSON, DragonJson). Schema:
		 *   { "format": 1, "_note": "...",
		 *     "actions": [ { "id": "Burst", "label": "@ui.act.burst", "group": "flight",
		 *                    "contexts": ["air"], "kbm": ["F", "J", "B"], "pad": ["Gamepad_FaceButton_Bottom"],
		 *                    "rebind": true, "protected": false, "hold": true, "shares": [] } ],
		 *     "axes": [ { "id": "MoveY", "key": "Gamepad_LeftY" } ] }
		 * Unknown members are errors except "_note"; ids must be unique; every context known.
		 * False with OutError naming the first problem ("actions[3].contexts: unknown 'flight'").
		 */
		bool ParseDefaults(const std::string& JsonText, Table& Out, std::string* OutError = nullptr);

		/** The player's change to one action: the complete key lists that replace the defaults. */
		struct Override
		{
			std::string Id;
			bool bHasKbm = false;
			std::vector<std::string> Kbm;
			bool bHasPad = false;
			std::vector<std::string> Pad;
		};

		/** Saved/Input/bindings.user.json: { "format": 1, "overrides": { "Burst": { "kbm": ["G"], "pad": [...] } } } */
		struct UserFile
		{
			int Format = 1;
			std::vector<Override> Overrides;
		};

		/** Lenient: unknown members and bad entries are skipped with a line in OutWarnings (a hand-edited file must not break the game). False only when the text is not JSON at all. */
		bool ParseUser(const std::string& JsonText, UserFile& Out, std::vector<std::string>* OutWarnings = nullptr);
		/** Pretty JSON, overrides sorted by id (stable diffs). */
		std::string WriteUser(const UserFile& In);

		/**
		 * Defaults + overrides -> the live table. An override for an unknown or non-rebindable action
		 * is ignored with a warning; one that would leave a protected action without any key on a
		 * device it had by default keeps that device's defaults (warning).
		 */
		void ApplyOverrides(const Table& Defaults, const UserFile& User, Table& Out, std::vector<std::string>* OutWarnings = nullptr);
		/** What differs between Current and Defaults, per action and per device list. Diff(D, D) is empty. */
		UserFile Diff(const Table& Defaults, const Table& Current);

		struct Conflict
		{
			int A = -1;                         // action indices into the table, A < B
			int B = -1;
			std::string Key;
		};
		/** Every key bound to two actions whose contexts overlap, unless either lists the other in Shares. */
		std::vector<Conflict> FindConflicts(const Table& T);
		/** The action (index) that binding Key to Action would collide with; -1 when none. */
		int ConflictFor(const Table& T, int Action, const std::string& Key);
		/**
		 * The flight axis (index into T.Axes) whose stick or trigger Key is the digital twin of
		 * ("Gamepad_LeftTrigger" of "Gamepad_LeftTriggerAxis", "Gamepad_LeftStick_Up" of
		 * "Gamepad_LeftY"...), when Action is read in flight and its defaults do not already hold
		 * Key (Fire's R2); -1 otherwise. The pawn reads the axes raw, so such a binding would fire the
		 * action on every pull of the trigger or push of the stick: a rebind must refuse it.
		 */
		int AxisConflictFor(const Table& T, const Table& Defaults, int Action, const std::string& Key);
		/** The raw axis key a digital pad key mirrors ("Gamepad_LeftStick_Up" -> "Gamepad_LeftY"); empty when none. */
		std::string AxisTwinOf(const std::string& Key);
		/**
		 * Structural checks beyond parsing: duplicates inside one list, a key on the wrong device list
		 * (a pad key in "kbm"), protected actions with no key, "shares" naming unknown ids. Empty = clean.
		 * Conflicts are reported separately (FindConflicts).
		 */
		std::vector<std::string> Validate(const Table& T);
	}
}
