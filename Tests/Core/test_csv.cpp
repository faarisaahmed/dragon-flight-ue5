// DragonCore::CsvTable: the reader behind Content/UI/Strings/*.csv.

#include "dtest.h"
#include "Core/DragonCsv.h"

using DragonCore::CsvTable;

TEST_CASE("csv: header, rows, columns, cells")
{
	CsvTable T;
	std::string Err;
	REQUIRE_MSG(CsvTable::Parse("id,text,notes\nwarm.lower,Lower,\nwarm.close,Close,a note\n", T, &Err), Err);
	CHECK_EQ(T.Header.size(), 3u);
	CHECK_EQ(T.NumRows(), 2u);
	CHECK_EQ(T.Column("id"), 0);
	CHECK_EQ(T.Column("notes"), 2);
	CHECK_EQ(T.Column("missing"), -1);
	CHECK_EQ_STR(T.Cell(0, "text"), "Lower");
	CHECK_EQ_STR(T.Cell(0, "notes"), "");
	CHECK_EQ_STR(T.Cell(1, 2), "a note");
	// out of range reads as ""
	CHECK_EQ_STR(T.Cell(2, 0), "");
	CHECK_EQ_STR(T.Cell(0, -1), "");
	CHECK_EQ_STR(T.Cell(0, 7), "");
	CHECK_EQ_STR(T.Cell(0, "missing"), "");
}

TEST_CASE("csv: quotes, escaped quotes, commas and newlines inside quotes")
{
	CsvTable T;
	std::string Err;
	const std::string Src =
		"id,text\n"
		"a,\"one, two\"\n"
		"b,\"say \"\"hi\"\"\"\n"
		"c,\"line one\nline two\"\n"
		"d,\"\"\n"
		"\"e\",plain\n";
	REQUIRE_MSG(CsvTable::Parse(Src, T, &Err), Err);
	REQUIRE(T.NumRows() == 5u);
	CHECK_EQ_STR(T.Cell(0, 1), "one, two");
	CHECK_EQ_STR(T.Cell(1, 1), "say \"hi\"");
	CHECK_EQ_STR(T.Cell(2, 1), "line one\nline two");
	CHECK_EQ_STR(T.Cell(3, 1), "");
	CHECK_EQ_STR(T.Cell(4, 0), "e");
}

TEST_CASE("csv: comments, blank lines, BOM, CRLF, no final newline")
{
	CsvTable T;
	std::string Err;
	const std::string Src =
		"\xEF\xBB\xBF# Places, the stable ids\r\n"
		"\r\n"
		"id,display\r\n"
		"# a comment between rows\r\n"
		"place_vardvik,Varðvík\r\n"
		"   \r\n"
		"place_hagey,\"Hagey\r\nnorth\"\r\n"
		"\"#not_a_comment\",x";
	REQUIRE_MSG(CsvTable::Parse(Src, T, &Err), Err);
	CHECK_EQ_STR(T.Header[0], "id");   // the BOM is not part of the first column name
	CHECK_EQ(T.Column("id"), 0);
	REQUIRE(T.NumRows() == 3u);
	CHECK_EQ_STR(T.Cell(0, "display"), "Varðvík");
	CHECK_EQ_STR(T.Cell(1, "display"), "Hagey\nnorth");   // CRLF inside quotes reads as \n
	CHECK_EQ_STR(T.Cell(2, "id"), "#not_a_comment");
	CHECK_EQ_STR(T.Cell(2, "display"), "x");
}

TEST_CASE("csv: unquoted fields keep their exact text")
{
	CsvTable T;
	REQUIRE(CsvTable::Parse("a,b\n x , y\n", T));
	CHECK_EQ_STR(T.Cell(0, 0), " x ");
	CHECK_EQ_STR(T.Cell(0, 1), " y");
}

TEST_CASE("csv: short rows pad, trailing comma is an empty cell")
{
	CsvTable T;
	std::string Err;
	REQUIRE_MSG(CsvTable::Parse("id,kind,display,ascii,gloss\nisle_a,isle\nisle_b,isle,B,B,\n", T, &Err), Err);
	REQUIRE(T.NumRows() == 2u);
	CHECK_EQ(T.Rows[0].size(), 5u);
	CHECK_EQ_STR(T.Cell(0, "kind"), "isle");
	CHECK_EQ_STR(T.Cell(0, "gloss"), "");
	CHECK_EQ(T.Rows[1].size(), 5u);
	CHECK_EQ_STR(T.Cell(1, "gloss"), "");
}

TEST_CASE("csv: long rows are errors with the line number")
{
	CsvTable T;
	std::string Err;
	const std::string Src = "# header follows\na,b,c,d\n1,2,3,4\n\n# x\n\n1,2,3,4,5\n";
	CHECK(!CsvTable::Parse(Src, T, &Err));
	CHECK_EQ_STR(Err, "line 7: 5 fields, header has 4");
	CHECK(T.Header.empty());
	CHECK(T.Rows.empty());

	// a quoted newline earlier in the file still counts as a line
	CHECK(!CsvTable::Parse("a,b\n\"x\ny\",1\n1,2,3\n", T, &Err));
	CHECK_EQ_STR(Err, "line 4: 3 fields, header has 2");
}

TEST_CASE("csv: malformed quotes")
{
	CsvTable T;
	std::string Err;
	CHECK(!CsvTable::Parse("a,b\n1,2\n3,\"never closed\n4,5\n", T, &Err));
	CHECK_EQ_STR(Err, "line 3: unterminated quote");
	CHECK(!CsvTable::Parse("a,b\n\"x\"y,2\n", T, &Err));
	CHECK_MSG(Err.find("line 2:") == 0, Err);
	// no error pointer: still just false
	CHECK(!CsvTable::Parse("a\n\"", T));
}

TEST_CASE("csv: empty and header-only input")
{
	CsvTable T;
	CHECK(CsvTable::Parse("", T));
	CHECK(T.Header.empty());
	CHECK_EQ(T.NumRows(), 0u);
	CHECK(CsvTable::Parse("# only comments\n\n", T));
	CHECK(T.Header.empty());
	CHECK(CsvTable::Parse("id,text", T));
	CHECK_EQ(T.Header.size(), 2u);
	CHECK_EQ(T.NumRows(), 0u);
	// a reused table is reset
	CHECK(CsvTable::Parse("x\n1\n", T));
	CHECK_EQ(T.Header.size(), 1u);
	CHECK_EQ(T.NumRows(), 1u);
}
