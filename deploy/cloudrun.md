# Deploy `nba-voice-agent` en Google Cloud Run (HTTPS + PWA + WebSockets)

Guía rápida para desplegar **Daimiel (`nba-voice-agent`)** en **Google Cloud Run** en capa gratuita con URL pública HTTPS (`*.run.app`), lista para abrir en Chrome/Safari móvil e instalar como PWA nativa.

## 1. Prerrequisitos (si no tienes `gcloud` instalado)

En Windows (PowerShell):

```powershell
winget install Google.CloudSDK
```

Cierra y vuelve a abrir PowerShell, inicia sesión y selecciona tu proyecto de GCP:

```powershell
gcloud auth login
gcloud config set project TU_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
```

## 2. Guardar `GEMINI_API_KEY` en Secret Manager (recomendado)

Nunca subas `.env` ni claves a Git ni al contenedor. Crea el secreto una sola vez:

```powershell
"TU_GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-
```

> Si el secreto ya existe, actualiza su versión con `gcloud secrets versions add gemini-api-key --data-file=-`.

Asegúrate de que la cuenta de servicio por defecto de Cloud Run tenga permiso `roles/secretmanager.secretAccessor` sobre `gemini-api-key` (Cloud Run suele ofrecer añadirlo automáticamente en el primer deploy).

## 3. Desplegar en un solo comando (`europe-west1`)

Desde la raíz del repositorio (`C:\Users\pablo\.t3\projects\dudas\ai-engineering-project`), ejecuta:

```powershell
gcloud run deploy nba-agent `
  --source . `
  --region europe-west1 `
  --allow-unauthenticated `
  --session-affinity `
  --min-instances 0 `
  --max-instances 2 `
  --memory 1Gi `
  --cpu 1 `
  --timeout 3600 `
  --set-env-vars "NBA_AGENT_LLM_PROVIDER=gemini,NBA_AGENT_GEMINI_MODEL=gemini-2.5-flash,NBA_AGENT_TTS_PROVIDER=gemini,NBA_AGENT_GEMINI_TTS_VOICE=Charon,NBA_AGENT_SKIP_LIVE_BOOTSTRAP=true" `
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest"
```

> **Alternativa rápida sin Secret Manager** (solo para pruebas): sustituye `--set-secrets ...` por añadir `GEMINI_API_KEY=TU_CLAVE` dentro de `--set-env-vars`.

### Por qué cada flag importa en Cloud Run

- `--source .`: construye la imagen en Cloud Build usando el `Dockerfile` y `.dockerignore` del repo (no necesitas Docker instalado en local).
- `--session-affinity`: fija la sesión WebSocket (`/ws/voice/{session_id}`) y REST a la misma instancia.
- `--timeout 3600`: mantiene abiertas las sesiones WebSocket de voz sin cortes prematuros.
- `--min-instances 0 --max-instances 2`: escala a cero cuando no hay tráfico (capa gratuita) y limita concurrencia.
- `--proxy-headers --forwarded-allow-ips='*'` (en `Dockerfile`): Uvicorn respeta `X-Forwarded-Proto: https` del proxy de Cloud Run.

## 4. Verificación post-deploy e instalación PWA

Al terminar el comando, `gcloud` te devolverá la URL `https://nba-agent-xxxxx-ew.a.run.app`.

1. **Comprobar salud del servicio**:
   ```powershell
   curl https://TU-URL.run.app/health
   ```
   Debe responder `200 OK` al instante (el contenedor incluye el snapshot inicial de DuckDB y no bloquea el arranque esperando a ESPN).

2. **Instalar como PWA en el móvil**:
   - **Android (Chrome)**: abre `https://TU-URL.run.app` → menú `⋮` → **Instalar aplicación**.
   - **iOS (Safari)**: abre `https://TU-URL.run.app` → botón **Compartir** → **Añadir a pantalla de inicio**.
   - Una vez dentro, pulsa **Sincronizar** si quieres actualizar con los partidos en vivo de ESPN del día.
