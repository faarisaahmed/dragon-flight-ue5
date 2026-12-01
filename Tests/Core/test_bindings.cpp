// DragonCore::Bindings: the input table behind FDragonActions (IMPL_M1C §2.7, §5.2, §9.5).
//
// The parity table below is the old DragonPawn.cpp GatherInput (and controller) key lists, copied
// by hand from the code before M1C. If bindings.json ever stops reproducing them, flight changes
// under the player's fingers and -Bench / AutoShot 40-44 move: these cases fail first.

#include "dtest.h"
#include "Core/DragonBindingsCore.h"

#include <algorithm>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace B = DragonCore::Bindings;

namespace
{
	std::string ReadRepoFile(const std::string& Rel, bool& bOk)
	{
		std::ifstream F(std::string(DF_REPO_ROOT "/") + Rel, std::ios::binary);
		bOk = static_cast<bool>(F);
		if (!bOk) return std::string();
		std::ostringstream S;
		S << F.rdbuf();
		return S.str();
	}

	bool LoadReal(B::Table& T)
	{
		bool bOk = false;
		const std::string Text = ReadRepoFile("Data/Input/bindings.json", bOk);
		if (!bOk)
		{
			std::printf("    Data/Input/bindings.json is missing\n");
			return false;
		}
		std::string Error;
		if (!B::ParseDefaults(Text, T, &Error))
		{
			std::printf("    bindings.json: %s\n", Error.c_str());
			return false;
		}
		return true;
	}

	enum DeviceMask : unsigned
	{
		Kb = 1,
		Mouse = 2,
		Pad = 4,
		Kbm = Kb | Mouse,
		All = Kb | Mouse | Pad
	};

	/** The keys FDragonActions reads for Action over Devices (the same filter as DragonInput.cpp). */
	std::vector<std::string> KeysFor(const B::Table& T, const std::string& Action, unsigned Devices)
	{
		std::vector<std::string> Out;
		const int i = T.Find(Action);
		if (i < 0) return Out;
		const B::ActionDef& A = T.Actions[static_cast<size_t>(i)];
		for (const std::string& K : A.Kbm)
		{
			const unsigned Bit = B::DeviceOf(K) == B::Device::Mouse ? Mouse : Kb;
			if (Devices & Bit) Out.push_back(K);
		}
		if (Devices & Pad) Out.insert(Out.end(), A.Pad.begin(), A.Pad.end());
		return Out;
	}

	std::string Join(std::vector<std::string> V)
	{
		std::sort(V.begin(), V.end());
		std::string S;
		for (const std::string& K : V) S += (S.empty() ? "" : ",") + K;
		return S;
	}

	/**
	 * One read the pawn or controller made before M1C: AnyDown/AnyPressed over a literal list, and
	 * the action + device filter that replaces it (IMPL_M1C §10 edit E2).
	 */
	struct ParityRow
	{
		const char* Where;      // what the old code was
		const char* Action;
		unsigned Devices;
		std::vector<std::string> Keys;
	};

	const std::vector<ParityRow>& ParityTable()
	{
		static const std::vector<ParityRow> Rows = {
			{ "W", "Faster", All, { "W" } },
			{ "S", "Slower", All, { "S" } },
			{ "A", "TurnLeft", All, { "A" } },
			{ "D", "TurnRight", All, { "D" } },
			{ "Vertical up / bUpPressed", "Climb", All, { "SpaceBar" } },
			{ "Vertical down", "Sink", All, { "LeftControl", "C", "K" } },
			{ "bSprint", "Sprint", All, { "LeftShift", "RightShift" } },
			{ "bBurst", "Burst", All, { "F", "J", "B", "Gamepad_FaceButton_Bottom" } },
			{ "Strafe right", "StrafeRight", All, { "X", "P", "Gamepad_FaceButton_Right" } },
			{ "Strafe left", "StrafeLeft", All, { "Z", "O", "Gamepad_FaceButton_Left" } },
			{ "KL", "KnifeLeft", All, { "Q", "L", "Gamepad_LeftShoulder" } },
			{ "KR", "KnifeRight", All, { "E", "Semicolon", "Gamepad_RightShoulder" } },
			{ "bLand", "Land", All, { "I", "R" } },
			{ "bFire", "Fire", All, { "One", "U", "LeftMouseButton", "Gamepad_RightTrigger" } },
			{ "bFirePressed", "Fire", Kbm, { "One", "U", "LeftMouseButton" } },
			{ "bFire with climb on R2", "Fire", Kbm, { "One", "U", "LeftMouseButton" } },
			{ "bAim", "Aim", All, { "RightMouseButton", "Two" } },
			// M2 playtest round 1: the pad's D-pad up/down went to Huff and the tail sweep (C32/C33 verbs had
			// no pad button at all); Recentre keeps the right-stick click, FaceCamera is keyboard-only by
			// default (rebindable; on a pad the right stick does its job).
			{ "bAlignDragon", "FaceCamera", All, { "G", "H" } },
			{ "bRecenter", "Recentre", All, { "V", "MiddleMouseButton", "Gamepad_RightThumbstick" } },
			{ "panel open: bFire", "Fire", Kb | Pad, { "One", "U", "Gamepad_RightTrigger" } },
			{ "panel open: bFirePressed", "Fire", Kb, { "One", "U" } },
			{ "panel open: bAim", "Aim", Kb, { "Two" } },
			{ "BoomDelta held +", "BoomOut", Pad, { "Gamepad_DPad_Right" } },
			{ "BoomDelta held -", "BoomIn", Pad, { "Gamepad_DPad_Left" } },
			{ "BoomDelta wheel +", "BoomOut", Kbm, { "MouseScrollDown" } },
			{ "BoomDelta wheel -", "BoomIn", Kbm, { "MouseScrollUp" } },
			{ "cruise reset", "CruiseReset", All, { "Gamepad_LeftThumbstick" } },
			// The controller's PlayerTick keys (DragonGameMode.cpp).
			{ "Esc", "Pause", Kbm, { "Escape" } },
			{ "Tab / M", "Chart", Kbm, { "Tab", "M" } },
			{ "T", "SkyTime", Kbm, { "T" } },
			{ "Slash / F1", "ControlsRef", Kbm, { "F1", "Slash" } },
			{ "F2", "DevQuality", Kbm, { "F2" } },
			{ "F3", "DevTime", Kbm, { "F3" } },
			{ "F4", "DevWeather", Kbm, { "F4" } },
			{ "F5", "DevRes", Kbm, { "F5" } },
			{ "F6", "HudCycle", Kbm, { "F6" } },
			{ "F8", "Report", Kbm, { "F8" } },
		};
		return Rows;
	}

	B::Table SmallTable()
	{
		const char* Text = R"({
			"format": 1,
			"actions": [
				{ "id": "Pause", "label": "@ui.act.pause", "group": "global", "contexts": ["global"], "kbm": ["Escape"], "pad": ["Gamepad_Special_Right"], "protected": true },
				{ "id": "Land", "label": "Land", "group": "flight", "contexts": ["air", "ground"], "kbm": ["I", "R"], "hold": true, "shares": ["Interact"] },
				{ "id": "Interact", "label": "@ui.act.interact", "group": "verbs", "contexts": ["ground"], "kbm": ["R"], "pad": ["Gamepad_FaceButton_Top"], "shares": ["Land"] },
				{ "id": "Fire", "label": "@ui.act.fire", "group": "flight", "contexts": ["air", "ground"], "kbm": ["One", "LeftMouseButton"], "pad": ["Gamepad_RightTrigger"] },
				{ "id": "Sink", "label": "@ui.act.sink", "group": "flight", "contexts": ["air"], "kbm": ["C"] },
				{ "id": "Crouch", "label": "@ui.act.crouch", "group": "verbs", "contexts": ["ground"], "kbm": ["C"] },
				{ "id": "MenuSubNext", "label": "@ui.act.menusubnext", "group": "menu", "contexts": ["menu"], "kbm": ["C"], "pad": ["Gamepad_RightTrigger"] },
				{ "id": "DevTime", "label": "@ui.act.devtime", "group": "dev", "contexts": ["dev"], "kbm": ["F3"], "rebind": false }
			],
			"axes": [ { "id": "MoveY", "key": "Gamepad_LeftY" } ]
		})";
		B::Table T;
		std::string Error;
		const bool bOk = B::ParseDefaults(Text, T, &Error);
		if (!bOk) std::printf("    SmallTable: %s\n", Error.c_str());
		return T;
	}
}

// --------------------------------------------------------------------------------------------
// The real file
// --------------------------------------------------------------------------------------------

TEST_CASE("bindings: the real Data/Input/bindings.json parses and validates clean")
{
	B::Table T;
	REQUIRE(LoadReal(T));
	CHECK_EQ(T.Actions.size(), 50u);
	CHECK_EQ(T.Axes.size(), 6u);
	const std::vector<std::string> Problems = B::Validate(T);
	for (const std::string& P : Problems) std::printf("    %s\n", P.c_str());
	CHECK(Problems.empty());
	const std::vector<B::Conflict> Conflicts = B::FindConflicts(T);
	for (const B::Conflict& C : Conflicts) std::printf("    conflict: %s / %s on %s\n", T.Actions[static_cast<size_t>(C.A)].Id.c_str(), T.Actions[static_cast<size_t>(C.B)].Id.c_str(), C.Key.c_str());
	CHECK(Conflicts.empty());

	// Every label is a string key of the input area, spelled from the id.
	for (const B::ActionDef& A : T.Actions)
	{
		std::string Lower = A.Id;
		std::transform(Lower.begin(), Lower.end(), Lower.begin(), [](char c) { return static_cast<char>(c >= 'A' && c <= 'Z' ? c - 'A' + 'a' : c); });
		CHECK_EQ_STR(A.Label, "@ui.act." + Lower);
	}
}

TEST_CASE("bindings: parity with the old GatherInput and controller key lists")
{
	B::Table T;
	REQUIRE(LoadReal(T));
	for (const ParityRow& Row : ParityTable())
	{
		REQUIRE_MSG(T.Find(Row.Action) >= 0, std::string("missing action ") + Row.Action);
		CHECK_MSG(Join(KeysFor(T, Row.Action, Row.Devices)) == Join(Row.Keys),
			std::string(Row.Where) + " (" + Row.Action + "): table " + Join(KeysFor(T, Row.Action, Row.Devices)) + ", old code " + Join(Row.Keys));
	}
	// The pad never had a key for these, and the axes are the raw sticks and triggers.
	CHECK(KeysFor(T, "Faster", Pad).empty());
	// Every hunt verb has a pad default (C32/C33 parity).
	CHECK_EQ_STR(Join(KeysFor(T, "Huff", Pad)).c_str(), "Gamepad_DPad_Up");
	CHECK_EQ_STR(Join(KeysFor(T, "TailSweep", Pad)).c_str(), "Gamepad_DPad_Down");
	CHECK_EQ_STR(Join(KeysFor(T, "Crouch", Pad)).c_str(), "Gamepad_LeftThumbstick");
	CHECK(KeysFor(T, "Land", Pad).empty());
	const char* AxisIds[] = { "MoveY", "TurnX", "LookX", "LookY", "TriggerR", "TriggerL" };
	const char* AxisKeys[] = { "Gamepad_LeftY", "Gamepad_LeftX", "Gamepad_RightX", "Gamepad_RightY", "Gamepad_RightTriggerAxis", "Gamepad_LeftTriggerAxis" };
	for (int i = 0; i < 6; ++i)
	{
		const int x = T.FindAxis(AxisIds[i]);
		REQUIRE(x >= 0);
		CHECK_EQ_STR(T.Axes[static_cast<size_t>(x)].Key, AxisKeys[i]);
	}
}

TEST_CASE("bindings: the deliberate overlaps of the real table")
{
	B::Table T;
	REQUIRE(LoadReal(T));
	// Land and Interact both use R (in the air R lands, on foot it interacts): shared on purpose.
	CHECK_EQ(B::ConflictFor(T, T.Find("Land"), "R"), -1);
	CHECK_EQ(B::ConflictFor(T, T.Find("Interact"), "R"), -1);
	// Glance and Interact share pad Y (tap / hold).
	CHECK_EQ(B::ConflictFor(T, T.Find("Glance"), "Gamepad_FaceButton_Top"), -1);
	// Sink (air) and Crouch (ground) both use C; the menu's C never meets either.
	CHECK_EQ(B::ConflictFor(T, T.Find("Sink"), "C"), -1);
	CHECK_EQ(B::ConflictFor(T, T.Find("MenuSubNext"), "C"), -1);
	// Real collisions are found: W on a knife edge would meet Faster; F1 on Pause meets ControlsRef
	// (global against global); Q in the menu meets the tab key.
	CHECK_EQ(B::ConflictFor(T, T.Find("KnifeLeft"), "W"), T.Find("Faster"));
	CHECK_EQ(B::ConflictFor(T, T.Find("Pause"), "F1"), T.Find("ControlsRef"));
	CHECK_EQ(B::ConflictFor(T, T.Find("MenuSecondary"), "Q"), T.Find("MenuTabPrev"));
	// Global meets flight: Escape for Huff would meet Pause.
	CHECK_EQ(B::ConflictFor(T, T.Find("Huff"), "Escape"), T.Find("Pause"));
	// Global meets menu: the root reads Pause, Chart and the controls reference over the menus
	// before any screen, so Enter or Up there would take the key from the menu.
	CHECK_EQ(B::ConflictFor(T, T.Find("ControlsRef"), "Enter"), T.Find("MenuAccept"));
	CHECK_EQ(B::ConflictFor(T, T.Find("Chart"), "Up"), T.Find("MenuUp"));
	CHECK_EQ(B::ConflictFor(T, T.Find("MenuTabPrev"), "Tab"), T.Find("Chart"));
	// ...except where they share on purpose: Esc is Pause and Back, pad Y is Glance and the menu's Y.
	CHECK_EQ(B::ConflictFor(T, T.Find("Pause"), "Escape"), -1);
	CHECK_EQ(B::ConflictFor(T, T.Find("Glance"), "Gamepad_FaceButton_Top"), -1);
}

TEST_CASE("bindings: the raw flight axes are not rebind targets")
{
	B::Table T;
	REQUIRE(LoadReal(T));
	CHECK_EQ_STR(B::AxisTwinOf("Gamepad_LeftTrigger"), "Gamepad_LeftTriggerAxis");
	CHECK_EQ_STR(B::AxisTwinOf("Gamepad_RightStick_Left"), "Gamepad_RightX");
	CHECK_EQ_STR(B::AxisTwinOf("Gamepad_LeftStick_Down"), "Gamepad_LeftY");
	CHECK(B::AxisTwinOf("Gamepad_LeftThumbstick").empty());
	CHECK(B::AxisTwinOf("Gamepad_FaceButton_Top").empty());
	// Chart on L2 would open the chart on every pull of the sink trigger; Burst on the left stick
	// on every push forward.
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("Chart"), "Gamepad_LeftTrigger"), T.FindAxis("TriggerL"));
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("Burst"), "Gamepad_LeftStick_Up"), T.FindAxis("MoveY"));
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("Glance"), "Gamepad_RightStick_Right"), T.FindAxis("LookX"));
	// Fire on R2 is how the game ships; the menus never read the axes; buttons are not axes.
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("Fire"), "Gamepad_RightTrigger"), -1);
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("MenuSubPrev"), "Gamepad_LeftTrigger"), -1);
	CHECK_EQ(B::AxisConflictFor(T, T, T.Find("Chart"), "Gamepad_FaceButton_Left"), -1);
}

// --------------------------------------------------------------------------------------------
// Parsing
// --------------------------------------------------------------------------------------------

TEST_CASE("bindings: strict parse rejects what a typo would produce")
{
	const auto Err = [](const char* Text)
	{
		B::Table T;
		std::string E;
		const bool bOk = B::ParseDefaults(Text, T, &E);
		return bOk ? std::string("OK") : E;
	};
	CHECK_EQ_STR(Err(R"({"format": 1, "actions": []})"), "OK");
	CHECK(Err(R"({"format": 2, "actions": []})").find("format") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [], "extra": 1})").find("unknown member 'extra'") != std::string::npos);
	CHECK(Err(R"({"format": 1, "_note": "fine", "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": ["flight"] } ]})") == "actions[0].contexts: unknown 'flight'");
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "wings", "contexts": ["air"] } ]})").find("group") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": ["air"] }, { "id": "A", "label": "y", "group": "flight", "contexts": ["air"] } ]})").find("twice") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": ["air"], "kbm": "W" } ]})").find("kbm") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": ["air"], "hold": 1 } ]})").find("hold") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": ["air"], "colour": 1 } ]})").find("colour") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [ { "id": "A", "label": "x", "group": "flight", "contexts": [] } ]})").find("contexts") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [], "axes": [ { "id": "MoveY" } ]})").find("axes[0].key") != std::string::npos);
	CHECK(Err(R"({"format": 1, "actions": [],})") != "OK");   // trailing comma: strict JSON
	CHECK(Err("") != "OK");

	B::Table T = SmallTable();
	REQUIRE(T.Actions.size() == 8u);
	const B::ActionDef& Land = T.Actions[static_cast<size_t>(T.Find("Land"))];
	CHECK(Land.bHold);
	CHECK(Land.bRebindable);
	CHECK(!Land.bProtected);
	CHECK_EQ(Land.Contexts, static_cast<uint32_t>(B::CtxAir | B::CtxGround));
	CHECK(Land.Pad.empty());
	CHECK_EQ_STR(Land.Label, "Land");
	CHECK(T.Actions[static_cast<size_t>(T.Find("Pause"))].bProtected);
	CHECK(!T.Actions[static_cast<size_t>(T.Find("DevTime"))].bRebindable);
	CHECK_EQ(T.Find("Nope"), -1);
	CHECK_EQ(T.FindAxis("MoveY"), 0);
}

TEST_CASE("bindings: contexts and devices")
{
	CHECK_EQ(B::ContextFromName("air"), static_cast<uint32_t>(B::CtxAir));
	CHECK_EQ(B::ContextFromName("dev"), static_cast<uint32_t>(B::CtxDev));
	CHECK_EQ(B::ContextFromName("Air"), 0u);
	CHECK(B::ContextsOverlap(B::CtxGlobal, B::CtxAir));
	CHECK(B::ContextsOverlap(B::CtxGround, B::CtxGlobal));
	CHECK(B::ContextsOverlap(B::CtxDev, B::CtxGlobal));
	CHECK(B::ContextsOverlap(B::CtxMenu, B::CtxMenu));
	CHECK(!B::ContextsOverlap(B::CtxAir, B::CtxGround));
	// The root reads global (and dev) keys over the menus before any screen does.
	CHECK(B::ContextsOverlap(B::CtxMenu, B::CtxGlobal));
	CHECK(B::ContextsOverlap(B::CtxMenu, B::CtxDev));
	CHECK(!B::ContextsOverlap(B::CtxMenu, B::CtxAir | B::CtxGround));
	CHECK(!B::ContextsOverlap(0, B::CtxAir));

	CHECK(B::DeviceOf("Gamepad_FaceButton_Bottom") == B::Device::Pad);
	CHECK(B::DeviceOf("Gamepad_LeftTriggerAxis") == B::Device::Pad);
	CHECK(B::DeviceOf("LeftMouseButton") == B::Device::Mouse);
	CHECK(B::DeviceOf("MiddleMouseButton") == B::Device::Mouse);
	CHECK(B::DeviceOf("ThumbMouseButton2") == B::Device::Mouse);
	CHECK(B::DeviceOf("MouseScrollDown") == B::Device::Mouse);
	CHECK(B::DeviceOf("MouseWheelAxis") == B::Device::Mouse);
	CHECK(B::DeviceOf("SpaceBar") == B::Device::Keyboard);
	CHECK(B::DeviceOf("M") == B::Device::Keyboard);
	CHECK(B::DeviceOf("LeftShift") == B::Device::Keyboard);
	CHECK(B::DeviceOf("") == B::Device::Unknown);
}

// --------------------------------------------------------------------------------------------
// Overrides
// --------------------------------------------------------------------------------------------

TEST_CASE("bindings: override, diff, write and read back")
{
	B::Table D;
	REQUIRE(LoadReal(D));
	CHECK(B::Diff(D, D).Overrides.empty());

	B::Table Live = D;
	Live.Actions[static_cast<size_t>(Live.Find("Burst"))].Kbm = { "G" };
	Live.Actions[static_cast<size_t>(Live.Find("Aim"))].Pad = { "Gamepad_LeftTrigger" };
	const B::UserFile U = B::Diff(D, Live);
	REQUIRE(U.Overrides.size() == 2u);

	const std::string Text = B::WriteUser(U);
	// Sorted by id: Aim before Burst whatever order they were changed in.
	CHECK(Text.find("\"Aim\"") < Text.find("\"Burst\""));
	// Only the device list that changed is written (Burst's pad stays the default).
	CHECK(Text.find("Gamepad_FaceButton_Bottom") == std::string::npos);

	B::UserFile Back;
	std::vector<std::string> Warnings;
	REQUIRE(B::ParseUser(Text, Back, &Warnings));
	CHECK(Warnings.empty());
	B::Table Again;
	B::ApplyOverrides(D, Back, Again, &Warnings);
	CHECK(Warnings.empty());
	CHECK(B::Diff(Live, Again).Overrides.empty());
	CHECK(B::Diff(Again, Live).Overrides.empty());
	const B::ActionDef& Burst = Again.Actions[static_cast<size_t>(Again.Find("Burst"))];
	REQUIRE(Burst.Kbm.size() == 1u);
	CHECK_EQ_STR(Burst.Kbm[0], "G");
	REQUIRE(Burst.Pad.size() == 1u);
	CHECK_EQ_STR(Burst.Pad[0], "Gamepad_FaceButton_Bottom");

	// Writing the same thing twice gives the same bytes (stable diffs of the user file).
	CHECK_EQ_STR(B::WriteUser(B::Diff(D, Again)), Text);
	// An empty diff still writes a valid file that reads back as no overrides.
	B::UserFile Empty;
	REQUIRE(B::ParseUser(B::WriteUser(B::Diff(D, D)), Empty, nullptr));
	CHECK(Empty.Overrides.empty());
}

TEST_CASE("bindings: a hand-edited user file is read leniently")
{
	B::UserFile U;
	std::vector<std::string> W;
	CHECK(!B::ParseUser("{ not json", U, &W));
	CHECK(!W.empty());

	W.clear();
	REQUIRE(B::ParseUser(R"({ "format": 1, "colour": "red", "overrides": {
		"Burst": { "kbm": ["G", 3, ""], "pad": "nope", "extra": true },
		"Land": 5,
		"Fire": {},
		"Aim": { "pad": [] }
	} })", U, &W));
	CHECK(W.size() >= 6u);   // colour, 3, "", pad not an array, extra, Land, Fire
	REQUIRE(U.Overrides.size() == 2u);
	CHECK_EQ_STR(U.Overrides[0].Id, "Burst");
	CHECK(U.Overrides[0].bHasKbm);
	CHECK(!U.Overrides[0].bHasPad);
	REQUIRE(U.Overrides[0].Kbm.size() == 1u);
	CHECK_EQ_STR(U.Overrides[0].Kbm[0], "G");
	CHECK_EQ_STR(U.Overrides[1].Id, "Aim");
	CHECK(U.Overrides[1].bHasPad);
	CHECK(U.Overrides[1].Pad.empty());   // an explicit "no pad button" is a real choice

	W.clear();
	REQUIRE(B::ParseUser("[1, 2]", U, &W));
	CHECK(U.Overrides.empty());
	CHECK(W.size() == 1u);
}

TEST_CASE("bindings: ApplyOverrides refuses what would break the table")
{
	const B::Table D = SmallTable();
	REQUIRE(!D.Actions.empty());
	B::UserFile U;
	B::Override O;

	O = B::Override(); O.Id = "Nope"; O.bHasKbm = true; O.Kbm = { "G" }; U.Overrides.push_back(O);
	O = B::Override(); O.Id = "DevTime"; O.bHasKbm = true; O.Kbm = { "G" }; U.Overrides.push_back(O);
	// Protected: clearing every keyboard key keeps the default; the pad list may change.
	O = B::Override(); O.Id = "Pause"; O.bHasKbm = true; O.bHasPad = true; O.Pad = { "Gamepad_Special_Left" }; U.Overrides.push_back(O);
	// Wrong device and duplicates are dropped, the rest kept.
	O = B::Override(); O.Id = "Fire"; O.bHasKbm = true; O.Kbm = { "Gamepad_FaceButton_Bottom", "U", "U", "LeftMouseButton" }; U.Overrides.push_back(O);
	// A pad list emptied on purpose stays empty (not protected).
	O = B::Override(); O.Id = "Interact"; O.bHasPad = true; U.Overrides.push_back(O);

	B::Table Out;
	std::vector<std::string> W;
	B::ApplyOverrides(D, U, Out, &W);
	CHECK(W.size() >= 5u);   // unknown, not rebindable, protected, wrong device, duplicate

	const B::ActionDef& Pause = Out.Actions[static_cast<size_t>(Out.Find("Pause"))];
	REQUIRE(Pause.Kbm.size() == 1u);
	CHECK_EQ_STR(Pause.Kbm[0], "Escape");
	REQUIRE(Pause.Pad.size() == 1u);
	CHECK_EQ_STR(Pause.Pad[0], "Gamepad_Special_Left");

	const B::ActionDef& DevTime = Out.Actions[static_cast<size_t>(Out.Find("DevTime"))];
	REQUIRE(DevTime.Kbm.size() == 1u);
	CHECK_EQ_STR(DevTime.Kbm[0], "F3");

	const B::ActionDef& Fire = Out.Actions[static_cast<size_t>(Out.Find("Fire"))];
	REQUIRE(Fire.Kbm.size() == 2u);
	CHECK_EQ_STR(Fire.Kbm[0], "U");
	CHECK_EQ_STR(Fire.Kbm[1], "LeftMouseButton");
	CHECK_EQ(Fire.Pad.size(), 1u);

	CHECK(Out.Actions[static_cast<size_t>(Out.Find("Interact"))].Pad.empty());
	CHECK_EQ(Out.Actions.size(), D.Actions.size());
}

// --------------------------------------------------------------------------------------------
// Conflicts and validation
// --------------------------------------------------------------------------------------------

TEST_CASE("bindings: conflicts honour contexts and shares both ways")
{
	B::Table T = SmallTable();
	REQUIRE(!T.Actions.empty());
	CHECK(B::FindConflicts(T).empty());

	// Shares listed only on one side still count from the other.
	T.Actions[static_cast<size_t>(T.Find("Interact"))].Shares.clear();
	CHECK(B::FindConflicts(T).empty());
	CHECK_EQ(B::ConflictFor(T, T.Find("Interact"), "I"), -1);

	// An injected clash: R on Fire meets Land (air|ground) and Interact (ground).
	T.Actions[static_cast<size_t>(T.Find("Fire"))].Kbm.push_back("R");
	const std::vector<B::Conflict> C = B::FindConflicts(T);
	REQUIRE(C.size() == 2u);
	for (const B::Conflict& X : C)
	{
		CHECK(X.A < X.B);
		CHECK_EQ_STR(X.Key, "R");
	}
	CHECK_EQ(B::ConflictFor(T, T.Find("Pause"), "R"), T.Find("Land"));   // global meets air|ground

	// A pad clash across contexts that never meet is none: RT fires in flight, pages the menu.
	CHECK_EQ(B::ConflictFor(T, T.Find("MenuSubNext"), "Gamepad_RightTrigger"), -1);
	// Dev keys are play-time keys.
	CHECK_EQ(B::ConflictFor(T, T.Find("Fire"), "F3"), T.Find("DevTime"));
	// Out of range and empty keys are no conflict.
	CHECK_EQ(B::ConflictFor(T, -1, "R"), -1);
	CHECK_EQ(B::ConflictFor(T, 99, "R"), -1);
	CHECK_EQ(B::ConflictFor(T, T.Find("Fire"), ""), -1);
}

TEST_CASE("bindings: Validate catches structural mistakes")
{
	B::Table T = SmallTable();
	REQUIRE(!T.Actions.empty());
	CHECK(B::Validate(T).empty());

	B::ActionDef& Fire = T.Actions[static_cast<size_t>(T.Find("Fire"))];
	Fire.Kbm.push_back("One");                          // twice in one list
	Fire.Kbm.push_back("Gamepad_FaceButton_Left");      // pad key in kbm
	Fire.Pad.push_back("Q");                            // keyboard key in pad
	Fire.Shares.push_back("Ghost");                     // unknown share
	B::ActionDef& Pause = T.Actions[static_cast<size_t>(T.Find("Pause"))];
	Pause.Kbm.clear();
	Pause.Pad.clear();                                  // protected with nothing
	T.Axes.push_back(B::AxisDef{ "LookX", "MouseX" });  // a mouse axis is not a pad axis

	const std::vector<std::string> P = B::Validate(T);
	if (P.size() != 6u)
	{
		for (const std::string& Line : P) std::printf("    %s\n", Line.c_str());
	}
	CHECK_EQ(P.size(), 6u);
}
