// DragonCore::Calendar: the game clock and the chapter calendar.

#include "dtest.h"
#include "Core/DragonCalendar.h"

namespace Cal = DragonCore::Calendar;

TEST_CASE("calendar: advance within a day")
{
	// 48 real minutes per day: one real second is 1/120 of a game hour
	const Cal::ClockStep S = Cal::Advance(10.0, 2, 60.0, 48.0);
	CHECK_NEAR(S.Hours, 10.5, 1e-12);
	CHECK_EQ(S.Day, 2);
	CHECK_EQ(S.DaysRolled, 0);
}

TEST_CASE("calendar: midnight rolls the day")
{
	const Cal::ClockStep S = Cal::Advance(23.9, 4, 30.0, 48.0);
	CHECK_EQ(S.Day, 5);
	CHECK_NEAR(S.Hours, 0.15, 1e-9);
	CHECK_EQ(S.DaysRolled, 1);
}

TEST_CASE("calendar: several midnights in one step")
{
	// 1 real minute per day: 150 s = 2.5 days
	const Cal::ClockStep S = Cal::Advance(12.0, 10, 150.0, 1.0);
	CHECK_EQ(S.DaysRolled, 3);   // 12:00 + 60 h = day +3, 00:00
	CHECK_EQ(S.Day, 13);
	CHECK_NEAR(S.Hours, 0.0, 1e-9);
	CHECK(S.Hours >= 0.0 && S.Hours < 24.0);

	const Cal::ClockStep T = Cal::Advance(6.0, 0, 3.0 * 60.0 + 30.0, 1.0);   // 3.5 days
	CHECK_EQ(T.DaysRolled, 3);
	CHECK_EQ(T.Day, 3);
	CHECK_NEAR(T.Hours, 18.0, 1e-9);
}

TEST_CASE("calendar: frozen clock and negative dt")
{
	Cal::ClockStep S = Cal::Advance(7.5, 3, 1000.0, 0.0);
	CHECK_EQ(S.Hours, 7.5);
	CHECK_EQ(S.Day, 3);
	CHECK_EQ(S.DaysRolled, 0);
	S = Cal::Advance(7.5, 3, 1000.0, -5.0);
	CHECK_EQ(S.Hours, 7.5);
	CHECK_EQ(S.DaysRolled, 0);
	S = Cal::Advance(7.5, 3, -50.0, 48.0);
	CHECK_EQ(S.Hours, 7.5);
	CHECK_EQ(S.Day, 3);
	CHECK_EQ(S.DaysRolled, 0);
}

TEST_CASE("calendar: out-of-range hours wrap without a rollover")
{
	Cal::ClockStep S = Cal::Advance(25.0, 1, 0.0, 48.0);
	CHECK_NEAR(S.Hours, 1.0, 1e-12);
	CHECK_EQ(S.Day, 1);
	CHECK_EQ(S.DaysRolled, 0);
	S = Cal::Advance(-1.0, 1, 0.0, 0.0);
	CHECK_NEAR(S.Hours, 23.0, 1e-12);
	CHECK_EQ(S.Day, 1);
	CHECK_EQ(S.DaysRolled, 0);
}

TEST_CASE("calendar: wrap hours")
{
	CHECK_EQ(Cal::WrapHours(0.0), 0.0);
	CHECK_EQ(Cal::WrapHours(23.5), 23.5);
	CHECK_EQ(Cal::WrapHours(24.0), 0.0);
	CHECK_EQ(Cal::WrapHours(49.5), 1.5);
	CHECK_EQ(Cal::WrapHours(-0.5), 23.5);
	CHECK_EQ(Cal::WrapHours(-48.0), 0.0);
	const double Tiny = Cal::WrapHours(-1e-17);
	CHECK(Tiny >= 0.0 && Tiny < 24.0);
	CHECK_EQ(Cal::WrapHours(std::nan("")), 0.0);   // NaN reads as midnight
}

TEST_CASE("calendar: rolled over")
{
	CHECK(Cal::RolledOver(23.95, 0.02));
	CHECK(!Cal::RolledOver(10.0, 10.5));
	CHECK(!Cal::RolledOver(10.0, 10.0));
	CHECK(!Cal::RolledOver(15.0, 3.0, true));   // a debug jump back is not a new day
	CHECK(Cal::RolledOver(15.0, 3.0, false));
}

TEST_CASE("calendar: format clock")
{
	CHECK_EQ_STR(Cal::FormatClock(7.0 + 5.0 / 60.0), "07:05");
	CHECK_EQ_STR(Cal::FormatClock(0.0), "00:00");
	CHECK_EQ_STR(Cal::FormatClock(15.5), "15:30");
	CHECK_EQ_STR(Cal::FormatClock(23.999), "23:59");   // floored, never 24:00
	CHECK_EQ_STR(Cal::FormatClock(9.0 + 59.9 / 60.0), "09:59");
	CHECK_EQ_STR(Cal::FormatClock(24.25), "00:15");
	CHECK_EQ_STR(Cal::FormatClock(-0.5), "23:30");
}

TEST_CASE("calendar: hour in span, including spans across midnight")
{
	CHECK(Cal::HourInSpan(12.0, 6.0, 18.0));
	CHECK(Cal::HourInSpan(6.0, 6.0, 18.0));    // From is inside
	CHECK(!Cal::HourInSpan(18.0, 6.0, 18.0));  // To is not
	CHECK(!Cal::HourInSpan(3.0, 6.0, 18.0));
	// night: 20..4
	CHECK(Cal::HourInSpan(23.0, 20.0, 4.0));
	CHECK(Cal::HourInSpan(0.0, 20.0, 4.0));
	CHECK(Cal::HourInSpan(3.99, 20.0, 4.0));
	CHECK(Cal::HourInSpan(20.0, 20.0, 4.0));
	CHECK(!Cal::HourInSpan(4.0, 20.0, 4.0));
	CHECK(!Cal::HourInSpan(12.0, 20.0, 4.0));
	// values outside [0, 24) wrap first
	CHECK(Cal::HourInSpan(25.0, 20.0, 4.0));
	CHECK(Cal::HourInSpan(-1.0, 20.0, 28.0));
	// whole day and empty spans
	CHECK(Cal::HourInSpan(13.0, 0.0, 24.0));
	CHECK(Cal::HourInSpan(0.0, 0.0, 24.0));
	CHECK(!Cal::HourInSpan(5.0, 5.0, 5.0));
}

TEST_CASE("calendar: default declination per act")
{
	CHECK_EQ(Cal::DefaultDeclinationForAct(0), -2.0);
	CHECK_EQ(Cal::DefaultDeclinationForAct(1), 20.0);
	CHECK_EQ(Cal::DefaultDeclinationForAct(2), 10.0);
	CHECK_EQ(Cal::DefaultDeclinationForAct(3), -2.0);
	CHECK_EQ(Cal::DefaultDeclinationForAct(-1), 18.0);
	CHECK_EQ(Cal::DefaultDeclinationForAct(4), 18.0);
}

TEST_CASE("calendar: chapter calendar add, replace, find, fallback")
{
	Cal::ChapterCalendar C;
	CHECK(C.Find("ch00_test") == nullptr);
	CHECK_EQ(C.DeclinationFor("ch00_test", 18.0), 18.0);

	Cal::ChapterDate D;
	D.ChapterId = "ch00_test";
	D.Act = 1;
	D.Declination = 20.0;
	D.StartDay = 4;
	D.LabelKey = "@cal.late_march";
	C.Add(D);
	Cal::ChapterDate E;
	E.ChapterId = "ch01";
	E.Act = 3;
	E.Declination = -2.0;
	E.SeasonShift = 0.4;
	C.Add(E);
	CHECK_EQ(C.All().size(), 2u);
	REQUIRE(C.Find("ch00_test") != nullptr);
	CHECK_EQ(C.Find("ch00_test")->StartDay, 4);
	CHECK_EQ_STR(C.Find("ch00_test")->LabelKey, "@cal.late_march");
	CHECK_EQ(C.DeclinationFor("ch01", 18.0), -2.0);
	CHECK_EQ(C.DeclinationFor("nope", 7.0), 7.0);

	// same id replaces in place
	D.Declination = 12.0;
	C.Add(D);
	CHECK_EQ(C.All().size(), 2u);
	CHECK_EQ(C.DeclinationFor("ch00_test", 18.0), 12.0);
	CHECK_EQ_STR(C.All()[0].ChapterId, "ch00_test");

	C.Clear();
	CHECK(C.All().empty());
	CHECK(C.Find("ch01") == nullptr);
}
