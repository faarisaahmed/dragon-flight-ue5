#pragma once

#include "CoreMinimal.h"

/**
 * Live layout numbers (SYS_UI §14.6). Content/UI/Tune.json is a flat JSON object of named numbers
 * and colours:
 *
 *   { "_note": "...", "Compass.SpanPx": 640, "Compass.Y": 28, "Color.Ember": "FF9A4D", ... }
 *
 * Code asks FDragonUITune::F("Compass.SpanPx", 640.f): the file wins when it has the key, the
 * default in code otherwise. In non-Shipping builds the file is re-read when its mtime changes
 * (checked once a second by UDragonUISubsystem's tick), so layout is iterated on the mini without
 * recompiling, and the tuned values are committed back. DF.UiTuneReload forces a reload;
 * DF.UiTuneDump writes every key the code has asked for, with the value in use, to
 * Saved/UiTuneUsed.json (copy the lines you want into Tune.json).
 *
 * Per-frame use: prefer FDragonTuned (below), which caches the value until the file changes.
 * Game thread only.
 */
struct DRAGONFLIGHT_API FDragonUITune
{
	static float F(FName Key, float Default);
	/** A colour key ("Color.Ember"): "RRGGBB" / "RRGGBBAA" in sRGB, decoded by FDragonUIStyle::Token. */
	static FLinearColor Color(FName Key, const FLinearColor& Default);
	static bool Has(FName Key);

	/** Reads Content/UI/Tune.json now. False (and the old values kept) when it is missing or not valid JSON. */
	static bool Reload();
	/** Non-Shipping: reloads when the file's mtime changed; at most once per second. */
	static void TickHotReload(double NowSeconds);
	/** Changes on every successful reload. */
	static uint32 GetSerial();
	static FString FilePath();
	/** Every key asked for so far, with the value in use. */
	static bool DumpUsed(const FString& Path);

private:
	/** DragonFlight.UI.Core reads a temporary file instead of Content/UI/Tune.json (empty = the real file). */
	static void SetPathOverride(const FString& Path);
	friend class FDragonUICoreTest;
};

/** A cached tunable: `static FDragonTuned SpanPx(TEXT("Compass.SpanPx"), 640.f); ... SpanPx.Get()`. */
struct DRAGONFLIGHT_API FDragonTuned
{
	FDragonTuned(const TCHAR* InKey, float InDefault) : Key(InKey), Default(InDefault) {}
	float Get() const
	{
		const uint32 S = FDragonUITune::GetSerial();
		if (S != Serial || !bHave) { Value = FDragonUITune::F(Key, Default); Serial = S; bHave = true; }
		return Value;
	}
	operator float() const { return Get(); }

private:
	FName Key;
	float Default;
	mutable float Value = 0.f;
	mutable uint32 Serial = 0;
	mutable bool bHave = false;
};
