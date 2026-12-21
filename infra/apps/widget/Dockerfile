# Se construye desde la raíz del monorepo:  docker build -f apps/widget/Dockerfile .
FROM node:22.12-alpine AS build
WORKDIR /repo
COPY package.json package-lock.json ./
COPY packages ./packages
COPY apps/widget ./apps/widget
RUN npm ci --workspace @wuala/widget --include-workspace-root
RUN npm run build -w @wuala/widget

FROM nginx:1.27.3-alpine
COPY apps/widget/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/widget/dist /usr/share/nginx/html
