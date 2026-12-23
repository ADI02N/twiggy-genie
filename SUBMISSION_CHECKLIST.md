# Submission and deployment checklist

## Prepared locally

- Master implementation prompt and feature matrix.
- Dockerfile, local Docker Compose volume, Render persistent-disk manifest and CI workflow.
- Deterministic evaluator, separate real-provider reports, unit/integration/frontend tests and TCP MCP smoke client.
- README, architecture, interview guide and secret-free source package.

## External steps still require access

1. Confirm the official challenge unlock date and create a new **public** repository afterward. GitHub access was not connected and the `gh` CLI was unavailable in this session; no repository was created or pushed.
2. Publish the reviewed source with `.env`, databases, dependency folders, archives and server logs excluded. Rotate any key that was pasted into chat and set the replacement locally or as a hosting secret.
3. Build the container in CI or on a Docker-enabled machine. Docker was unavailable locally, so a clean Python environment test does not establish a successful Docker/Linux build.
4. Deploy to an authorized hosting account. `render.yaml` requests a paid Starter service and a 1 GB disk; review the current price and billing before applying it. [Render's documentation](https://render.com/docs/disks) states that persistent disks need a paid service. No billable resources have been created.
5. Set the public HTTPS origin, Groq secret/model configuration, persistent `TWIGGY_DB` path, and ensure the non-root application user can write its mounted state directory. Verify restart persistence using a fresh simulated user/order.
6. Verify the live `/health`, UI, `POST /api/eval/token`, and `/mcp` from outside the host:

```powershell
python smoke_mcp.py --base https://YOUR_DEPLOYED_HOST
```

7. Test the intended external assistant's supported remote transport and authentication flow. Static bearer MCP interoperability with the official SDK does not prove that every assistant's UI accepts custom headers; do not invent OAuth/client compatibility.
8. Repeat the verified local desktop/mobile flows on the hosted app. Local browser inspection is now completed and documented in UI_DESIGN.md. Physical-device and actual microphone/transcript/playback checks are still pending; do not claim voice bonus verification from mocked tests alone.
9. Record final deployment, repository and MCP links and submit them with the honest evaluation report. Do not replace dataset-limited failures with fabricated success metrics.

## Local commands

```powershell
python test_runner.py
node --test tests/frontend_controls.cjs
python evaluate.py
python run.py
python smoke_mcp.py
```

After Docker is installed, `docker compose up --build` uses a named volume. Do not use `docker compose down -v` unless you explicitly intend to delete that database volume.
