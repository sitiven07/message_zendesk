# Se construye desde la raíz del monorepo:  docker build -f apps/agent-desk/Dockerfile .
FROM node:22.12-alpine AS build
WORKDIR /repo
COPY package.json package-lock.json ./
COPY packages ./packages
COPY apps/agent-desk ./apps/agent-desk
RUN npm ci --workspace @wuala/agent-desk --include-workspace-root
RUN npm run build -w @wuala/agent-desk

FROM nginx:1.27.3-alpine
COPY apps/agent-desk/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/agent-desk/dist /usr/share/nginx/html
