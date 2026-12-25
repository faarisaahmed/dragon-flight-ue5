#include "Core/DragonCalendar.h"
#include "DragonCompiler.h"

#include <cmath>
#include <cstdio>

namespace DragonCore
{
	namespace Calendar
	{
		double WrapHours(double Hours)
		{
			if (!std::isfinite(Hours)) return 0.0;
			double H = std::fmod(Hours, 24.0);
			if (H < 0.0) H += 24.0;
			// -1e-17 + 24 rounds to exactly 24.0, which is outside [0, 24).
			if (H >= 24.0) H = 0.0;
			return H;
		}

		ClockStep Advance(double Hours, int64_t Day, double DtSeconds, double DayLengthMinutes)
		{
			ClockStep S;
			S.Hours = WrapHours(Hours);
			S.Day = Day;
			if (!(DayLengthMinutes > 0.0) || !(DtSeconds > 0.0) || !std::isfinite(DtSeconds)) return S;   // frozen, or nothing to do

			// A game day is DayLengthMinutes real minutes, so one real second is 24 / (60 * L) game hours.
			const double H = S.Hours + DtSeconds * 24.0 / (DayLengthMinutes * 60.0);
			const double Rolled = std::floor(H / 24.0);
			double NewHours = H - Rolled * 24.0;
			int64_t Days = static_cast<int64_t>(Rolled);
			// floor/subtract can land a hair outside [0, 24) when H is just below a multiple of 24.
			if (NewHours >= 24.0) { NewHours -= 24.0; ++Days; }
			if (NewHours < 0.0) NewHours = 0.0;
			S.Hours = NewHours;
			S.Day = Day + Days;
			S.DaysRolled = static_cast<int>(Days);
			return S;
		}

		bool RolledOver(double PrevHours, double NewHours, bool bJump)
		{
			if (bJump) return false;
			return WrapHours(NewHours) < WrapHours(PrevHours);
		}

		std::string FormatClock(double Hours)
		{
			// The epsilon keeps 7:05 (7.08333...) from reading 07:04 through float error; it is
			// far below a minute, so flooring still means "the minute that has begun".
			const long long Minutes = static_cast<long long>(std::floor(WrapHours(Hours) * 60.0 + 1e-6));
			const int H = static_cast<int>((Minutes / 60) % 24);
			const int M = static_cast<int>(Minutes % 60);
			char Buf[16];
			std::snprintf(Buf, sizeof(Buf), "%02d:%02d", H, M);
			return Buf;
		}

		bool HourInSpan(double H, double From, double To)
		{
			// A span of a whole day or more ({"from":0,"to":24}) is always true; otherwise it is
			// the half-open [From, To) on the clock face, so 20..4 holds 23:00 and 03:59 but not 04:00.
			if (std::fabs(To - From) >= 24.0) return true;
			const double Hw = WrapHours(H);
			const double Fw = WrapHours(From);
			const double Tw = WrapHours(To);
			if (Fw == Tw) return false;
			if (Fw < Tw) return Hw >= Fw && Hw < Tw;
			return Hw >= Fw || Hw < Tw;
		}

		double DefaultDeclinationForAct(int Act)
		{
			switch (Act)
			{
			case 0: return -2.0;    // prologue: late winter, low sun
			case 1: return 20.0;    // Act I: high summer
			case 2: return 10.0;    // Act II: late summer into autumn
			case 3: return -2.0;    // Act III: the year turns back to winter
			default: return 18.0;   // free flight's value (ADragonSky::Declination)
			}
		}

		void ChapterCalendar::Add(const ChapterDate& Date)
		{
			for (ChapterDate& D : Dates)
			{
				if (D.ChapterId == Date.ChapterId)
				{
					D = Date;
					return;
				}
			}
			Dates.push_back(Date);
		}

		const ChapterDate* ChapterCalendar::Find(const std::string& ChapterId) const
		{
			for (const ChapterDate& D : Dates)
				if (D.ChapterId == ChapterId) return &D;
			return nullptr;
		}

		double ChapterCalendar::DeclinationFor(const std::string& ChapterId, double Fallback) const
		{
			const ChapterDate* D = Find(ChapterId);
			return D ? D->Declination : Fallback;
		}
	}
}
