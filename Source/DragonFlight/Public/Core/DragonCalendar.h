#pragma once

// UE-free (see DragonCoreTypes.h). The game clock and the chapter calendar (STORY_BIBLE §4.3,
// ROADMAP C18): Saga mode pins the sun's declination per chapter; free flight leaves ADragonSky's
// own Declination (18) untouched, which is what keeps the AutoShot gallery pixel-stable.

#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Calendar
	{
		/** The result of advancing the clock: new hour, new day index, and how many midnights passed. */
		struct ClockStep
		{
			double Hours = 0.0;      // [0, 24)
			int64_t Day = 0;
			int DaysRolled = 0;      // midnights crossed by this step (0 for a frozen clock)
		};

		/**
		 * Advances Hours by DtSeconds of real time when a game day lasts DayLengthMinutes real
		 * minutes (ADragonSky::DayLengthMinutes, 48 by default). DayLengthMinutes <= 0 freezes the
		 * clock. Negative Dt is treated as 0. Hours outside [0, 24) are wrapped first (wrapping
		 * does not count as a rollover).
		 */
		ClockStep Advance(double Hours, int64_t Day, double DtSeconds, double DayLengthMinutes);

		/**
		 * True when an externally driven clock (the sky's Tick) moved forward through midnight:
		 * NewHours < PrevHours, with both in [0, 24). A debug jump backwards (TimeOfDay 3 at 15:00)
		 * is not a rollover; callers that know they jumped pass bJump = true.
		 */
		bool RolledOver(double PrevHours, double NewHours, bool bJump = false);

		/** Wraps any hour value into [0, 24). */
		double WrapHours(double Hours);

		/** "07:05" (hours and minutes, minutes floored). */
		std::string FormatClock(double Hours);

		/** Hour H lies in the span From..To, which may wrap midnight (From 20, To 4 = night). */
		bool HourInSpan(double H, double From, double To);

		/** One chapter's date: what the sky does while the chapter is current. */
		struct ChapterDate
		{
			std::string ChapterId;        // "ch00_test"
			int Act = 0;                  // 0 prologue, 1-3 the acts, -1 unknown
			double Declination = 18.0;    // degrees: the sun's path (ADragonSky::Declination)
			double SeasonShift = 0.0;     // 0..1, Act III's southward creep of the snow line (read by M5+)
			int StartDay = 0;             // the chapter begins on this saga day (for the journal)
			std::string LabelKey;         // "@cal.late_march" (display only)
		};

		/**
		 * The bible's declination per act when a chapter gives none: prologue -2, Act I +20,
		 * Act II +10, Act III -2; anything else 18 (today's free-flight value).
		 */
		double DefaultDeclinationForAct(int Act);

		/** All chapters' dates, from story.json (each chapter's "calendar" block). */
		class ChapterCalendar
		{
		public:
			void Clear() { Dates.clear(); }
			/** Adds or replaces the entry with the same ChapterId. */
			void Add(const ChapterDate& Date);
			const ChapterDate* Find(const std::string& ChapterId) const;
			/** The chapter's declination, or Fallback when the chapter is unknown. */
			double DeclinationFor(const std::string& ChapterId, double Fallback) const;
			const std::vector<ChapterDate>& All() const { return Dates; }

		private:
			std::vector<ChapterDate> Dates;
		};
	}
}
