# Construir desde la raíz del monorepo: docker build -f apps/console/Dockerfile .
FROM node:22.12-alpine AS build
WORKDIR /repo
COPY package.json package-lock.json ./
COPY packages ./packages
COPY apps/console ./apps/console
RUN npm install --workspace @wuala/console --include-workspace-root
ARG BACKEND_URL=http://backend:8000
RUN BACKEND_URL=$BACKEND_URL npm run build -w @wuala/console

FROM node:22.12-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /repo/apps/console/.next/standalone ./
COPY --from=build /repo/apps/console/.next/static ./apps/console/.next/static
COPY --from=build /repo/apps/console/public ./apps/console/public
EXPOSE 3000
CMD ["node", "apps/console/server.js"]
