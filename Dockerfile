# syntax=docker/dockerfile:1

# ---------------------------------------------------------------- deps stage
# better-sqlite3 v13 resolves its native binary from `prebuilds/<target>.node`
# and ships builds for linux/arm64 and linux/amd64. Its `install` script
# unconditionally runs `node-gyp rebuild`, which would need a Python and a
# C++ toolchain in the image for no benefit — the prebuilt binary is already
# there. So we skip lifecycle scripts.
FROM node:24-bookworm-slim AS deps
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts \
 && node -e "const D=require('better-sqlite3'); const db=new D(':memory:'); db.exec('create table t(a)'); console.log('better-sqlite3 prebuilt binary OK')"

# -------------------------------------------------------------- builder stage
FROM node:24-bookworm-slim AS builder
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
# The build must not try to open the database; the app only reads it at
# request time. A placeholder keeps the tracer happy.
RUN mkdir -p /app/data && touch /app/data/clues.db \
 && printf '{}' > /app/data/wordlist.json \
 && printf '{}' > /app/data/synonyms.json \
 && printf '{}' > /app/data/indicators.json \
 && npm run build \
 && rm -rf /app/data

# --------------------------------------------------------------- runner stage
FROM node:24-bookworm-slim AS runner
WORKDIR /app/web
ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# Production dependencies only.
COPY --from=deps /app/web/node_modules ./node_modules
COPY --from=builder /app/web/.next ./.next
COPY --from=builder /app/web/package.json ./package.json
COPY --from=builder /app/web/next.config.ts ./next.config.ts

# The SQLite database is mounted at /app/data (see docker-compose.yml).
# data/clues.db -> ../data/clues.db relative to /app/web
RUN mkdir -p /app/data
VOLUME ["/app/data"]

RUN groupadd --system --gid 1001 nodejs \
 && useradd --system --uid 1001 --gid nodejs nextjs \
 && chown -R nextjs:nodejs /app/data
USER nextjs

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "require('http').get('http://127.0.0.1:3000/',r=>process.exit(r.statusCode<400?0:1)).on('error',()=>process.exit(1))"

CMD ["npm", "run", "start"]
