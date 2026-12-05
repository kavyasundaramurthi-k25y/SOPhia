# SOPhia frontend

React + TypeScript + Vite + Tailwind. See the main [README](../README.md).

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to http://localhost:8000
npm test           # Vitest
npm run lint       # ESLint
npm run typecheck  # tsc
npm run build
```

`VITE_API_URL` sets the API origin for builds served separately from the backend (e.g. Vercel).
