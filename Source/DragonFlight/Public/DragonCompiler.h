#pragma once

// Unreal makes hidden-variable warnings errors. Clang (the Mac build) and MSVC disagree about locals inside lambdas:
// MSVC also reports ones clang accepts. The Mac build still checks them, so MSVC's versions are off.
#if defined(_MSC_VER) && !defined(__clang__)
#pragma warning(disable : 4456 4457 4458 4459)
#endif
