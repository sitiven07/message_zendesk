# Se construye desde la raíz del monorepo: docker build -f infra/apps/widget/Dockerfile .
FROM node:22.12-alpine AS build
RUN apk add --no-cache jq
WORKDIR /app
COPY infra/packages/support-sdk /sdk
COPY infra/apps/widget/package.json ./
RUN jq '.dependencies["@wuala/support-sdk"] = "file:///sdk"' package.json > /tmp/p.json \
    && mv /tmp/p.json package.json
RUN npm install
COPY infra/apps/widget ./
RUN ./node_modules/.bin/vite build && ./node_modules/.bin/vite build --config vite.embed.config.ts

FROM nginx:1.27.3-alpine
COPY infra/apps/widget/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
