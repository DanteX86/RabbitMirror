#!/usr/bin/env python3

import importlib
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union
from zoneinfo import ZoneInfo

from ..exceptions import InvalidFormatError
from .base_parser import BaseParser, ParserConfig

if TYPE_CHECKING:  # pragma: no cover
    from bs4 import BeautifulSoup  # noqa: F401


TIMEZONE_VARIABLE = "RABBITMIRROR_TIMEZONE"


def load_timezone(name: str) -> ZoneInfo:
    """Return the named zone, or raise ValueError when it is not available."""
    try:
        return ZoneInfo(name)
    except (LookupError, ValueError, OSError) as e:
        raise ValueError(
            f"Unknown time zone '{name}'. Use a name such as America/New_York."
        ) from e


def configured_timezone() -> Optional[ZoneInfo]:
    """Return the viewer's time zone, or None when it is not set."""
    name = os.getenv(TIMEZONE_VARIABLE)
    return load_timezone(name) if name else None


class YouTubeParser(BaseParser):
    """
    Parser for YouTube watch history files exported from Google Takeout.

    Supports the HTML format provided by YouTube's data export feature.
    """

    PLATFORM_NAME = "youtube"
    SUPPORTED_FORMATS = [".html", ".htm"]
    VERSION = "1.0.3"

    # Each Takeout record has a body cell plus these two side cells, which hold
    # product and location details rather than viewing records.
    SIDE_CELL_CLASSES = {"mdl-typography--text-right", "mdl-typography--caption"}

    # Takeout lists viewed community posts and Playables (games) with the videos.
    NON_VIDEO_URL = re.compile(
        r"youtube\.com/(?:post/|playables(?:[/?#]|$)|[^?#]+/community(?:[/?#]|$))"
    )
    VIDEO_ID = re.compile(
        r"(?:[?&]v=|youtu\.be/|/(?:watch|shorts|embed|live|v)/)([a-zA-Z0-9_-]{11})"
    )

    def __init__(self, config: ParserConfig):
        """Read the viewer's time zone, which Takeout itself does not state."""
        super().__init__(config)
        self.local_timezone = configured_timezone()

    def _label_offset(self, label: str, year: int) -> Optional[timedelta]:
        """Return the offset a label such as EST stands for in the viewer's zone.

        Takeout can print the winter label, and the winter clock, all year. The
        label is therefore taken literally instead of being matched to the date.
        """
        for month in (1, 7):
            moment = datetime(year, month, 1, tzinfo=self.local_timezone)
            if self.local_timezone and moment.tzname() == label:
                return moment.utcoffset()
        return None

    def validate_format(self, file_path: Union[str, Path]) -> bool:
        """
        Validate that the file is a YouTube watch history HTML file.

        Args:
            file_path: Path to the file to validate

        Returns:
            bool: True if format is valid, False otherwise
        """
        file_path = Path(file_path)

        # Check file extension
        if file_path.suffix.lower() not in self.SUPPORTED_FORMATS:
            return False

        # Check file content for YouTube-specific markers
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                # Read first few KB to check for YouTube markers
                content = f.read(8192)

                # Look for YouTube-specific patterns
                youtube_markers = [
                    "youtube.com",
                    "Watch History",
                    "content-cell",
                    "mdl-typography--caption",
                ]

                return any(marker in content for marker in youtube_markers)

        except (IOError, UnicodeDecodeError):
            return False

    def _parse_file_content(self, content: str) -> "BeautifulSoup":
        """
        Parse YouTube HTML content using BeautifulSoup.

        Args:
            content: Raw HTML content as string

        Returns:
            BeautifulSoup object for parsing
        """
        bs4 = importlib.import_module("bs4")
        return bs4.BeautifulSoup(content, "lxml")

    def _extract_entries(self, soup: "BeautifulSoup") -> List[Any]:
        """
        Extract video entries from YouTube HTML.

        Args:
            soup: BeautifulSoup object containing parsed HTML

        Returns:
            List of raw entry elements
        """
        # YouTube uses div.content-cell for each video entry
        entries = self.record_cells(soup)

        if not entries:
            # Try alternative selectors for different YouTube export formats
            alt_selectors = ["div.outer-cell", ".activity-record", "[data-target-id]"]

            for selector in alt_selectors:
                entries = soup.select(selector)
                if entries:
                    break

        return entries

    @classmethod
    def record_cells(cls, soup: Any) -> List[Any]:
        """Return the cells that hold viewing records, without their side cells."""
        return [
            cell
            for cell in soup.select("div.content-cell")
            if not cls.SIDE_CELL_CLASSES.intersection(cell.get("class") or [])
        ]

    @classmethod
    def is_video_url(cls, url: str) -> bool:
        """Return False only for links known not to be videos."""
        return not cls.NON_VIDEO_URL.search(url)

    @staticmethod
    def timestamp_text(entry: Any, title_link: Any) -> Optional[str]:
        """Return the text that should hold a record's event time.

        Takeout writes the time as plain text at the end of the body cell, after
        the title and channel links. A nested caption element is also accepted.
        """
        caption = entry.find("div", class_="mdl-typography--caption")
        if caption:
            return str(caption.get_text())
        trailing = [
            str(text)
            for text in title_link.find_next_siblings(string=True)
            if text.strip()
        ]
        return trailing[-1] if trailing else None

    def _parse_entry(self, raw_entry: Any) -> Optional[Dict[str, Any]]:
        """
        Parse a single YouTube video entry.

        Args:
            raw_entry: Raw BeautifulSoup entry element

        Returns:
            Parsed entry dictionary or None if parsing failed
        """
        try:
            # Extract title and URL
            title_link = raw_entry.find("a")
            if not title_link:
                return None

            title = title_link.get_text(strip=True)
            if not title:
                return None

            url = title_link.get("href", "").strip()

            # Extract video ID from URL
            video_id = self._extract_video_id(url)

            # Extract timestamp
            timestamp_fields = self._timestamp_fields(
                self.timestamp_text(raw_entry, title_link)
            )

            # Extract channel name if available
            channel_name = self._extract_channel_name(raw_entry)

            # Extract additional metadata
            metadata = self._extract_metadata(raw_entry)

            entry: Dict[str, Any] = {
                "title": title,
                "url": url,
                "video_id": video_id,
                "platform": self.PLATFORM_NAME,
                "entry_type": "watch_history",
                **timestamp_fields,
            }

            if not self.is_video_url(url):
                entry["exclusion_reason"] = "not_a_video"

            # Add optional fields
            if channel_name:
                entry["channel"] = channel_name

            if metadata:
                entry.update(metadata)

            return entry

        except (AttributeError, ValueError, TypeError) as e:
            self.logger.warning("Failed to parse YouTube entry: %s", e)
            return None

    def _extract_video_id(self, url: str) -> Optional[str]:
        """
        Extract YouTube video ID from URL.

        Args:
            url: YouTube video URL

        Returns:
            Video ID or None if not found
        """
        if not url:
            return None

        match = self.VIDEO_ID.search(url)
        return match.group(1) if match else None

    def _extract_channel_name(self, entry_element: Any) -> Optional[str]:
        """
        Extract channel name from entry element.

        Args:
            entry_element: BeautifulSoup entry element

        Returns:
            Channel name or None if not found
        """
        # Try different selectors for channel name
        channel_selectors = [
            ".channel-name",
            ".content-cell a[href*='channel']",
            ".content-cell a[href*='user']",
        ]

        for selector in channel_selectors:
            channel_element = entry_element.select_one(selector)
            if channel_element:
                channel_name = channel_element.get_text(strip=True)
                if channel_name and channel_name != "YouTube":
                    return channel_name

        return None

    def _extract_metadata(self, entry_element: Any) -> Dict[str, Any]:
        """
        Extract additional metadata from entry.

        Args:
            entry_element: BeautifulSoup entry element

        Returns:
            Dictionary of metadata
        """
        metadata: Dict[str, Any] = {}

        # Look for watched/removed indicators
        text_content = entry_element.get_text().lower()

        if "watched" in text_content:
            metadata["status"] = "watched"
        elif "removed" in text_content or "deleted" in text_content:
            metadata["status"] = "removed"

        # A clock in the timestamp (or title) is not a video duration. Only
        # parse explicitly labelled duration metadata when it is present.
        duration_element = entry_element.select_one(
            ".duration, .video-duration, [data-duration]"
        )
        duration_text = (
            duration_element.get("data-duration")
            or duration_element.get_text(strip=True)
            if duration_element is not None
            else ""
        )
        match = re.fullmatch(r"(\d+):([0-5]\d)", duration_text)
        if match:
            minutes, seconds = match.groups()
            metadata["duration"] = f"{minutes}:{seconds}"
            metadata["duration_seconds"] = int(minutes) * 60 + int(seconds)

        return metadata

    def _convert_youtube_timestamp(self, timestamp_str: str) -> Optional[str]:
        """
        Convert YouTube timestamp to ISO format.

        Args:
            timestamp_str: Raw timestamp string

        Returns:
            Local wall-time ISO string, or None when the timestamp is missing.
            Use the entry's timestamp_utc for a resolved instant. Invalid values
            raise InvalidFormatError; processing time is never an event time.
        """
        fields = self._timestamp_fields(timestamp_str)
        if fields["timestamp_status"] == "invalid":
            raise InvalidFormatError(
                f"Invalid YouTube timestamp format: {timestamp_str}",
                file_path=str(self.config.file_path),
                error_code="INVALID_TIMESTAMP_FORMAT",
            )
        return fields["timestamp"]

    def _timestamp_fields(self, timestamp_raw: Optional[str]) -> Dict[str, Any]:
        """Preserve timestamp evidence without guessing an offset or event time.

        ``timestamp`` retains the historical local wall-time representation.
        An explicit numeric offset or UTC/GMT/Z additionally yields
        ``timestamp_utc``. Other abbreviations are retained but unresolved: an
        abbreviation alone does not establish the export's geographic zone.

        When the viewer's time zone is set, its own abbreviations are resolved
        too, and ``timestamp`` is the wall time in that zone.
        """
        fields: Dict[str, Any] = {
            "timestamp": None,
            "timestamp_raw": timestamp_raw,
            "timestamp_status": "missing",
            "timestamp_timezone": None,
            "timestamp_timezone_status": "unspecified",
            "timestamp_utc": None,
            "timestamp_precision": None,
        }
        value = timestamp_raw.strip() if timestamp_raw is not None else ""
        if not value or value.casefold() == "unknown":
            return fields

        fields["timestamp_status"] = "invalid"
        parsed: Optional[datetime] = None
        precision = "second"

        # Parse ISO values first so numeric offsets and fractions survive. The
        # explicit grammar gives every supported Python the same accepted input formats.
        iso_pattern = (
            r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}"
            r"(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2})?)?"
        )
        if re.fullmatch(iso_pattern, value):
            try:
                iso_value = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", value)
                iso_value = re.sub(
                    r"\.(\d{1,6})",
                    lambda match: "." + match.group(1).ljust(6, "0"),
                    iso_value,
                )
                parsed = datetime.fromisoformat(iso_value.replace("Z", "+00:00"))
            except ValueError:
                pass
            if len(value) == 10:
                precision = "date"
            elif "." in value:
                precision = "subsecond"
            elif re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?:Z|[+-]|$)", value):
                precision = "minute"

        zone_match = re.search(r"(Z|[+-]\d{2}:?\d{2})$", value)
        if parsed is not None and parsed.tzinfo is not None and zone_match:
            fields["timestamp_timezone"] = zone_match.group(1)
            if zone_match.group(1) != "Z" and not re.fullmatch(
                r"[+-](?:[01]\d|2[0-3]):?[0-5]\d", zone_match.group(1)
            ):
                return fields
            fields["timestamp_timezone_status"] = "explicit_offset"

        # Non-ISO Takeout formats may carry a separate timezone suffix. AM/PM
        # is part of the clock, not a timezone abbreviation.
        timestamp_clean = value
        zone_suffix = re.search(r"\s+([A-Z]{2,5}|[+-]\d{2}:?\d{2})$", value)
        zone = None
        if parsed is None and zone_suffix and zone_suffix.group(1) not in {"AM", "PM"}:
            zone = zone_suffix.group(1)
            timestamp_clean = value[: zone_suffix.start()].rstrip()
            fields["timestamp_timezone"] = zone
            fields["timestamp_timezone_status"] = "unresolved_abbreviation"

        # YouTube timestamp formats
        formats = [
            "%b %d, %Y, %I:%M:%S %p",  # Dec 15, 2023, 2:30:45 PM
            "%b %d, %Y %I:%M:%S %p",  # Dec 15, 2023 2:30:45 PM (no comma)
            "%B %d, %Y, %I:%M:%S %p",  # December 15, 2023, 2:30:45 PM
            "%B %d, %Y %I:%M:%S %p",  # December 15, 2023 2:30:45 PM
            "%m/%d/%Y %I:%M:%S %p",  # 12/15/2023 2:30:45 PM
            "%Y-%m-%d %H:%M:%S",  # 2023-12-15 14:30:45
            "%Y-%m-%dT%H:%M:%S",  # 2023-12-15T14:30:45
            "%Y-%m-%d",  # 2023-12-15
        ]

        if parsed is None:
            for fmt in formats:
                try:
                    parsed = datetime.strptime(timestamp_clean, fmt)
                    precision = "date" if fmt == "%Y-%m-%d" else "second"
                    break
                except ValueError:
                    continue

        if parsed is None:
            return fields

        if zone in {"UTC", "GMT"}:
            parsed = parsed.replace(tzinfo=timezone.utc)
            fields["timestamp_timezone_status"] = "explicit_offset"
        elif zone and re.fullmatch(r"[+-]\d{2}:?\d{2}", zone):
            try:
                parsed = parsed.replace(tzinfo=datetime.strptime(zone, "%z").tzinfo)
                fields["timestamp_timezone_status"] = "explicit_offset"
            except ValueError:
                return fields

        elif zone:
            offset = self._label_offset(zone, parsed.year)
            if offset is not None:
                parsed = parsed.replace(tzinfo=timezone(offset))
                fields["timestamp_timezone_status"] = "resolved_by_setting"

        if parsed.tzinfo is not None:
            try:
                fields["timestamp_utc"] = parsed.astimezone(timezone.utc).isoformat()
                if self.local_timezone:
                    parsed = parsed.astimezone(self.local_timezone)
            except (OverflowError, ValueError):
                # A valid local date can map outside datetime's UTC range.
                # Keep the original evidence as an invalid/unsupported record.
                return fields

        fields["timestamp"] = parsed.replace(tzinfo=None).isoformat()
        fields["timestamp_status"] = "parsed"
        fields["timestamp_precision"] = precision
        return fields

    def get_format_info(self) -> Dict[str, Any]:
        """
        Get information about the YouTube export format.

        Returns:
            Dictionary with format information
        """
        return {
            "platform": self.PLATFORM_NAME,
            "formats": self.SUPPORTED_FORMATS,
            "description": "YouTube watch history HTML export from Google Takeout",
            "source_instructions": [
                "1. Go to https://takeout.google.com/",
                "2. Select 'YouTube and YouTube Music'",
                "3. Choose 'history' > 'watch-history.html'",
                "4. Download and extract the file",
            ],
            "common_issues": [
                "File must be the HTML export, not JSON",
                "Ensure file encoding is UTF-8",
                "Large files may take time to process",
            ],
        }
