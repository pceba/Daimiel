# Deploy `nba-voice-agent` en Render.com ($0 sin tarjeta · HTTPS + PWA + WebSockets)

Despliegue 100% gratuito en **Render** usando el `Dockerfile` y el Blueprint [`render.yaml`](../render.yaml), **sin tarjeta de crédito** y con auto-deploy en cada `git push` a `main`.

## Despliegue en 1 clic

1. Abre el enlace de Blueprint de Render:
   **https://render.com/deploy?repo=https://github.com/pceba/Daimiel**
2. Inicia sesión con tu cuenta de **GitHub** (no pide tarjeta para el plan `free`).
3. Render detectará `render.yaml` automáticamente (región `frankfurt`, Docker, `/health`, variables de Gemini) y solo te pedirá pegar tu **`GEMINI_API_KEY`**.
4. Pulsa **Apply / Create Blueprint**.

En ~2–3 minutos tendrás tu URL pública fija:
`https://daimiel-nba-agent.onrender.com`

## Instalar como PWA en el móvil

- **Android (Chrome)**: abre `https://daimiel-nba-agent.onrender.com` → menú `⋮` → **Instalar aplicación**.
- **iOS (Safari)**: abre la URL → **Compartir** → **Añadir a pantalla de inicio**.

> **Nota del plan gratuito de Render**: tras 15 minutos sin tráfico el contenedor entra en reposo y tarda ~30–40 s en despertar en la primera visita; una vez despierto, WebSockets (`/ws/voice/{session_id}`), voz y PWA funcionan con normalidad a coste $0.
