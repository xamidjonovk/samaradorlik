# syntax=docker/dockerfile:1.7
# Build context: repo root (pnpm workspace)

FROM node:22-alpine AS base
RUN apk add --no-cache libc6-compat
RUN corepack enable && corepack prepare pnpm@9.15.9 --activate
WORKDIR /app

# Install workspace deps (cached on manifest changes only)
FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY frontend/package.json frontend/
COPY shared/package.json shared/
RUN pnpm install --frozen-lockfile

# Development: source is bind-mounted at runtime; keep node_modules baked
FROM deps AS development
COPY shared shared
COPY frontend frontend
EXPOSE 3000
WORKDIR /app/frontend
CMD ["pnpm", "dev"]

# Build standalone Next output
FROM deps AS builder
# NEXT_PUBLIC_* are inlined into the client bundle at build time, so they must
# be present here (not just at runtime). Pass via compose build.args.
ARG NEXT_PUBLIC_API_URL=/api/v1
ARG NEXT_PUBLIC_WS_URL=/ws
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_PUBLIC_WS_URL=${NEXT_PUBLIC_WS_URL}
COPY shared shared
COPY frontend frontend
RUN pnpm -C frontend build

# Production runtime: just the standalone bundle + static + public
FROM node:22-alpine AS production
RUN apk add --no-cache libc6-compat curl
ENV NODE_ENV=production
WORKDIR /app
RUN addgroup --system --gid 1001 nodejs && adduser --system --uid 1001 nextjs
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/static ./frontend/.next/static
# `output: standalone` excludes public/ from the bundle — copy it explicitly or
# every /Hokimiyat.svg-style asset 404s in production.
COPY --from=builder --chown=nextjs:nodejs /app/frontend/public ./frontend/public
USER nextjs
EXPOSE 3000
ENV PORT=3000 HOSTNAME=0.0.0.0
CMD ["node", "frontend/server.js"]
