#include "UI/DragonUITune.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "UI/DragonUIStyle.h"
#include "HAL/FileManager.h"
#include "Misc/DateTime.h"
#include "Misc/Paths.h"
#include <string>

// Content/UI/Tune.json: live layout numbers (IMPL_M1C §2.6). Read with the project's own JSON
// parser (DragonCore::Json) so Tools and the game agree on what is valid: strict JSON, no comments.

namespace
{
	struct FTuneState
	{
		TMap<FName, float> Numbers;
		TMap<FName, FLinearColor> Colors;
		// What the code asked for, with the value in use (DF.UiTuneDump). Never pruned: a key is a name in code.
		TMap<FName, float> UsedNumbers;
		TMap<FName, FLinearColor> UsedColors;
		uint32 Serial = 0;
		FDateTime FileTime = FDateTime::MinValue();
		double LastCheck = -1.0e9;
		FString PathOverride;
		bool bTriedLoad = false;
	};

	FTuneState& State()
	{
		static FTuneState S;
		return S;
	}

	/** The first ask loads the file: the loading screen and tests can ask before the subsystem starts. */
	void EnsureLoaded()
	{
		FTuneState& S = State();
		if (S.bTriedLoad) return;
		S.bTriedLoad = true;
		FDragonUITune::Reload();
	}

	/** "RRGGBB" / "RRGGBBAA" (optional '#'): true and the colour (sRGB hex decoded, as every token) when valid. */
	bool ParseHex(const FString& In, FLinearColor& Out)
	{
		FString H = In.TrimStartAndEnd();
		if (H.StartsWith(TEXT("#"))) H.RightChopInline(1);
		if (H.Len() != 6 && H.Len() != 8) return false;
		for (const TCHAR C : H)
		{
			if (!FChar::IsHexDigit(C)) return false;
		}
		Out = FDragonUIStyle::Token(*H);
		return true;
	}

	FString ToHex(const FLinearColor& C)
	{
		// Back to the sRGB hex the token was written in (Token decodes it), alpha as coverage.
		const FColor S = C.ToFColor(true);
		const int32 A = FMath::Clamp(FMath::RoundToInt(C.A * 255.f), 0, 255);
		return FString::Printf(TEXT("%02X%02X%02X%02X"), S.R, S.G, S.B, A);
	}
}

float FDragonUITune::F(FName Key, float Default)
{
	EnsureLoaded();
	FTuneState& S = State();
	const float* Found = S.Numbers.Find(Key);
	const float V = Found ? *Found : Default;
#if !UE_BUILD_SHIPPING
	S.UsedNumbers.FindOrAdd(Key) = V;
#endif
	return V;
}

FLinearColor FDragonUITune::Color(FName Key, const FLinearColor& Default)
{
	EnsureLoaded();
	FTuneState& S = State();
	const FLinearColor* Found = S.Colors.Find(Key);
	const FLinearColor V = Found ? *Found : Default;
#if !UE_BUILD_SHIPPING
	S.UsedColors.FindOrAdd(Key) = V;
#endif
	return V;
}

bool FDragonUITune::Has(FName Key)
{
	EnsureLoaded();
	const FTuneState& S = State();
	return S.Numbers.Contains(Key) || S.Colors.Contains(Key);
}

bool FDragonUITune::Reload()
{
	FTuneState& S = State();
	S.bTriedLoad = true;
	const FString Path = FilePath();
	S.FileTime = IFileManager::Get().GetTimeStamp(*Path);

	std::string Utf8;
	if (!DragonBridge::ReadFileUtf8(Path, Utf8))
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] Tune.json: cannot read %s (code defaults are used)"), *Path);
		return false;
	}
	DragonCore::Json Root;
	std::string Error;
	if (!DragonCore::Json::Parse(Utf8, Root, &Error) || !Root.IsObject())
	{
		// Keep the old values: a half-typed edit during hot reload must not snap the layout to defaults.
		UE_LOG(LogDragon, Warning, TEXT("[UI] Tune.json: %s (kept the previous values)"),
			Error.empty() ? TEXT("not a JSON object") : *DragonBridge::ToF(Error));
		return false;
	}

	TMap<FName, float> Numbers;
	TMap<FName, FLinearColor> Colors;
	int32 Skipped = 0;
	for (size_t i = 0; i < Root.Size(); ++i)
	{
		const std::string& K = Root.KeyAt(i);
		if (K.empty() || K[0] == '_') continue;   // "_note" and other comments
		const DragonCore::Json& V = Root.ValueAt(i);
		const FString KeyF = DragonBridge::ToF(K);
		if (V.IsNumber())
		{
			Numbers.Add(FName(*KeyF), static_cast<float>(V.AsNumber()));
		}
		else if (V.IsString())
		{
			FLinearColor C;
			if (ParseHex(DragonBridge::ToF(V.AsString()), C)) Colors.Add(FName(*KeyF), C);
			else
			{
				++Skipped;
				UE_LOG(LogDragon, Warning, TEXT("[UI] Tune.json: '%s' is not a colour (RRGGBB or RRGGBBAA)"), *KeyF);
			}
		}
		else
		{
			++Skipped;
			UE_LOG(LogDragon, Warning, TEXT("[UI] Tune.json: '%s' must be a number or a colour string"), *KeyF);
		}
	}
	S.Numbers = MoveTemp(Numbers);
	S.Colors = MoveTemp(Colors);
	++S.Serial;
	if (S.Serial == 0) S.Serial = 1;   // FDragonTuned treats 0 as "never read"
	// Colours feed the style's token cache, which keys on this serial; fonts do not depend on Tune.json.
	UE_LOG(LogDragon, Log, TEXT("[UI] Tune.json: %d numbers, %d colours%s"), S.Numbers.Num(), S.Colors.Num(),
		Skipped ? *FString::Printf(TEXT(", %d skipped"), Skipped) : TEXT(""));
	return true;
}

void FDragonUITune::TickHotReload(double NowSeconds)
{
#if !UE_BUILD_SHIPPING
	FTuneState& S = State();
	if (NowSeconds - S.LastCheck < 1.0) return;
	S.LastCheck = NowSeconds;
	const FDateTime T = IFileManager::Get().GetTimeStamp(*FilePath());
	if (T == FDateTime::MinValue() || T == S.FileTime) return;
	if (Reload()) { UE_LOG(LogDragon, Display, TEXT("[UI] Tune.json changed: reloaded")); }
	else S.FileTime = T;   // a broken save: wait for the next change rather than retry every second
#endif
}

uint32 FDragonUITune::GetSerial()
{
	return State().Serial;
}

FString FDragonUITune::FilePath()
{
	const FTuneState& S = State();
	if (!S.PathOverride.IsEmpty()) return S.PathOverride;
	return FPaths::ProjectContentDir() / TEXT("UI/Tune.json");
}

bool FDragonUITune::DumpUsed(const FString& Path)
{
	const FTuneState& S = State();
	TArray<FName> Keys;
	S.UsedNumbers.GetKeys(Keys);
	TArray<FName> ColorKeys;
	S.UsedColors.GetKeys(ColorKeys);
	Keys.Sort(FNameLexicalLess());
	ColorKeys.Sort(FNameLexicalLess());

	DragonCore::Json Out = DragonCore::Json::MakeObject();
	Out.Set("_note", DragonCore::Json("Every Tune.json key the code asked for this run, with the value in use. Copy lines into Content/UI/Tune.json."));
	for (const FName& K : Keys) Out.Set(DragonBridge::ToStd(K.ToString()), DragonCore::Json(static_cast<double>(S.UsedNumbers[K])));
	for (const FName& K : ColorKeys) Out.Set(DragonBridge::ToStd(K.ToString()), DragonCore::Json(DragonBridge::ToStd(ToHex(S.UsedColors[K]))));
	const bool bOk = DragonBridge::WriteFileUtf8(Path, Out.Dump(2) + "\n");
	UE_LOG(LogDragon, Display, TEXT("[UI] tune dump: %d numbers, %d colours -> %s%s"), Keys.Num(), ColorKeys.Num(), *Path, bOk ? TEXT("") : TEXT(" (FAILED)"));
	return bOk;
}

void FDragonUITune::SetPathOverride(const FString& Path)
{
	FTuneState& S = State();
	S.PathOverride = Path;
	S.FileTime = FDateTime::MinValue();
}
