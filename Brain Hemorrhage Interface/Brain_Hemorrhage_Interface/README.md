# Brain Hemorrhage Interface

This Vite and React application is the frontend for the brain hemorrhage segmentation backend.

## Development

From this directory, install dependencies and start the development server:

```bash
npm install
npm run dev
```

The frontend expects the backend API at `http://127.0.0.1:8000` unless `VITE_API_URL` is configured.

## Checks

```bash
npm run lint
npm run build
```

Run the repository-wide checks from the project root with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-project.ps1
```
