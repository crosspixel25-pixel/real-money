# API package notes

The REST surface is implemented by `backend/app/routes/*` and served by
`backend.app.main:app`. This folder holds tooling around it.

## Export the OpenAPI schema

```bash
python api/export_openapi.py            # writes api/openapi.json
```

Import `api/openapi.json` into Postman/Insomnia or generate typed clients:

```bash
npx openapi-typescript api/openapi.json -o frontend/lib/types.gen.ts
```

## Conventions

* Auth: `Authorization: Bearer <jwt>` from `/api/auth/login`.
* Errors: `{"detail": "message"}` with 400/401/403/409/429/500.
* Timestamps: ISO-8601 UTC.
* Money: account currency floats; volumes are broker lots.
* Every trading response carries the identifiers needed for audit (`ticket`, `retcode`, `reason`).
