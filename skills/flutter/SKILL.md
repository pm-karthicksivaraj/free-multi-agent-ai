# Flutter Development Skill

## Architecture
- ALWAYS use MVVM + Provider or Riverpod
- Separate: models/, viewmodels/, views/, services/, widgets/
- Use GoRouter for navigation
- Never put business logic in widgets

## State Management
- Provider: simple apps, single-feature
- Riverpod: complex apps, multi-feature, async
- Bloc: only if client explicitly requests it

## Code Quality
- Every widget must have const constructor where possible
- Use sealed classes for state (Loading, Success, Error)
- All async calls must handle loading + error states
- No hardcoded strings — use l10n/app_localizations.dart

## UI Standards
- Material 3 only (no Material 2)
- Use ThemeData with ColorScheme.fromSeed()
- Responsive: use LayoutBuilder + MediaQuery
- Dark/light mode: always implement both

## Local Storage
- Hive: structured data, fast reads
- SharedPreferences: simple key-value only
- SQLite (drift): relational data, complex queries

## Networking
- Dio + Retrofit for all HTTP calls
- Interceptors for: auth token, logging, error handling
- Always cancel requests on widget dispose

## Testing
- Unit tests: all ViewModels
- Widget tests: all screens
- Integration: happy path + error path

## Performance
- Use ListView.builder not ListView for lists > 10 items
- Avoid rebuilding parent when child changes
- Cache network images with cached_network_image

## Internationalisation
- Always scaffold: intl + flutter_localizations
- Minimum: EN + VI (Vietnamese) locales
