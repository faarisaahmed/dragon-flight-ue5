#pragma once

// dtest: a tiny self-contained test framework for Tests/Core (no downloads, no exceptions, no RTTI).
//
//   #include "dtest.h"
//   TEST_CASE("calendar: midnight rolls the day")
//   {
//       auto S = DragonCore::Calendar::Advance(23.9, 4, 30.0, 48.0);
//       CHECK(S.Day == 5);
//       CHECK_NEAR(S.Hours, 0.15, 1e-9);
//       REQUIRE(S.DaysRolled == 1);   // stops this test case on failure
//   }
//
// Each test_*.cpp is linked with dtest_main.cpp into its own binary (see Makefile); a binary runs
// all its cases, prints failures as file:line, and exits non-zero if any check failed.
// ./build/test_x "calendar"  runs only cases whose name contains "calendar".

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace dtest
{
	using Fn = void (*)();

	struct Case
	{
		const char* Name;
		const char* File;
		int Line;
		Fn Body;
	};

	inline std::vector<Case>& Registry()
	{
		static std::vector<Case> R;
		return R;
	}

	struct State
	{
		int Checks = 0;
		int Failures = 0;
		bool bCaseFailed = false;
		const char* CurrentCase = "";
	};

	inline State& Get()
	{
		static State S;
		return S;
	}

	struct Registrar
	{
		Registrar(const char* Name, const char* File, int Line, Fn Body) { Registry().push_back(Case{ Name, File, Line, Body }); }
	};

	inline bool Report(bool bOk, const char* Expr, const char* File, int Line, const std::string& Extra = std::string())
	{
		State& S = Get();
		++S.Checks;
		if (bOk) return true;
		++S.Failures;
		S.bCaseFailed = true;
		std::printf("%s:%d: FAILED in \"%s\": %s%s%s\n", File, Line, S.CurrentCase, Expr, Extra.empty() ? "" : "\n    ", Extra.c_str());
		return false;
	}

	inline std::string Num(double V)
	{
		char B[64];
		std::snprintf(B, sizeof(B), "%.17g", V);
		return B;
	}

	/** Runs every registered case whose name contains Filter (nullptr: all). Returns the exit code. */
	int RunAll(const char* Filter);
}

#define DTEST_CAT2(A, B) A##B
#define DTEST_CAT(A, B) DTEST_CAT2(A, B)

#define TEST_CASE(Name) \
	static void DTEST_CAT(dtest_case_, __LINE__)(); \
	static ::dtest::Registrar DTEST_CAT(dtest_reg_, __LINE__)(Name, __FILE__, __LINE__, &DTEST_CAT(dtest_case_, __LINE__)); \
	static void DTEST_CAT(dtest_case_, __LINE__)()

/** Records a failure and carries on. */
#define CHECK(Expr) ((void)::dtest::Report(static_cast<bool>(Expr), #Expr, __FILE__, __LINE__))
/** Records a failure and leaves the test case. */
#define REQUIRE(Expr) do { if (!::dtest::Report(static_cast<bool>(Expr), #Expr, __FILE__, __LINE__)) return; } while (0)
/** CHECK with a message (std::string or const char*) printed on failure. */
#define CHECK_MSG(Expr, Msg) ((void)::dtest::Report(static_cast<bool>(Expr), #Expr, __FILE__, __LINE__, std::string(Msg)))
#define REQUIRE_MSG(Expr, Msg) do { if (!::dtest::Report(static_cast<bool>(Expr), #Expr, __FILE__, __LINE__, std::string(Msg))) return; } while (0)
/** Equality that prints both sides (for anything std::to_string or std::string can show, use CHECK_EQ_STR for strings). */
#define CHECK_EQ(A, B) ((void)::dtest::Report((A) == (B), #A " == " #B, __FILE__, __LINE__, "left " + ::dtest::Num(static_cast<double>(A)) + ", right " + ::dtest::Num(static_cast<double>(B))))
#define CHECK_EQ_STR(A, B) ((void)::dtest::Report(std::string(A) == std::string(B), #A " == " #B, __FILE__, __LINE__, "left \"" + std::string(A) + "\", right \"" + std::string(B) + "\""))
#define CHECK_NEAR(A, B, Tol) ((void)::dtest::Report(std::fabs(static_cast<double>(A) - static_cast<double>(B)) <= (Tol), #A " ~= " #B, __FILE__, __LINE__, "left " + ::dtest::Num(static_cast<double>(A)) + ", right " + ::dtest::Num(static_cast<double>(B))))
