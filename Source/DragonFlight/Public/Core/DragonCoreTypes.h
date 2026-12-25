#pragma once

// UE-free core (Docs/Design/IMPL_M1AB.md, "Core rules"): standard C++17 only. These files are
// compiled into the game module AND by Tests/Core with Apple clang on the dev Mac, which cannot
// run UE. So: no UE headers, no exceptions (UE builds with -fno-exceptions: no throw/try, no
// std::stoi/stod), no RTTI, and no identifier that a UE macro would eat when the shared PCH is
// force-included (PI, check, verify, ensure, TEXT, IN, OUT, OPTIONAL, DELTA, SMALL_NUMBER...).

#include <cmath>
#include "DragonCompiler.h"
#include <cstdint>
#include <string>

namespace DragonCore
{
	constexpr double Pi = 3.14159265358979323846;

	/**
	 * A point or offset in METRES on UE axes (X east, Y south, Z up), the same frame as
	 * ADragonPawn::GetPosM(). Compass north is -Y (DragonPhotoDirector: bearing 0 = -Y).
	 */
	struct Vec3
	{
		double X = 0.0, Y = 0.0, Z = 0.0;

		Vec3() = default;
		Vec3(double InX, double InY, double InZ = 0.0) : X(InX), Y(InY), Z(InZ) {}

		Vec3 operator+(const Vec3& O) const { return Vec3(X + O.X, Y + O.Y, Z + O.Z); }
		Vec3 operator-(const Vec3& O) const { return Vec3(X - O.X, Y - O.Y, Z - O.Z); }
		Vec3 operator*(double S) const { return Vec3(X * S, Y * S, Z * S); }
		bool operator==(const Vec3& O) const { return X == O.X && Y == O.Y && Z == O.Z; }
		bool operator!=(const Vec3& O) const { return !(*this == O); }

		double Length() const { return std::sqrt(X * X + Y * Y + Z * Z); }
		double Length2D() const { return std::sqrt(X * X + Y * Y); }
	};

	inline double Dist(const Vec3& A, const Vec3& B) { return (A - B).Length(); }
	/** Horizontal distance: story "near" tests ignore height (height has its own aglMax/aglMin). */
	inline double Dist2D(const Vec3& A, const Vec3& B) { return (A - B).Length2D(); }
	inline Vec3 Lerp(const Vec3& A, const Vec3& B, double T) { return A + (B - A) * T; }
	inline double Clamp(double V, double Lo, double Hi) { return V < Lo ? Lo : (V > Hi ? Hi : V); }
	inline double Lerp(double A, double B, double T) { return A + (B - A) * T; }

	/** UE yaw in degrees of the horizontal direction From -> To (0 = +X, 90 = +Y). */
	inline double YawDegTo(const Vec3& From, const Vec3& To)
	{
		return std::atan2(To.Y - From.Y, To.X - From.X) * 180.0 / Pi;
	}

	/** Compass bearing in degrees [0, 360) of From -> To: 0 north (-Y), 90 east (+X). */
	inline double BearingDegTo(const Vec3& From, const Vec3& To)
	{
		double B = std::atan2(To.X - From.X, -(To.Y - From.Y)) * 180.0 / Pi;
		if (B < 0.0) B += 360.0;
		return B;
	}

	/** One of the eight winds for a bearing: "n", "ne", "e", "se", "s", "sw", "w", "nw" (string keys "dir.<x>"). */
	inline const char* CompassPoint(double BearingDeg)
	{
		static const char* const Names[8] = { "n", "ne", "e", "se", "s", "sw", "w", "nw" };
		double B = std::fmod(BearingDeg, 360.0);
		if (B < 0.0) B += 360.0;
		return Names[static_cast<int>((B + 22.5) / 45.0) % 8];
	}
}
