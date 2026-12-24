import importlib
import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from .exceptions import DependencyError, ParsingError
from .parsers import BaseParser, ParserConfig, ParserFactory, ParserResult
from .parsers.youtube_parser import YouTubeParser, configured_timezone

if TYPE_CHECKING:  # pragma: no cover - for type hints only
    from bs4 import BeautifulSoup  # noqa: F401


class HistoryParser:
    def __init__(self, file_path: str, platform: str = "youtube"):
        """Initialize a HistoryParser.

        Args:
            file_path: Path to the history export file to parse.
            platform: Platform identifier (e.g., "youtube", "netflix", "spotify").
                Defaults to "youtube" for backward compatibility with callers
                that only pass the file path.
        """
        self.file_path = file_path
        self.platform = platform
        self.excluded_entries: List[Dict[str, Any]] = []

    def _get_parser(self) -> BaseParser:
        try:
            configured_timezone()
        except ValueError as e:
            raise ParsingError(str(e), file_path=self.file_path) from e
        config = ParserConfig(file_path=self.file_path)
        parser = ParserFactory.get_parser(self.platform, config)
        if not parser:
            raise ParsingError(f"Unsupported platform: {self.platform}")
        return parser

    def parse(self) -> ParserResult:
        """Parse file using appropriate platform parser and return structured data."""
        parser = self._get_parser()
        result = parser.parse()
        self.excluded_entries = result.excluded_entries
        return result

    def _parse_with_fallback(self) -> List[Dict[str, Any]]:
        """Parse file with multiple encoding fallbacks."""
        encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]

        for encoding in encodings:
            try:
                with open(self.file_path, "r", encoding=encoding) as f:
                    try:
                        bs4 = importlib.import_module("bs4")
                    except ImportError as e:
                        raise DependencyError(
                            (
                                "BeautifulSoup (bs4) is required to parse HTML. "
                                "Install with 'pip install beautifulsoup4'."
                            )
                        ) from e
                    soup = bs4.BeautifulSoup(f, "lxml")
                return self._extract_entries(soup)
            except UnicodeDecodeError:
                continue

        # If all encodings fail
        raise ParsingError(
            f"Unable to decode file with any supported encoding: {encodings}",
            file_path=self.file_path,
            error_code="ENCODING_FAILED",
        )

    def _extract_entries(self, soup: Any) -> List[Dict[str, Any]]:
        """Extract individual entries from the parsed HTML."""
        entries = []
        self.excluded_entries = []
        failed_entries = 0

        for i, entry in enumerate(YouTubeParser.record_cells(soup)):
            try:
                parsed_entry = self._parse_entry(entry)
                if parsed_entry:
                    if parsed_entry.get("exclusion_reason"):
                        self.excluded_entries.append(parsed_entry)
                        failed_entries += 1
                        continue
                    if parsed_entry.get("timestamp_status") in {"missing", "invalid"}:
                        parsed_entry["exclusion_reason"] = (
                            f"{parsed_entry['timestamp_status']}_timestamp"
                        )
                        self.excluded_entries.append(parsed_entry)
                        logging.warning(
                            "Excluded entry %s: %s; raw record retained",
                            i,
                            parsed_entry["exclusion_reason"],
                        )
                        failed_entries += 1
                        continue
                    entries.append(parsed_entry)
            except (AttributeError, ValueError, TypeError) as e:
                failed_entries += 1
                # Log but don't fail the entire operation
                logging.warning("Failed to parse entry %s: %s", i, e)

        if failed_entries > 0:
            logging.info(
                "Successfully parsed %s entries, failed: %s",
                len(entries),
                failed_entries,
            )

        return entries

    def _parse_entry(self, entry) -> Optional[Dict[str, Any]]:
        """Parse a single watch history entry with error recovery."""
        try:
            title_tag = entry.find("a")
            if not title_tag:
                return None

            title = title_tag.get_text(strip=True)
            if not title:
                return None

            url = title_tag.get("href", "").strip()

            # Use the same evidence-preserving conversion as the platform parser.
            timestamp_raw = YouTubeParser.timestamp_text(entry, title_tag)
            timestamp_fields = YouTubeParser(
                ParserConfig(file_path=self.file_path)
            )._timestamp_fields(timestamp_raw)

            parsed = {"title": title, "url": url, **timestamp_fields}
            if not YouTubeParser.is_video_url(url):
                parsed["exclusion_reason"] = "not_a_video"
            return parsed
        except (AttributeError, ValueError, TypeError) as e:
            # Log but don't fail - return None to skip this entry
            logging.getLogger().warning("Failed to parse entry: %s", e)
            return None

    def _convert_timestamp(self, timestamp_str: str) -> Optional[str]:
        """Convert local wall time without substituting the processing clock."""
        parser = YouTubeParser(ParserConfig(file_path=self.file_path))
        return parser._convert_youtube_timestamp(timestamp_str)
