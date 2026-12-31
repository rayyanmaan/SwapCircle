# GitHub Actions

| Workflow | Runs on | What it does |
|---|---|---|
| `ci.yml` | every push to any branch except `main`; pull requests into `main`; called by `deploy.yml` | Backend unit tests, backend integration tests (with coverage), frontend lint + Jest + production build, backend Docker build |
| `deploy.yml` | push to `main` (merging a PR), or by hand | Runs `ci.yml`; if it passes, deploys that commit to Render and checks the live site |

Backend tests are tagged automatically in `Backend/tests/conftest.py`. Tests that drive the app over HTTP are `integration`; the rest are `unit`. To run one kind locally:

```bash
cd Backend && pytest -m unit
cd Backend && pytest -m integration
```

Deployment config for Render is in `render.yaml` at the repo root.
