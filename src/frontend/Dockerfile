# Frontend: the Angular app built once and served by nginx, which also forwards /ask
# to the voicebot API (nginx.conf). Usually started by docker compose at the repo root.
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.29-alpine
# openssl for the self-signed HTTPS certificate made at container start.
RUN apk add --no-cache openssl
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=755 self-signed-cert.sh /docker-entrypoint.d/40-self-signed-cert.sh
COPY --from=build /app/dist/voicebot-ui/browser /usr/share/nginx/html
EXPOSE 80 443
