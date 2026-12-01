#include "UI/DragonInput.h"
#include "Core/DragonBindingsCore.h"
#include "DragonCoreBridge.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonUISettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/Paths.h"

#include <algorithm>
#include <cstddef>
#include <string>
#include <vector>

// FDragonActions (IMPL_M1C §2.7, §5). The pawn and the controller ask Down/Pressed per action; each
// is the same PlayerController call the pawn made before (IsInputKeyDown / WasInputKeyJustPressed)
// over the same key list, so flight cannot change (the parity rule; DragonFlight.UI.InputParity).
// Parsing, overrides, diffs and conflicts are DragonCore::Bindings (UE-free, Tests/Core).

namespace
{
	namespace DFB = DragonCore::Bindings;

	/** bindings.json's "id" of each EDragonAction, in enum order. */
	const TCHAR* const ActionIds[] = {
		TEXT("Faster"), TEXT("Slower"), TEXT("TurnLeft"), TEXT("TurnRight"), TEXT("Climb"), TEXT("Sink"), TEXT("Sprint"),
		TEXT("Burst"), TEXT("StrafeLeft"), TEXT("StrafeRight"), TEXT("KnifeLeft"), TEXT("KnifeRight"), TEXT("Land"), TEXT("Fire"),
		TEXT("Aim"), TEXT("FaceCamera"), TEXT("Recentre"), TEXT("BoomIn"), TEXT("BoomOut"), TEXT("CruiseReset"),
		TEXT("Interact"), TEXT("Crouch"), TEXT("Huff"), TEXT("TailSweep"), TEXT("Sense"), TEXT("Glance"),
		TEXT("Pause"), TEXT("Chart"), TEXT("Saga"), TEXT("SkyTime"), TEXT("ControlsRef"), TEXT("Photo"), TEXT("HudCycle"), TEXT("Report"),
		TEXT("DevQuality"), TEXT("DevTime"), TEXT("DevWeather"), TEXT("DevRes"),
		TEXT("MenuAccept"), TEXT("MenuBack"), TEXT("MenuTabPrev"), TEXT("MenuTabNext"), TEXT("MenuSubPrev"), TEXT("MenuSubNext"),
		TEXT("MenuSecondary"), TEXT("MenuTertiary"), TEXT("MenuUp"), TEXT("MenuDown"), TEXT("MenuLeft"), TEXT("MenuRight"),
	};
	static_assert(UE_ARRAY_COUNT(ActionIds) == (int32)EDragonAction::Count, "ActionIds must list every EDragonAction in order");

	const char* const AxisIds[] = { "MoveY", "TurnX", "LookX", "LookY", "TriggerR", "TriggerL" };
	static_assert(UE_ARRAY_COUNT(AxisIds) == (int32)EDragonAxis::Count, "AxisIds must list every EDragonAxis in order");

	constexpr int32 NumActions = (int32)EDragonAction::Count;

	// The compiled copy of Data/Input/bindings.json, used when the file is missing or broken so
	// flight never loses its keys. Keep it identical to the file:
	//   python3 -I Tools/Input/validate_bindings.py --write-builtin   (rewrites this block)
	//   python3 -I Tools/Input/validate_bindings.py --check-builtin   (fails when they differ)
	// (Under 16 KB on purpose: MSVC's limit for one string literal.)
	// BEGIN BUILTIN BINDINGS
	const char* const BuiltInBindingsJson = R"DFJSON(
{
  "format": 1,
  "_note": "Default controls (IMPL_M1C 5.2, ROADMAP C23/C33): the single source for the game (FDragonActions), the Controls page and Tools/Input/validate_bindings.py. Keys are UE FKey names. The flight keys must equal the old DragonPawn GatherInput lists (parity: test_bindings, DragonFlight.UI.InputParity). DragonInput.cpp compiles a copy of this file: after any edit run python3 -I Tools/Input/validate_bindings.py --write-builtin. Player changes live in Saved/Input/bindings.user.json.",
  "actions": [
    { "id": "Faster", "label": "@ui.act.faster", "group": "flight", "contexts": ["air", "ground"], "kbm": ["W"], "pad": [] },
    { "id": "Slower", "label": "@ui.act.slower", "group": "flight", "contexts": ["air", "ground"], "kbm": ["S"], "pad": [] },
    { "id": "TurnLeft", "label": "@ui.act.turnleft", "group": "flight", "contexts": ["air", "ground"], "kbm": ["A"], "pad": [] },
    { "id": "TurnRight", "label": "@ui.act.turnright", "group": "flight", "contexts": ["air", "ground"], "kbm": ["D"], "pad": [] },
    { "id": "Climb", "label": "@ui.act.climb", "group": "flight", "contexts": ["air", "ground"], "kbm": ["SpaceBar"], "pad": [], "hold": true },
    { "id": "Sink", "label": "@ui.act.sink", "group": "flight", "contexts": ["air"], "kbm": ["LeftControl", "C", "K"], "pad": [], "hold": true },
    { "id": "Sprint", "label": "@ui.act.sprint", "group": "flight", "contexts": ["air", "ground"], "kbm": ["LeftShift", "RightShift"], "pad": [], "hold": true },
    { "id": "Burst", "label": "@ui.act.burst", "group": "flight", "contexts": ["air", "ground"], "kbm": ["F", "J", "B"], "pad": ["Gamepad_FaceButton_Bottom"], "hold": true },
    { "id": "StrafeLeft", "label": "@ui.act.strafeleft", "group": "flight", "contexts": ["air", "ground"], "kbm": ["Z", "O"], "pad": ["Gamepad_FaceButton_Left"] },
    { "id": "StrafeRight", "label": "@ui.act.straferight", "group": "flight", "contexts": ["air", "ground"], "kbm": ["X", "P"], "pad": ["Gamepad_FaceButton_Right"] },
    { "id": "KnifeLeft", "label": "@ui.act.knifeleft", "group": "flight", "contexts": ["air", "ground"], "kbm": ["Q", "L"], "pad": ["Gamepad_LeftShoulder"] },
    { "id": "KnifeRight", "label": "@ui.act.kniferight", "group": "flight", "contexts": ["air", "ground"], "kbm": ["E", "Semicolon"], "pad": ["Gamepad_RightShoulder"] },
    { "id": "Land", "label": "@ui.act.land", "group": "flight", "contexts": ["air", "ground"], "kbm": ["I", "R"], "pad": [], "hold": true, "shares": ["Interact"] },
    { "id": "Fire", "label": "@ui.act.fire", "group": "flight", "contexts": ["air", "ground"], "kbm": ["One", "U", "LeftMouseButton"], "pad": ["Gamepad_RightTrigger"] },
    { "id": "Aim", "label": "@ui.act.aim", "group": "camera", "contexts": ["air", "ground"], "kbm": ["RightMouseButton", "Two"], "pad": [], "hold": true },
    { "id": "FaceCamera", "label": "@ui.act.facecamera", "group": "camera", "contexts": ["air", "ground"], "kbm": ["G", "H"], "pad": ["Gamepad_DPad_Up"] },
    { "id": "Recentre", "label": "@ui.act.recentre", "group": "camera", "contexts": ["air", "ground"], "kbm": ["V", "MiddleMouseButton"], "pad": ["Gamepad_DPad_Down", "Gamepad_RightThumbstick"] },
    { "id": "BoomIn", "label": "@ui.act.boomin", "group": "camera", "contexts": ["air", "ground"], "kbm": ["MouseScrollUp"], "pad": ["Gamepad_DPad_Left"] },
    { "id": "BoomOut", "label": "@ui.act.boomout", "group": "camera", "contexts": ["air", "ground"], "kbm": ["MouseScrollDown"], "pad": ["Gamepad_DPad_Right"] },
    { "id": "CruiseReset", "label": "@ui.act.cruisereset", "group": "flight", "contexts": ["air"], "kbm": [], "pad": ["Gamepad_LeftThumbstick"] },
    { "id": "Interact", "label": "@ui.act.interact", "group": "verbs", "contexts": ["ground"], "kbm": ["R"], "pad": ["Gamepad_FaceButton_Top"], "hold": true, "shares": ["Land", "Glance"] },
    { "id": "Crouch", "label": "@ui.act.crouch", "group": "verbs", "contexts": ["ground"], "kbm": ["C"], "pad": [], "hold": true },
    { "id": "Huff", "label": "@ui.act.huff", "group": "verbs", "contexts": ["air", "ground"], "kbm": ["Three"], "pad": [] },
    { "id": "TailSweep", "label": "@ui.act.tailsweep", "group": "verbs", "contexts": ["ground"], "kbm": ["Four"], "pad": [] },
    { "id": "Sense", "label": "@ui.act.sense", "group": "verbs", "contexts": ["air", "ground"], "kbm": ["Y"], "pad": [], "hold": true },
    { "id": "Glance", "label": "@ui.act.glance", "group": "global", "contexts": ["global"], "kbm": ["LeftAlt"], "pad": ["Gamepad_FaceButton_Top"], "shares": ["Interact", "MenuTertiary"] },
    { "id": "Pause", "label": "@ui.act.pause", "group": "global", "contexts": ["global"], "kbm": ["Escape"], "pad": ["Gamepad_Special_Right"], "protected": true, "shares": ["MenuBack"] },
    { "id": "Chart", "label": "@ui.act.chart", "group": "global", "contexts": ["global"], "kbm": ["Tab", "M"], "pad": ["Gamepad_Special_Left"], "protected": true },
    { "id": "Saga", "label": "@ui.act.saga", "group": "global", "contexts": ["global"], "kbm": ["N"], "pad": [] },
    { "id": "SkyTime", "label": "@ui.act.skytime", "group": "global", "contexts": ["global"], "kbm": ["T"], "pad": [] },
    { "id": "ControlsRef", "label": "@ui.act.controlsref", "group": "global", "contexts": ["global"], "kbm": ["F1", "Slash"], "pad": [] },
    { "id": "Photo", "label": "@ui.act.photo", "group": "global", "contexts": ["global"], "kbm": ["F7"], "pad": [] },
    { "id": "HudCycle", "label": "@ui.act.hudcycle", "group": "global", "contexts": ["global"], "kbm": ["F6"], "pad": [] },
    { "id": "Report", "label": "@ui.act.report", "group": "global", "contexts": ["global"], "kbm": ["F8"], "pad": [] },
    { "id": "DevQuality", "label": "@ui.act.devquality", "group": "dev", "contexts": ["dev"], "kbm": ["F2"], "pad": [], "rebind": false },
    { "id": "DevTime", "label": "@ui.act.devtime", "group": "dev", "contexts": ["dev"], "kbm": ["F3"], "pad": [], "rebind": false },
    { "id": "DevWeather", "label": "@ui.act.devweather", "group": "dev", "contexts": ["dev"], "kbm": ["F4"], "pad": [], "rebind": false },
    { "id": "DevRes", "label": "@ui.act.devres", "group": "dev", "contexts": ["dev"], "kbm": ["F5"], "pad": [], "rebind": false },
    { "id": "MenuAccept", "label": "@ui.act.menuaccept", "group": "menu", "contexts": ["menu"], "kbm": ["Enter", "SpaceBar"], "pad": ["Gamepad_FaceButton_Bottom"], "rebind": false, "protected": true },
    { "id": "MenuBack", "label": "@ui.act.menuback", "group": "menu", "contexts": ["menu"], "kbm": ["Escape", "BackSpace"], "pad": ["Gamepad_FaceButton_Right"], "rebind": false, "protected": true },
    { "id": "MenuTabPrev", "label": "@ui.act.menutabprev", "group": "menu", "contexts": ["menu"], "kbm": ["Q"], "pad": ["Gamepad_LeftShoulder"] },
    { "id": "MenuTabNext", "label": "@ui.act.menutabnext", "group": "menu", "contexts": ["menu"], "kbm": ["E"], "pad": ["Gamepad_RightShoulder"] },
    { "id": "MenuSubPrev", "label": "@ui.act.menusubprev", "group": "menu", "contexts": ["menu"], "kbm": ["Z"], "pad": ["Gamepad_LeftTrigger"] },
    { "id": "MenuSubNext", "label": "@ui.act.menusubnext", "group": "menu", "contexts": ["menu"], "kbm": ["C"], "pad": ["Gamepad_RightTrigger"] },
    { "id": "MenuSecondary", "label": "@ui.act.menusecondary", "group": "menu", "contexts": ["menu"], "kbm": ["X"], "pad": ["Gamepad_FaceButton_Left"] },
    { "id": "MenuTertiary", "label": "@ui.act.menutertiary", "group": "menu", "contexts": ["menu"], "kbm": ["F"], "pad": ["Gamepad_FaceButton_Top"] },
    { "id": "MenuUp", "label": "@ui.act.menuup", "group": "menu", "contexts": ["menu"], "kbm": ["W", "Up"], "pad": ["Gamepad_DPad_Up"], "rebind": false },
    { "id": "MenuDown", "label": "@ui.act.menudown", "group": "menu", "contexts": ["menu"], "kbm": ["S", "Down"], "pad": ["Gamepad_DPad_Down"], "rebind": false },
    { "id": "MenuLeft", "label": "@ui.act.menuleft", "group": "menu", "contexts": ["menu"], "kbm": ["A", "Left"], "pad": ["Gamepad_DPad_Left"], "rebind": false },
    { "id": "MenuRight", "label": "@ui.act.menuright", "group": "menu", "contexts": ["menu"], "kbm": ["D", "Right"], "pad": ["Gamepad_DPad_Right"], "rebind": false }
  ],
  "axes": [
    { "id": "MoveY", "key": "Gamepad_LeftY" },
    { "id": "TurnX", "key": "Gamepad_LeftX" },
    { "id": "LookX", "key": "Gamepad_RightX" },
    { "id": "LookY", "key": "Gamepad_RightY" },
    { "id": "TriggerR", "key": "Gamepad_RightTriggerAxis" },
    { "id": "TriggerL", "key": "Gamepad_LeftTriggerAxis" }
  ]
}
)DFJSON";
	// END BUILTIN BINDINGS

	std::string ToStdKey(const FKey& Key)
	{
		return DragonBridge::ToStd(Key.GetFName());
	}

	bool IsPadSlot(EDragonBindSlot Slot)
	{
		return Slot == EDragonBindSlot::Pad0 || Slot == EDragonBindSlot::Pad1;
	}

	int32 SlotIndex(EDragonBindSlot Slot)
	{
		switch (Slot)
		{
		case EDragonBindSlot::Kbm0: return 0;
		case EDragonBindSlot::Kbm1: return 1;
		case EDragonBindSlot::Kbm2: return 2;
		case EDragonBindSlot::Pad0: return 0;
		case EDragonBindSlot::Pad1: return 1;
		}
		return 0;
	}

	/**
	 * Puts a parsed table into EDragonAction / EDragonAxis order, so an action's index is its enum
	 * value everywhere (Live, Bindings, Infos). An action the enum lacks is dropped (logged); one the
	 * file lacks makes the file unusable (the built-in table takes over).
	 */
	bool OrderTable(const DFB::Table& In, DFB::Table& Out, FString& OutError)
	{
		Out = DFB::Table();
		Out.Format = In.Format;
		for (int32 i = 0; i < NumActions; ++i)
		{
			const int Index = In.Find(DragonBridge::ToStd(FString(ActionIds[i])));
			if (Index < 0)
			{
				OutError = FString::Printf(TEXT("no action '%s'"), ActionIds[i]);
				return false;
			}
			Out.Actions.push_back(In.Actions[(size_t)Index]);
		}
		for (const DFB::ActionDef& A : In.Actions)
		{
			if (Out.Find(A.Id) < 0) UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: action '%s' is not an EDragonAction (ignored)"), *DragonBridge::ToF(A.Id));
		}
		for (const char* AxisId : AxisIds)
		{
			const int Index = In.FindAxis(AxisId);
			if (Index < 0)
			{
				OutError = FString::Printf(TEXT("no axis '%s'"), *DragonBridge::ToF(AxisId));
				return false;
			}
			Out.Axes.push_back(In.Axes[(size_t)Index]);
		}
		return true;
	}

	/**
	 * Drops key names the engine does not know (a typo in bindings.json or the user file), so a
	 * slot index in the Core table is the same index in the FKey arrays.
	 */
	void DropUnknownKeys(DFB::Table& T, const TCHAR* What)
	{
		const auto Clean = [What](const std::string& Id, std::vector<std::string>& List)
		{
			List.erase(std::remove_if(List.begin(), List.end(), [What, &Id](const std::string& Name)
			{
				if (FKey(FName(*DragonBridge::ToF(Name))).IsValid()) return false;
				UE_LOG(LogDragon, Warning, TEXT("[UI] bindings (%s): %s: unknown key '%s' (dropped)"), What, *DragonBridge::ToF(Id), *DragonBridge::ToF(Name));
				return true;
			}), List.end());
		};
		for (DFB::ActionDef& A : T.Actions)
		{
			Clean(A.Id, A.Kbm);
			Clean(A.Id, A.Pad);
		}
	}

	/**
	 * The same drop on the player's overrides, BEFORE ApplyOverrides: its protected rule ("never
	 * loses the last key of a device") must see the list as it will be, or a typo ("Escpae") would
	 * pass the rule as a key and leave Pause with no keyboard key once dropped.
	 */
	void DropUnknownUserKeys(DFB::UserFile& U)
	{
		const auto Clean = [](const std::string& Id, std::vector<std::string>& List)
		{
			List.erase(std::remove_if(List.begin(), List.end(), [&Id](const std::string& Name)
			{
				if (FKey(FName(*DragonBridge::ToF(Name))).IsValid()) return false;
				UE_LOG(LogDragon, Warning, TEXT("[UI] bindings (user): %s: unknown key '%s' (dropped)"), *DragonBridge::ToF(Id), *DragonBridge::ToF(Name));
				return true;
			}), List.end());
		};
		for (DFB::Override& O : U.Overrides)
		{
			if (O.bHasKbm) Clean(O.Id, O.Kbm);
			if (O.bHasPad) Clean(O.Id, O.Pad);
		}
	}

	void FillBinding(const DFB::ActionDef& A, FDragonBinding& Out, uint32* OutMouseBits)
	{
		Out.Kbm.Reset();
		Out.Pad.Reset();
		uint32 MouseBits = 0;
		for (const std::string& Name : A.Kbm)
		{
			// Bit i marks a mouse key; a 33rd keyboard key (only a hand-edited file could have one)
			// is treated as keyboard, which only matters for the pawn's mouse filters.
			if (DFB::DeviceOf(Name) == DFB::Device::Mouse && Out.Kbm.Num() < 32) MouseBits |= 1u << Out.Kbm.Num();
			Out.Kbm.Add(FKey(FName(*DragonBridge::ToF(Name))));
		}
		for (const std::string& Name : A.Pad) Out.Pad.Add(FKey(FName(*DragonBridge::ToF(Name))));
		if (OutMouseBits) *OutMouseBits = MouseBits;
	}
}

// ---------------------------------------------------------------------------------------------
// Loading
// ---------------------------------------------------------------------------------------------

FDragonActions& FDragonActions::Get()
{
	static FDragonActions Instance;
	if (!Instance.bLoaded) Instance.Load();
	return Instance;
}

FString FDragonActions::DefaultsPath()
{
	// Data/Input is what people edit during development (as Data/Story); a packaged game has only
	// the staged copy under Content/InputData (IMPL_M1C §2.7, edits B and G).
	const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Input/bindings.json"));
	if (FPaths::FileExists(Dev)) return Dev;
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("InputData/bindings.json"));
}

FString FDragonActions::UserPath()
{
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Input/bindings.user.json"));
}

void FDragonActions::LoadBuiltIn()
{
	bBuiltIn = true;
	bTableBroken = false;
	DFB::Table Parsed;
	std::string Error;
	FString OrderError;
	if (DFB::ParseDefaults(BuiltInBindingsJson, Parsed, &Error) && OrderTable(Parsed, DefaultsTable, OrderError)) return;

	// Cannot happen while validate_bindings.py --check-builtin passes; still never index past the end.
	UE_LOG(LogDragon, Error, TEXT("[UI] bindings: the built-in table is broken (%s%s): no keys are bound"), *DragonBridge::ToF(Error), *OrderError);
	bTableBroken = true;
	DefaultsTable = DFB::Table();
	for (int32 i = 0; i < NumActions; ++i)
	{
		DFB::ActionDef A;
		A.Id = DragonBridge::ToStd(FString(ActionIds[i]));
		A.Label = A.Id;
		A.Group = "flight";
		A.Contexts = DFB::CtxAir | DFB::CtxGround;
		DefaultsTable.Actions.push_back(A);
	}
	for (const char* AxisId : AxisIds) DefaultsTable.Axes.push_back(DFB::AxisDef{ AxisId, std::string() });
}

bool FDragonActions::Load()
{
	// Defaults: the file, else the compiled copy.
	bBuiltIn = false;
	bTableBroken = false;
	const FString Path = DefaultsPath();
	std::string Text;
	std::string ParseError;
	FString Problem;
	DFB::Table Parsed;
	if (!DragonBridge::ReadFileUtf8(Path, Text)) Problem = TEXT("cannot be read");
	else if (!DFB::ParseDefaults(Text, Parsed, &ParseError)) Problem = DragonBridge::ToF(ParseError);
	else OrderTable(Parsed, DefaultsTable, Problem);   // sets Problem when an action or axis is missing
	if (!Problem.IsEmpty())
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: %s: %s; using the built-in table"), *Path, *Problem);
		LoadBuiltIn();
	}
	DropUnknownKeys(DefaultsTable, TEXT("defaults"));
	for (const std::string& P : DFB::Validate(DefaultsTable)) UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: %s"), *DragonBridge::ToF(P));
	for (const DFB::Conflict& C : DFB::FindConflicts(DefaultsTable))
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: default conflict %s / %s on %s"), *DragonBridge::ToF(DefaultsTable.Actions[(size_t)C.A].Id),
			*DragonBridge::ToF(DefaultsTable.Actions[(size_t)C.B].Id), *DragonBridge::ToF(C.Key));
	}

	// The player's changes (a bad file or entry costs only that entry: ParseUser is lenient).
	DFB::UserFile User;
	std::vector<std::string> Warnings;
	std::string UserText;
	const FString UPath = UserPath();
	if (IFileManager::Get().FileExists(*UPath) && DragonBridge::ReadFileUtf8(UPath, UserText))
	{
		if (!DFB::ParseUser(UserText, User, &Warnings)) User = DFB::UserFile();
	}
	DropUnknownUserKeys(User);
	DFB::ApplyOverrides(DefaultsTable, User, Live, &Warnings);
	for (const std::string& W : Warnings) UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: %s"), *DragonBridge::ToF(W));
	DropUnknownKeys(Live, TEXT("user"));   // nothing left to drop after the line above; kept as the last word

	bLoaded = true;
	Rebuild();
	++Serial;
	const int32 NumOverrides = (int32)DFB::Diff(DefaultsTable, Live).Overrides.size();
	UE_LOG(LogDragon, Log, TEXT("[UI] bindings: %d actions, %d overrides (%s)"), NumActions, NumOverrides, bBuiltIn ? TEXT("built-in table") : *Path);
	OnBindingsChanged.Broadcast();
	// True whenever there is a usable table; false only if even the built-in copy failed.
	return !bTableBroken;
}

void FDragonActions::Rebuild()
{
	Bindings.SetNum(NumActions);
	DefaultBindings.SetNum(NumActions);
	Infos.SetNum(NumActions);
	KbmMouseBits.SetNum(NumActions);
	LiteralLabels.SetNum(NumActions);
	for (int32 i = 0; i < NumActions; ++i)
	{
		const DFB::ActionDef& D = DefaultsTable.Actions[(size_t)i];
		FillBinding(Live.Actions[(size_t)i], Bindings[i], &KbmMouseBits[i]);
		FillBinding(D, DefaultBindings[i], nullptr);

		FDragonActionInfo& Facts = Infos[i];
		Facts.Action = (EDragonAction)i;
		Facts.Id = EnumToId((EDragonAction)i);
		Facts.Group = FName(*DragonBridge::ToF(D.Group));
		Facts.Contexts = D.Contexts;
		Facts.bRebindable = D.bRebindable;
		Facts.bProtected = D.bProtected;
		Facts.bHold = D.bHold;
		// "@ui.act.burst" is a string key; anything else is literal text (a modder's quick label).
		const FString LabelText = DragonBridge::ToF(D.Label);
		const bool bKey = LabelText.StartsWith(TEXT("@"));
		const FString LabelKeyText = bKey ? LabelText.RightChop(1) : LabelText;
		Facts.LabelKey = FName(*LabelKeyText);
		LiteralLabels[i] = bKey ? FText::GetEmpty() : FText::FromString(LabelText);
	}
	for (int32 a = 0; a < (int32)EDragonAxis::Count; ++a)
	{
		const std::string& Name = Live.Axes.size() > (size_t)a ? Live.Axes[(size_t)a].Key : std::string();
		AxisKeys[a] = Name.empty() ? FKey() : FKey(FName(*DragonBridge::ToF(Name)));
	}
}

void FDragonActions::Commit()
{
	Rebuild();
	++Serial;
	OnBindingsChanged.Broadcast();
}

bool FDragonActions::Save() const
{
	const std::string Text = DFB::WriteUser(DFB::Diff(DefaultsTable, Live));
	const FString Path = UserPath();
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path), true);
	const bool bOk = DragonBridge::WriteFileUtf8(Path, Text);
	if (!bOk) UE_LOG(LogDragon, Warning, TEXT("[UI] bindings: could not write %s"), *Path);
	return bOk;
}

void FDragonActions::ResetAction(EDragonAction Action)
{
	const int32 i = (int32)Action;
	if (i < 0 || i >= NumActions || !bLoaded) return;
	Live.Actions[(size_t)i].Kbm = DefaultsTable.Actions[(size_t)i].Kbm;
	Live.Actions[(size_t)i].Pad = DefaultsTable.Actions[(size_t)i].Pad;
	Commit();
}

void FDragonActions::ResetAll()
{
	if (!bLoaded) return;
	Live = DefaultsTable;
	Commit();
}

// ---------------------------------------------------------------------------------------------
// Queries
// ---------------------------------------------------------------------------------------------

template<typename TTest>
bool FDragonActions::AnyKey(int32 Index, EDragonDevices Devices, TTest&& Test) const
{
	if (Index < 0 || Index >= Bindings.Num()) return false;
#if UE_BUILD_SHIPPING
	// Dev keys are compiled out of player builds (ROADMAP C34).
	if ((Infos[Index].Contexts & DFB::CtxDev) != 0) return false;
#endif
	const FDragonBinding& B = Bindings[Index];
	const bool bKeyboard = EnumHasAnyFlags(Devices, EDragonDevices::Keyboard);
	const bool bMouse = EnumHasAnyFlags(Devices, EDragonDevices::Mouse);
	if (bKeyboard || bMouse)
	{
		const uint32 MouseBits = KbmMouseBits[Index];
		for (int32 k = 0; k < B.Kbm.Num(); ++k)
		{
			const bool bIsMouse = k < 32 && ((MouseBits >> k) & 1u) != 0;
			if (bIsMouse ? !bMouse : !bKeyboard) continue;
			if (Test(B.Kbm[k])) return true;
		}
	}
	if (EnumHasAnyFlags(Devices, EDragonDevices::Pad))
	{
		for (const FKey& K : B.Pad)
		{
			if (Test(K)) return true;
		}
	}
	return false;
}

bool FDragonActions::Down(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices) const
{
	if (!PC) return false;
	return AnyKey((int32)Action, Devices, [PC](const FKey& K) { return PC->IsInputKeyDown(K); });
}

bool FDragonActions::Pressed(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices) const
{
	if (!PC) return false;
	return AnyKey((int32)Action, Devices, [PC](const FKey& K) { return PC->WasInputKeyJustPressed(K); });
}

bool FDragonActions::Released(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices) const
{
	if (!PC) return false;
	return AnyKey((int32)Action, Devices, [PC](const FKey& K) { return PC->WasInputKeyJustReleased(K); });
}

float FDragonActions::Axis(const APlayerController* PC, EDragonAxis InAxis) const
{
	int32 a = (int32)InAxis;
	if (!PC || a < 0 || a >= (int32)EDragonAxis::Count) return 0.f;
	if (FDragonUISettings::Get().bSouthpaw)
	{
		// Southpaw: the sticks trade jobs (move and turn on the right, look on the left).
		switch (InAxis)
		{
		case EDragonAxis::MoveY: a = (int32)EDragonAxis::LookY; break;
		case EDragonAxis::TurnX: a = (int32)EDragonAxis::LookX; break;
		case EDragonAxis::LookX: a = (int32)EDragonAxis::TurnX; break;
		case EDragonAxis::LookY: a = (int32)EDragonAxis::MoveY; break;
		default: break;
		}
	}
	return AxisKeys[a].IsValid() ? PC->GetInputAnalogKeyState(AxisKeys[a]) : 0.f;
}

bool FDragonActions::Matches(const FKey& Key, EDragonAction Action, EDragonDevices Devices) const
{
	if (!Key.IsValid()) return false;
	return AnyKey((int32)Action, Devices, [&Key](const FKey& K) { return K == Key; });
}

bool FDragonActions::FindAction(const FKey& Key, uint32 ContextBits, EDragonAction& OutAction) const
{
	// Exact context bits, no global->air|ground expansion: a caller asking for the global keys
	// must not get Faster for W.
	for (int32 i = 0; i < Infos.Num(); ++i)
	{
		if ((Infos[i].Contexts & ContextBits) == 0) continue;
		if (Matches(Key, (EDragonAction)i))
		{
			OutAction = (EDragonAction)i;
			return true;
		}
	}
	return false;
}

const FDragonBinding& FDragonActions::Binding(EDragonAction Action) const
{
	static const FDragonBinding Empty;
	return Bindings.IsValidIndex((int32)Action) ? Bindings[(int32)Action] : Empty;
}

const FDragonBinding& FDragonActions::DefaultBinding(EDragonAction Action) const
{
	static const FDragonBinding Empty;
	return DefaultBindings.IsValidIndex((int32)Action) ? DefaultBindings[(int32)Action] : Empty;
}

const FDragonActionInfo& FDragonActions::Info(EDragonAction Action) const
{
	static const FDragonActionInfo Empty;
	return Infos.IsValidIndex((int32)Action) ? Infos[(int32)Action] : Empty;
}

FText FDragonActions::Label(EDragonAction Action) const
{
	const int32 i = (int32)Action;
	if (!Infos.IsValidIndex(i)) return FText::GetEmpty();
	if (!LiteralLabels[i].IsEmpty()) return LiteralLabels[i];
	return FDragonStrings::Get(Infos[i].LabelKey);
}

FKey FDragonActions::PrimaryKey(EDragonAction Action, EUiInputDevice Device) const
{
	const FDragonBinding& B = Binding(Action);
	if (Device == EUiInputDevice::Gamepad) return B.Pad.Num() > 0 ? B.Pad[0] : FKey();
	return B.Kbm.Num() > 0 ? B.Kbm[0] : FKey();
}

FName FDragonActions::EnumToId(EDragonAction Action)
{
	static const TArray<FName> Names = []()
	{
		TArray<FName> Out;
		for (const TCHAR* Id : ActionIds) Out.Add(FName(Id));
		return Out;
	}();
	return Names.IsValidIndex((int32)Action) ? Names[(int32)Action] : NAME_None;
}

bool FDragonActions::IdToEnum(FName Id, EDragonAction& OutAction)
{
	for (int32 i = 0; i < NumActions; ++i)
	{
		if (EnumToId((EDragonAction)i) == Id)
		{
			OutAction = (EDragonAction)i;
			return true;
		}
	}
	return false;
}

// ---------------------------------------------------------------------------------------------
// Rebinding
// ---------------------------------------------------------------------------------------------

EDragonAction FDragonActions::ConflictFor(EDragonAction Action, const FKey& Key) const
{
	if (!Key.IsValid() || (int32)Action >= NumActions || Live.Actions.size() != (size_t)NumActions) return EDragonAction::Count;
	const int Other = DFB::ConflictFor(Live, (int)Action, ToStdKey(Key));
	return Other < 0 ? EDragonAction::Count : (EDragonAction)Other;
}

bool FDragonActions::IsFlightAxisKey(EDragonAction Action, const FKey& Key) const
{
	if (!Key.IsValid() || (int32)Action >= NumActions || Live.Actions.size() != (size_t)NumActions) return false;
	return DFB::AxisConflictFor(Live, DefaultsTable, (int)Action, ToStdKey(Key)) >= 0;
}

bool FDragonActions::BindNoCommit(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key)
{
	const int32 i = (int32)Action;
	if (i < 0 || i >= NumActions || !Key.IsValid() || Live.Actions.size() != (size_t)NumActions) return false;
	DFB::ActionDef& A = Live.Actions[(size_t)i];
	if (!A.bRebindable) return false;
	const std::string Name = ToStdKey(Key);
	const DFB::Device D = DFB::DeviceOf(Name);
	const bool bPadSlot = IsPadSlot(Slot);
	if (bPadSlot ? D != DFB::Device::Pad : (D != DFB::Device::Keyboard && D != DFB::Device::Mouse)) return false;

	std::vector<std::string>& List = bPadSlot ? A.Pad : A.Kbm;
	const size_t Index = (size_t)SlotIndex(Slot);
	if (Index < List.size() && List[Index] == Name) return true;
	// The key moves: it leaves whatever slot of this action had it, then takes the asked slot
	// (replacing that slot's key, or appending when the slot was empty).
	List.erase(std::remove(List.begin(), List.end(), Name), List.end());
	if (Index < List.size()) List[Index] = Name;
	else List.push_back(Name);
	return true;
}

bool FDragonActions::Bind(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key)
{
	const std::vector<std::string> Before = Live.Actions.size() == (size_t)NumActions && (int32)Action < NumActions
		? (IsPadSlot(Slot) ? Live.Actions[(size_t)Action].Pad : Live.Actions[(size_t)Action].Kbm) : std::vector<std::string>();
	if (!BindNoCommit(Action, Slot, Key)) return false;
	const std::vector<std::string>& After = IsPadSlot(Slot) ? Live.Actions[(size_t)Action].Pad : Live.Actions[(size_t)Action].Kbm;
	if (After != Before) Commit();
	return true;
}

bool FDragonActions::Clear(EDragonAction Action, EDragonBindSlot Slot)
{
	const int32 i = (int32)Action;
	if (i < 0 || i >= NumActions || Live.Actions.size() != (size_t)NumActions) return false;
	DFB::ActionDef& A = Live.Actions[(size_t)i];
	if (!A.bRebindable) return false;
	const bool bPadSlot = IsPadSlot(Slot);
	std::vector<std::string>& List = bPadSlot ? A.Pad : A.Kbm;
	const size_t Index = (size_t)SlotIndex(Slot);
	if (Index >= List.size()) return true;   // already empty
	const DFB::ActionDef& D = DefaultsTable.Actions[(size_t)i];
	const bool bHadDevice = bPadSlot ? !D.Pad.empty() : !D.Kbm.empty();
	if (A.bProtected && List.size() == 1 && bHadDevice) return false;
	List.erase(List.begin() + (std::ptrdiff_t)Index);
	Commit();
	return true;
}

bool FDragonActions::SwapWithConflict(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key)
{
	if (ConflictFor(Action, Key) == EDragonAction::Count) return Bind(Action, Slot, Key);
	const int32 i = (int32)Action;
	const bool bPadSlot = IsPadSlot(Slot);
	const std::string Name = ToStdKey(Key);
	std::string Old;
	{
		const std::vector<std::string>& Mine = bPadSlot ? Live.Actions[(size_t)i].Pad : Live.Actions[(size_t)i].Kbm;
		const size_t Index = (size_t)SlotIndex(Slot);
		if (Index < Mine.size()) Old = Mine[Index];
	}

	const DFB::Table Backup = Live;
	if (!BindNoCommit(Action, Slot, Key)) return false;
	// Every action Key collided with gives it up: the first takes the old key of the slot (the
	// modal's "Swap"), any others just lose it. All or nothing.
	bool bOldGiven = Old.empty();
	for (int32 Guard = 0; Guard < NumActions; ++Guard)
	{
		const EDragonAction Other = ConflictFor(Action, Key);
		if (Other == EDragonAction::Count) break;
		DFB::ActionDef& O = Live.Actions[(size_t)Other];
		std::vector<std::string>& List = bPadSlot ? O.Pad : O.Kbm;
		const auto It = std::find(List.begin(), List.end(), Name);
		if (!O.bRebindable || It == List.end())
		{
			Live = Backup;
			return false;
		}
		if (!bOldGiven && std::find(List.begin(), List.end(), Old) == List.end())
		{
			*It = Old;
			bOldGiven = true;
		}
		else
		{
			List.erase(It);
		}
		const DFB::ActionDef& D = DefaultsTable.Actions[(size_t)Other];
		if (O.bProtected && List.empty() && !(bPadSlot ? D.Pad : D.Kbm).empty())
		{
			Live = Backup;
			return false;
		}
	}
	Commit();
	return true;
}

FKey FDragonActions::KeyInSlot(EDragonAction Action, EDragonBindSlot Slot) const
{
	const FDragonBinding& B = Binding(Action);
	const int32 Index = SlotIndex(Slot);
	if (IsPadSlot(Slot)) return B.Pad.IsValidIndex(Index) ? B.Pad[Index] : FKey();
	return B.Kbm.IsValidIndex(Index) ? B.Kbm[Index] : FKey();
}

bool FDragonActions::IsChanged(EDragonAction Action) const
{
	const int32 i = (int32)Action;
	if (i < 0 || i >= NumActions || Live.Actions.size() != (size_t)NumActions) return false;
	const DFB::ActionDef& L = Live.Actions[(size_t)i];
	const DFB::ActionDef& D = DefaultsTable.Actions[(size_t)i];
	return L.Kbm != D.Kbm || L.Pad != D.Pad;
}

// ---------------------------------------------------------------------------------------------
// Capture (the preprocessor feeds it keys; see DragonInputPreprocessor.cpp)
// ---------------------------------------------------------------------------------------------

void FDragonActions::BeginCapture(EDragonDevices Allowed, TFunction<void(EDragonCaptureResult, FKey)> Done, float TimeoutS)
{
	if (IsCapturing()) FinishCapture(EDragonCaptureResult::Cancelled, FKey());
	CaptureDone = MoveTemp(Done);
	CaptureAllowed = Allowed;
	CaptureDeadline = FPlatformTime::Seconds() + FMath::Max(0.0, (double)TimeoutS);
}

void FDragonActions::CancelCapture()
{
	FinishCapture(EDragonCaptureResult::Cancelled, FKey());
}

bool FDragonActions::IsCapturing() const
{
	return CaptureDone.IsSet();
}

void FDragonActions::FinishCapture(EDragonCaptureResult Result, const FKey& Key)
{
	if (!CaptureDone.IsSet()) return;
	// Cleared before the call: the callback may well start the next capture (a "press the next key" flow).
	TFunction<void(EDragonCaptureResult, FKey)> Done = MoveTemp(CaptureDone);
	CaptureDone.Reset();
	Done(Result, Key);
}

// ---------------------------------------------------------------------------------------------
// Key labels
// ---------------------------------------------------------------------------------------------

FText FDragonActions::KeyLabel(const FKey& Key)
{
	if (!Key.IsValid()) return FText::GetEmpty();
	// Keycaps are drawn every frame by the HUD's prompts: look each key up once.
	static TMap<FName, FText> Cache;
	if (const FText* Hit = Cache.Find(Key.GetFName())) return *Hit;

	const FName StringKey(*(FString(TEXT("ui.key.")) + Key.GetFName().ToString().ToLower()));
	const FString* Short = FDragonStrings::Find(StringKey);
	const FText Out = Short ? FText::FromString(*Short) : Key.GetDisplayName(false);
	Cache.Add(Key.GetFName(), Out);
	return Out;
}
