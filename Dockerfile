FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.js ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY backend ./backend
COPY --from=frontend /app/dist ./dist
CMD ["sh", "-c", "exec python -m backend.server --host 0.0.0.0 --port \"${PORT:-10000}\""]
