#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Styling/SlateBrush.h"
#include "DragonUIAssets.generated.h"

class UTexture2D;

/** The UI's textures (all white on transparent and tinted in code, except Map and the chapter art). */
enum class EDragonTex : uint8
{
	Knot,           // Knot.png 256²: the triquetra
	KnotDraw,       // KnotDraw.png 2048x256: 8 frames of the knot being drawn (boot weave)
	Rule,           // Rule.png 1024x64: tapered hairline with a central knot
	Corner,         // Corner.png 128²: ring-chain corner (knot at top-left; mirror by UV)
	Ring,           // Ring.png 512²: ring with an interlace band (rose)
	Map,            // Map_4096.jpg: the current relief chart ("Eagle" style)
	Glyphs,         // Glyphs.png 1024x512 atlas + Glyphs.json
	Icons,          // Icons.png 1024x1024 atlas + Icons.json
	RopeEdge,       // RopeEdge.png 1024²: rope vignette (Taken)
	Keyhole,        // Keyhole.png 300x420 mask: picture-stone card
	Beast,          // Beast.png 2048x256: Urnes ribbon beast (title frame, chapter cards)
	MapInk,         // Map_Ink_4096.jpg: Mór's Chart (M3)
	MapCharcoal,    // Map_Charcoal_2048.jpg: the chart before chart_inked
	MapBlank,       // Map_Blank_1024.png: the vellum under the fog
	ChartIcons,     // ChartIcons.png + ChartIcons.json: the chart's marks and legend
	Count
};

/** A cell of an atlas, in UVs, with its native size in pixels. */
struct DRAGONFLIGHT_API FDragonAtlasCell
{
	bool bValid = false;
	FVector2f UV0 = FVector2f(0.f, 0.f);
	FVector2f UV1 = FVector2f(1.f, 1.f);
	FVector2f SizePx = FVector2f(64.f, 64.f);
	/** Keycaps: the label rect inside the cap (UV of the cap), where the key's name is drawn live. */
	FVector2f LabelUV0 = FVector2f(0.f, 0.f);
	FVector2f LabelUV1 = FVector2f(1.f, 1.f);
};

/**
 * Keeps the UI's textures alive and hands out brushes and atlas cells (SYS_UI §14.2).
 *
 * Load order per texture: the cooked asset /Game/UI/T_<Name> if the builder imported one
 * (`BuildArchipelago -UiOnly`, later), else the loose file Content/UI/<File> through
 * FImageUtils::ImportFileAsTexture2D (what ADragonHUD::LoadArt does today; Content/UI is staged
 * NonUFS and synced to the mini by mini.sh). A missing file is logged once and its brush draws
 * nothing, so a missing atlas never crashes the game: glyphs fall back to keycap text.
 *
 * Atlas tables (written by Tools/WorldBake/ui_art_m1c.py; IMPL_M1C §9.2 has the schema):
 *   Glyphs.json  { "cell": 64, "size": [1024, 512], "cells": { "<name>": [col, row, wCells, hCells], ... },
 *                  "labels": { "<keycap name>": [x0, y0, x1, y1] } }
 *     names: "key.1u" "key.1_5u" "key.2u" "key.space" (blank caps, label drawn live), "mouse.lmb",
 *     "mouse.rmb", "mouse.mmb", "mouse.wheel_up", "mouse.wheel_down", "mouse.move", "xbox.a" ... "xbox.view",
 *     "xbox.menu", "ps.cross" ... "ps.options", "ps.touchpad", "pad.dpad_up" ..., "pad.ls", "pad.rs",
 *     "pad.ls_click", "pad.rs_click", "mod.hold", "mod.double", "mod.alternate"
 *   Icons.json   same shape; names: "marker.objective", "marker.pin", "marker.place", "marker.lair",
 *     "codex.saga", "codex.hoard", "codex.folk", "codex.wildlife", "codex.lore", "injury.torn",
 *     "injury.bruised", "injury.dazed", "injury.soaked", "eye.closed", "eye.lidded", "eye.open",
 *     "eye.rays", "lock.chain", "check.knot", "chevron", "caret.up", "caret.down", "sigil.0".."sigil.5"
 *
 * A game-instance subsystem: created before the MoviePlayer loading screen is built
 * (UDragonGameInstance::Init calls Super::Init first), so the boot screen can copy its brushes.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonUIAssets : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	static UDragonUIAssets* Get(const UObject* WorldContext = nullptr);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** Loads everything not yet loaded (idempotent; game thread). */
	void EnsureLoaded();
	UTexture2D* Texture(EDragonTex Tex);
	/** A brush for the whole texture (tint with the draw call's colour). Never null (an empty brush when missing). */
	const FSlateBrush* Brush(EDragonTex Tex);
	/** Pixel size of a texture (0,0 when missing). */
	FVector2f TextureSize(EDragonTex Tex);

	bool Glyph(FName Name, FDragonAtlasCell& Out) const;
	bool Icon(FName Name, FDragonAtlasCell& Out) const;
	/** A cell of ChartIcons.png (M3: chart.*, pin.*, legend.*); nullptr when absent or the texture is missing. */
	const FDragonAtlasCell* ChartIconCell(FName Name) const;

	/** Content/UI/Chapters/<File> loaded on demand (chapter card art), cached; nullptr when absent. */
	UTexture2D* LoadLoose(const FString& RelativePath);
	const FSlateBrush* LooseBrush(const FString& RelativePath);

	/** A save thumbnail (JPEG bytes) as a transient texture, cached by slot name + date. */
	const FSlateBrush* ThumbnailBrush(const FString& Key, const TArray<uint8>& Jpeg);

	/** Content/UI/<file> for a texture. */
	static FString FileFor(EDragonTex Tex);

private:
	bool LoadAtlas(const FString& JsonFile, TMap<FName, FDragonAtlasCell>& Out, FVector2f AtlasSize) const;
	UTexture2D* LoadOne(EDragonTex Tex);

	UPROPERTY(Transient) TArray<TObjectPtr<UTexture2D>> Textures;
	UPROPERTY(Transient) TMap<FString, TObjectPtr<UTexture2D>> Loose;
	UPROPERTY(Transient) TMap<FString, TObjectPtr<UTexture2D>> Thumbs;
	/** Sized once in Initialize and never resized: callers keep FSlateBrush pointers into it. */
	TArray<FSlateBrush> Brushes;
	/** Shared pointers so a brush's address survives the map growing (SImage keeps the pointer). */
	TMap<FString, TSharedPtr<FSlateBrush>> LooseBrushes;
	TMap<FString, TSharedPtr<FSlateBrush>> ThumbBrushes;
	TMap<FName, FDragonAtlasCell> GlyphCells;
	TMap<FName, FDragonAtlasCell> IconCells;
	TMap<FName, FDragonAtlasCell> ChartIconCells;
	TBitArray<> Tried;
	FSlateBrush EmptyBrush;
};
