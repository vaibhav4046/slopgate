# SlopGate web dashboard — production image
# NOTE: Docker is not installed on this build machine, so this image has not
# been built or run here. It was validated by review against the Next.js
# standalone-output pattern and the repo layout. Build it where Docker is
# available with:  docker build -t slopgate/dashboard ./web
# Run with:         docker run -p 3000:3000 -e NEXT_PUBLIC_SLOPGATE_API_URL=<backend-url> slopgate/dashboard

# ---------- build stage ----------
FROM node:24-alpine AS builder
WORKDIR /app

# Install dependencies first (cached unless package files change)
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# Copy the app and build a standalone production bundle
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# ---------- runtime stage ----------
FROM node:24-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

# Non-root user (Next.js docs pattern)
RUN addgroup --system --gid 1001 nodejs \
 && adduser --system --uid 1001 nextjs

# Standalone output: server + minimal node_modules + static assets
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
