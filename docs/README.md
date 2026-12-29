# AI Gateway documentation

This standalone Fumadocs app serves the AI Gateway guides. It needs Node.js 22.18 or later on the 22.x line, or Node.js 24.11 or later.

From the repository root:

```sh
npm --prefix docs ci
npm --prefix docs run dev -- --port 3001
```

Open [http://localhost:3001](http://localhost:3001).

## Build and preview

```sh
npm --prefix docs run build
npm --prefix docs start -- --listen 3001
```

For static hosting, use `docs/` as the project directory, run `npm ci` and `npm run build`, and publish the `out/` directory. Serve it at the root of its own origin with clean URLs enabled. Set `DOCS_SITE_URL` to the public origin at build time to include absolute Open Graph image URLs. The gateway and its provider keys are unnecessary for building or serving the site.

Edit guide pages in `content/docs/` and order them in `content/docs/meta.json`.
