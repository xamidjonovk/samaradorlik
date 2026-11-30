---
title: Project Overview Index
tags: [overview, index, architecture]
date: 2026-05-07
status: current
---

# Hokimiyat — Project Overview

Government task management system for hokimiyat (regional administration) efficiency tracking.

## Overview Notes

| File | What it covers |
|---|---|
| [[Architecture]] | System architecture, infra stack, data flow |
| [[Backend]] | FastAPI domain structure, shared layer, Celery, Kafka |
| [[Frontend]] | Next.js 15 pages, components, state, WebSocket |
| [[Platform]] | Android (Kotlin) app — auth, navigation, push |
| [[Domains]] | Business domain breakdown with responsibilities |
| [[Infrastructure]] | Docker Compose services, ports, volumes (dev) |
| [[Deploy — Production Compose]] | Production compose topology, image builds, healthchecks |

## Quick orientation

- Entry point: `docker-compose.yml` — brings up 10 services
- API base: `https://<host>/api/v1` → FastAPI on port 8000
- Frontend: Next.js on port 3000, served via nginx (80/443)
- Mobile: Android app at `platform/` consuming same API
- Docs vault: `./docs/` — Obsidian Flavored Markdown
