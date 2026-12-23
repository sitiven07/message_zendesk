# Build standalone — contexto: raíz del monorepo
FROM node:22.12-alpine AS build
RUN apk add --no-cache jq
WORKDIR /app
# support-sdk (fuente TS, sin build previo)
COPY infra/packages/support-sdk /sdk
# package.json del console: reemplaza referencia workspace por ruta local
COPY infra/apps/console/package.json ./
RUN jq '.dependencies["@wuala/support-sdk"] = "file:///sdk"' package.json > /tmp/p.json \
    && mv /tmp/p.json package.json
RUN npm install
# Código fuente
COPY infra/apps/console ./
ARG NEXT_PUBLIC_BACKEND_API=http://192.168.8.235:8000
ENV NEXT_PUBLIC_BACKEND_API=$NEXT_PUBLIC_BACKEND_API
RUN npm run build

FROM node:22.12-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
