#include "DragonIds.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonCsv.h"
#include "Core/DragonRegard.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Internationalization/Text.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include <string>

// Both tables are small, read-only after load and touched from the game thread only (HUD, story,
// save headers), so they live in file statics behind lazy loads; no UObject, nothing to collect.

static TAutoConsoleVariable<int32> CVarAsciiNames(
	TEXT("df.AsciiNames"), 0,
	TEXT("1: show every name by its ASCII fallback (Vardey for Varðey), for fonts that lack ð, þ, ǫ or accents."),
	ECVF_Default);

namespace
{
	struct FIdRow
	{
		EDragonIdKind Kind = EDragonIdKind::Unknown;
		FText Display;
		FText AsciiDisplay;
		FString Ascii;
		FText Gloss;
		FText AsciiGloss;
	};

	struct FIdTables
	{
		bool bLoaded = false;
		bool bOk = false;
		TMap<FName, FIdRow> Rows;
		TMap<FString, FName> WorldToId;      // World.json island name -> isle_*
		TMap<FName, FString> IdToWorld;
		TSet<FName> Warned;                  // unknown ids already reported
	};

	FIdTables& Ids()
	{
		static FIdTables T;
		return T;
	}

	struct FStringRow
	{
		FString Text;
		FText AsText;    // built once: the HUD asks every frame
	};

	struct FStringTables
	{
		bool bLoaded = false;
		bool bOk = false;
		TMap<FName, FStringRow> Rows;
		TSet<FName> Warned;
	};

	FStringTables& Strings()
	{
		static FStringTables T;
		return T;
	}

	EDragonIdKind ParseKind(const FString& S)
	{
		if (S == TEXT("isle")) return EDragonIdKind::Isle;
		if (S == TEXT("place")) return EDragonIdKind::Place;
		if (S == TEXT("stack")) return EDragonIdKind::Stack;
		if (S == TEXT("npc")) return EDragonIdKind::Npc;
		if (S == TEXT("animal")) return EDragonIdKind::Animal;
		if (S == TEXT("ship")) return EDragonIdKind::Ship;
		if (S == TEXT("law")) return EDragonIdKind::Law;
		if (S == TEXT("dragon")) return EDragonIdKind::Dragon;
		if (S == TEXT("ending") || S == TEXT("end")) return EDragonIdKind::Ending;
		return EDragonIdKind::Unknown;
	}

	/**
	 * The ASCII fallback rule of STORY_BIBLE §11.4 for text the table gives no fallback for (an
	 * empty ascii cell, and every gloss/role line, which may name a place: "beacon-keeper of
	 * Varðvík"). ð -> d, þ -> th, ǫ/ø -> o, æ -> ae, accents dropped; anything else is kept.
	 */
	FString FoldToAscii(const FString& In)
	{
		FString Out;
		Out.Reserve(In.Len() + 4);
		for (const TCHAR C : In)
		{
			switch (static_cast<uint32>(C))
			{
			case 0x00F0: Out += TEXT("d"); break;                     // ð
			case 0x00D0: Out += TEXT("D"); break;                     // Ð
			case 0x00FE: Out += TEXT("th"); break;                    // þ
			case 0x00DE: Out += TEXT("Th"); break;                    // Þ
			case 0x01EB: case 0x00F8: case 0x00F6: case 0x00F3: case 0x00F2: case 0x00F4: Out += TEXT("o"); break;   // ǫ ø ö ó ò ô
			case 0x01EA: case 0x00D8: case 0x00D6: case 0x00D3: case 0x00D2: case 0x00D4: Out += TEXT("O"); break;
			case 0x00E6: Out += TEXT("ae"); break;                    // æ
			case 0x00C6: Out += TEXT("Ae"); break;                    // Æ
			case 0x00E1: case 0x00E0: case 0x00E2: case 0x00E4: case 0x00E5: Out += TEXT("a"); break;
			case 0x00C1: case 0x00C0: case 0x00C2: case 0x00C4: case 0x00C5: Out += TEXT("A"); break;
			case 0x00E9: case 0x00E8: case 0x00EA: case 0x00EB: Out += TEXT("e"); break;
			case 0x00C9: case 0x00C8: case 0x00CA: case 0x00CB: Out += TEXT("E"); break;
			case 0x00ED: case 0x00EC: case 0x00EE: case 0x00EF: Out += TEXT("i"); break;
			case 0x00CD: case 0x00CC: case 0x00CE: case 0x00CF: Out += TEXT("I"); break;
			case 0x00FA: case 0x00F9: case 0x00FB: case 0x00FC: Out += TEXT("u"); break;
			case 0x00DA: case 0x00D9: case 0x00DB: case 0x00DC: Out += TEXT("U"); break;
			case 0x00FD: case 0x00FF: Out += TEXT("y"); break;
			case 0x00DD: Out += TEXT("Y"); break;
			default: Out.AppendChar(C); break;
			}
		}
		return Out;
	}

	/** Reads and parses one CSV of the strings folder. False (logged) when missing or malformed. */
	bool ReadTable(const FString& FileName, DragonCore::CsvTable& Out)
	{
		const FString Path = FDragonIds::StringsDir() / FileName;
		std::string Bytes;
		if (!DragonBridge::ReadFileUtf8(Path, Bytes))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Ids] %s not found at %s"), *FileName, *Path);
			return false;
		}
		std::string Error;
		if (!DragonCore::CsvTable::Parse(Bytes, Out, &Error))
		{
			UE_LOG(LogDragon, Error, TEXT("[Ids] %s: %s"), *FileName, *DragonBridge::ToF(Error));
			return false;
		}
		return true;
	}

	/** Column index, or -1 with an error naming the file and the column. */
	int RequireColumn(const DragonCore::CsvTable& T, const TCHAR* FileName, const char* Name)
	{
		const int Col = T.Column(Name);
		if (Col < 0) UE_LOG(LogDragon, Error, TEXT("[Ids] %s has no '%s' column"), FileName, *DragonBridge::ToF(Name));
		return Col;
	}

	/** The row for Id, loading on first use; nullptr (and one warning per id) when unknown. */
	const FIdRow* FindRow(FName Id, bool bWarn)
	{
		if (Id.IsNone()) return nullptr;
		FDragonIds::Load();
		FIdTables& T = Ids();
		if (const FIdRow* Row = T.Rows.Find(Id)) return Row;
		if (bWarn && !T.Warned.Contains(Id))
		{
			// Once per id: a missing row shows the raw id on screen, which is the visible part of the report.
			T.Warned.Add(Id);
			UE_LOG(LogDragon, Warning, TEXT("[Ids] unknown id '%s' (add it to Places.csv)"), *Id.ToString());
		}
		return nullptr;
	}
}

// Re-reads every string table without restarting (edit a CSV on the mini, then type this).
static FAutoConsoleCommand CmdReloadStrings(
	TEXT("DF.ReloadStrings"),
	TEXT("Reload Content/UI/Strings/Places.csv, WorldKeys.csv, DragonUI.csv and every UI/*.csv (the M1C interface strings)."),
	FConsoleCommandDelegate::CreateLambda([]()
	{
		FDragonIds::Load(true);
		FDragonStrings::Load(true);
	}));

// ---------------------------------------------------------------------------
// FDragonIds
// ---------------------------------------------------------------------------

FString FDragonIds::StringsDir()
{
	// Content/UI is staged NonUFS as "UI" and synced to the mini by Tools/mini.sh, so this one
	// path serves the editor, -game runs and a packaged build alike.
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("UI/Strings"));
}

bool FDragonIds::Load(bool bForce)
{
	FIdTables& T = Ids();
	if (T.bLoaded && !bForce) return T.bOk;

	// Mark loaded before reading: a missing file is reported once, not on every lookup.
	T.bLoaded = true;
	T.bOk = false;
	T.Rows.Reset();
	T.WorldToId.Reset();
	T.IdToWorld.Reset();
	T.Warned.Reset();

	DragonCore::CsvTable Places;
	if (!ReadTable(TEXT("Places.csv"), Places)) return false;
	const int CId = RequireColumn(Places, TEXT("Places.csv"), "id");
	const int CKind = RequireColumn(Places, TEXT("Places.csv"), "kind");
	const int CDisplay = RequireColumn(Places, TEXT("Places.csv"), "display");
	const int CAscii = RequireColumn(Places, TEXT("Places.csv"), "ascii");
	const int CGloss = RequireColumn(Places, TEXT("Places.csv"), "gloss");
	if (CId < 0 || CKind < 0 || CDisplay < 0 || CAscii < 0 || CGloss < 0) return false;

	for (size_t r = 0; r < Places.NumRows(); ++r)
	{
		const FString IdStr = DragonBridge::ToF(Places.Cell(r, CId));
		if (IdStr.IsEmpty()) continue;
		const FName Id(*IdStr);
		if (T.Rows.Contains(Id))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Ids] Places.csv: duplicate id '%s' (the first row wins)"), *IdStr);
			continue;
		}
		FIdRow Row;
		const FString KindStr = DragonBridge::ToF(Places.Cell(r, CKind));
		Row.Kind = ParseKind(KindStr);
		if (Row.Kind == EDragonIdKind::Unknown)
			UE_LOG(LogDragon, Warning, TEXT("[Ids] Places.csv: '%s' has unknown kind '%s'"), *IdStr, *KindStr);

		// (Locals named *Str: Display/Ascii/Gloss are member functions, and shadowing is an error in UE builds.)
		FString DisplayStr = DragonBridge::ToF(Places.Cell(r, CDisplay));
		if (DisplayStr.IsEmpty()) DisplayStr = IdStr;
		FString AsciiStr = DragonBridge::ToF(Places.Cell(r, CAscii));
		if (AsciiStr.IsEmpty()) AsciiStr = FoldToAscii(DisplayStr);
		const FString GlossStr = DragonBridge::ToF(Places.Cell(r, CGloss));

		Row.Display = FText::FromString(DisplayStr);
		Row.Ascii = AsciiStr;
		Row.AsciiDisplay = FText::FromString(AsciiStr);
		Row.Gloss = FText::FromString(GlossStr);
		Row.AsciiGloss = FText::FromString(FoldToAscii(GlossStr));
		T.Rows.Add(Id, MoveTemp(Row));
	}

	// The save layout and Regard depend on every settlement having a row; a gap here is a data bug.
	for (const FName& S : Settlements())
		if (!T.Rows.Contains(S)) UE_LOG(LogDragon, Warning, TEXT("[Ids] Places.csv lacks settlement '%s'"), *S.ToString());

	// WorldKeys.csv is optional: without it only island lookups by position fail.
	DragonCore::CsvTable Keys;
	if (ReadTable(TEXT("WorldKeys.csv"), Keys))
	{
		const int CKey = RequireColumn(Keys, TEXT("WorldKeys.csv"), "world_key");
		const int CKeyId = RequireColumn(Keys, TEXT("WorldKeys.csv"), "id");
		if (CKey >= 0 && CKeyId >= 0)
		{
			for (size_t r = 0; r < Keys.NumRows(); ++r)
			{
				const FString Key = DragonBridge::ToF(Keys.Cell(r, CKey));
				const FString IdStr = DragonBridge::ToF(Keys.Cell(r, CKeyId));
				if (Key.IsEmpty() || IdStr.IsEmpty()) continue;
				const FName Id(*IdStr);
				if (!T.Rows.Contains(Id))
					UE_LOG(LogDragon, Warning, TEXT("[Ids] WorldKeys.csv: '%s' maps to '%s', which Places.csv lacks"), *Key, *IdStr);
				T.WorldToId.Add(Key, Id);
				T.IdToWorld.Add(Id, Key);
			}
		}
	}

	// M3: -AsciiNames on the command line = df.AsciiNames 1 from the start (fonts without ð, þ, ǫ; the M3 name shots).
	if (FParse::Param(FCommandLine::Get(), TEXT("AsciiNames"))) CVarAsciiNames->Set(1, ECVF_SetByCommandline);

	T.bOk = true;
	UE_LOG(LogDragon, Log, TEXT("[Ids] %d ids, %d world keys from %s ascii=%d"), T.Rows.Num(), T.WorldToId.Num(), *StringsDir(), UseAscii() ? 1 : 0);
	return true;
}

const TArray<FName>& FDragonIds::Settlements()
{
	// From the Core list, not the CSV: the order is the save layout and must not depend on data.
	static const TArray<FName> List = []()
	{
		TArray<FName> L;
		L.Reserve(DragonCore::NumSettlements);
		for (int i = 0; i < DragonCore::NumSettlements; ++i) L.Add(FName(DragonCore::SettlementIds[i]));
		return L;
	}();
	return List;
}

int32 FDragonIds::SettlementIndex(FName PlaceId)
{
	return PlaceId.IsNone() ? INDEX_NONE : Settlements().IndexOfByKey(PlaceId);
}

bool FDragonIds::IsKnown(FName Id)
{
	return FindRow(Id, false) != nullptr;
}

EDragonIdKind FDragonIds::Kind(FName Id)
{
	const FIdRow* Row = FindRow(Id, true);
	return Row ? Row->Kind : EDragonIdKind::Unknown;
}

FText FDragonIds::Display(FName Id)
{
	if (Id.IsNone()) return FText::GetEmpty();
	const FIdRow* Row = FindRow(Id, true);
	if (!Row) return FText::FromName(Id);
	return UseAscii() ? Row->AsciiDisplay : Row->Display;
}

FString FDragonIds::Ascii(FName Id)
{
	if (Id.IsNone()) return FString();
	const FIdRow* Row = FindRow(Id, true);
	return Row ? Row->Ascii : Id.ToString();
}

FText FDragonIds::Gloss(FName Id)
{
	const FIdRow* Row = FindRow(Id, true);
	if (!Row) return FText::GetEmpty();
	return UseAscii() ? Row->AsciiGloss : Row->Gloss;
}

FName FDragonIds::FromWorldIsland(const FString& WorldJsonName)
{
	if (WorldJsonName.IsEmpty()) return NAME_None;
	Load();
	// M3: World.json names its islands by id (rename_stage.py); an id maps to itself.
	if (WorldJsonName.StartsWith(TEXT("isle_")) && Ids().Rows.Contains(FName(*WorldJsonName))) return FName(*WorldJsonName);
	const FName* Id = Ids().WorldToId.Find(WorldJsonName);
	return Id ? *Id : NAME_None;
}

FString FDragonIds::ToWorldIsland(FName IslandId)
{
	if (IslandId.IsNone()) return FString();
	Load();
	const FString* Key = Ids().IdToWorld.Find(IslandId);
	return Key ? *Key : FString();
}

FName FDragonIds::IslandAt(const UObject* WorldContext, const FVector& WorldCm, double* OutDistanceCm)
{
	if (OutDistanceCm) *OutDistanceCm = TNumericLimits<double>::Max();
	if (!WorldContext || !GEngine) return NAME_None;
	const UWorld* World = GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull);
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!WS) return NAME_None;

	// NearestIsland measures to the island's rough edge, so the distance is negative over it.
	double Distance = TNumericLimits<double>::Max();
	const FName Id = WS->NearestIslandId(WorldCm, Distance);
	if (OutDistanceCm) *OutDistanceCm = Distance;
	return Id;
}

bool FDragonIds::UseAscii()
{
	return CVarAsciiNames.GetValueOnGameThread() != 0;
}

// ---------------------------------------------------------------------------
// FDragonStrings
// ---------------------------------------------------------------------------

bool FDragonStrings::Load(bool bForce)
{
	FStringTables& T = Strings();
	if (T.bLoaded && !bForce) return T.bOk;

	T.bLoaded = true;
	T.bOk = false;
	T.Rows.Reset();
	T.Warned.Reset();

	DragonCore::CsvTable Table;
	if (!ReadTable(TEXT("DragonUI.csv"), Table)) return false;
	const int CId = RequireColumn(Table, TEXT("DragonUI.csv"), "id");
	const int CText = RequireColumn(Table, TEXT("DragonUI.csv"), "text");
	if (CId < 0 || CText < 0) return false;

	for (size_t r = 0; r < Table.NumRows(); ++r)
	{
		const FString Key = DragonBridge::ToF(Table.Cell(r, CId));
		if (Key.IsEmpty()) continue;
		const FName Name(*Key);
		if (T.Rows.Contains(Name))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Ids] DragonUI.csv: duplicate key '%s' (the first row wins)"), *Key);
			continue;
		}
		FStringRow Row;
		Row.Text = DragonBridge::ToF(Table.Cell(r, CText));
		Row.AsText = FText::FromString(Row.Text);
		T.Rows.Add(Name, MoveTemp(Row));
	}

	// M1C: every package's strings live in Content/UI/Strings/UI/<area>.csv (same columns). Sorted, so
	// which row wins a duplicate never depends on the file system's order.
	TArray<FString> Extra;
	IFileManager::Get().FindFiles(Extra, *(FDragonIds::StringsDir() / TEXT("UI/*.csv")), true, false);
	Extra.Sort();
	for (const FString& File : Extra)
	{
		const FString Rel = TEXT("UI/") + File;
		DragonCore::CsvTable More;
		if (!ReadTable(Rel, More)) continue;
		const int MId = RequireColumn(More, *Rel, "id");
		const int MText = RequireColumn(More, *Rel, "text");
		if (MId < 0 || MText < 0) continue;
		for (size_t r = 0; r < More.NumRows(); ++r)
		{
			const FString Key = DragonBridge::ToF(More.Cell(r, MId));
			if (Key.IsEmpty()) continue;
			const FName Name(*Key);
			if (T.Rows.Contains(Name))
			{
				UE_LOG(LogDragon, Warning, TEXT("[Ids] %s: duplicate key '%s' (the first row wins)"), *Rel, *Key);
				continue;
			}
			FStringRow Row;
			Row.Text = DragonBridge::ToF(More.Cell(r, MText));
			Row.AsText = FText::FromString(Row.Text);
			T.Rows.Add(Name, MoveTemp(Row));
		}
	}

	T.bOk = true;
	UE_LOG(LogDragon, Log, TEXT("[Ids] %d UI strings from %s (DragonUI.csv + %d in UI/)"), T.Rows.Num(), *FDragonIds::StringsDir(), Extra.Num());
	return true;
}

const FString* FDragonStrings::Find(FName Key)
{
	if (Key.IsNone()) return nullptr;
	Load();
	const FStringRow* Row = Strings().Rows.Find(Key);
	return Row ? &Row->Text : nullptr;
}

FText FDragonStrings::Get(FName Key)
{
	Load();
	FStringTables& T = Strings();
	if (const FStringRow* Row = T.Rows.Find(Key)) return Row->AsText;
	if (!T.Warned.Contains(Key))
	{
		T.Warned.Add(Key);
		UE_LOG(LogDragon, Warning, TEXT("[Ids] missing UI string '%s' (add it to DragonUI.csv)"), *Key.ToString());
	}
	// The gap shows on screen as "[key]" instead of hiding behind an empty line.
	return FText::FromString(FString::Printf(TEXT("[%s]"), *Key.ToString()));
}

FText FDragonStrings::Format(FName Key, const FFormatNamedArguments& Args)
{
	Load();
	if (const FStringRow* Row = Strings().Rows.Find(Key)) return FText::Format(FTextFormat(Row->AsText), Args);
	return Get(Key);   // "[key]" plus the one warning
}
