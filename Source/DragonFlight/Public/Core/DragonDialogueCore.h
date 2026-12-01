#pragma once

// UE-free (see DragonCoreTypes.h). Dialogue data (Data/Story/dialogue/<lang>/*.json), subtitle
// timing and layout (SYS_UI §5.12), the subtitle queue, and a WAV reader for the optional voice
// files (Content/Audio/VO/<lang>/<id>.wav). No voice is generated in M1B: lines are subtitles,
// and a wav plays only if one exists.

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	struct DialogueLine
	{
		std::string Id;                // "d.test.001"
		std::string Speaker;           // stable id ("npc_mor"); DragonIds gives the name
		std::string Text;              // UTF-8, the subtitle
		std::string Audio;             // relative to Content/Audio ("VO/en/d.test.001.wav"); "" = none
		std::string Mood;              // free text for the actor / TTS later ("calm", "wry")
		std::string Tag;               // shown before the text: "*in the old tongue*"
		double DurS = 0.0;             // > 0 overrides the computed subtitle time
		int Priority = 1;              // 0 urgent .. 3 ambient
		bool bInterrupt = false;       // clears lines on screen instead of queueing
		bool bAmbient = false;         // a bark: hidden beyond 80 m unless "Ambient chatter subtitles: All"
	};

	struct SpeakerInfo
	{
		std::string Id;
		int Colour = 0;                // 0..5, the subtitle speaker colour set
		std::string Role;              // key, "@role.mor" (the speaker card's role line)
		bool bWordless = false;        // the dragon: vocal sounds, no subtitle text
	};

	/**
	 * All dialogue for one language. Files merge in load order; a later definition of the same id
	 * replaces the earlier one (and is reported in OutWarnings so duplicates are caught).
	 *
	 * File format (IMPL_M1AB.md §5.4):
	 *   { "format": 1, "lang": "en",
	 *     "speakers": { "npc_mor": { "colour": 2, "role": "@role.mor" } },
	 *     "strings":  { "ch00.title": "A Test of the Runner" },
	 *     "lines":    { "d.test.001": { "speaker": "npc_mor", "text": "...", "audio": "", "mood": "calm",
	 *                                   "dur": 0, "priority": 1, "interrupt": false, "ambient": false, "tag": "" } } }
	 */
	class DialogueTable
	{
	public:
		bool LoadFile(const std::string& Utf8, const std::string& Context, std::vector<std::string>& OutErrors, std::vector<std::string>* OutWarnings = nullptr);
		void Clear();

		const DialogueLine* FindLine(const std::string& Id) const;
		/** A UI/story string by key, without the leading '@'. */
		const std::string* FindString(const std::string& Key) const;
		const SpeakerInfo* FindSpeaker(const std::string& Id) const;
		size_t NumLines() const { return Lines.size(); }
		std::vector<std::string> LineIds() const;
		std::vector<std::string> StringKeys() const;
		std::string Lang;

	private:
		std::map<std::string, DialogueLine> Lines;
		std::map<std::string, std::string> Strings;
		std::map<std::string, SpeakerInfo> Speakers;
	};

	/** Characters (Unicode code points, not bytes) in UTF-8 text. */
	size_t Utf8Length(const std::string& Utf8);

	/** SYS_UI §5.12: max(1.6 s, 0.065 s per character + 0.6 s, the voice clip's length). */
	double SubtitleSeconds(const std::string& Utf8Text, double VoiceSeconds = 0.0);

	/**
	 * Breaks text into lines of at most MaxChars code points at spaces (a word longer than MaxChars
	 * is split hard). More than MaxLines lines: the caller shows them as consecutive cards
	 * (SplitCards), never a third line.
	 */
	std::vector<std::string> SplitSubtitle(const std::string& Utf8Text, size_t MaxChars = 42);
	/** Groups SplitSubtitle's lines into cards of MaxLines lines each. */
	std::vector<std::vector<std::string>> SplitCards(const std::string& Utf8Text, size_t MaxChars = 42, size_t MaxLines = 2);

	/**
	 * What is on screen: at most MaxVisible lines; the oldest is pushed up and fades out over
	 * FadeS when a newer one needs its place (SYS_UI §5.12). Times are seconds of the caller's clock.
	 */
	class SubtitleQueue
	{
	public:
		struct Item
		{
			std::string LineId;
			double Age = 0.0;
			double Duration = 0.0;
			double Alpha = 1.0;        // fades in over 0.15 s, out over FadeS
			bool bLeaving = false;
		};

		size_t MaxVisible = 2;
		double FadeS = 0.3;

		/** Adds a line. bInterrupt: everything showing starts leaving now. */
		void Push(const std::string& LineId, double Duration, bool bInterrupt);
		/**
		 * Ages items; returns the ids of lines that FINISHED (their full duration elapsed) this tick.
		 * A line cut short (pushed up, interrupted, or dropped while waiting) is reported too, once,
		 * so nothing that waits on a line can wait forever.
		 */
		std::vector<std::string> Tick(double Dt);
		const std::vector<Item>& Items() const { return Visible; }
		/** Lines waiting for room (more than MaxVisible pushed at once). */
		size_t NumWaiting() const { return Waiting.size(); }
		bool IsBusy() const { return !Visible.empty() || !Waiting.empty(); }
		bool IsShowing(const std::string& LineId) const;
		void Clear();

	private:
		/** Moves waiting lines on screen while there is room (or the oldest has shown long enough to be pushed up). */
		void Promote();

		std::vector<Item> Visible;
		std::vector<Item> Waiting;
		std::vector<std::string> Done;   // lines that left early (pushed up, interrupted): reported by the next Tick
	};

	/** 16-bit PCM decoded from a WAV file. */
	struct WavData
	{
		int SampleRate = 0;
		int Channels = 0;
		std::vector<int16_t> Samples;  // interleaved
		double Seconds() const { return (SampleRate > 0 && Channels > 0) ? static_cast<double>(Samples.size()) / (SampleRate * Channels) : 0.0; }
	};

	/**
	 * Reads RIFF/WAVE: PCM 16-bit, or 32-bit float (converted), mono or stereo, any rate. Skips
	 * unknown chunks (LIST, bext...). Anything else is an error naming what was found.
	 */
	bool ParseWav(const std::vector<uint8_t>& Bytes, WavData& Out, std::string* OutError = nullptr);
}
