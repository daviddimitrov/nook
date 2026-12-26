# Purl

Bücher mit Freunden: Regal nach Herzen, Merkliste, Jahresrückblick, Teilen als Blasen.
Läuft unter https://purl-club.de (https://purl.daviddimitrov.de und https://nook.daviddimitrov.de leiten dorthin um).

- `backend/`: Python-Lambdas (API, Anmeldung per Einladung, Session-Cookie)
- `infra/`: CDK-Stack „Nook“ (DynamoDB, Cognito, HTTP API, CloudFront)
- `web/`: React-App (Vite)

## Deploy

GitHub Actions auf `main` mit der Rolle `nook-github-deploy` (angelegt im Quarto-Repo).

Secrets: `GOOGLE_BOOKS_KEY`, `NOOK_START_INVITE` (Startlink fürs erste Konto: `/?einladung=<Wert>`), optional `SONAR_TOKEN`.
Variable: `NOOK_IMPORT` (einmaliger Umzug aus Quarto, `nookname=quartoname`, mehrere mit Komma).
