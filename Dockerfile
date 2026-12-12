FROM node:22-bookworm-slim AS build
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY astro.config.mjs tsconfig.json ./
COPY src ./src
COPY public ./public
ARG ASTRO_SITE_URL
ENV ASTRO_SITE_URL=${ASTRO_SITE_URL} ASTRO_BASE_PATH=/ PUBLIC_CTA_ENDPOINT=/api/cta
RUN pnpm build

FROM nginxinc/nginx-unprivileged:stable-alpine
COPY cta-bot-tg/site.nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
