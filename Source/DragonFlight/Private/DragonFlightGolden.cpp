#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonFlightModel.h"
#include "DragonCoreBridge.h"
#include "Misc/Paths.h"
#include <cstdio>
#include <cstdint>
#include <string>
#include <vector>

// THE FLIGHT PARITY GOLDEN (ROADMAP M2; IMPL_M2 §8.2; the frame table in DragonHuntVerify.h).
//
// FDragonFlightModel is driven with no world and no pawn by a fixed script of 600 frames, and every
// frame's state is written in C99 hex floats, so two runs agree only if every bit agrees. It is written
// BEFORE the M2 flight edit (§10 A) and compared after: the edit puts every restraint term behind
// "bR", and with a default FDragonFlightInput (no restraint) the model must run exactly its old
// instructions. Nothing in this file names FDragonFlightInput::Restraint, so the same source compiles
// against the unedited header and the edited one.

namespace
{
	/** C99 hex float: exact, so equal text means equal bits (doubles; floats widen without loss). */
	void AppendHex(std::string& Out, const char* Key, double V)
	{
		char Buf[64];
		std::snprintf(Buf, sizeof(Buf), " %s=%a", Key, V);
		Out += Buf;
	}

	void AppendInt(std::string& Out, const char* Key, int V)
	{
		char Buf[48];
		std::snprintf(Buf, sizeof(Buf), " %s=%d", Key, V);
		Out += Buf;
	}

	/** FNV-1a 64 over bytes (each golden line plus its '\n'). */
	uint64_t Fnv1a(uint64_t H, const std::string& S)
	{
		for (const char C : S)
		{
			H ^= static_cast<uint8_t>(C);
			H *= 0x100000001b3ull;
		}
		H ^= static_cast<uint8_t>('\n');
		H *= 0x100000001b3ull;
		return H;
	}

	void SplitLines(const std::string& Text, std::vector<std::string>& Out)
	{
		Out.clear();
		size_t Start = 0;
		while (Start < Text.size())
		{
			size_t End = Text.find('\n', Start);
			if (End == std::string::npos) End = Text.size();
			std::string Line = Text.substr(Start, End - Start);
			// A copy that went through a Windows editor must still compare equal.
			if (!Line.empty() && Line.back() == '\r') Line.pop_back();
			Out.push_back(Line);
			Start = End + 1;
		}
	}

	/** Runs the script; the lines (no newlines), the fnv line last. */
	void RunLines(std::vector<std::string>& Lines)
	{
		Lines.clear();
		Lines.reserve(DragonFlightGolden::Frames + 1);
		FDragonFlightModel Model;
		FVector PosM(0.0, 0.0, 300.0);
		uint64_t Hash = 0xcbf29ce484222325ull;
		std::string Line;
		for (int32 F = 0; F < DragonFlightGolden::Frames; ++F)
		{
			FDragonFlightInput In;
			bool bSnareNow = false;
			DragonFlightGolden::Script(F, In, bSnareNow);
			if (bSnareNow) Model.Snare(4.f);
			Model.Update(DragonFlightGolden::Dt, In, PosM);

			Line.clear();
			char Head[24];
			std::snprintf(Head, sizeof(Head), "f=%d", F);
			Line += Head;
			AppendHex(Line, "x", PosM.X);
			AppendHex(Line, "y", PosM.Y);
			AppendHex(Line, "z", PosM.Z);
			AppendHex(Line, "h", Model.Heading);
			AppendHex(Line, "as", Model.Airspeed);
			AppendHex(Line, "act", Model.ActiveSpeed);
			AppendHex(Line, "cv", Model.ClimbVel);
			AppendHex(Line, "roll", Model.CurrentRoll);
			AppendHex(Line, "pitch", Model.CurrentPitch);
			AppendHex(Line, "path", Model.PathAngle);
			AppendInt(Line, "mode", static_cast<int>(Model.Mode));
			AppendHex(Line, "knife", Model.KnifeAmount);
			AppendHex(Line, "snared", Model.Snared);
			AppendInt(Line, "rolldir", static_cast<int>(Model.RollDir));
			Hash = Fnv1a(Hash, Line);
			Lines.push_back(Line);
		}
		char Tail[40];
		std::snprintf(Tail, sizeof(Tail), "fnv=%016llx", static_cast<unsigned long long>(Hash));
		Lines.push_back(Tail);
	}
}

FString DragonFlightGolden::DefaultPath()
{
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("FlightGolden.txt"));
}

void DragonFlightGolden::Script(int32 F, FDragonFlightInput& In, bool& bSnareNow)
{
	// Keys as the pawn maps them (Docs/Controls.md, Data/Input/bindings.json): W Move +1, A Turn +1 (left),
	// Space Vertical +1, C Vertical -1, E KnifeWant -1 (right wing down), Q KnifeWant +1, F burst, X strafe right.
	In = FDragonFlightInput();
	bSnareNow = false;
	auto In_ = [F](int32 A, int32 B) { return F >= A && F <= B; };

	if (In_(0, 59)) In.Move = 1.f;                                   // cruise
	else if (In_(60, 119)) { In.Move = 1.f; In.Turn = 1.f; }         // turning
	else if (In_(120, 179)) { In.Move = 1.f; In.Vertical = 1.f; }    // trim climb
	// The table's "180-183 E tap" sits 6 frames before "190-219 E held": the roll gate (tap 0.26 s, gap 0.32 s)
	// reads that as a double-tap and rolls, and the knife edge never shows. E is held alone, so the golden
	// has a real knife edge; the double-tap roll comes from Q at 220-231 as the table has it.
	else if (In_(190, 219)) In.KnifeWant = -1;                       // E held: knife edge, right wing down
	else if (In_(220, 223)) In.KnifeWant = 1;                        // Q tap
	else if (In_(228, 231)) In.KnifeWant = 1;                        // Q tap again: the barrel roll
	// 232-299 F (burst). The table's "300-303 F tap" follows straight on, so a held F would never read as a
	// tap and the turbo gate would never arm; F lifts for 296-299 so the double-tap is a real one.
	else if (In_(232, 295)) In.bBurst = true;
	else if (In_(300, 303)) In.bBurst = true;                        // F tap
	else if (In_(308, 339)) In.bBurst = true;                        // F held: turbo
	else if (In_(340, 343)) In.Vertical = 1.f;                       // Space tap
	else if (In_(348, 400)) In.Vertical = 1.f;                       // Space held: zoom -> stall -> dive
	else if (In_(420, 479))
	{
		// Snared for 4 s, wrenching: the turn reverses every 6 frames (each reversal a SNARE_SHAKE crossing).
		bSnareNow = F == 420;
		In.Turn = (((F - 420) / 6) % 2 == 0) ? 1.f : -1.f;
	}
	else if (In_(480, 509)) In.Strafe = 1.f;                         // X: strafe right
	else if (F == 510) { In.bAlignRequest = true; In.CamYaw = 1.f; }  // face where the camera looks
	else if (In_(511, 539)) In.Vertical = -1.f;                      // C held: sink / drop
	// 180-189, 224-227, 296-299, 304-307, 344-347, 401-419, 540-599: nothing held.
}

FString DragonFlightGolden::Run()
{
	std::vector<std::string> Lines;
	RunLines(Lines);
	std::string Text;
	Text.reserve(Lines.size() * 260);
	for (const std::string& L : Lines)
	{
		Text += L;
		Text += '\n';
	}
	return DragonBridge::ToF(Text);
}

bool DragonFlightGolden::Write(const FString& Path)
{
	const FString Text = Run();
	const bool bOk = DragonBridge::WriteFileUtf8(Path, DragonBridge::ToStd(Text));
	if (bOk) { UE_LOG(LogDragon, Display, TEXT("[HuntTest] golden written frames=%d %s"), Frames, *Path); }
	else { UE_LOG(LogDragon, Error, TEXT("[HuntTest] golden: cannot write %s"), *Path); }
	return bOk;
}

bool DragonFlightGolden::Compare(const FString& Path, FString& OutFirstDiff)
{
	OutFirstDiff.Reset();
	std::string FileText;
	if (!DragonBridge::ReadFileUtf8(Path, FileText))
	{
		OutFirstDiff = FString::Printf(TEXT("no golden at %s (write it with -HuntSelfTest -FlightGoldenWrite before the flight edit)"), *Path);
		return false;
	}
	std::vector<std::string> Want, Got;
	SplitLines(FileText, Want);
	RunLines(Got);
	const size_t N = Want.size() > Got.size() ? Want.size() : Got.size();
	for (size_t i = 0; i < N; ++i)
	{
		const std::string& W = i < Want.size() ? Want[i] : std::string("<missing>");
		const std::string& G = i < Got.size() ? Got[i] : std::string("<missing>");
		if (W != G)
		{
			OutFirstDiff = FString::Printf(TEXT("line %d: expected %s got %s"), static_cast<int32>(i + 1), *DragonBridge::ToF(W), *DragonBridge::ToF(G));
			return false;
		}
	}
	return true;
}
