# Localization implementation report

The shared catalog now contains paired Turkish and English labels for the
redesigned navigation destinations and all shared sub-tabs. History uses these
keys for category labels, status badges, and technical detail tokens. Category
labels are rebuilt when the language changes so an existing History controller
does not retain stale Turkish text in English mode.

Backend diagnostics should remain machine-readable until they reach the UI;
call `translate_backend_message(language, message)` for stable errors and
`translate_status(language, enum)` for history/health status enums. Unknown
status values render as a localized “Unknown/Bilinmiyor” label rather than
leaking a raw enum.

The catalog completeness tests cover paired navigation/tab keys, status enum
translation, and representative English diagnostics received while Turkish is
selected.

`translate_desktop_settings_error(language, message)` now covers stable errors
from `studio/desktop_settings/service.py` (unknown setting, missing schema/key,
read-only policy, and read-back verification). Desktop Settings UI should call
this at the point where `DesktopSettingChange.error` is rendered, preserving
the schema/key suffix.

Services page labels and inline status badges now use `_tr(...)` and refresh in
place on language changes, including loading, unavailable, empty, read-only,
protected, and action controls.
