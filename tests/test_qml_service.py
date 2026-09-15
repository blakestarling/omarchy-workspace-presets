import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVICE_QML = PROJECT_ROOT / "Service.qml"


def service_source() -> str:
    return SERVICE_QML.read_text(encoding="utf-8")


def binding(name: str, source: str) -> str:
    """Return one QML property binding, including its continuation lines.

    A continued binding indents past the property keyword, so the block ends
    at the next line that starts a new member at the same depth.
    """
    match = re.search(
        rf"^  readonly property string {name}:(.*?)(?=\n  [A-Za-z/]|\n\n)",
        source,
        re.DOTALL | re.MULTILINE,
    )
    if match is None:
        raise AssertionError(f"Service.qml must declare {name}")
    return match.group(1)


class SourceDirResolutionTests(unittest.TestCase):
    """The service shells out to backend/main.py, so an unresolved plugin
    directory disables every command the plugin has. The shell only stamps
    __sourceDir into first-party manifests - publicPluginManifest() deletes it
    from the copy a third-party plugin receives - so the binding cannot rest on
    that field alone."""

    def test_the_plugin_directory_does_not_rest_on_the_private_manifest_field(self):
        self.assertIn(
            "Qt.resolvedUrl",
            binding("sourceDir", service_source()),
            "sourceDir must fall back to this document's own URL when the "
            "manifest arrives without __sourceDir",
        )

    def test_the_manifest_field_is_still_preferred_when_it_is_offered(self):
        self.assertIn(
            "manifest.__sourceDir",
            binding("sourceDir", service_source()),
            "a manifest that does carry __sourceDir stays authoritative",
        )

    def test_the_backend_path_is_built_from_the_resolved_directory(self):
        self.assertIn(
            "sourceDir + \"/backend/main.py\"",
            binding("backendPath", service_source()),
        )

    def test_no_command_can_start_without_a_resolved_backend_path(self):
        self.assertIn(
            'backendPath === ""',
            service_source(),
            "startNext() must keep refusing to run an empty interpreter target",
        )


class LocalDirectoryOfTests(unittest.TestCase):
    """Process takes a filesystem path; Qt.resolvedUrl returns a percent-encoded
    URL. The conversion is what keeps a home directory containing a space, or
    any non-ASCII character, from producing a backend path that does not
    exist."""

    def setUp(self):
        source = service_source()
        match = re.search(
            r"function localDirectoryOf\(url\) \{(.*?)\n  \}", source, re.DOTALL
        )
        self.assertIsNotNone(
            match, "Service.qml must define localDirectoryOf()"
        )
        self.body = match.group(1)

    def test_only_a_local_file_url_yields_a_path(self):
        self.assertIn('indexOf("file://") !== 0', self.body)
        self.assertIn('return ""', self.body)

    def test_percent_escapes_are_decoded(self):
        self.assertIn("decodeURIComponent", self.body)

    def test_a_malformed_escape_is_refused_rather_than_thrown(self):
        self.assertIn("catch", self.body)

    def test_a_trailing_separator_is_removed_before_the_path_is_joined(self):
        self.assertRegex(self.body, r"while \(.*charAt\(.*\) === \"/\"\)")


class StartupRetryTests(unittest.TestCase):
    """initialize() returns without setting initialized while the backend path
    is empty, so an unbounded retry timer wakes the shell for the lifetime of
    the session and the panel never says why."""

    def test_the_startup_retry_is_bounded(self):
        self.assertRegex(
            service_source(),
            r"running: !root\.initialized && root\.initializeAttempts < \d+",
        )

    def test_giving_up_reports_a_visible_failure(self):
        source = service_source()
        match = re.search(
            r"Timer \{\n\s+interval: 100(.*?)\n  \}", source, re.DOTALL
        )
        self.assertIsNotNone(match, "Service.qml must keep the startup retry timer")
        self.assertIn("errorMessage", match.group(1))


if __name__ == "__main__":
    unittest.main()
