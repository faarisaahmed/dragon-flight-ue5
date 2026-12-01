#pragma once

#include "CoreMinimal.h"

/** What an id names (Places.csv "kind" column). */
enum class EDragonIdKind : uint8
{
	Unknown,
	Isle,       // isle_vardey
	Place,      // place_vardvik (the 12 Regard settlements, and other named places)
	Stack,      // stack_stedji (sea stacks and landmarks)
	Npc,        // npc_mor
	Animal,     // animal_fonn
	Ship,       // ship_gjold
	Law,        // law_grid
	Dragon,     // dragon_gestr
	Ending      // end_peace
};

/**
 * Stable ids for everything with a name (STORY_BIBLE §11.4): saves, story data and code refer to
 * `isle_vardey`, never to "Varðey", so a rename never breaks a save and names never leak again.
 *
 * Content/UI/Strings/Places.csv (UTF-8) gives each id its display name, an ASCII fallback (used
 * when the HUD font lacks a glyph such as ǫ, ð or Þ, or with df.AsciiNames 1) and a gloss/role line:
 *   id,kind,display,ascii,gloss
 *   isle_vardey,isle,Varðey,Vardey,the beacon isle
 *
 * Content/UI/Strings/WorldKeys.csv maps the island names World.json still uses (the world bake's
 * names) to ids, until the bake itself is renamed:
 *   world_key,id
 *
 * Loaded lazily on first use, game thread only. Content/UI is synced to the mini by Tools/mini.sh
 * and staged NonUFS ("UI"), so the same path works in the editor and in a packaged build.
 */
struct DRAGONFLIGHT_API FDragonIds
{
	/** Loads (or with bForce reloads) both CSVs. False when Places.csv is missing or malformed (logged). */
	static bool Load(bool bForce = false);
	static FString StringsDir();

	/** The 12 Regard settlements in canonical order (= DragonCore::SettlementIds). */
	static const TArray<FName>& Settlements();
	static int32 SettlementIndex(FName PlaceId);

	static bool IsKnown(FName Id);
	static EDragonIdKind Kind(FName Id);
	/** The display name; the ASCII fallback when UseAscii(); the id itself (and a one-time warning) when unknown. */
	static FText Display(FName Id);
	static FString Ascii(FName Id);
	/** The gloss ("the beacon isle") or, for people, the role line ("beacon-keeper of Varðvík"). */
	static FText Gloss(FName Id);

	/** World.json island name -> id (NAME_None when unmapped). */
	static FName FromWorldIsland(const FString& WorldJsonName);
	static FString ToWorldIsland(FName IslandId);
	/** The island id nearest a point (UE cm), via UDragonWorldSubsystem::NearestIsland. OutDistanceCm < 0 when over it. */
	static FName IslandAt(const UObject* WorldContext, const FVector& WorldCm, double* OutDistanceCm = nullptr);

	/** df.AsciiNames (console variable, default 0). */
	static bool UseAscii();
};

/**
 * UI strings by key from Content/UI/Strings/DragonUI.csv (columns: id,text,notes). Story text keys
 * ("@ch00.b01.obj") live in the dialogue files instead and are resolved by
 * UDragonStoryDirector::ResolveText, which falls back to this table.
 */
struct DRAGONFLIGHT_API FDragonStrings
{
	static bool Load(bool bForce = false);
	/** nullptr when missing. */
	static const FString* Find(FName Key);
	/** The text, or "[key]" when missing, so a gap shows on screen instead of hiding. */
	static FText Get(FName Key);
	/** Get() with {name} arguments (FText::Format). */
	static FText Format(FName Key, const FFormatNamedArguments& Args);
};
