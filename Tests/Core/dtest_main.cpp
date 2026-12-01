// dtest's runner: linked into every test binary (see dtest.h and the Makefile).

#include "dtest.h"

int dtest::RunAll(const char* Filter)
{
	State& S = Get();
	int Ran = 0, FailedCases = 0;
	for (const Case& C : Registry())
	{
		if (Filter && *Filter && !std::strstr(C.Name, Filter)) continue;
		S.CurrentCase = C.Name;
		S.bCaseFailed = false;
		C.Body();
		++Ran;
		if (S.bCaseFailed) ++FailedCases;
	}
	std::printf("%s: %d case(s), %d check(s), %d failure(s) in %d case(s)\n",
		FailedCases ? "FAIL" : "ok", Ran, S.Checks, S.Failures, FailedCases);
	return FailedCases ? 1 : 0;
}

int main(int Argc, char** Argv)
{
	return dtest::RunAll(Argc > 1 ? Argv[1] : nullptr);
}
