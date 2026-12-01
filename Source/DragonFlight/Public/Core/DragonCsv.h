#pragma once

// UE-free (see DragonCoreTypes.h). Reads the string tables in Content/UI/Strings/*.csv.

#include <string>
#include <vector>

namespace DragonCore
{
	/**
	 * A CSV table (RFC 4180, UTF-8).
	 *  - The first row that is not blank and not a comment is the header.
	 *  - A line whose first character is '#' (outside quotes) is a comment; blank lines are skipped.
	 *  - Fields may be quoted; "" inside quotes is one quote; quoted fields may hold commas and newlines.
	 *  - CRLF or LF; a UTF-8 BOM is skipped. Unquoted fields are NOT trimmed (exact text).
	 *  - A row shorter than the header reads as "" for its missing cells; a longer row is an error.
	 */
	struct CsvTable
	{
		std::vector<std::string> Header;
		std::vector<std::vector<std::string>> Rows;

		/** OutError reads "line 7: 5 fields, header has 4" or "line 3: unterminated quote". */
		static bool Parse(const std::string& Utf8, CsvTable& Out, std::string* OutError = nullptr);

		/** Header index of a column, -1 when absent. */
		int Column(const std::string& Name) const;
		/** A cell, or "" when the row or column is out of range. */
		const std::string& Cell(size_t Row, int Col) const;
		const std::string& Cell(size_t Row, const std::string& ColumnName) const { return Cell(Row, Column(ColumnName)); }
		size_t NumRows() const { return Rows.size(); }
	};
}
