#include "Core/DragonDialogueCore.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <initializer_list>

// UE-free (IMPL_M1AB.md §2). Dialogue files, subtitle timing/layout, the subtitle queue and a WAV
// reader. Everything here is unit-tested by Tests/Core/test_dialogue.cpp on the dev Mac.

namespace DragonCore
{
	namespace
	{
		/** Every loader ignores "_note"; anything else not in Allowed is an error (a typo must not pass silently). */
		void CheckKeys(const Json& Obj, std::initializer_list<const char*> Allowed, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			for (size_t I = 0; I < Obj.Size(); ++I)
			{
				const std::string& Key = Obj.KeyAt(I);
				if (Key == "_note") continue;
				bool bKnown = false;
				for (const char* A : Allowed)
				{
					if (Key == A) { bKnown = true; break; }
				}
				if (!bKnown) OutErrors.push_back(Where + ": unknown key '" + Key + "'");
			}
		}

		/** Optional string member: absent leaves Out alone; any other type is an error. */
		bool ReadStr(const Json& Obj, const char* Key, std::string& Out, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const Json* V = Obj.Find(Key);
			if (!V) return true;
			if (!V->IsString())
			{
				OutErrors.push_back(Where + ": '" + Key + "' must be a string");
				return false;
			}
			Out = V->AsString();
			return true;
		}

		bool ReadBool(const Json& Obj, const char* Key, bool& Out, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const Json* V = Obj.Find(Key);
			if (!V) return true;
			if (!V->IsBool())
			{
				OutErrors.push_back(Where + ": '" + Key + "' must be true or false");
				return false;
			}
			Out = V->AsBool();
			return true;
		}

		/** Optional number in [Lo, Hi]; bInteger also demands a whole number. */
		bool ReadNum(const Json& Obj, const char* Key, double& Out, double Lo, double Hi, bool bInteger, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const Json* V = Obj.Find(Key);
			if (!V) return true;
			const double N = V->AsNumber(0.0);
			if (!V->IsNumber() || N < Lo || N > Hi || (bInteger && std::floor(N) != N))
			{
				char Buf[96];
				std::snprintf(Buf, sizeof(Buf), "%s %g..%g", bInteger ? "a whole number" : "a number", Lo, Hi);
				OutErrors.push_back(Where + ": '" + Key + "' must be " + Buf);
				return false;
			}
			Out = N;
			return true;
		}

		inline bool IsContinuation(unsigned char C) { return (C & 0xC0) == 0x80; }

		/** Byte offset of the code point with index CodePoint (Utf8.size() when past the end). */
		size_t ByteOffsetOf(const std::string& Utf8, size_t CodePoint)
		{
			size_t Count = 0;
			for (size_t I = 0; I < Utf8.size(); ++I)
			{
				if (IsContinuation(static_cast<unsigned char>(Utf8[I]))) continue;
				if (Count == CodePoint) return I;
				++Count;
			}
			return Utf8.size();
		}

		uint32_t ReadU32(const std::vector<uint8_t>& B, size_t At)
		{
			return static_cast<uint32_t>(B[At]) | (static_cast<uint32_t>(B[At + 1]) << 8) | (static_cast<uint32_t>(B[At + 2]) << 16) | (static_cast<uint32_t>(B[At + 3]) << 24);
		}

		uint16_t ReadU16(const std::vector<uint8_t>& B, size_t At)
		{
			return static_cast<uint16_t>(B[At] | (B[At + 1] << 8));
		}

		bool Tag4(const std::vector<uint8_t>& B, size_t At, const char* Id)
		{
			return std::memcmp(&B[At], Id, 4) == 0;
		}

		/** A visible line may be pushed up by a newer one only after this long (the shortest subtitle time, SYS_UI §5.12), so it can be read at all. */
		constexpr double MinShowS = 1.6;
		/** SYS_UI §5.12: a line fades in over 150 ms. */
		constexpr double FadeInS = 0.15;
	}

	// =============================================================================================
	// DialogueTable
	// =============================================================================================

	bool DialogueTable::LoadFile(const std::string& Utf8, const std::string& Context, std::vector<std::string>& OutErrors, std::vector<std::string>* OutWarnings)
	{
		const size_t ErrorsBefore = OutErrors.size();
		Json Root;
		std::string ParseError;
		if (!Json::Parse(Utf8, Root, &ParseError))
		{
			OutErrors.push_back(Context + ": " + ParseError);
			return false;
		}
		if (!Root.IsObject())
		{
			OutErrors.push_back(Context + ": the file must be a JSON object");
			return false;
		}
		CheckKeys(Root, { "format", "lang", "speakers", "strings", "lines" }, Context, OutErrors);
		if (Root.Int("format", -1) != 1 || !Root["format"].IsNumber()) OutErrors.push_back(Context + ": 'format' must be 1");

		const Json& LangJ = Root["lang"];
		if (!LangJ.IsString() || LangJ.AsString().empty()) OutErrors.push_back(Context + ": 'lang' must be a language code such as \"en\"");
		else if (!Lang.empty() && LangJ.AsString() != Lang) OutErrors.push_back(Context + ": lang '" + LangJ.AsString() + "' does not match the table's '" + Lang + "'");

		// Parse into temporaries first: a broken file must not half-apply over good data.
		std::map<std::string, SpeakerInfo> NewSpeakers;
		std::map<std::string, std::string> NewStrings;
		std::map<std::string, DialogueLine> NewLines;

		if (const Json* SpeakersJ = Root.Find("speakers"))
		{
			if (!SpeakersJ->IsObject()) OutErrors.push_back(Context + ": 'speakers' must be an object");
			for (size_t I = 0; I < SpeakersJ->Size() && SpeakersJ->IsObject(); ++I)
			{
				const std::string& Id = SpeakersJ->KeyAt(I);
				if (Id == "_note") continue;
				const Json& S = SpeakersJ->ValueAt(I);
				const std::string Where = Context + ": speaker '" + Id + "'";
				if (!S.IsObject()) { OutErrors.push_back(Where + " must be an object"); continue; }
				CheckKeys(S, { "colour", "role", "wordless" }, Where, OutErrors);
				SpeakerInfo Info;
				Info.Id = Id;
				double Colour = 0.0;
				ReadNum(S, "colour", Colour, 0.0, 5.0, true, Where, OutErrors);
				Info.Colour = static_cast<int>(Colour);
				ReadStr(S, "role", Info.Role, Where, OutErrors);
				ReadBool(S, "wordless", Info.bWordless, Where, OutErrors);
				NewSpeakers[Id] = Info;
			}
		}

		if (const Json* StringsJ = Root.Find("strings"))
		{
			if (!StringsJ->IsObject()) OutErrors.push_back(Context + ": 'strings' must be an object");
			for (size_t I = 0; I < StringsJ->Size() && StringsJ->IsObject(); ++I)
			{
				const std::string& Key = StringsJ->KeyAt(I);
				if (Key == "_note") continue;
				const Json& V = StringsJ->ValueAt(I);
				if (!Key.empty() && Key[0] == '@') { OutErrors.push_back(Context + ": string key '" + Key + "' is written without its '@'"); continue; }
				if (!V.IsString()) { OutErrors.push_back(Context + ": string '" + Key + "' must be a string"); continue; }
				NewStrings[Key] = V.AsString();
			}
		}

		if (const Json* LinesJ = Root.Find("lines"))
		{
			if (!LinesJ->IsObject()) OutErrors.push_back(Context + ": 'lines' must be an object");
			for (size_t I = 0; I < LinesJ->Size() && LinesJ->IsObject(); ++I)
			{
				const std::string& Id = LinesJ->KeyAt(I);
				if (Id == "_note") continue;
				const Json& L = LinesJ->ValueAt(I);
				const std::string Where = Context + ": line '" + Id + "'";
				if (!L.IsObject()) { OutErrors.push_back(Where + " must be an object"); continue; }
				CheckKeys(L, { "speaker", "text", "audio", "mood", "dur", "priority", "interrupt", "ambient", "tag" }, Where, OutErrors);
				DialogueLine Line;
				Line.Id = Id;
				if (!L["speaker"].IsString() || L["speaker"].AsString().empty()) OutErrors.push_back(Where + ": 'speaker' must be a speaker id");
				else Line.Speaker = L["speaker"].AsString();
				if (!L["text"].IsString()) OutErrors.push_back(Where + ": 'text' must be a string");
				else Line.Text = L["text"].AsString();
				ReadStr(L, "audio", Line.Audio, Where, OutErrors);
				ReadStr(L, "mood", Line.Mood, Where, OutErrors);
				ReadStr(L, "tag", Line.Tag, Where, OutErrors);
				ReadNum(L, "dur", Line.DurS, 0.0, 600.0, false, Where, OutErrors);
				double Priority = 1.0;
				ReadNum(L, "priority", Priority, 0.0, 3.0, true, Where, OutErrors);
				Line.Priority = static_cast<int>(Priority);
				ReadBool(L, "interrupt", Line.bInterrupt, Where, OutErrors);
				ReadBool(L, "ambient", Line.bAmbient, Where, OutErrors);
				NewLines[Id] = Line;
			}
		}

		if (OutErrors.size() != ErrorsBefore) return false;

		// Merge in load order: later files win, but say so, because a duplicate id across files is
		// almost always a copy-paste slip.
		if (Lang.empty()) Lang = LangJ.AsString();
		for (auto& KV : NewSpeakers)
		{
			if (OutWarnings && Speakers.count(KV.first)) OutWarnings->push_back(Context + ": speaker '" + KV.first + "' redefined (the later definition wins)");
			Speakers[KV.first] = KV.second;
		}
		for (auto& KV : NewStrings)
		{
			if (OutWarnings && Strings.count(KV.first)) OutWarnings->push_back(Context + ": string '" + KV.first + "' redefined (the later definition wins)");
			Strings[KV.first] = KV.second;
		}
		for (auto& KV : NewLines)
		{
			if (OutWarnings && Lines.count(KV.first)) OutWarnings->push_back(Context + ": line '" + KV.first + "' redefined (the later definition wins)");
			Lines[KV.first] = KV.second;
		}
		return true;
	}

	void DialogueTable::Clear()
	{
		Lines.clear();
		Strings.clear();
		Speakers.clear();
		Lang.clear();
	}

	const DialogueLine* DialogueTable::FindLine(const std::string& Id) const
	{
		const auto It = Lines.find(Id);
		return It == Lines.end() ? nullptr : &It->second;
	}

	const std::string* DialogueTable::FindString(const std::string& Key) const
	{
		// Callers sometimes pass the reference form; accept both so "@ch00.title" cannot miss.
		const std::string Bare = (!Key.empty() && Key[0] == '@') ? Key.substr(1) : Key;
		const auto It = Strings.find(Bare);
		return It == Strings.end() ? nullptr : &It->second;
	}

	const SpeakerInfo* DialogueTable::FindSpeaker(const std::string& Id) const
	{
		const auto It = Speakers.find(Id);
		return It == Speakers.end() ? nullptr : &It->second;
	}

	std::vector<std::string> DialogueTable::LineIds() const
	{
		std::vector<std::string> Out;
		Out.reserve(Lines.size());
		for (const auto& KV : Lines) Out.push_back(KV.first);
		return Out;
	}

	std::vector<std::string> DialogueTable::StringKeys() const
	{
		std::vector<std::string> Out;
		Out.reserve(Strings.size());
		for (const auto& KV : Strings) Out.push_back(KV.first);
		return Out;
	}

	// =============================================================================================
	// Timing and layout
	// =============================================================================================

	size_t Utf8Length(const std::string& Utf8)
	{
		size_t N = 0;
		for (const char C : Utf8)
			if (!IsContinuation(static_cast<unsigned char>(C))) ++N;
		return N;
	}

	double SubtitleSeconds(const std::string& Utf8Text, double VoiceSeconds)
	{
		const double Read = 0.065 * static_cast<double>(Utf8Length(Utf8Text)) + 0.6;
		return std::max(std::max(1.6, Read), VoiceSeconds);
	}

	std::vector<std::string> SplitSubtitle(const std::string& Utf8Text, size_t MaxChars)
	{
		if (MaxChars == 0) MaxChars = 1;
		std::vector<std::string> Out;
		std::string Cur;
		size_t CurLen = 0;
		auto Flush = [&Out, &Cur, &CurLen]()
		{
			if (CurLen == 0) return;
			Out.push_back(Cur);
			Cur.clear();
			CurLen = 0;
		};

		size_t I = 0;
		while (I < Utf8Text.size())
		{
			const char C = Utf8Text[I];
			// An author's own line break is kept as a break; other whitespace only separates words.
			if (C == '\n') { Flush(); ++I; continue; }
			if (C == ' ' || C == '\t' || C == '\r') { ++I; continue; }
			size_t J = I;
			while (J < Utf8Text.size() && Utf8Text[J] != ' ' && Utf8Text[J] != '\t' && Utf8Text[J] != '\r' && Utf8Text[J] != '\n') ++J;
			std::string Word = Utf8Text.substr(I, J - I);
			I = J;
			size_t WordLen = Utf8Length(Word);
			if (CurLen > 0 && CurLen + 1 + WordLen <= MaxChars)
			{
				Cur += ' ';
				Cur += Word;
				CurLen += 1 + WordLen;
				continue;
			}
			Flush();
			// A word longer than a line (a URL, a run of letters) is cut at code points, never mid-character.
			while (WordLen > MaxChars)
			{
				const size_t Cut = ByteOffsetOf(Word, MaxChars);
				Out.push_back(Word.substr(0, Cut));
				Word.erase(0, Cut);
				WordLen -= MaxChars;
			}
			Cur = Word;
			CurLen = WordLen;
		}
		Flush();
		return Out;
	}

	std::vector<std::vector<std::string>> SplitCards(const std::string& Utf8Text, size_t MaxChars, size_t MaxLines)
	{
		if (MaxLines == 0) MaxLines = 1;
		const std::vector<std::string> Rows = SplitSubtitle(Utf8Text, MaxChars);
		std::vector<std::vector<std::string>> Cards;
		for (size_t I = 0; I < Rows.size(); ++I)
		{
			if (I % MaxLines == 0) Cards.emplace_back();
			Cards.back().push_back(Rows[I]);
		}
		return Cards;
	}

	// =============================================================================================
	// SubtitleQueue
	//
	// Room is counted in lines that are NOT leaving: a line that is pushed up keeps fading in its
	// old place while the new one appears below it (SYS_UI §5.12). A line that leaves early (pushed
	// up, interrupted, or dropped from the waiting list by an interrupt) is still reported by the
	// next Tick as finished: the story's "said" conditions and Listen beats wait on that report,
	// and a line that never reports would soft-lock them.
	// =============================================================================================

	void SubtitleQueue::Push(const std::string& LineId, double Duration, bool bInterrupt)
	{
		Item New;
		New.LineId = LineId;
		New.Duration = std::max(0.0, Duration);
		New.Alpha = 0.0;
		if (bInterrupt)
		{
			for (Item& V : Visible)
			{
				if (V.bLeaving) continue;
				V.bLeaving = true;
				Done.push_back(V.LineId);
			}
			for (const Item& W : Waiting) Done.push_back(W.LineId);
			Waiting.clear();
			Visible.push_back(New);
			return;
		}
		Waiting.push_back(New);
		Promote();
	}

	void SubtitleQueue::Promote()
	{
		while (!Waiting.empty())
		{
			size_t Showing = 0;
			Item* Oldest = nullptr;
			for (Item& V : Visible)
			{
				if (V.bLeaving) continue;
				++Showing;
				if (!Oldest) Oldest = &V;
			}
			if (Showing >= MaxVisible)
			{
				// Push the oldest up only once it has been readable for a moment; lines pushed in
				// the same instant wait their turn instead of flashing past.
				if (!Oldest || Oldest->Age < MinShowS) return;
				Oldest->bLeaving = true;
				Done.push_back(Oldest->LineId);
			}
			Visible.push_back(Waiting.front());
			Waiting.erase(Waiting.begin());
		}
	}

	std::vector<std::string> SubtitleQueue::Tick(double Dt)
	{
		std::vector<std::string> Finished;
		Finished.swap(Done);
		if (Dt < 0.0) Dt = 0.0;
		const double FadeRate = FadeS > 0.0 ? Dt / FadeS : 1.0;
		for (size_t I = 0; I < Visible.size();)
		{
			Item& V = Visible[I];
			if (V.bLeaving)
			{
				V.Alpha -= FadeRate;
				if (V.Alpha <= 0.0)
				{
					Visible.erase(Visible.begin() + static_cast<std::ptrdiff_t>(I));
					continue;
				}
				++I;
				continue;
			}
			V.Age += Dt;
			V.Alpha = std::min(1.0, V.Age / FadeInS);
			if (V.Age >= V.Duration)
			{
				V.bLeaving = true;
				Finished.push_back(V.LineId);
			}
			++I;
		}
		Promote();
		// A promotion can push a line up; report it this tick rather than one frame late.
		for (const std::string& Id : Done) Finished.push_back(Id);
		Done.clear();
		return Finished;
	}

	bool SubtitleQueue::IsShowing(const std::string& LineId) const
	{
		for (const Item& V : Visible)
			if (!V.bLeaving && V.LineId == LineId) return true;
		for (const Item& W : Waiting)
			if (W.LineId == LineId) return true;
		return false;
	}

	void SubtitleQueue::Clear()
	{
		Visible.clear();
		Waiting.clear();
		Done.clear();
	}

	// =============================================================================================
	// WAV
	// =============================================================================================

	bool ParseWav(const std::vector<uint8_t>& Bytes, WavData& Out, std::string* OutError)
	{
		Out = WavData();
		auto Fail = [OutError](const std::string& Why)
		{
			if (OutError) *OutError = Why;
			return false;
		};
		if (Bytes.size() < 12 || !Tag4(Bytes, 0, "RIFF") || !Tag4(Bytes, 8, "WAVE")) return Fail("not a RIFF/WAVE file");

		bool bHaveFmt = false;
		uint16_t Format = 0, NumCh = 0, Bits = 0, BlockAlign = 0;
		uint32_t Rate = 0;
		size_t DataAt = 0, DataSize = 0;
		bool bHaveData = false;

		size_t At = 12;
		while (At + 8 <= Bytes.size())
		{
			const uint32_t Size = ReadU32(Bytes, At + 4);
			const size_t Body = At + 8;
			const size_t Avail = Bytes.size() - Body;
			if (Tag4(Bytes, At, "fmt "))
			{
				if (Size < 16 || Avail < 16) return Fail("fmt chunk too short");
				Format = ReadU16(Bytes, Body);
				NumCh = ReadU16(Bytes, Body + 2);
				Rate = ReadU32(Bytes, Body + 4);
				BlockAlign = ReadU16(Bytes, Body + 12);
				Bits = ReadU16(Bytes, Body + 14);
				// WAVE_FORMAT_EXTENSIBLE: the real format is the first two bytes of the sub-format GUID.
				if (Format == 0xFFFE)
				{
					if (Size < 40 || Avail < 40) return Fail("extensible fmt chunk too short");
					Format = ReadU16(Bytes, Body + 24);
				}
				bHaveFmt = true;
			}
			else if (Tag4(Bytes, At, "data"))
			{
				DataAt = Body;
				// Streaming writers leave the size at 0 or 0xFFFFFFFF: take what is there.
				DataSize = (Size == 0 || Size > Avail) ? Avail : Size;
				bHaveData = true;
				if (bHaveFmt) break;
			}
			// Everything else (LIST, bext, cue, fact...) is skipped. Chunks are padded to even sizes.
			const size_t Next = Body + static_cast<size_t>(Size) + (Size & 1u);
			if (Next <= At || Size > Avail) break;
			At = Next;
		}
		if (!bHaveFmt) return Fail("no fmt chunk");
		if (!bHaveData) return Fail("no data chunk");
		if (NumCh != 1 && NumCh != 2) return Fail("unsupported channel count " + std::to_string(NumCh) + " (mono or stereo only)");
		if (Rate == 0) return Fail("sample rate 0");

		if (Format == 1 && Bits == 16)
		{
			const size_t Frame = 2u * NumCh;
			if (BlockAlign != 0 && BlockAlign != Frame) return Fail("PCM 16-bit with block align " + std::to_string(BlockAlign));
			const size_t N = (DataSize / Frame) * NumCh;
			Out.Samples.resize(N);
			for (size_t I = 0; I < N; ++I) Out.Samples[I] = static_cast<int16_t>(ReadU16(Bytes, DataAt + I * 2));
		}
		else if (Format == 3 && Bits == 32)
		{
			const size_t Frame = 4u * NumCh;
			const size_t N = (DataSize / Frame) * NumCh;
			Out.Samples.resize(N);
			for (size_t I = 0; I < N; ++I)
			{
				const uint32_t U = ReadU32(Bytes, DataAt + I * 4);
				float F = 0.f;
				std::memcpy(&F, &U, sizeof(F));
				if (!(F == F)) F = 0.f;   // NaN
				const double C = Clamp(static_cast<double>(F), -1.0, 1.0);
				Out.Samples[I] = static_cast<int16_t>(std::lround(C * 32767.0));
			}
		}
		else
		{
			const char* Kind = Format == 1 ? "PCM" : Format == 3 ? "float" : "format";
			return Fail(std::string("unsupported: ") + Kind + " " + std::to_string(Format == 1 || Format == 3 ? Bits : Format) + (Format == 1 || Format == 3 ? "-bit" : "") + " (PCM 16-bit or float 32-bit only)");
		}
		Out.SampleRate = static_cast<int>(Rate);
		Out.Channels = NumCh;
		return true;
	}
}
