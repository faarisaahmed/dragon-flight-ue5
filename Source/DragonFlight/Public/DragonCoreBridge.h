#pragma once

#include "CoreMinimal.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Misc/FileHelper.h"
#include <string>

/**
 * Conversions between the UE-free core (Source/DragonFlight/Public/Core, std types, metres) and UE
 * types. Header-only and complete: every UE wrapper uses these, so there is one way to cross.
 * Never `using namespace DragonCore` in a UE file: its type names (Json, Vec3...) are short on
 * purpose and would collide.
 */
namespace DragonBridge
{
	/** FString -> UTF-8 std::string. */
	inline std::string ToStd(const FString& S)
	{
		const FTCHARToUTF8 Conv(*S);
		return std::string(Conv.Get(), Conv.Length());
	}

	/** UTF-8 std::string -> FString. */
	inline FString ToF(const std::string& S)
	{
		const FUTF8ToTCHAR Conv(S.data(), static_cast<int32>(S.size()));
		return FString(Conv.Length(), Conv.Get());
	}

	inline FName ToName(const std::string& S) { return S.empty() ? NAME_None : FName(*ToF(S)); }
	inline std::string ToStd(FName N) { return N.IsNone() ? std::string() : ToStd(N.ToString()); }

	/** Core metres -> UE metres (same axes; FVector so it can be multiplied by DragonUnits::M). */
	inline FVector ToFVector(const DragonCore::Vec3& V) { return FVector(V.X, V.Y, V.Z); }
	inline DragonCore::Vec3 ToVec3(const FVector& V) { return DragonCore::Vec3(V.X, V.Y, V.Z); }

	/**
	 * Reads a whole file as raw bytes into a std::string (UTF-8 stays UTF-8: no TCHAR round trip).
	 * False when it cannot be read.
	 */
	inline bool ReadFileUtf8(const FString& Path, std::string& Out)
	{
		TArray<uint8> Bytes;
		if (!FFileHelper::LoadFileToArray(Bytes, *Path, FILEREAD_Silent)) return false;
		Out.assign(reinterpret_cast<const char*>(Bytes.GetData()), static_cast<size_t>(Bytes.Num()));
		return true;
	}

	/** Writes UTF-8 bytes exactly (no BOM). */
	inline bool WriteFileUtf8(const FString& Path, const std::string& Utf8)
	{
		TArray<uint8> Bytes;
		Bytes.Append(reinterpret_cast<const uint8*>(Utf8.data()), static_cast<int32>(Utf8.size()));
		return FFileHelper::SaveArrayToFile(Bytes, *Path);
	}
}
